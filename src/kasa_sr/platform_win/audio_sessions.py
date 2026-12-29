"""Windows audio sessions (the per-program volumes in the volume mixer) for audio ducking and sound split.

Uses the Core Audio interfaces through comtypes: every active playback device, every session on it, its
process, its own volume (ISimpleAudioVolume) and its left and right channels (IChannelAudioVolume). All calls
are made from the one thread that runs AudioThread, which initialises COM for itself.
"""
from __future__ import annotations

import ctypes
import os
import threading
import time
from ctypes import POINTER, byref, c_float, c_int, c_uint, c_void_p
from ctypes import wintypes
from typing import Callable, Dict, List, Optional, Set

from ..core.audio_mix import AudioMixer

try:  # pragma: no cover - Windows only
    import comtypes
    from comtypes import COMMETHOD, GUID, HRESULT, IUnknown
except Exception:  # pragma: no cover
    comtypes = None

if comtypes is not None:  # pragma: no cover - Windows only
    LPCGUID = POINTER(GUID)

    class ISimpleAudioVolume(IUnknown):
        _iid_ = GUID("{87CE5498-68D6-44E5-9215-6DA47EF883D8}")
        _methods_ = [
            COMMETHOD([], HRESULT, "SetMasterVolume", (["in"], c_float, "level"), (["in"], LPCGUID, "ctx")),
            COMMETHOD([], HRESULT, "GetMasterVolume", (["out"], POINTER(c_float), "level")),
            COMMETHOD([], HRESULT, "SetMute", (["in"], wintypes.BOOL, "mute"), (["in"], LPCGUID, "ctx")),
            COMMETHOD([], HRESULT, "GetMute", (["out"], POINTER(wintypes.BOOL), "mute")),
        ]

    class IChannelAudioVolume(IUnknown):
        _iid_ = GUID("{1C158861-B533-4B30-B1CF-E853E51C59B8}")
        _methods_ = [
            COMMETHOD([], HRESULT, "GetChannelCount", (["out"], POINTER(c_uint), "count")),
            COMMETHOD([], HRESULT, "SetChannelVolume", (["in"], c_uint, "index"), (["in"], c_float, "level"),
                      (["in"], LPCGUID, "ctx")),
            COMMETHOD([], HRESULT, "GetChannelVolume", (["in"], c_uint, "index"), (["out"], POINTER(c_float), "level")),
            COMMETHOD([], HRESULT, "SetAllVolumes", (["in"], c_uint, "count"), (["in"], POINTER(c_float), "levels"),
                      (["in"], LPCGUID, "ctx")),
            COMMETHOD([], HRESULT, "GetAllVolumes", (["in"], c_uint, "count"), (["in"], POINTER(c_float), "levels")),
        ]

    class IAudioSessionControl(IUnknown):
        _iid_ = GUID("{F4B1A599-7266-4319-A8CA-E70ACB11E8CD}")
        _methods_ = [
            COMMETHOD([], HRESULT, "GetState", (["out"], POINTER(c_int), "state")),
            COMMETHOD([], HRESULT, "GetDisplayName", (["out"], POINTER(wintypes.LPWSTR), "name")),
            COMMETHOD([], HRESULT, "SetDisplayName", (["in"], wintypes.LPCWSTR), (["in"], LPCGUID)),
            COMMETHOD([], HRESULT, "GetIconPath", (["out"], POINTER(wintypes.LPWSTR))),
            COMMETHOD([], HRESULT, "SetIconPath", (["in"], wintypes.LPCWSTR), (["in"], LPCGUID)),
            COMMETHOD([], HRESULT, "GetGroupingParam", (["out"], POINTER(GUID))),
            COMMETHOD([], HRESULT, "SetGroupingParam", (["in"], LPCGUID), (["in"], LPCGUID)),
            COMMETHOD([], HRESULT, "RegisterAudioSessionNotification", (["in"], c_void_p)),
            COMMETHOD([], HRESULT, "UnregisterAudioSessionNotification", (["in"], c_void_p)),
        ]

    class IAudioSessionControl2(IAudioSessionControl):
        _iid_ = GUID("{BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D}")
        _methods_ = [
            COMMETHOD([], HRESULT, "GetSessionIdentifier", (["out"], POINTER(wintypes.LPWSTR), "sid")),
            COMMETHOD([], HRESULT, "GetSessionInstanceIdentifier", (["out"], POINTER(c_void_p), "iid")),
            COMMETHOD([], HRESULT, "GetProcessId", (["out"], POINTER(wintypes.DWORD), "pid")),
            COMMETHOD([], HRESULT, "IsSystemSoundsSession"),
            COMMETHOD([], HRESULT, "SetDuckingPreference", (["in"], wintypes.BOOL)),
        ]

    class IAudioSessionEnumerator(IUnknown):
        _iid_ = GUID("{E2F5BB11-0570-40CA-ACDD-3AA01277DEE8}")
        _methods_ = [
            COMMETHOD([], HRESULT, "GetCount", (["out"], POINTER(c_int), "count")),
            COMMETHOD([], HRESULT, "GetSession", (["in"], c_int, "index"),
                      (["out"], POINTER(POINTER(IAudioSessionControl)), "session")),
        ]

    class IAudioSessionManager2(IUnknown):
        _iid_ = GUID("{77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F}")
        _methods_ = [
            # IAudioSessionManager
            COMMETHOD([], HRESULT, "GetAudioSessionControl", (["in"], LPCGUID), (["in"], wintypes.DWORD),
                      (["out"], POINTER(POINTER(IAudioSessionControl)))),
            COMMETHOD([], HRESULT, "GetSimpleAudioVolume", (["in"], LPCGUID), (["in"], wintypes.DWORD),
                      (["out"], POINTER(POINTER(ISimpleAudioVolume)))),
            # IAudioSessionManager2
            COMMETHOD([], HRESULT, "GetSessionEnumerator", (["out"], POINTER(POINTER(IAudioSessionEnumerator)), "e")),
            COMMETHOD([], HRESULT, "RegisterSessionNotification", (["in"], c_void_p)),
            COMMETHOD([], HRESULT, "UnregisterSessionNotification", (["in"], c_void_p)),
            COMMETHOD([], HRESULT, "RegisterDuckNotification", (["in"], wintypes.LPCWSTR), (["in"], c_void_p)),
            COMMETHOD([], HRESULT, "UnregisterDuckNotification", (["in"], c_void_p)),
        ]

    class IMMDevice(IUnknown):
        _iid_ = GUID("{D666063F-1587-4E43-81F1-B948E807363F}")
        _methods_ = [
            COMMETHOD([], HRESULT, "Activate", (["in"], LPCGUID, "iid"), (["in"], wintypes.DWORD, "ctx"),
                      (["in"], c_void_p, "params"), (["out"], POINTER(POINTER(IUnknown)), "obj")),
            COMMETHOD([], HRESULT, "OpenPropertyStore", (["in"], wintypes.DWORD), (["out"], POINTER(c_void_p))),
            COMMETHOD([], HRESULT, "GetId", (["out"], POINTER(c_void_p))),
            COMMETHOD([], HRESULT, "GetState", (["out"], POINTER(wintypes.DWORD))),
        ]

    class IMMDeviceCollection(IUnknown):
        _iid_ = GUID("{0BD7A1BE-7A1A-44DB-8397-CC5392387B5E}")
        _methods_ = [
            COMMETHOD([], HRESULT, "GetCount", (["out"], POINTER(c_uint), "count")),
            COMMETHOD([], HRESULT, "Item", (["in"], c_uint, "index"), (["out"], POINTER(POINTER(IMMDevice)), "dev")),
        ]

    class IMMDeviceEnumerator(IUnknown):
        _iid_ = GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
        _methods_ = [
            COMMETHOD([], HRESULT, "EnumAudioEndpoints", (["in"], c_int, "flow"), (["in"], wintypes.DWORD, "state"),
                      (["out"], POINTER(POINTER(IMMDeviceCollection)), "devices")),
            COMMETHOD([], HRESULT, "GetDefaultAudioEndpoint", (["in"], c_int), (["in"], c_int),
                      (["out"], POINTER(POINTER(IMMDevice)))),
            COMMETHOD([], HRESULT, "GetDevice", (["in"], wintypes.LPCWSTR), (["out"], POINTER(POINTER(IMMDevice)))),
            COMMETHOD([], HRESULT, "RegisterEndpointNotificationCallback", (["in"], c_void_p)),
            COMMETHOD([], HRESULT, "UnregisterEndpointNotificationCallback", (["in"], c_void_p)),
        ]

    CLSID_MMDeviceEnumerator = GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}")
    E_RENDER, DEVICE_STATE_ACTIVE, CLSCTX_ALL = 0, 1, 23
    S_OK = 0


