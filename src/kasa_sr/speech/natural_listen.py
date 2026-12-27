"""Kasa Assistant listening with an accurate speech recognizer that runs on this computer.

Microphone audio (16 kHz) goes through Silero VAD, which finds where speech starts and ends, and each spoken
request is then recognized by Moonshine (see natural_voices.py, part "listening"). Nothing is recorded to disk
and no audio leaves the computer. The old Windows desktop recognizer is still used for the wake phrase and
for short yes/no confirmations, which it does well with a fixed list of phrases.
"""

from __future__ import annotations

import os
import re
import threading
import time
from typing import Callable, Iterable, Optional

from . import natural_voices as nv

RATE = 16000
WINDOW = 512  # Silero VAD works on 32 ms windows at 16 kHz

_lock = threading.Lock()
_recognizer = None
_twi = None

#: "en" (Moonshine, English) or "twi" (Whisper for Akan), set from Kasa's settings.
LANGUAGE = "en"


def ready(language: str = "") -> bool:
    language = language or LANGUAGE
    try:
        return nv.installed("twi" if language == "twi" else "listening")
    except Exception:
        return False


def twi_ready() -> bool:
    return ready("twi")


def bytes_text(text: str) -> str:
    """The Twi model's tokens are bytes written as Latin-1 letters (so no letter is lost between tokens, as ɛ and
    ɔ were); turn them back into the real text."""
    try:
        return " ".join(text.encode("latin-1").decode("utf-8", "replace").split())
    except UnicodeEncodeError:
        return " ".join(text.split())


def twi_recognizer():
    global _twi
    with _lock:
        if _twi is None:
            from ..core.addons import add_site
            add_site(nv.pack_dir() / "site", ("sherpa_onnx/lib",))
            import sherpa_onnx
            d = nv.pack_dir() / nv.AKAN_DIR
            _twi = sherpa_onnx.OfflineRecognizer.from_whisper(
                encoder=str(d / "encoder.int8.onnx"), decoder=str(d / "decoder.int8.onnx"),
                tokens=str(d / "tokens.txt"), language="", task="transcribe",
                num_threads=max(1, min(4, (os.cpu_count() or 2))), tail_paddings=-1)
        return _twi


def _load(language: str):
    return twi_recognizer() if language == "twi" else recognizer()


def recognizer():
    global _recognizer
    with _lock:
        if _recognizer is None:
            from ..core.addons import add_site
            add_site(nv.pack_dir() / "site", ("sherpa_onnx/lib",))
            import sherpa_onnx
            d = nv.pack_dir() / nv.MOONSHINE_DIR
            _recognizer = sherpa_onnx.OfflineRecognizer.from_moonshine(
                preprocessor=str(d / "preprocess.onnx"), encoder=str(d / "encode.int8.onnx"),
                uncached_decoder=str(d / "uncached_decode.int8.onnx"),
                cached_decoder=str(d / "cached_decode.int8.onnx"), tokens=str(d / "tokens.txt"), num_threads=2)
        return _recognizer


def _vad(silence: float):
    import sherpa_onnx
    config = sherpa_onnx.VadModelConfig()
    config.silero_vad.model = str(nv.pack_dir() / "model" / nv.VAD.name)
    config.silero_vad.min_silence_duration = silence
    config.silero_vad.min_speech_duration = 0.2
    config.silero_vad.threshold = 0.5
    config.sample_rate = RATE
    return sherpa_onnx.VoiceActivityDetector(config, buffer_size_in_seconds=40)


def transcribe(samples, language: str = "") -> str:
    language = language or LANGUAGE
    if language == "twi":
        rec = twi_recognizer()
        stream = rec.create_stream()
        stream.accept_waveform(RATE, [0.0] * int(0.2 * RATE) + list(samples) + [0.0] * int(0.3 * RATE))
        rec.decode_stream(stream)
        return bytes_text(stream.result.text or "")
    rec = recognizer()
    stream = rec.create_stream()
    # A little silence around the speech: without it the recognizer often dropped the last word
    # ("what's the time now" came back as "what's the").
    padded = [0.0] * int(0.3 * RATE) + list(samples) + [0.0] * int(0.5 * RATE)
    stream.accept_waveform(RATE, padded)
    rec.decode_stream(stream)
    return " ".join((stream.result.text or "").split())


