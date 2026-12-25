"""What the computer is playing, captured through WASAPI loopback (the same way screen recorders hear it), as
16 kHz mono samples for Kasa's speech recognizer. Used to transcribe WhatsApp voice messages and any other
audio. Kept in memory only: nothing is written to disk, and nothing leaves the computer unless you chose a cloud
AI for it.

The conversion helpers at the top are pure Python and tested everywhere; the capture itself needs Windows."""
from __future__ import annotations

import array
import struct
import sys
import time
from typing import Callable, List, Optional

RATE = 16000


def to_mono_16k(raw: bytes, channels: int, rate: int, is_float: bool, bits: int) -> List[float]:
    """Interleaved device samples (float32 or int16/int32) to mono floats in -1..1 at 16 kHz."""
    if not raw or channels < 1 or rate < 8000:
        return []
    if is_float and bits == 32:
        values = array.array("f")
        values.frombytes(raw[: len(raw) - len(raw) % 4])
        scale = 1.0
    elif bits == 16:
        values = array.array("h")
        values.frombytes(raw[: len(raw) - len(raw) % 2])
        scale = 1.0 / 32768.0
    elif bits == 32:
        values = array.array("i")
        values.frombytes(raw[: len(raw) - len(raw) % 4])
        scale = 1.0 / 2147483648.0
    else:
        return []
    frames = len(values) // channels
    mono = [sum(values[i * channels + c] for c in range(channels)) * scale / channels for i in range(frames)]
    if rate == RATE:
        return mono
    step = rate / RATE
    out, pos = [], 0.0
    while pos + step <= frames:
        start, end = int(pos), max(int(pos + step), int(pos) + 1)
        chunk = mono[start:end]
        out.append(sum(chunk) / len(chunk))  # averaging is a simple low-pass before taking fewer samples
        pos += step
    return out


def loudness(samples: List[float]) -> float:
    if not samples:
        return 0.0
    return (sum(s * s for s in samples) / len(samples)) ** 0.5


def wav_bytes(samples: List[float], rate: int = RATE) -> bytes:
    """16-bit mono WAV in memory (for a cloud AI that takes audio)."""
    pcm = array.array("h", (max(-32768, min(32767, int(s * 32767))) for s in samples)).tobytes()
    header = struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", 36 + len(pcm), b"WAVE", b"fmt ", 16, 1, 1, rate, rate * 2, 2,
                         16, b"data", len(pcm))
    return header + pcm


