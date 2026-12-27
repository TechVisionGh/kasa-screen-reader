"""Plays 16-bit mono PCM through the Windows waveOut API, and stops at once.

Used by the natural voices: each sentence is queued as one buffer while the next is being made, and
``stop`` (Ctrl) drops everything queued without waiting for the current buffer to finish. On other systems a
silent stand-in keeps the same timing, so the speech logic can be tested anywhere.
"""

from __future__ import annotations

import sys
import threading
import time
from typing import List, Tuple

# A sleeping audio endpoint can mute the first few samples after a long quiet
# interval. Pad just that transition, never every navigation key or sentence.
IDLE_LEAD_IN_S = 0.08
IDLE_THRESHOLD_S = 20.0


def idle_lead_in_bytes(rate: int, quiet_seconds: float, *, first_buffer: bool = False) -> bytes:
    """Protect an endpoint's first buffer after opening or a long quiet interval."""
    return bytes(round(rate * IDLE_LEAD_IN_S) * 2) if first_buffer or quiet_seconds >= IDLE_THRESHOLD_S else b""


WAVE_MAPPER = 0xFFFFFFFF  # the device index that means "the system's current default output"

# The output device chosen in settings, by its winmm name ("" = system default). open_output() reads this so
# the natural voices and Africa-TTS play to the card the user picked (e.g. laptop speakers) while a DAW keeps
# the default card. Set from the runtime when settings change; a factory passed in by a test ignores it.
_preferred_device_name = ""


def set_preferred_output_device(name: str) -> None:
    """Remember which output device open_output() should use. Empty string restores the system default."""
    global _preferred_device_name
    _preferred_device_name = name or ""


def preferred_output_device() -> str:
    return _preferred_device_name


def list_output_devices() -> List[Tuple[str, int]]:  # pragma: no cover - Windows only
    """Every waveOut playback device Windows reports, as (name, index). Empty off Windows. The names are the
    short winmm names (up to 31 characters), the same ones resolve_output_index() matches against."""
    if sys.platform != "win32":
        return []
    import ctypes
    from ctypes import wintypes

    class WaveOutCaps(ctypes.Structure):
        _fields_ = [("wMid", wintypes.WORD), ("wPid", wintypes.WORD), ("vDriverVersion", wintypes.UINT),
                    ("szPname", wintypes.WCHAR * 32), ("dwFormats", wintypes.DWORD), ("wChannels", wintypes.WORD),
                    ("wReserved1", wintypes.WORD), ("dwSupport", wintypes.DWORD)]

    winmm = ctypes.WinDLL("winmm")
    winmm.waveOutGetNumDevs.restype = wintypes.UINT
    winmm.waveOutGetDevCapsW.argtypes = [ctypes.c_size_t, ctypes.POINTER(WaveOutCaps), wintypes.UINT]
    devices: List[Tuple[str, int]] = []
    for i in range(winmm.waveOutGetNumDevs()):
        caps = WaveOutCaps()
        if winmm.waveOutGetDevCapsW(i, ctypes.byref(caps), ctypes.sizeof(caps)) == 0:
            name = (caps.szPname or "").strip()
            if name:
                devices.append((name, i))
    return devices


def resolve_output_index(name: str) -> int:  # pragma: no cover - Windows only
    """The waveOut index for a device name, or WAVE_MAPPER (default) when the name is empty or no longer present
    (the card was unplugged or renamed). An exact name match first, then a prefix match, since winmm truncates
    long names to 31 characters."""
    if not name:
        return WAVE_MAPPER
    devices = list_output_devices()
    for dev_name, index in devices:
        if dev_name == name:
            return index
    for dev_name, index in devices:
        if dev_name.startswith(name[:31]) or name.startswith(dev_name[:31]):
            return index
    return WAVE_MAPPER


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

    def queued_ahead_seconds(self) -> float:
        with self._lock:
            return self._paused_left if self._paused_left is not None else max(0.0, self._until - time.monotonic())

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

    def __init__(self, rate: int, device: int = WAVE_MAPPER) -> None:
        import ctypes
        from ctypes import wintypes

        self.rate = rate
        self.device = device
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
        # A sound card that is busy for a moment (a call starting, Windows switching devices) refuses to open:
        # error 32 once lost a whole phrase (owner's log, 26 December, 10:25). Try again briefly, then the
        # Windows default device, before giving up.
        result = 0
        for attempt in range(4):
            device = self.device if attempt < 3 else WAVE_MAPPER
            result = winmm.waveOutOpen(ctypes.byref(self._handle), device, ctypes.byref(fmt), 0, 0, 0)
            if not result:
                break
            time.sleep(0.12)
        if result:
            raise OSError(f"Windows could not open the audio output ({result}).")
        self._queued: List[tuple] = []  # (header, buffer): both must stay alive until played
        self._lock = threading.Lock()
        self._estimated_end = time.monotonic()
        self._has_written = False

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
            now = time.monotonic()
            if not self._queued:
                pcm = idle_lead_in_bytes(self.rate, now - self._estimated_end, first_buffer=not self._has_written) + pcm
            buf = ctypes.create_string_buffer(pcm, len(pcm))
            hdr = self._Hdr(ctypes.cast(buf, ctypes.c_void_p), len(pcm), 0, None, 0, 0)
            if self._winmm.waveOutPrepareHeader(self._handle, ctypes.byref(hdr), ctypes.sizeof(hdr)):
                raise RuntimeError("Audio buffer preparation failed")
            if self._winmm.waveOutWrite(self._handle, ctypes.byref(hdr), ctypes.sizeof(hdr)):
                self._winmm.waveOutUnprepareHeader(self._handle, ctypes.byref(hdr), ctypes.sizeof(hdr))
                raise RuntimeError("Audio buffer submission failed")
            self._estimated_end = max(now, self._estimated_end) + len(pcm) / (2 * self.rate)
            self._queued.append((hdr, buf))
            self._has_written = True

    def queued_ahead_seconds(self) -> float:
        """Queued future audio, excluding the currently playing (possibly long) buffer."""
        with self._lock:
            self._collect()
            return sum(hdr.dwBufferLength for hdr, _ in self._queued[1:]) / (2 * self.rate)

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
            if self._queued:
                self._estimated_end = time.monotonic() + sum(hdr.dwBufferLength for hdr, _ in self._queued) / (2 * self.rate)

    def stop(self) -> None:
        with self._lock:
            if self._queued:
                self._estimated_end = time.monotonic()
            self._winmm.waveOutReset(self._handle)  # marks every queued buffer done at once
            self._collect()

    def close(self) -> None:
        self.stop()
        with self._lock:
            self._winmm.waveOutClose(self._handle)


def open_output(rate: int):
    if sys.platform == "win32":
        return WaveOut(rate, resolve_output_index(_preferred_device_name))
    return SilentOut(rate)