def _take_string(raw) -> str:  # pragma: no cover - Windows only
    """Read a string Windows allocated for us, and free it (scanned every second: no slow leak)."""
    if not raw:
        return ""
    try:
        return ctypes.wstring_at(raw)
    finally:
        ctypes.windll.ole32.CoTaskMemFree(ctypes.c_void_p(raw))


def default_render_fingerprint() -> str:  # pragma: no cover - Windows only
    """Default roles and all active playback endpoint IDs, not only the defaults.

    Non-default headphones can be the selected speech device. Their removal or
    return must trigger a rebind even when the Windows default is unchanged.
    """
    if comtypes is None:
        return "none"
    try:
        enum = comtypes.CoCreateInstance(CLSID_MMDeviceEnumerator, IMMDeviceEnumerator, CLSCTX_ALL)
        ids = []
        for role in (0, 1, 2):  # console, multimedia, communications
            try:
                dev = enum.GetDefaultAudioEndpoint(E_RENDER, role)
                ids.append(_take_string(dev.GetId()))
            except Exception:
                ids.append("")
        devices = enum.EnumAudioEndpoints(E_RENDER, DEVICE_STATE_ACTIVE)
        active = []
        for i in range(devices.GetCount()):
            active.append(_take_string(devices.Item(i).GetId()))
        return repr((tuple(ids), tuple(sorted(set(active))))) if any(ids) or active else "none"
    except Exception:
        return "none"


