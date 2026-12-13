"""Keep Kasa awake and quick to answer after it has been idle.

Two Windows power savers made the first key after a quiet spell slow, or its first words lost:

1. The sound device sleeps. After a few seconds of silence Windows lets the sound card or a Bluetooth headset
   power down; the next phrase has to wake it. NVDA keeps the device awake by playing silence; Kasa keeps a
   quiet stream playing for as long as it runs (``KeepAudioAwake``).
2. Windows 11 puts background programs into "efficiency mode" (EcoQoS) and runs them slowly. Kasa and its
   Eloquence helper are background programs, so both opt out and run at a slightly higher priority
   (``stay_responsive``), as a screen reader must answer a key at once.
"""
from __future__ import annotations

import struct
import sys
import threading
import time
from typing import Optional

RATE = 22050


def silence(seconds: float = 0.5, rate: int = RATE) -> bytes:
    """16-bit mono PCM silence."""
    return b"\x00\x00" * int(rate * seconds)


def whisper(seconds: float = 0.5, rate: int = RATE, peak: int = 16) -> bytes:
    """Quiet nonzero PCM. A one-bit signal can be rounded to silence by the Windows mixer."""
    seed, out = 12345, bytearray()
    for _ in range(int(rate * seconds)):
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        amplitude = (seed >> 16) % (2 * peak + 1) - peak
        out += struct.pack("<h", amplitude)
    return bytes(out)


def stay_responsive(pid: Optional[int] = None, log=lambda s: None) -> bool:  # pragma: no cover - Windows only
    """Opt a process (Kasa itself when ``pid`` is None) out of efficiency mode and timer throttling, and raise it
    to above-normal priority. Returns True when Windows accepted it."""
    if sys.platform != "win32":
        return False
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    # The handle of Kasa itself is -1: without these types Python could not pass it (it failed in 0.20 to 0.22).
    k32.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k32.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]

    class PowerThrottling(ctypes.Structure):
        _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG), ("StateMask", wintypes.ULONG)]

    own = pid is None
    h = k32.GetCurrentProcess() if own else k32.OpenProcess(0x0200 | 0x0400, False, pid)  # SET_INFO | QUERY_INFO
    if not h:
        return False
    ok = True
    try:
        # PROCESS_POWER_THROTTLING_EXECUTION_SPEED (1) | IGNORE_TIMER_RESOLUTION (4); StateMask 0 = never throttle
        info = PowerThrottling(1, 0x1 | 0x4, 0)
        if not k32.SetProcessInformation(h, 4, ctypes.byref(info), ctypes.sizeof(info)):  # ProcessPowerThrottling
            info = PowerThrottling(1, 0x1, 0)  # older Windows 10: execution speed only
            ok = bool(k32.SetProcessInformation(h, 4, ctypes.byref(info), ctypes.sizeof(info)))
        ok = bool(k32.SetPriorityClass(h, 0x8000)) and ok  # ABOVE_NORMAL_PRIORITY_CLASS
    except Exception as exc:
        log(f"stay responsive failed: {exc}")
        ok = False
    finally:
        if not own:
            k32.CloseHandle(h)
    return ok


class KeepAudioAwake:  # pragma: no cover - Windows only
    """A quiet stream that loops for as long as Kasa runs, so the sound device never powers down between
    phrases. Reopened every few minutes and after errors, so it follows a change of the default device."""

    REOPEN_S = 120.0
    POLL_S = 0.25

    @staticmethod
    def stream_needs_reopen(flags: int, elapsed: float, gap: float, refresh: bool) -> bool:
        return bool(flags & 0x01) or gap > 2.0 or elapsed >= KeepAudioAwake.REOPEN_S or refresh

    def __init__(self, log=lambda s: None) -> None:
        self.log = log
        self._stop = threading.Event()
        self._refresh = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if sys.platform != "win32" or self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, name="kasa-audio-awake", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def refresh(self) -> None:
        """Ask the audio thread to reopen after a device or Windows session change."""
        self._refresh.set()

    def _run(self) -> None:
        import ctypes
        from ctypes import wintypes
        winmm = ctypes.WinDLL("winmm")

        class WaveFormat(ctypes.Structure):
            _fields_ = [("wFormatTag", wintypes.WORD), ("nChannels", wintypes.WORD), ("nSamplesPerSec", wintypes.DWORD),
                        ("nAvgBytesPerSec", wintypes.DWORD), ("nBlockAlign", wintypes.WORD),
                        ("wBitsPerSample", wintypes.WORD), ("cbSize", wintypes.WORD)]

        class WaveHdr(ctypes.Structure):
            _fields_ = [("lpData", ctypes.c_void_p), ("dwBufferLength", wintypes.DWORD),
                        ("dwBytesRecorded", wintypes.DWORD), ("dwUser", ctypes.c_void_p), ("dwFlags", wintypes.DWORD),
                        ("dwLoops", wintypes.DWORD), ("lpNext", ctypes.c_void_p), ("reserved", ctypes.c_void_p)]

        winmm.waveOutOpen.argtypes = [ctypes.POINTER(wintypes.HANDLE), wintypes.UINT,
                                     ctypes.POINTER(WaveFormat), ctypes.c_size_t, ctypes.c_size_t, wintypes.DWORD]
        header_args = [wintypes.HANDLE, ctypes.POINTER(WaveHdr), wintypes.UINT]
        winmm.waveOutPrepareHeader.argtypes = header_args
        winmm.waveOutWrite.argtypes = header_args
        winmm.waveOutUnprepareHeader.argtypes = header_args
        winmm.waveOutReset.argtypes = [wintypes.HANDLE]
        winmm.waveOutClose.argtypes = [wintypes.HANDLE]

        data = whisper(0.5)
        buf = ctypes.create_string_buffer(data, len(data))
        fmt = WaveFormat(1, 1, RATE, RATE * 2, 2, 16, 0)
        failures = 0
        while not self._stop.is_set():
            self._refresh.clear()
            handle = wintypes.HANDLE()
            hdr = WaveHdr(ctypes.cast(buf, ctypes.c_void_p), len(data), 0, None, 0x4 | 0x8, 0xFFFFFFFF)
            prepared = False
            result = winmm.waveOutOpen(ctypes.byref(handle), 0xFFFFFFFF, ctypes.byref(fmt), 0, 0, 0)
            try:
                if not result:
                    result = winmm.waveOutPrepareHeader(handle, ctypes.byref(hdr), ctypes.sizeof(hdr))
                    prepared = result == 0
                if not result:
                    result = winmm.waveOutWrite(handle, ctypes.byref(hdr), ctypes.sizeof(hdr))
                if not result:
                    failures = 0
                    start = previous = time.monotonic()
                    while not self._stop.wait(self.POLL_S):
                        now = time.monotonic()
                        if self.stream_needs_reopen(hdr.dwFlags, now - start, now - previous, self._refresh.is_set()):
                            break
                        previous = now
            finally:
                if handle:
                    if prepared:
                        winmm.waveOutReset(handle)
                        winmm.waveOutUnprepareHeader(handle, ctypes.byref(hdr), ctypes.sizeof(hdr))
                    winmm.waveOutClose(handle)
            if result:
                failures += 1
                if failures in (1, 5):
                    self.log(f"keep audio awake: Windows audio write or open failed ({result})")
                self._stop.wait(min(5.0, 0.25 * failures))
