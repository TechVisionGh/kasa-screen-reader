"""Short, user-requested Windows microphone recording and immediate local playback."""
from __future__ import annotations

from pathlib import Path
import tempfile
import uuid
import wave


def record_and_play(wait, seconds: float = 4.0) -> bool:
    import ctypes
    from ctypes import wintypes
    import winsound

    winmm = ctypes.WinDLL("winmm")
    send = winmm.mciSendStringW
    send.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.UINT, wintypes.HWND]
    send.restype = wintypes.DWORD
    alias = "kasa" + uuid.uuid4().hex

    def command(words: str) -> None:
        number = send(words, None, 0, None)
        if number:
            raise OSError(f"Windows audio capture error {number}")

    with tempfile.TemporaryDirectory(prefix="kasa-mic-") as temporary:
        path = Path(temporary) / "test.wav"
        command(f"open new type waveaudio alias {alias}")
        try:
            command(f"record {alias}")
            if wait(seconds):
                return False
            command(f"stop {alias}")
            command(f'save {alias} "{path}"')
        finally:
            send(f"close {alias}", None, 0, None)
        try:
            with wave.open(str(path), "rb") as sound:
                if sound.getnframes() == 0:
                    raise OSError("Windows returned an empty microphone recording.")
        except wave.Error as exc:
            raise OSError("Windows returned an unreadable microphone recording.") from exc
        winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_NODEFAULT)
        return True