class OutputChangeTracker:
    """Confirm a changed endpoint inventory twice before asking for a rebind."""
    def __init__(self):
        self.baseline = None
        self.candidate = None
        self.last_message = ""

    @staticmethod
    def describe(before: str, after: str) -> str:
        # The fingerprint contains local endpoint IDs, not display names. Do
        # not claim a particular device type or log hardware identifiers.
        from ast import literal_eval

        def decode(value):
            if value == "none":
                return None
            roles, active = literal_eval(value)
            return tuple(roles), set(active)

        try:
            old, new = decode(before), decode(after)
            if old is None or new is None:
                return "Audio output changed."
            removed = old[1] - new[1]
            added = new[1] - old[1]
            if removed and added:
                return "Audio output devices changed."
            if added:
                return "Audio output connected."
            if removed:
                return "Audio output disconnected."
            if old[0][:2] != new[0][:2]:
                return "Windows default audio output changed."
            # A communications-only default change may require recovery but
            # is not a headset arrival/removal and need not interrupt a call.
            return ""
        except (TypeError, ValueError, SyntaxError):
            return "Audio output changed."

    def update(self, current: str) -> bool:
        if self.baseline is None:
            if current != "none" or self.candidate == "none":
                self.baseline, self.candidate = current, None
            else:
                self.candidate = current
            return False
        if current == self.baseline:
            self.candidate = None
            return False
        if current != self.candidate:
            self.candidate = current
            return False
        self.last_message = self.describe(self.baseline, current)
        self.baseline, self.candidate = current, None
        return True


