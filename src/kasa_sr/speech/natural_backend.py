"""The "natural" speech driver: neural voices that run on this computer (see natural_voices.py).

Speech is made one sentence at a time on a background thread and queued for playback, so the first words
start quickly and Kasa's speech thread is never blocked. Every request carries a generation number: a stop
(Ctrl) or a newer phrase bumps it, the audio queue is emptied at once, and any sentence still being made for
the old request is thrown away instead of being played late.
"""

from __future__ import annotations

import queue
import threading
import time
from collections import OrderedDict
from typing import Callable, List, Optional, Sequence

from . import natural_voices as nv
from .backends import SpeechBackend


#: The Twi voice's dictionary and its Gemini learner, set by the runtime (None: words are said as written).
TWI_WORDS = None
TWI_LEARNER = None


def _call(out, name: str) -> None:
    method = getattr(out, name, None)
    if method is not None:
        try:
            method()
        except Exception:
            pass


class NaturalSpeaker:
    """Speaks with one natural voice. Thread safe: speak, stop and busy may be called from any thread."""

    def __init__(self, voice: nv.Voice, output_factory: Optional[Callable[[int], object]] = None,
                 synthesize: Optional[Callable] = None) -> None:
        from ..platform_win.wave_out import open_output
        self.voice = voice
        self.volume = 100
        self._open_output = output_factory or open_output
        self._synthesize = synthesize or self._generate
        self._outputs: dict = {}
        self._jobs: "queue.Queue" = queue.Queue()
        self._generation = 0
        self._failed_generation: Optional[int] = None
        self._closed = False
        self._pending = 0  # jobs queued or being made; counted under the lock, so busy() never blinks
        self._making: Optional[int] = None  # generation of the job being made
        self._paused = False
        # Short phrases already built, so arrowing back and forth through a menu is heard at once.
        self._cache: "OrderedDict[tuple, tuple]" = OrderedDict()
        self._cache_bytes = 0
        self._last_slow_note = 0.0
        self._lock = threading.Lock()
        self._capacity_wake = threading.Event()
        self._thread = threading.Thread(target=self._run, name="kasa-natural-voice", daemon=True)
        self._thread.start()

    # ------------------------------------------------------------------ public
    def speak(self, text: str, rate: int = 0, *, after: bool = False, event_sink=None) -> int:
        if self.voice.model == "nanotwi" and TWI_WORDS is not None:
            # The Twi voice's own dictionary (twi_words.py): your words, and those learned from Gemini.
            if TWI_LEARNER is not None:
                try:
                    TWI_LEARNER.offer(text)
                except Exception:
                    pass
            text = TWI_WORDS.apply(text)
        elif self.voice.model == "afritts" and TWI_WORDS is not None:
            text = TWI_WORDS.apply(text, mine_only=True)  # English words stay English for this voice
        with self._lock:
            if self._closed:
                raise RuntimeError("Natural speaker is closed")
            if not after:
                self._stop_locked()
                self._resume_outputs()  # new speech is never left silent by an earlier pause
            generation = self._generation
            self._pending += 1
            self._jobs.put((generation, text, rate, self.voice, event_sink))
            self._capacity_wake.set()
        return generation

    def _stop_locked(self) -> None:
        self._generation += 1
        self._drain()
        for rate, out in list(self._outputs.items()):
            try:
                out.stop()
            except Exception:
                _call(out, "close")
                self._outputs.pop(rate, None)
        self._capacity_wake.set()

    def stop(self) -> None:
        with self._lock:
            if not self._closed:
                self._stop_locked()

    def _stop_generation(self, generation: int) -> None:
        with self._lock:
            if not self._closed and generation == self._generation:
                self._stop_locked()

    def pause(self) -> None:
        """Shift: hold the voice where it is. Sentences still being made wait behind it."""
        with self._lock:
            self._paused = True
            for out in self._outputs.values():
                _call(out, "pause")

    def resume(self) -> None:
        with self._lock:
            self._resume_outputs()
            self._capacity_wake.set()

    def _resume_outputs(self) -> None:  # called with the lock held
        if self._paused:
            self._paused = False
            for out in self._outputs.values():
                _call(out, "resume")

    def busy(self) -> bool:
        with self._lock:
            # A job still being made for a stopped request does not count: it will be thrown away.
            waiting = self._pending - (1 if self._making is not None and self._making != self._generation else 0)
            return waiting > 0 or any(out.busy() for out in self._outputs.values())

    def wait(self, canceled: Callable[[], bool] = lambda: False, timeout: float = 60.0,
             *, generation: Optional[int] = None) -> bool:
        """True only when this generation drains successfully; never stop newer speech."""
        with self._lock:
            generation = self._generation if generation is None else generation
        end = time.monotonic() + timeout
        while True:
            if canceled() or time.monotonic() > end:
                self._stop_generation(generation)
                return False
            with self._lock:
                if self._closed or generation != self._generation:
                    return False
                waiting = self._pending - (1 if self._making is not None and self._making != generation else 0)
                if waiting <= 0 and not any(out.busy() for out in self._outputs.values()):
                    return self._failed_generation != generation
            time.sleep(0.05)

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            self._stop_locked()
            self._jobs.put(None)
            for out in self._outputs.values():
                _call(out, "close")
            self._outputs.clear()

    # ----------------------------------------------------------------- worker
    def _drain(self) -> None:  # called with the lock held
        try:
            while True:
                if self._jobs.get_nowait() is not None:
                    self._pending -= 1
        except queue.Empty:
            pass

    @staticmethod
    def _generate(voice: nv.Voice, text: str, speed: float):
        if voice.model == "afritts":
            return nv.afritts_generate(voice, text, speed)
        audio = nv.engine(voice.model).generate(text, sid=voice.speaker, speed=speed)
        if voice.model == "nanotwi":
            return nv.louder(list(audio.samples)), audio.sample_rate
        return audio.samples, audio.sample_rate

    def _output(self, rate: int):
        out = self._outputs.get(rate)
        if out is None:
            out = self._outputs[rate] = self._open_output(rate)
            if self._paused:
                _call(out, "pause")
        return out

    CACHE_MAX_LETTERS = 80
    CACHE_MAX_BYTES = 24 * 1024 * 1024
    CACHE_MAX_ENTRIES = 512
    MAX_AUDIO_AHEAD_S = 4.0

    def _build(self, voice: nv.Voice, piece: str, rate: int, *, first: bool = False):
        """16 bit audio for one sentence: from the cache when this exact phrase was built before."""
        volume = self.volume  # snapshot: a concurrent slider move must not poison a cache entry
        trim = first and voice.model not in ("nanotwi", "afritts")
        key = (voice.name, rate, volume, piece, trim)
        hit = self._cache.get(key)
        if hit is not None:
            self._cache.move_to_end(key)
            return hit
        started = time.monotonic()
        samples, sample_rate = self._synthesize(voice, piece, nv.rate_to_speed(rate))
        if not isinstance(sample_rate, int) or sample_rate <= 0:
            raise ValueError("Invalid speech sample rate")
        if trim:
            samples = nv.trim_initial_silence(samples, sample_rate)
        pcm = nv.to_pcm16(samples, volume)
        took = time.monotonic() - started
        if took > 0.6 and time.monotonic() - self._last_slow_note > 30:
            self._last_slow_note = time.monotonic()
            from .backends import _trace
            audio = len(pcm) / 2 / max(1, sample_rate)
            _trace(f"natural voice: {voice.name} took {took:.1f}s to build {len(piece)} letters "
                   f"({audio:.1f}s of speech)")
        if pcm and len(piece) <= self.CACHE_MAX_LETTERS and len(pcm) <= self.CACHE_MAX_BYTES:
            self._cache[key] = (pcm, sample_rate)
            self._cache_bytes += len(pcm)
            while (self._cache_bytes > self.CACHE_MAX_BYTES or len(self._cache) > self.CACHE_MAX_ENTRIES) and self._cache:
                _, (old, _) = self._cache.popitem(last=False)
                self._cache_bytes -= len(old)
        return pcm, sample_rate

    def _wait_for_capacity(self, generation: int) -> bool:
        """Keep a small playback runway, not an entire document's PCM in memory."""
        while True:
            with self._lock:
                if generation != self._generation:
                    return False
                ahead = sum(getattr(out, "queued_ahead_seconds", lambda: 0.0)()
                            for out in self._outputs.values())
                if not self._paused and ahead < self.MAX_AUDIO_AHEAD_S:
                    return True
                self._capacity_wake.clear()
            self._capacity_wake.wait(0.05)

    def _run(self) -> None:
        while True:
            job = self._jobs.get()
            if job is None:
                return
            generation, text, rate, voice, event_sink = job
            with self._lock:
                self._making = generation
            try:
                pieces = nv.sentences(text)
                if voice.model in ("kokoro", "afritts"):
                    pieces = nv.first_clause_apart(pieces)
                for index, piece in enumerate(pieces):
                    if not self._wait_for_capacity(generation):
                        break
                    pcm, sample_rate = self._build(voice, piece, rate, first=index == 0)
                    if not pcm:
                        raise RuntimeError("Natural voice returned empty audio")
                    if generation != self._generation:
                        break  # stopped while this sentence was being made: never play it late
                    with self._lock:
                        if generation == self._generation:
                            out = self._output(sample_rate)
                            try:
                                out.play(pcm)
                            except Exception:
                                # Do not replay a partially submitted phrase. Dispose of this
                                # endpoint so the next key can open the newly available device.
                                self._outputs.pop(sample_rate, None)
                                _call(out, "stop")
                                _call(out, "close")
                                raise
                            onset = time.perf_counter() if index == 0 else None
                        else:
                            onset = None
                    if onset is not None and event_sink is not None:
                        try:
                            event_sink("onset", onset)
                        except Exception:
                            pass  # an observer must not break the voice worker
            except Exception as exc:  # a voice problem must never stop Kasa
                from .backends import _trace
                _trace(f"natural voice: could not speak ({type(exc).__name__})")
                with self._lock:
                    if generation == self._generation:
                        self._failed_generation = generation
                if event_sink is not None:
                    try:
                        event_sink("failure")
                    except Exception:
                        pass
            finally:
                with self._lock:
                    self._pending = max(0, self._pending - 1)
                    self._making = None


