"""Kasa Assistant listening with an accurate speech recognizer that runs on this computer.

Microphone audio (16 kHz) goes through Silero VAD, which finds where speech starts and ends, and each spoken
request is then recognized by Moonshine (see natural_voices.py, part "listening"). Nothing is recorded to disk
and no audio leaves the computer. The old Windows desktop recognizer is still used for the wake phrase and
for short yes/no confirmations, which it does well with a fixed list of phrases.
"""

from __future__ import annotations

import threading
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


def listen_from(chunks: Iterable, canceled: Callable[[], bool] = lambda: False, *, wait_for_speech: float = 8.0,
                longest: float = 12.0, pause: float = 0.7) -> str:
    """Recognize one spoken request from an iterable of 16 kHz float sample chunks.

    Waits up to ``wait_for_speech`` seconds for speech to start, ends after a ``pause`` of silence, and never
    takes more than ``longest`` seconds of speech. Returns '' if nothing was said or it was canceled."""
    recognizer()  # load before listening, so the first words are not lost
    vad = _vad(pause)
    pending: list = []
    speech: list = []
    heard_at: Optional[int] = None  # all timing is in audio received, so a slow computer never cuts you off
    ended_at: Optional[int] = None  # when the last piece of speech ended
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
            ended_at = received
        if vad.is_speech_detected():
            ended_at = None  # still talking (a comma or a breath is not the end)
        elif speech and ended_at is not None and received - ended_at >= pause * RATE:
            break  # a real pause after the request
        if heard_at is None and received > wait_for_speech * RATE:
            return ""
        if heard_at is not None and received - heard_at > (longest + 1) * RATE:
            break
    else:
        vad.flush()
    while not vad.empty():
        speech.extend(vad.front.samples)
        vad.pop()
    if not speech or canceled():
        return ""
    return transcribe(speech[: int(longest * RATE)])


def listen(canceled: Callable[[], bool] = lambda: False, *, dictation: bool = False) -> str:
    """Listen on the default microphone for one request (or, with ``dictation``, a message with longer
    pauses allowed)."""
    from ..platform_win.wave_in import Microphone
    with Microphone(RATE) as mic:
        return listen_from(mic.chunks(canceled), canceled, pause=1.2 if dictation else 0.7,
                           longest=30.0 if dictation else 12.0)