class WinSession:  # pragma: no cover - Windows only
    def __init__(self, key: str, pid: int, system: bool, volume, channels, control=None, *, live_mix=False) -> None:
        self.key, self.pid, self.system = key, pid, system
        self._volume, self._channels = volume, channels
        self._control = control
        self.live_mix = live_mix  # a DJ master/cue session must not be ducked or channel-split

    def keep_during_calls(self) -> bool:
        """Never lowered or muted by Windows during a call ("When Windows detects communications activity"), as
        NVDA asks for its own voice. Kasa went silent during WhatsApp calls (owner, 20 December)."""
        if self._control is None:
            return False
        self._control.SetDuckingPreference(True)
        return True

    def get_volume(self) -> float:
        return float(self._volume.GetMasterVolume())

    def set_volume(self, value: float) -> None:
        self._volume.SetMasterVolume(max(0.0, min(1.0, value)), None)

    def channel_count(self) -> int:
        return int(self._channels.GetChannelCount()) if self._channels is not None else 0

    def set_channels(self, left: float, right: float) -> None:
        self._channels.SetChannelVolume(0, left, None)
        self._channels.SetChannelVolume(1, right, None)


def list_sessions() -> List["WinSession"]:  # pragma: no cover - Windows only
    """Every audio session on every active playback device."""
    from .uia_adapter import process_name
    from ..apps.virtualdj import is_virtualdj
    out: List[WinSession] = []
    dj_pids = {}
    enum = comtypes.CoCreateInstance(CLSID_MMDeviceEnumerator, IMMDeviceEnumerator, CLSCTX_ALL)
    devices = enum.EnumAudioEndpoints(E_RENDER, DEVICE_STATE_ACTIVE)
    for d in range(devices.GetCount()):
        try:
            dev = devices.Item(d)
            dev_id = _take_string(dev.GetId()) or str(d)
            manager = dev.Activate(byref(IAudioSessionManager2._iid_), CLSCTX_ALL, None).QueryInterface(
                IAudioSessionManager2)
            sessions = manager.GetSessionEnumerator()
        except Exception:
            continue
        for i in range(sessions.GetCount()):
            try:
                ctl = sessions.GetSession(i).QueryInterface(IAudioSessionControl2)
                system = ctl.IsSystemSoundsSession() == S_OK
                try:
                    pid = int(ctl.GetProcessId())
                except Exception:
                    pid = 0  # a session shared by several processes
                key = f"{dev_id}|{_take_string(ctl.GetSessionInstanceIdentifier()) or i}"
                volume = ctl.QueryInterface(ISimpleAudioVolume)
                try:
                    channels = ctl.QueryInterface(IChannelAudioVolume)
                except Exception:
                    channels = None
                if pid not in dj_pids:
                    dj_pids[pid] = is_virtualdj(process_name(pid))
                out.append(WinSession(key, pid, system, volume, channels, ctl, live_mix=dj_pids[pid]))
            except Exception:
                continue
    return out


class _PROCESSENTRY32W(ctypes.Structure):  # pragma: no cover - Windows only
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                ("szExeFile", wintypes.WCHAR * 260)]


