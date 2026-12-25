"""Short sounds ("earcons") so you know at once that Kasa started or stopped, before any speech.

The sounds are generated here (no audio files to ship or license). Kasa's own signature is a warm, round
open step: on start, a low root rising through its fifth to the octave (G, D, G); on exit, the same falling
back down. The open fifth and lower register give it its own character, rather than the bright major scale
other readers use. They are written once as WAV files to Kasa's settings folder, under a version suffix so a
new signature replaces the one an existing user already has.
"""
from __future__ import annotations

import io
import math
import struct
import sys
import wave
from pathlib import Path
from typing import List, Optional, Tuple

RATE = 22050

# Bumped whenever the start/exit signature changes, so the cached WAV in a user's settings folder is rewritten
# instead of the old sound lingering.
EARCON_VERSION = 2

# Kasa's signature: an open root-fifth-octave on G (warm, round), rising to start and falling to exit.
START_NOTES: List[Tuple[float, float]] = [(392.00, 0.0), (587.33, 0.13), (783.99, 0.26)]
EXIT_NOTES: List[Tuple[float, float]] = [(783.99, 0.0), (587.33, 0.1), (392.00, 0.2)]


def chime(notes: List[Tuple[float, float]], length: float = 0.95, volume: float = 0.32) -> bytes:
    """16-bit mono WAV bytes: each note is a bell-like tone (fundamental + soft overtone, fast decay)."""
    n = int(RATE * length)
    buf = [0.0] * n
    for freq, start in notes:
        s0 = int(start * RATE)
        for i in range(s0, n):
            t = (i - s0) / RATE
            env = math.exp(-t * 6.0) * min(1.0, t * 400)  # 2.5 ms attack, bell decay
            buf[i] += env * (math.sin(2 * math.pi * freq * t) + 0.25 * math.sin(4 * math.pi * freq * t))
    peak = max(1e-9, max(abs(x) for x in buf))
    scale = volume * 32767 / peak
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", int(x * scale)) for x in buf))
    return out.getvalue()


def ensure_sound(folder: Path, name: str) -> Path:
    path = folder / f"{name}-v{EARCON_VERSION}.wav"
    if not path.exists():
        folder.mkdir(parents=True, exist_ok=True)
        if name.startswith("progress") and name[8:].isdigit():
            from ..core.calm import progress_notes
            path.write_bytes(chime(progress_notes(int(name[8:])), length=0.09, volume=0.22))
        elif name in ("focus-mode", "browse-mode"):
            pitches = (560, 880) if name == "focus-mode" else (880, 560)
            path.write_bytes(chime([(pitches[0], 0.0), (pitches[1], 0.065)], length=0.16, volume=0.20))
        else:
            path.write_bytes(chime(START_NOTES if name == "start" else EXIT_NOTES))
    return path


def _play_on_device(path: Path, wait: bool) -> bool:  # pragma: no cover - Windows only
    """Play the sound through the chosen output device (the same card as the speech), not the default one.
    Raises on any trouble so play() can fall back to the simple default-device path."""
    import threading
    import time
    import wave as _wave
    from ..platform_win.wave_out import open_output
    with _wave.open(str(path), "rb") as w:
        rate = w.getframerate()
        pcm = w.readframes(w.getnframes())
    out = open_output(rate)
    out.play(pcm)
    if wait:
        while out.busy():
            time.sleep(0.01)
        out.close()
        return True

    def _drain() -> None:
        try:
            while out.busy():
                time.sleep(0.02)
        finally:
            try:
                out.close()
            except Exception:
                pass

    threading.Thread(target=_drain, name="kasa-earcon", daemon=True).start()
    return True


def play(name: str, folder: Optional[Path] = None, wait: bool = False) -> bool:  # pragma: no cover - Windows only
    if sys.platform != "win32":
        return False
    try:
        from ..core.settings import default_config_dir
        path = ensure_sound((folder or default_config_dir()) / "sounds", name)
    except Exception:
        return False
    # When a specific sound card is chosen, play the sound there too, so Kasa's whole sound scheme follows the
    # speech onto that card, the way NVDA does. Any trouble falls through to the default-device path below.
    try:
        from ..platform_win.wave_out import preferred_output_device
        if preferred_output_device() and _play_on_device(path, wait):
            return True
    except Exception:
        pass
    try:
        import winsound
        flags = winsound.SND_FILENAME | winsound.SND_NODEFAULT | (0 if wait else winsound.SND_ASYNC)
        winsound.PlaySound(str(path), flags)
        return True
    except Exception:
        return False