class NaturalVoiceBackend(SpeechBackend):
    """Kasa speech driver "natural"."""

    scoped_audio_events = True
    reports_first_audio = True  # audio_onset when the first piece starts playing (Speech Health Monitor)

    name = "natural"

    def __init__(self) -> None:
        voices = nv.voices_installed()
        if not voices:
            raise RuntimeError("No natural voice is installed.")
        self._voices = voices
        # Do not start a second worker until the model has loaded successfully.
        nv.engine(voices[0].model)
        self._speaker = NaturalSpeaker(voices[0])

    @property
    def build_seconds_per_char(self) -> float:
        """How long this voice may take to build each letter before playing (used for the stuck check).
        Kokoro voices take about a second for a short phrase on a laptop; the Piper voice is quick."""
        # The Africa-TTS voices take about as long to build a phrase as to say it, plus a second.
        return {"kokoro": 0.15, "afritts": 0.25}.get(self._speaker.voice.model, 0.03)

    def speak(self, text: str, rate: int, pitch: int) -> None:
        self._speaker.speak(text, rate, event_sink=getattr(self, "_event_sink", None))

    def speak_after(self, text: str, rate: int, pitch: int) -> None:
        self._speaker.speak(text, rate, after=True, event_sink=getattr(self, "_event_sink", None))

    def cancel(self) -> None:
        self._speaker.stop()
        self._speaker.resume()

    def pause(self) -> None:
        self._speaker.pause()

    def resume(self) -> None:
        self._speaker.resume()

    def is_speaking(self) -> bool:
        return self._speaker.busy()

    def set_volume(self, volume: int) -> None:
        self._speaker.volume = max(0, min(100, int(volume)))

    def list_voices(self) -> List[str]:
        return [v.name for v in self._voices]

    def select_voice(self, hints: Sequence[str]) -> Optional[str]:
        for hint in hints:
            voice = nv.find_voice(hint)
            if voice is not None and voice in self._voices:
                self._speaker.stop()
                self._speaker.voice = voice
                # Load the voice now, not on its first phrase (Linda's first phrase took 1.8 s on 20 December).
                threading.Thread(target=nv.engine, args=(voice.model,), name="kasa-voice-load", daemon=True).start()
                return voice.name
        return None

    def close(self) -> None:
        self._speaker.close()