class Loopback:  # pragma: no cover - Windows only
    """Capture the default playback device. Use as a context manager; call read() in a loop."""

    def __init__(self) -> None:
        if sys.platform != "win32":
            raise OSError("Capturing played sound needs Windows.")
        self._client = self._capture = None

    def __enter__(self) -> "Loopback":
        import ctypes
        import comtypes
        from comtypes import GUID, HRESULT, IUnknown, COMMETHOD
        from ctypes import POINTER, c_void_p, c_uint32, c_uint64, c_int64, c_ubyte, c_ulong

        class WAVEFORMATEX(ctypes.Structure):
            _pack_ = 1  # byte packed, as Windows declares it
            _fields_ = [("wFormatTag", ctypes.c_ushort), ("nChannels", ctypes.c_ushort),
                        ("nSamplesPerSec", c_ulong), ("nAvgBytesPerSec", c_ulong), ("nBlockAlign", ctypes.c_ushort),
                        ("wBitsPerSample", ctypes.c_ushort), ("cbSize", ctypes.c_ushort)]

        class IAudioCaptureClient(IUnknown):
            _iid_ = GUID("{C8ADBD64-E71E-48a0-A4DE-185C395CD317}")
            _methods_ = [
                COMMETHOD([], HRESULT, "GetBuffer", (["out"], POINTER(POINTER(c_ubyte)), "data"),
                          (["out"], POINTER(c_uint32), "frames"), (["out"], POINTER(c_ulong), "flags"),
                          (["out"], POINTER(c_uint64), "pos"), (["out"], POINTER(c_uint64), "qpc")),
                COMMETHOD([], HRESULT, "ReleaseBuffer", (["in"], c_uint32, "frames")),
                COMMETHOD([], HRESULT, "GetNextPacketSize", (["out"], POINTER(c_uint32), "frames")),
            ]

        class IAudioClient(IUnknown):
            _iid_ = GUID("{1CB9AD4C-DBFA-4c32-B178-C2F568A703B2}")
            _methods_ = [
                COMMETHOD([], HRESULT, "Initialize", (["in"], c_uint32, "mode"), (["in"], c_ulong, "flags"),
                          (["in"], c_int64, "duration"), (["in"], c_int64, "period"),
                          (["in"], POINTER(WAVEFORMATEX), "fmt"), (["in"], c_void_p, "session")),
                COMMETHOD([], HRESULT, "GetBufferSize", (["out"], POINTER(c_uint32), "frames")),
                COMMETHOD([], HRESULT, "GetStreamLatency", (["out"], POINTER(c_int64), "latency")),
                COMMETHOD([], HRESULT, "GetCurrentPadding", (["out"], POINTER(c_uint32), "frames")),
                COMMETHOD([], HRESULT, "IsFormatSupported", (["in"], c_uint32, "mode"),
                          (["in"], POINTER(WAVEFORMATEX), "fmt"), (["out"], POINTER(POINTER(WAVEFORMATEX)), "closest")),
                COMMETHOD([], HRESULT, "GetMixFormat", (["out"], POINTER(POINTER(WAVEFORMATEX)), "fmt")),
                COMMETHOD([], HRESULT, "GetDevicePeriod", (["out"], POINTER(c_int64), "default"),
                          (["out"], POINTER(c_int64), "minimum")),
                COMMETHOD([], HRESULT, "Start"),
                COMMETHOD([], HRESULT, "Stop"),
                COMMETHOD([], HRESULT, "Reset"),
                COMMETHOD([], HRESULT, "SetEventHandle", (["in"], c_void_p, "event")),
                COMMETHOD([], HRESULT, "GetService", (["in"], POINTER(GUID), "iid"), (["out"], POINTER(c_void_p), "obj")),
            ]

        class IMMDevice(IUnknown):
            _iid_ = GUID("{D666063F-1587-4E43-81F1-B948E807363F}")
            _methods_ = [
                COMMETHOD([], HRESULT, "Activate", (["in"], POINTER(GUID), "iid"), (["in"], c_ulong, "ctx"),
                          (["in"], c_void_p, "params"), (["out"], POINTER(c_void_p), "obj")),
            ]

        class IMMDeviceEnumerator(IUnknown):
            _iid_ = GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
            _methods_ = [
                COMMETHOD([], HRESULT, "EnumAudioEndpoints", (["in"], c_uint32, "flow"), (["in"], c_ulong, "mask"),
                          (["out"], POINTER(c_void_p), "devices")),
                COMMETHOD([], HRESULT, "GetDefaultAudioEndpoint", (["in"], c_uint32, "flow"), (["in"], c_uint32, "role"),
                          (["out"], POINTER(POINTER(IMMDevice)), "device")),
            ]

        comtypes.CoInitialize()
        self._comtypes = comtypes
        enumerator = comtypes.CoCreateInstance(GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}"), IMMDeviceEnumerator,
                                               comtypes.CLSCTX_ALL)
        device = enumerator.GetDefaultAudioEndpoint(0, 1)  # eRender, eMultimedia
        iid = IAudioClient._iid_
        client = ctypes.cast(c_void_p(device.Activate(ctypes.byref(iid), comtypes.CLSCTX_ALL, None)),
                             POINTER(IAudioClient))
        fmt = client.GetMixFormat()
        f = fmt.contents
        self.channels, self.rate, self.bits = f.nChannels, f.nSamplesPerSec, f.wBitsPerSample
        tag = f.wFormatTag
        if tag == 0xFFFE:  # WAVE_FORMAT_EXTENSIBLE: the sub-format GUID's first 2 bytes say PCM (1) or float (3)
            sub = ctypes.cast(ctypes.addressof(f) + ctypes.sizeof(WAVEFORMATEX) + 6, POINTER(ctypes.c_ushort))
            tag = sub.contents.value
        self.is_float = tag == 3
        AUDCLNT_STREAMFLAGS_LOOPBACK = 0x00020000
        client.Initialize(0, AUDCLNT_STREAMFLAGS_LOOPBACK, 10_000_000, 0, fmt, None)  # 1 s buffer, shared mode
        cap_iid = IAudioCaptureClient._iid_
        self._capture = ctypes.cast(c_void_p(client.GetService(ctypes.byref(cap_iid))), POINTER(IAudioCaptureClient))
        self._client = client
        self._ctypes = ctypes
        client.Start()
        return self

    def read(self) -> List[float]:
        """Whatever has played since the last read, as 16 kHz mono (empty when nothing is playing)."""
        ctypes = self._ctypes
        out: List[float] = []
        block = self.channels * self.bits // 8
        while True:
            if not self._capture.GetNextPacketSize():
                break
            data, frames, flags, _, _ = self._capture.GetBuffer()
            if frames:
                if flags & 0x2:  # AUDCLNT_BUFFERFLAGS_SILENT
                    out.extend([0.0] * int(frames * RATE / self.rate))
                else:
                    raw = ctypes.string_at(data, frames * block)
                    out.extend(to_mono_16k(raw, self.channels, self.rate, self.is_float, self.bits))
            self._capture.ReleaseBuffer(frames)
        return out

    def __exit__(self, *exc) -> None:
        try:
            if self._client is not None:
                self._client.Stop()
        except Exception:
            pass
        self._client = self._capture = None


def record_until_quiet(canceled: Callable[[], bool], *, longest: float = 300.0, quiet_after: float = 2.5,
                       wait_for_sound: float = 6.0, source=None) -> List[float]:  # pragma: no cover - Windows only
    """Capture played sound until it has been quiet for ``quiet_after`` seconds after sound began (the voice
    message ended), ``longest`` seconds pass, or ``canceled``. Returns 16 kHz mono samples."""
    samples: List[float] = []
    started = time.monotonic()
    heard_at: Optional[float] = None
    with (source or Loopback()) as lb:
        while not canceled():
            time.sleep(0.1)
            chunk = lb.read()
            samples.extend(chunk)
            now = time.monotonic()
            if loudness(chunk) > 0.003:
                heard_at = now
            if heard_at is None and now - started > wait_for_sound:
                break  # nothing ever played
            if heard_at is not None and now - heard_at > quiet_after:
                break
            if now - started > longest:
                break
    return samples