class Gain:
    """Make a quiet microphone loud enough to be heard (owner, 25 December: "when I talk it is not listening").
    Laptop microphones often record speech at a few percent of full scale, under the speech detector's
    threshold. The gain follows the loudest recent sound, so loud speech is never distorted, and silence is not
    blown up into noise: gain is capped at 8 times."""

    def __init__(self, target: float = 0.3, most: float = 8.0) -> None:
        self.target, self.most = target, most
        self.peak = 0.0

    def __call__(self, chunk):
        if not chunk:
            return chunk
        loud = max(abs(x) for x in chunk)
        self.peak = max(loud, self.peak * 0.995)
        if self.peak < 0.004:
            return chunk  # silence: leave it
        gain = min(self.most, max(1.0, self.target / self.peak))
        if gain <= 1.01:
            return chunk
        return [max(-1.0, min(1.0, x * gain)) for x in chunk]


def transcribe_long(samples, canceled: Callable[[], bool] = lambda: False, language: str = "") -> str:
    """A whole recording (a voice message), cut where the speaker pauses so each piece is short enough for the
    recognizer, then joined."""
    vad = _vad(0.5)
    pieces = []
    for start in range(0, len(samples), WINDOW):
        if canceled():
            return ""
        window = samples[start:start + WINDOW]
        if len(window) < WINDOW:
            window = list(window) + [0.0] * (WINDOW - len(window))
        vad.accept_waveform(window)
        while not vad.empty():
            pieces.append(transcribe(vad.front.samples, language))
            vad.pop()
    vad.flush()
    while not vad.empty():
        pieces.append(transcribe(vad.front.samples, language))
        vad.pop()
    return " ".join(p for p in pieces if p).strip()


#: Picks between the English and the Twi hearing of a request (set by the runtime): (english, twi) -> text.
CHOOSE: Optional[Callable[[str, str], str]] = None


def listen_from(chunks: Iterable, canceled: Callable[[], bool] = lambda: False, *, wait_for_speech: float = 8.0,
                longest: float = 12.0, pause: float = 0.9, vad=None, commands: bool = False,
                on_speech: Callable[[], None] | None = None) -> str:
    """Recognize one spoken request from an iterable of 16 kHz float sample chunks.

    Waits up to ``wait_for_speech`` seconds for speech to start, ends after a ``pause`` of silence, and never
    takes more than ``longest`` seconds of speech. Returns '' if nothing was said or it was canceled."""
    _load(LANGUAGE)  # load before listening, so the first words are not lost
    vad = vad if vad is not None else _vad(pause)
    gain = Gain()
    pending: list = []
    speech: list = []
    heard_at: Optional[int] = None  # all timing is in audio received, so a slow computer never cuts you off
    received = 0
    for chunk in chunks:
        if canceled():
            return ""
        pending.extend(gain(chunk))
        received += len(chunk)
        while len(pending) >= WINDOW:
            vad.accept_waveform(pending[:WINDOW])
            del pending[:WINDOW]
        if heard_at is None and vad.is_speech_detected():
            heard_at = received
        while not vad.empty():
            speech.extend(vad.front.samples)
            vad.pop()
            if heard_at is None:
                heard_at = received
        if speech and not vad.is_speech_detected():
            break  # Silero has already waited for the configured pause; don't wait twice.
        if heard_at is None and received > wait_for_speech * RATE:
            return ""
        if heard_at is not None and received - heard_at > (longest + 1) * RATE:
            break
    if canceled():
        return ""
    vad.flush()  # also flush when the maximum duration was reached during continuous speech
    while not vad.empty():
        speech.extend(vad.front.samples)
        vad.pop()
    if canceled():
        return ""
    if (speech or heard_at is not None) and on_speech is not None:
        on_speech()  # distinguish undecodable speech from ordinary silence
    if not speech:
        return ""
    speech = speech[: int(longest * RATE)]
    if commands and LANGUAGE == "twi" and ready("en"):
        # Kasa listens in Twi, but many requests are said in English ("what time is it", "open Word"). Hear
        # both, and let Kasa keep the one it understands (owner, 25 December: English requests were missed).
        english, twi = transcribe(speech, "en"), transcribe(speech, "twi")
        text = CHOOSE(english, twi) if CHOOSE is not None else (twi or english)
    else:
        text = transcribe(speech)
    return "" if canceled() else text