# ------------------------------------------------------------------ the assistant's own voice
_assistant: Optional[NaturalSpeaker] = None
_auxiliary_lock = threading.Lock()


def assistant_speaker(voice_name: str = nv.DEFAULT_ASSISTANT) -> Optional[NaturalSpeaker]:
    """The assistant's natural voice, or None when the assistant voices are not installed."""
    global _assistant
    if not nv.installed("assistant"):
        return None
    voice = nv.find_voice(voice_name) or nv.find_voice(nv.DEFAULT_ASSISTANT)
    if voice is None or voice.model != "kokoro":
        voice = nv.find_voice(nv.DEFAULT_ASSISTANT)
    if voice is None:
        return None
    with _auxiliary_lock:
        if _assistant is None:
            _assistant = NaturalSpeaker(voice)
        else:
            _assistant.voice = voice
        return _assistant


def say_and_wait(text: str, canceled: Callable[[], bool] = lambda: False, voice_name: str = nv.DEFAULT_ASSISTANT,
                 rate: int = 0) -> bool:
    """Speak with the assistant's natural voice and wait until it is heard (so the microphone, opened next,
    does not hear the assistant). False when no natural assistant voice is installed or it could not speak."""
    try:
        speaker = assistant_speaker(voice_name)
    except Exception:
        return False
    if speaker is None:
        return False
    try:
        generation = speaker.speak(text, rate)
        return speaker.wait(canceled, generation=generation)
    except Exception:
        return False


# ------------------------------------------------------------------ the Twi voice for translated reading
_twi: Optional[NaturalSpeaker] = None


def twi_speaker() -> Optional[NaturalSpeaker]:
    """The Twi voice, for reading a translation aloud, or None when it is not downloaded."""
    global _twi
    if not nv.installed("twi_voice"):
        return None
    with _auxiliary_lock:
        if _twi is None:
            voice = nv.find_voice("Natural Twi, Asante Twi, fast")
            if voice is None:
                return None
            _twi = NaturalSpeaker(voice)
        return _twi

