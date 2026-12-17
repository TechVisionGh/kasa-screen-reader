"""Reads the default microphone through the Windows waveIn API: 16-bit mono, kept in memory only.

Windows signals an event each time a buffer is full (CALLBACK_EVENT), so Kasa waits for real sound instead of
polling, and every waveIn call is checked: a failure says which call failed and Windows' error number, which
goes into Kasa's log (never any audio).
"""

from __future__ import annotations

import array
import sys
import time
from typing import Callable, Iterator, List

CALLBACK_EVENT = 0x00050000
WAVE_MAPPER = 0xFFFFFFFF
# Keep failed-close buffers alive until Windows releases them; never free memory still owned by a driver.
_retired = []


class Microphone:  # pragma: no cover - Windows only
    WHDR_DONE = 0x1
    BUFFERS = 8
    BUFFER_SECONDS = 0.1
    NO_SOUND_SECONDS = 3.0

    def __init__(self, rate: int = 16000) -> None:
        if sys.platform != "win32":
            raise OSError("The microphone reader needs Windows.")
        self.rate = rate
        self._handle = None
        self._event = None
        self._headers: List[tuple] = []
        self.buffers_heard = 0
        self._next_buffer = 0

    def _check(self, result: int, what: str) -> None:
        if result:
            text = self._ctypes.create_unicode_buffer(256)
            try:
                self._winmm.waveInGetErrorTextW(result, text, 256)
            except Exception:
                pass
            raise OSError(f"{what} failed with Windows error {result}: {text.value or 'unknown'}")

    def __enter__(self) -> "Microphone":
        for previous in _retired[:]:
            if previous._release():
                _retired.remove(previous)
        if _retired:
            raise OSError("Windows has not released the previous microphone session.")
        self._next_buffer = self.buffers_heard = 0
        import ctypes
        from ctypes import wintypes
        self._ctypes = ctypes
        winmm = self._winmm = ctypes.WinDLL("winmm")
        kernel = self._kernel = ctypes.WinDLL("kernel32", use_last_error=True)

        class WaveFormat(ctypes.Structure):
            _pack_ = 1  # WAVEFORMATEX is byte packed
            _fields_ = [("wFormatTag", wintypes.WORD), ("nChannels", wintypes.WORD),
                        ("nSamplesPerSec", wintypes.DWORD), ("nAvgBytesPerSec", wintypes.DWORD),
                        ("nBlockAlign", wintypes.WORD), ("wBitsPerSample", wintypes.WORD), ("cbSize", wintypes.WORD)]

        class WaveHdr(ctypes.Structure):
            _fields_ = [("lpData", ctypes.c_void_p), ("dwBufferLength", wintypes.DWORD),
                        ("dwBytesRecorded", wintypes.DWORD), ("dwUser", ctypes.c_void_p), ("dwFlags", wintypes.DWORD),
                        ("dwLoops", wintypes.DWORD), ("lpNext", ctypes.c_void_p), ("reserved", ctypes.c_void_p)]

        self._Hdr = WaveHdr
        winmm.waveInOpen.argtypes = [ctypes.POINTER(wintypes.HANDLE), wintypes.UINT, ctypes.POINTER(WaveFormat),
                                     ctypes.c_size_t, ctypes.c_size_t, wintypes.DWORD]
        winmm.waveInOpen.restype = wintypes.UINT
        args = [wintypes.HANDLE, ctypes.POINTER(WaveHdr), wintypes.UINT]
        for name in ("waveInPrepareHeader", "waveInUnprepareHeader", "waveInAddBuffer"):
            getattr(winmm, name).argtypes = args
            getattr(winmm, name).restype = wintypes.UINT
        for name in ("waveInStart", "waveInStop", "waveInReset", "waveInClose"):
            getattr(winmm, name).argtypes = [wintypes.HANDLE]
            getattr(winmm, name).restype = wintypes.UINT
        winmm.waveInGetErrorTextW.argtypes = [wintypes.UINT, wintypes.LPWSTR, wintypes.UINT]
        kernel.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
        kernel.CreateEventW.restype = wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel.WaitForSingleObject.restype = wintypes.DWORD
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]

        self._event = kernel.CreateEventW(None, False, False, None)  # auto-reset
        if not self._event:
            raise OSError(f"CreateEvent failed ({ctypes.get_last_error()})")
        handle = wintypes.HANDLE()
        fmt = WaveFormat(1, 1, self.rate, self.rate * 2, 2, 16, 0)
        try:
            self._check(winmm.waveInOpen(ctypes.byref(handle), WAVE_MAPPER, ctypes.byref(fmt),
                                         self._event, 0, CALLBACK_EVENT), "Opening the microphone")
        except OSError:
            kernel.CloseHandle(self._event)
            self._event = None
            raise
        self._handle = handle
        try:
            size = int(self.rate * self.BUFFER_SECONDS) * 2
            for _ in range(self.BUFFERS):
                buf = ctypes.create_string_buffer(size)
                hdr = WaveHdr(ctypes.cast(buf, ctypes.c_void_p), size, 0, None, 0, 0)
                self._check(winmm.waveInPrepareHeader(self._handle, ctypes.byref(hdr), ctypes.sizeof(hdr)),
                            "Preparing a microphone buffer")
                self._headers.append((hdr, buf))
                self._check(winmm.waveInAddBuffer(self._handle, ctypes.byref(hdr), ctypes.sizeof(hdr)),
                            "Giving a buffer to the microphone")
            self._check(winmm.waveInStart(self._handle), "Starting the microphone")
        except OSError:
            self.__exit__(OSError, None, None)
            raise
        return self

    def _requeue(self, hdr) -> None:
        hdr.dwFlags &= ~self.WHDR_DONE
        hdr.dwBytesRecorded = 0
        self._check(self._winmm.waveInAddBuffer(self._handle, self._ctypes.byref(hdr),
                                               self._ctypes.sizeof(hdr)),
                    "Giving a buffer back to the microphone")
        self._next_buffer = (self._next_buffer + 1) % len(self._headers)

    def discard_buffered(self) -> None:
        """Drop completed buffers from the talk cue, not the in-progress buffer with the user's first words."""
        for _ in range(len(self._headers)):
            hdr, _buf = self._headers[self._next_buffer]
            if not hdr.dwFlags & self.WHDR_DONE:
                break
            self._requeue(hdr)

    def chunks(self, canceled: Callable[[], bool] = lambda: False) -> Iterator[list]:
        """Float samples (-1..1), a tenth of a second at a time, until canceled or the caller stops."""
        ctypes = self._ctypes
        last_data = time.monotonic()
        while not canceled():
            hdr, buf = self._headers[self._next_buffer]
            if not hdr.dwFlags & self.WHDR_DONE:
                result = self._kernel.WaitForSingleObject(self._event, 200)
                if result == 0xFFFFFFFF:
                    raise OSError("Waiting for microphone audio failed.")
                if canceled():
                    return
                if not hdr.dwFlags & self.WHDR_DONE:
                    if time.monotonic() - last_data >= self.NO_SOUND_SECONDS:
                        raise OSError("The microphone stopped returning audio buffers.")
                    continue
            count = min(int(hdr.dwBytesRecorded), int(hdr.dwBufferLength))
            data = ctypes.string_at(buf, count - count % 2)
            self._requeue(hdr)
            if not data:
                if time.monotonic() - last_data >= self.NO_SOUND_SECONDS:
                    raise OSError("The microphone returned empty audio buffers.")
                continue  # zero-length buffers are not recorded silence
            last_data = time.monotonic()
            self.buffers_heard += 1
            samples = array.array("h")
            samples.frombytes(data)
            if sys.byteorder != "little":
                samples.byteswap()
            yield [sample / 32768.0 for sample in samples]

    def _release(self) -> bool:
        ctypes, winmm = self._ctypes, self._winmm
        if self._handle is not None:
            for _ in range(3):
                winmm.waveInReset(self._handle)
                remaining = []
                for hdr, buf in self._headers:
                    if winmm.waveInUnprepareHeader(self._handle, ctypes.byref(hdr), ctypes.sizeof(hdr)):
                        remaining.append((hdr, buf))
                self._headers = remaining
                if not remaining and not winmm.waveInClose(self._handle):
                    self._handle = None
                    break
                time.sleep(0.025)
        if self._handle is not None:
            return False
        self._headers.clear()
        if self._event:
            self._kernel.CloseHandle(self._event)
            self._event = None
        return True

    def __exit__(self, *exc) -> None:
        if not self._release():
            if self not in _retired:
                _retired.append(self)
            if not exc or exc[0] is None:
                raise OSError("Windows could not release the recording device. The next listen will retry.")
