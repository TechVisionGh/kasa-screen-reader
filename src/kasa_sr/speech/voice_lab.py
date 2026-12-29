"""Offline Eloquent comparisons with fixed public test text, not model training."""
from __future__ import annotations

import json
import sys
import tempfile
import time
import wave
from pathlib import Path

from .eloquence import EloquenceBackend, bundled_eci_dll

SAMPLE = ("Settings applied. Bold on. Undo. Nothing changed. "
          "The office file is ready. Please check the pronunciation and navigate to the next item.")
# A/B comparison at both requested rates and dialects, plus a moderate fast-reading check.
PROFILES = (
    ("us-11", 65536, 11025, 0, {}),
    ("us-22", 65536, 22050, 0, {}),
    ("uk-11", 65537, 11025, 0, {}),
    ("uk-22", 65537, 22050, 0, {}),
    ("uk-fast", 65537, 22050, 4, {}),
    ("uk-inflection", 65537, 22050, 0, {"inflection": 55}),
)


def capture(dll, cache, profile, folder, backend=EloquenceBackend):
    name, dialect, requested, rate, shape = profile
    voice = backend(dll, dialect, cache, sample_rate=requested, shape=shape,
                    test_pcm=True, capture_pcm=True)
    try:
        if voice.select_voice(("Reed",)) != "Reed":
            raise RuntimeError("Reed unavailable")
        voice.set_volume(100)
        voice.set_boost(100)  # raw synthesis, not playback gain
        start = time.monotonic()
        voice.speak(SAMPLE, rate, 0)
        deadline = start + 30
        while voice.is_speaking() and time.monotonic() < deadline:
            time.sleep(0.02)
        if voice.is_speaking() or not voice.test_pcm_result or not voice.captured_pcm:
            raise RuntimeError("PCM capture incomplete")
        samples, peak, actual = voice.test_pcm_result
        pcm = voice.captured_pcm
        if actual not in (8000, 11025, 22050) or samples <= 0 or len(pcm) != samples * 2 or not 500 <= peak <= 32768:
            raise RuntimeError("Invalid or silent PCM capture")
        path = folder / (name + ".wav")
        with path.open("xb") as stream, wave.open(stream, "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(actual)
            out.writeframes(pcm)
        return {"profile": name, "requested_hz": requested, "actual_hz": actual,
                "sample_count": samples, "seconds": round(samples / actual, 3),
                "peak": peak, "generation_seconds": round(time.monotonic() - start, 3),
                "dialect": dialect, "rate": rate, "shape": shape, "wav": path.name}
    finally:
        voice.close()


def run(folder: Path) -> int:
    if sys.platform != "win32":
        print("Kasa Voice Lab requires Windows and an installed Eloquent runtime.")
        return 1
    dll = bundled_eci_dll()
    if not dll:
        print("Bundled Eloquent runtime missing.")
        return 1
    try:
        folder.mkdir()
    except OSError as exc:
        print(f"Choose a new output folder: {exc}")
        return 1
    folder = folder.resolve()
    results = []
    with tempfile.TemporaryDirectory(prefix="kasa-voice-lab-") as cache:
        for profile in PROFILES:
            try:
                result = capture(dll, Path(cache), profile, folder)
            except Exception as exc:
                result = {"profile": profile[0], "error": str(exc)}
            results.append(result)
            print(json.dumps(result), flush=True)
    report = {"sample": SAMPLE, "engine": "Third-party ETI Eloquence",
              "method": "Raw PCM; no playback gain or resampling. Listening tests are required.",
              "results": results}
    with (folder / "report.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)
    return int(any("error" in result for result in results))