def listen(canceled: Callable[[], bool] = lambda: False, *, dictation: bool = False,
           on_ready: Callable[[], None] | None = None,
           on_speech: Callable[[], None] | None = None) -> str:
    """Listen on the default microphone for one request (or, with ``dictation``, a message with longer
    pauses allowed)."""
    from ..platform_win.wave_in import Microphone
    _load(LANGUAGE)
    pause = 1.2 if dictation else 0.9
    vad = _vad(pause)
    if canceled():
        return ""
    with Microphone(RATE) as mic:
        if canceled():
            return ""
        if on_ready:
            # Discard only audio from startup, before the ready cue; speech starting during
            # or immediately after the cue must remain in the queue.
            mic.discard_buffered()
            on_ready()  # model, VAD and actual microphone are ready before the talk cue
        return listen_from(mic.chunks(canceled), canceled, pause=pause,
                           wait_for_speech=10.0 if dictation else 9.0,
                           longest=30.0 if dictation else 12.0, vad=vad, commands=not dictation,
                           on_speech=on_speech)


_WAKE = re.compile(r"^\W*(?:(?:hey|hi|hello)\W+)?(?:kasa|casa|kassa|kaza|kasah|assistant)\b\W*(.*)$",
                   re.IGNORECASE | re.S)


def wake_words(text: str) -> Optional[str]:
    """If ``text`` starts with a wake phrase ("Hello Kasa", "Hey Kasa", "Hello Assistant"), what was said after
    it ('' if nothing), otherwise None. A bare "Kasa" alone does not count, so talk about Kasa does not wake it."""
    match = _WAKE.match(text.strip())
    if not match:
        return None
    if not re.match(r"^\W*(?:hey|hi|hello)\b", text.strip(), re.IGNORECASE):
        return None
    return match[1].strip(" ,.!?")


def wait_for_wake(chunks: Iterable, canceled: Callable[[], bool] = lambda: False, *, vad=None) -> Optional[str]:
    """Listen until someone says the wake phrase. Returns what followed it in the same breath ('' if
    nothing), or None if canceled. Only short stretches of speech are recognized, so it stays light."""
    recognizer()
    vad = vad if vad is not None else _vad(0.5)
    gain = Gain()  # wake audio needs the same quiet-microphone assistance as commands
    pending: list = []
    for chunk in chunks:
        if canceled():
            return None
        pending.extend(gain(chunk))
        while len(pending) >= WINDOW:
            vad.accept_waveform(pending[:WINDOW])
            del pending[:WINDOW]
        while not vad.empty():
            if canceled():
                return None
            samples = vad.front.samples
            vad.pop()
            if len(samples) > 8 * RATE:
                continue  # a long stretch of talk is a conversation in the room, not someone calling Kasa
            rest = wake_words(transcribe(samples, "en"))  # wake phrase is English, even in Twi mode
            if rest is not None and not canceled():
                return rest
    return None


def listen_for_wake(canceled: Callable[[], bool] = lambda: False) -> Optional[str]:
    from ..platform_win.wave_in import Microphone
    # Periodically reopen the default endpoint, even if a disconnected old device still returns silence.
    if canceled():
        return None
    recognizer()
    vad = _vad(0.5)
    deadline = time.monotonic() + 30.0
    def stop():
        return canceled() or time.monotonic() >= deadline
    with Microphone(RATE) as mic:
        return wait_for_wake(mic.chunks(stop), stop, vad=vad)


def choose_heard(english: str, twi: str, understood: Callable[[str], bool]) -> str:
    """The English hearing when Kasa understands it as a request; otherwise the Twi one (for Kasa AI)."""
    if english and understood(english):
        return english
    return twi or english
