"""Plays 16-bit mono PCM through the Windows waveOut API, and stops at once.

Used by the natural voices: each sentence is queued as one buffer while the next is being made, and
``stop`` (Ctrl) drops everything queued without waiting for the current buffer to finish. On other systems a
silent stand-in keeps the same timing, so the speech logic can be tested anywhere.
"""

from __future__ import annotations

import sys
import threading
import time
from typing import List


class SilentOut:
    """Same interface, no sound: "plays" for as long as the audio would last."""

    def __init__(self, rate: int) -> None:
        self.rate = rate
        self._until = 0.0
        self._paused_left = None  # seconds of audio left while paused
        self._lock = threading.Lock()

    def play(self, pcm: bytes) -> None:
        with self._lock:
            if self._paused_left is not None:
                self._paused_left += len(pcm) / 2 / self.rate
                return
            start = max(time.monotonic(), self._until)
            self._until = start + len(pcm) / 2 / self.rate

    def busy(self) -> bool:
        with self._lock:
            if self._paused_left is not None:
                return self._paused_left > 0
            return time.monotonic() < self._until

    def pause(self) -> None:
        with self._lock:
            if self._paused_left is None:
                self._paused_left = max(0.0, self._until - time.monotonic())

    def resume(self) -> None:
        with self._lock:
            if self._paused_left is not None:
                self._until = time.monotonic() + self._paused_left
                self._paused_left = None

    def stop(self) -> None:
        with self._lock:
            self._until = 0.0
            if self._paused_left is not None:
                self._paused_left = 0.0

    def close(self) -> None:
        self.stop()


class WaveOut:  # pragma: no cover - Windows only
    WHDR_DONE = 0x1

    def __init__(self, rate: int) -> None:
        import ctypes
        from ctypes import wintypes

        self.rate = rate
        self._ctypes = ctypes
        self._winmm = winmm = ctypes.WinDLL("winmm")

        class WaveFormat(ctypes.Structure):
            _fields_ = [("wFormatTag", wintypes.WORD), ("nChannels", wintypes.WORD),
                        ("nSamplesPerSec", wintypes.DWORD), ("nAvgBytesPerSec", wintypes.DWORD),
                        ("nBlockAlign", wintypes.WORD), ("wBitsPerSample", wintypes.WORD), ("cbSize", wintypes.WORD)]

        class WaveHdr(ctypes.Structure):
            _fields_ = [("lpData", ctypes.c_void_p), ("dwBufferLength", wintypes.DWORD),
                        ("dwBytesRecorded", wintypes.DWORD), ("dwUser", ctypes.c_void_p), ("dwFlags", wintypes.DWORD),
                        ("dwLoops", wintypes.DWORD), ("lpNext", ctypes.c_void_p), ("reserved", ctypes.c_void_p)]

        self._Hdr = WaveHdr
        winmm.waveOutOpen.argtypes = [ctypes.POINTER(wintypes.HANDLE), wintypes.UINT, ctypes.POINTER(WaveFormat),
                                      ctypes.c_size_t, ctypes.c_size_t, wintypes.DWORD]
        args = [wintypes.HANDLE, ctypes.POINTER(WaveHdr), wintypes.UINT]
        winmm.waveOutPrepareHeader.argtypes = args
        winmm.waveOutWrite.argtypes = args
        winmm.waveOutUnprepareHeader.argtypes = args
        winmm.waveOutReset.argtypes = [wintypes.HANDLE]
        winmm.waveOutPause.argtypes = [wintypes.HANDLE]
        winmm.waveOutRestart.argtypes = [wintypes.HANDLE]
        winmm.waveOutClose.argtypes = [wintypes.HANDLE]
        self._handle = wintypes.HANDLE()
        fmt = WaveFormat(1, 1, rate, rate * 2, 2, 16, 0)
        result = winmm.waveOutOpen(ctypes.byref(self._handle), 0xFFFFFFFF, ctypes.byref(fmt), 0, 0, 0)
        if result:
            raise OSError(f"Windows could not open the audio output ({result}).")
        self._queued: List[tuple] = []  # (header, buffer): both must stay alive until played
        self._lock = threading.Lock()

    def _collect(self) -> None:
        keep = []
        for hdr, buf in self._queued:
            if hdr.dwFlags & self.WHDR_DONE:
                self._winmm.waveOutUnprepareHeader(self._handle, self._ctypes.byref(hdr), self._ctypes.sizeof(hdr))
            else:
                keep.append((hdr, buf))
        self._queued = keep

    def play(self, pcm: bytes) -> None:
        if not pcm:
            return
        ctypes = self._ctypes
        with self._lock:
            self._collect()
            buf = ctypes.create_string_buffer(pcm, len(pcm))
            hdr = self._Hdr(ctypes.cast(buf, ctypes.c_void_p), len(pcm), 0, None, 0, 0)
            if self._winmm.waveOutPrepareHeader(self._handle, ctypes.byref(hdr), ctypes.sizeof(hdr)):
                return
            if self._winmm.waveOutWrite(self._handle, ctypes.byref(hdr), ctypes.sizeof(hdr)):
                self._winmm.waveOutUnprepareHeader(self._handle, ctypes.byref(hdr), ctypes.sizeof(hdr))
                return
            self._queued.append((hdr, buf))

    def busy(self) -> bool:
        with self._lock:
            self._collect()
            return bool(self._queued)

    def pause(self) -> None:
        with self._lock:
            self._winmm.waveOutPause(self._handle)

    def resume(self) -> None:
        with self._lock:
            self._winmm.waveOutRestart(self._handle)

    def stop(self) -> None:
        with self._lock:
            self._winmm.waveOutReset(self._handle)  # marks every queued buffer done at once
            self._collect()

    def close(self) -> None:
        self.stop()
        with self._lock:
            self._winmm.waveOutClose(self._handle)


def open_output(rate: int):
    if sys.platform == "win32":
        return WaveOut(rate)
    return SilentOut(rate)