def own_process_ids(root: Optional[int] = None) -> Set[int]:  # pragma: no cover - Windows only
    """Kasa and every process it started (the Eloquence helper, recognition helpers)."""
    root = root or os.getpid()
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k32.Process32FirstW.argtypes = [wintypes.HANDLE, POINTER(_PROCESSENTRY32W)]
    k32.Process32NextW.argtypes = [wintypes.HANDLE, POINTER(_PROCESSENTRY32W)]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    snap = k32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    parents: Dict[int, int] = {}
    if not snap or snap == wintypes.HANDLE(-1).value:
        raise OSError("Could not enumerate Kasa's audio helper processes")
    try:
        entry = _PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(entry)
        ok = k32.Process32FirstW(snap, byref(entry))
        if not ok:
            raise OSError("Could not read Kasa's audio helper process snapshot")
        while ok:
            parents[entry.th32ProcessID] = entry.th32ParentProcessID
            ok = k32.Process32NextW(snap, byref(entry))
    finally:
        k32.CloseHandle(snap)
    own = {root}
    grew = True
    while grew:
        grew = False
        for pid, parent in parents.items():
            if parent in own and pid not in own and pid != parent:
                own.add(pid)
                grew = True
    return own


class AudioThread:  # pragma: no cover - Windows only
    """Runs the mixer on its own COM thread, ten times a second."""

    def __init__(self, speaking: Callable[[], bool], log: Callable[[str], None],
                 on_output_changed: Optional[Callable[[], None]] = None,
                 on_output_changed_detail: Optional[Callable[[str], None]] = None) -> None:
        self._speaking = speaking
        self._log = log
        self._on_output_changed = on_output_changed
        self._on_output_changed_detail = on_output_changed_detail
        self._stop = threading.Event()
        self._own: Set[int] = {os.getpid()}
        self._own_at = 0.0
        self.mixer = AudioMixer(list_sessions, self._own_pids)
        self._thread: Optional[threading.Thread] = None
        self._failed = False

    def _own_pids(self) -> Set[int]:
        now = time.monotonic()
        if now - self._own_at > 5.0:  # a helper may have restarted
            try:
                self._own = own_process_ids()
            except Exception:
                pass
            self._own_at = now
        return self._own

    def start(self) -> None:
        if comtypes is None or self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, name="kasa-audio-mix", daemon=True)
        self._thread.start()

    def _protect_own_sessions(self, kept: set) -> None:
        # This scope releases the COM references before returning to the wait loop.
        own = self._own_pids()
        sessions = list_sessions()
        kept.intersection_update(s.key for s in sessions if s.pid in own)
        for session in sessions:
            if session.pid in own and session.key not in kept:
                try:
                    if session.keep_during_calls():
                        kept.add(session.key)
                        self._log(f"audio: Kasa's voice kept during calls (pid {session.pid})")
                except Exception:
                    pass  # do not remember a failed protection request as success

    def _run(self) -> None:
        initialized = False
        try:
            comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
            initialized = True
        except Exception:
            pass
        kept: set = set()
        next_call_check = 0.0
        output_change = OutputChangeTracker()
        try:
            while not self._stop.wait(0.1):
                now = time.monotonic()
                if now >= next_call_check:  # Kasa's own voice is never silenced by Windows during calls
                    next_call_check = now + 1.0
                    try:
                        self._protect_own_sessions(kept)
                    except Exception:
                        pass
                    if self._on_output_changed is not None or self._on_output_changed_detail is not None:
                        # The output device can switch under the speech driver (a call, headphones, a default
                        # change) and leave it playing to nothing while it still reports it is speaking. When
                        # that happens, restart the voice so it binds to the new device, the way the user had
                        # to by hand with Ctrl+Alt+K.
                        try:
                            current = default_render_fingerprint()
                            if output_change.update(current):
                                self._log("audio: output device changed, restarting speech")
                                try:
                                    if self._on_output_changed_detail is not None:
                                        self._on_output_changed_detail(output_change.last_message)
                                    elif self._on_output_changed is not None:
                                        self._on_output_changed()
                                except Exception:
                                    pass
                        except Exception:
                            pass
                try:
                    self.mixer.tick(bool(self._speaking()))
                except Exception as exc:
                    if not self._failed:
                        self._failed = True
                        self._log(f"audio mix: {exc!r}")
            self.mixer.close()
        finally:
            if initialized:
                try:
                    comtypes.CoUninitialize()
                except Exception:
                    pass

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
