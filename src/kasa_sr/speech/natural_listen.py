"""Kasa Assistant listening with an accurate speech recognizer that runs on this computer.

Microphone audio (16 kHz) goes through Silero VAD, which finds where speech starts and ends, and each spoken
request is then recognized by Moonshine (see natural_voices.py, part "listening"). Nothing is recorded to disk
and no audio leaves the computer. The old Windows desktop recognizer is still used for the wake phrase and
for short yes/no confirmations, which it does well with a fixed list of phrases.
"""

from __future__ import annotations

import re
import threading
import time
from typing import Callable, Iterable, Optional

from . import natural_voices as nv

RATE = 16000
WINDOW = 512  # Silero VAD works on 32 ms windows at 16 kHz

_lock = threading.Lock()
_recognizer = None


def ready() -> bool:
    try:
        return nv.installed("listening")
    except Exception:
        return False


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


def transcribe(samples) -> str:
    rec = recognizer()
    stream = rec.create_stream()
    # A little silence around the speech: without it the recognizer often dropped the last word
    # ("what's the time now" came back as "what's the").
    padded = [0.0] * int(0.3 * RATE) + list(samples) + [0.0] * int(0.5 * RATE)
    stream.accept_waveform(RATE, padded)
    rec.decode_stream(stream)
    return " ".join((stream.result.text or "").split())


def transcribe_long(samples, canceled: Callable[[], bool] = lambda: False) -> str:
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
            pieces.append(transcribe(vad.front.samples))
            vad.pop()
    vad.flush()
    while not vad.empty():
        pieces.append(transcribe(vad.front.samples))
        vad.pop()
    return " ".join(p for p in pieces if p).strip()


def listen_from(chunks: Iterable, canceled: Callable[[], bool] = lambda: False, *, wait_for_speech: float = 8.0,
                longest: float = 12.0, pause: float = 0.9, vad=None) -> str:
    """Recognize one spoken request from an iterable of 16 kHz float sample chunks.

    Waits up to ``wait_for_speech`` seconds for speech to start, ends after a ``pause`` of silence, and never
    takes more than ``longest`` seconds of speech. Returns '' if nothing was said or it was canceled."""
    recognizer()  # load before listening, so the first words are not lost
    vad = vad if vad is not None else _vad(pause)
    pending: list = []
    speech: list = []
    heard_at: Optional[int] = None  # all timing is in audio received, so a slow computer never cuts you off
    received = 0
    for chunk in chunks:
        if canceled():
            return ""
        pending.extend(chunk)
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
    if not speech or canceled():
        return ""
    text = transcribe(speech[: int(longest * RATE)])
    return "" if canceled() else text


def listen(canceled: Callable[[], bool] = lambda: False, *, dictation: bool = False,
           on_ready: Callable[[], None] | None = None) -> str:
    """Listen on the default microphone for one request (or, with ``dictation``, a message with longer
    pauses allowed)."""
    from ..platform_win.wave_in import Microphone
    recognizer()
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
                           wait_for_speech=10.0 if dictation else 6.0,
                           longest=30.0 if dictation else 12.0, vad=vad)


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
    pending: list = []
    for chunk in chunks:
        if canceled():
            return None
        pending.extend(chunk)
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
            rest = wake_words(transcribe(samples))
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
