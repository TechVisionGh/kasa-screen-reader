"""Reads the default microphone through the Windows waveIn API: 16-bit mono, kept in memory only."""

from __future__ import annotations

import array
import sys
import time
from typing import Callable, Iterator, List


class Microphone:  # pragma: no cover - Windows only
    WHDR_DONE = 0x1
    BUFFERS = 8
    BUFFER_SECONDS = 0.1

    def __init__(self, rate: int = 16000) -> None:
        if sys.platform != "win32":
            raise OSError("The microphone reader needs Windows.")
        self.rate = rate
        self._handle = None
        self._headers: List[tuple] = []

    def __enter__(self) -> "Microphone":
        import ctypes
        from ctypes import wintypes
        self._ctypes = ctypes
        winmm = self._winmm = ctypes.WinDLL("winmm")

        class WaveFormat(ctypes.Structure):
            _fields_ = [("wFormatTag", wintypes.WORD), ("nChannels", wintypes.WORD),
                        ("nSamplesPerSec", wintypes.DWORD), ("nAvgBytesPerSec", wintypes.DWORD),
                        ("nBlockAlign", wintypes.WORD), ("wBitsPerSample", wintypes.WORD), ("cbSize", wintypes.WORD)]

        class WaveHdr(ctypes.Structure):
            _fields_ = [("lpData", ctypes.c_void_p), ("dwBufferLength", wintypes.DWORD),
                        ("dwBytesRecorded", wintypes.DWORD), ("dwUser", ctypes.c_void_p), ("dwFlags", wintypes.DWORD),
                        ("dwLoops", wintypes.DWORD), ("lpNext", ctypes.c_void_p), ("reserved", ctypes.c_void_p)]

        winmm.waveInOpen.argtypes = [ctypes.POINTER(wintypes.HANDLE), wintypes.UINT, ctypes.POINTER(WaveFormat),
                                     ctypes.c_size_t, ctypes.c_size_t, wintypes.DWORD]
        args = [wintypes.HANDLE, ctypes.POINTER(WaveHdr), wintypes.UINT]
        for name in ("waveInPrepareHeader", "waveInUnprepareHeader", "waveInAddBuffer"):
            getattr(winmm, name).argtypes = args
        for name in ("waveInStart", "waveInReset", "waveInClose"):
            getattr(winmm, name).argtypes = [wintypes.HANDLE]
        self._handle = wintypes.HANDLE()
        fmt = WaveFormat(1, 1, self.rate, self.rate * 2, 2, 16, 0)
        result = winmm.waveInOpen(ctypes.byref(self._handle), 0xFFFFFFFF, ctypes.byref(fmt), 0, 0, 0)
        if result:
            self._handle = None
            raise OSError(f"Windows could not open the microphone ({result}).")
        size = int(self.rate * self.BUFFER_SECONDS) * 2
        for _ in range(self.BUFFERS):
            buf = ctypes.create_string_buffer(size)
            hdr = WaveHdr(ctypes.cast(buf, ctypes.c_void_p), size, 0, None, 0, 0)
            winmm.waveInPrepareHeader(self._handle, ctypes.byref(hdr), ctypes.sizeof(hdr))
            winmm.waveInAddBuffer(self._handle, ctypes.byref(hdr), ctypes.sizeof(hdr))
            self._headers.append((hdr, buf))
        if winmm.waveInStart(self._handle):
            self.__exit__()
            raise OSError("Windows could not start the microphone.")
        return self

    def chunks(self, canceled: Callable[[], bool] = lambda: False) -> Iterator[list]:
        """Float samples (-1..1), about a tenth of a second at a time, until canceled or the caller stops."""
        ctypes, winmm = self._ctypes, self._winmm
        index = 0
        silent_for = 0.0
        while not canceled():
            hdr, buf = self._headers[index]
            if not hdr.dwFlags & self.WHDR_DONE:
                time.sleep(0.01)
                silent_for += 0.01
                if silent_for > 3.0:
                    raise OSError("The microphone stopped sending sound.")
                continue
            silent_for = 0.0
            data = ctypes.string_at(buf, hdr.dwBytesRecorded)
            samples = array.array("h")
            samples.frombytes(data[: len(data) // 2 * 2])
            if sys.byteorder != "little":
                samples.byteswap()
            hdr.dwFlags &= ~self.WHDR_DONE
            hdr.dwBytesRecorded = 0
            winmm.waveInAddBuffer(self._handle, ctypes.byref(hdr), ctypes.sizeof(hdr))
            index = (index + 1) % len(self._headers)
            yield [s / 32768.0 for s in samples]

    def __exit__(self, *exc) -> None:
        if self._handle is None:
            return
        ctypes, winmm = self._ctypes, self._winmm
        winmm.waveInReset(self._handle)
        for hdr, _buf in self._headers:
            winmm.waveInUnprepareHeader(self._handle, ctypes.byref(hdr), ctypes.sizeof(hdr))
        winmm.waveInClose(self._handle)
        self._handle = None
        self._headers.clear()
