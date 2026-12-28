"""Independent, one-shot recovery of an installed Kasa's stalled input pump.

No speech or accessibility text is exchanged or recorded. Only native event
signals and the OS's last-input counter are used. A normal exit is never restarted.
"""
from __future__ import annotations

import os
import re
import secrets
import subprocess
import sys
import threading
import time
from pathlib import Path


class FreezePolicy:
    """Require a live pulse first, a sustained stall, and subsequent user input."""

    def __init__(self, timeout=25.0, input_grace=5.0, max_gap=4.0):
        self.timeout, self.input_grace, self.max_gap = timeout, input_grace, max_gap
        self.last = self.pulse_at = self.activity_at = None
        self.input_tick = None

    def observe(self, now, tick, *, pulse=False, safe=True):
        gap = self.last is not None and now - self.last > self.max_gap
        self.last = now
        if not safe or tick is None or gap:
            self.pulse_at = self.activity_at = self.input_tick = None
            return False
        if pulse:
            self.pulse_at, self.input_tick, self.activity_at = now, tick, None
            return False
        if self.pulse_at is None:
            return False
        if tick != self.input_tick:
            self.input_tick = tick
            if self.activity_at is None:
                self.activity_at = now
        return (self.activity_at is not None and now - self.pulse_at >= self.timeout
                and now - self.activity_at >= self.input_grace)


class _Native:
    def __init__(self):
        import ctypes as c
        from ctypes import wintypes as w
        self.c, self.w = c, w
        self.k = c.WinDLL("kernel32", use_last_error=True)
        self.u = c.WinDLL("user32", use_last_error=True)
        H, D, B, P = w.HANDLE, w.DWORD, w.BOOL, c.c_void_p
        for obj, name, args, result in (
            (self.k, "CreateEventW", [P, B, B, w.LPCWSTR], H),
            (self.k, "OpenEventW", [D, B, w.LPCWSTR], H),
            (self.k, "SetEvent", [H], B), (self.k, "ResetEvent", [H], B),
            (self.k, "CloseHandle", [H], B),
            (self.k, "GetCurrentProcess", [], H),
            (self.k, "OpenProcess", [D, B, D], H),
            (self.k, "GetProcessTimes", [H, P, P, P, P], B),
            (self.k, "QueryFullProcessImageNameW", [H, D, w.LPWSTR, c.POINTER(D)], B),
            (self.k, "WaitForSingleObject", [H, D], D),
            (self.k, "WaitForMultipleObjects", [D, c.POINTER(H), B, D], D),
            (self.k, "TerminateProcess", [H, w.UINT], B),
            (self.u, "GetLastInputInfo", [P], B),
            (self.u, "OpenInputDesktop", [D, B, D], H),
            (self.u, "GetUserObjectInformationW", [H, c.c_int, P, D, c.POINTER(D)], B),
            (self.u, "CloseDesktop", [H], B),
        ):
            fn = getattr(obj, name)
            fn.argtypes, fn.restype = args, result

    def creation(self, handle):
        times = [self.w.FILETIME() for _ in range(4)]
        if not self.k.GetProcessTimes(handle, *(self.c.byref(t) for t in times)):
            raise OSError("process identity unavailable")
        return (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime

    def image(self, handle):
        buf = self.c.create_unicode_buffer(32768)
        length = self.w.DWORD(len(buf))
        if not self.k.QueryFullProcessImageNameW(handle, 0, buf, self.c.byref(length)):
            raise OSError("process image unavailable")
        return buf.value

    def event(self, name, manual, initial=False):
        self.c.set_last_error(0)
        handle = self.k.CreateEventW(None, manual, initial, name)
        if not handle:
            raise OSError("event creation failed")
        if self.c.get_last_error() == 183:
            self.k.CloseHandle(handle)
            raise OSError("event already exists")
        return handle

    def signalled(self, handle):
        result = self.k.WaitForSingleObject(handle, 0)
        if result not in (0, 258):
            raise OSError("event wait failed")
        return result == 0

    def wait(self, handles, ms):
        arr = (self.w.HANDLE * len(handles))(*handles)
        return self.k.WaitForMultipleObjects(len(arr), arr, False, ms)

    def last_input(self):
        # Fail closed when the interactive desktop cannot be queried (lock/UAC).
        desk = self.u.OpenInputDesktop(0, False, 1)  # DESKTOP_READOBJECTS
        if not desk:
            return None
        try:
            buf = self.c.create_unicode_buffer(256)
            size = self.w.DWORD()
            if not self.u.GetUserObjectInformationW(desk, 2, buf, self.c.sizeof(buf), self.c.byref(size)):
                return None
            if buf.value.casefold() != "default":
                return None
        finally:
            self.u.CloseDesktop(desk)
        info = (self.w.DWORD * 2)(8, 0)
        return int(info[1]) if self.u.GetLastInputInfo(self.c.byref(info)) else None

    def close(self, *handles):
        for handle in handles:
            if handle:
                self.k.CloseHandle(handle)


def _names(pid, nonce):
    prefix = f"Local\\KasaRecovery-{pid}-{nonce}-"
    return [prefix + suffix for suffix in ("pulse", "stop", "inhibit")]


def _child_env():
    env = os.environ.copy()
    for name in ("KASA_INSTANCE_HELD", "KASA_CHIME_PLAYED"):
        env.pop(name, None)
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return env


class Supervisor:
    def __init__(self, native, handles):
        self.native, self.handles = native, handles
        self.lock = threading.Lock()
        self.stopped = False

    @classmethod
    def start(cls):
        if (sys.platform != "win32" or not getattr(sys, "frozen", False)
                or sys.argv[1:] or Path(sys.executable).name.casefold() != "kasascreenreader.exe"):
            return None  # CLI, safe/secure desktop and recovered sessions are not armed
        helper = Path(sys.executable).with_name("KasaConsole.exe")
        if not helper.is_file():
            return None
        native, handles = _Native(), []
        try:
            nonce, pid = secrets.token_hex(16), os.getpid()
            for name, manual, initial in zip(_names(pid, nonce), (False, True, True), (False, False, True)):
                handles.append(native.event(name, manual, initial))
            result = cls(native, handles)
            identity = native.creation(native.k.GetCurrentProcess())
            def spawn():
                try:
                    subprocess.Popen([str(helper), "--process-supervisor", str(pid), str(identity), nonce],
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW,
                                     env=_child_env())
                except OSError:
                    result.disarm()
            threading.Thread(target=spawn, name="kasa-recovery-start", daemon=True).start()
            return result
        except Exception:
            native.close(*handles)
            return None

    def pulse(self, safe):
        with self.lock:
            if self.stopped:
                return
            try:
                allowed = bool(safe())
            except Exception:
                allowed = False
            (self.native.k.ResetEvent if allowed else self.native.k.SetEvent)(self.handles[2])
            self.native.k.SetEvent(self.handles[0])

    def inhibit(self):
        with self.lock:
            if not self.stopped:
                self.native.k.SetEvent(self.handles[2])

    def disarm(self):
        with self.lock:
            if not self.stopped:
                self.stopped = True
                self.native.k.SetEvent(self.handles[1])
                self.native.close(*self.handles)


def monitor(pid, identity, nonce):
    """Only monitor the exact, still-live installed Kasa instance identified by its creator."""
    if (sys.platform != "win32" or pid <= 0 or identity <= 0
            or not re.fullmatch(r"[0-9a-f]{32}", nonce)
            or Path(sys.executable).name.casefold() != "kasaconsole.exe"):
        return 2
    native = _Native()
    process = native.k.OpenProcess(0x100000 | 0x1000 | 0x0001, False, pid)
    handles = []
    if not process:
        return 0
    try:
        target = Path(sys.executable).with_name("KasaScreenReader.exe")
        if (native.creation(process) != identity
                or os.path.normcase(native.image(process)) != os.path.normcase(str(target))):
            return 2
        for name in _names(pid, nonce):
            handle = native.k.OpenEventW(0x100000, False, name)
            if not handle:
                return 0
            handles.append(handle)
        pulse, stop, inhibit = handles
        policy = FreezePolicy()
        while True:
            outcome = native.wait([stop, process, pulse], 1000)
            if outcome not in (2, 258):  # intentional stop, exit, or a wait failure
                return 0
            tick = native.last_input()
            safe = tick is not None and not native.signalled(inhibit)
            if not policy.observe(time.monotonic(), tick, pulse=outcome == 2, safe=safe):
                continue
            # A late pulse, shutdown, privacy-state change or desktop switch wins over recovery.
            if (native.wait([stop, process, pulse], 0) != 258 or native.signalled(inhibit)
                    or native.last_input() is None):
                policy = FreezePolicy()
                continue
            if native.k.TerminateProcess(process, 1) and native.k.WaitForSingleObject(process, 5000) == 0:
                # A fresh mutex and a one-shot flag avoid duplicate sessions and restart loops.
                subprocess.Popen([str(target), "--recovery-restart"], env=_child_env())
            return 0
    except (OSError, ValueError):
        return 2
    finally:
        native.close(*handles, process)


def self_test():
    """Frozen Windows smoke test: real named events and process identity, no termination."""
    native = _Native()
    handles = []
    try:
        for name, manual, initial in zip(_names(os.getpid(), secrets.token_hex(16)), (False, True, True),
                                         (False, False, True)):
            handles.append(native.event(name, manual, initial))
        pulse, stop, inhibit = handles
        assert native.creation(native.k.GetCurrentProcess()) > 0
        assert Path(native.image(native.k.GetCurrentProcess())).name.casefold() == "kasaconsole.exe"
        assert native.signalled(inhibit) and not native.signalled(stop)
        assert native.k.SetEvent(pulse) and native.wait([stop, pulse], 0) == 1
        assert not native.signalled(pulse)
        assert native.k.SetEvent(stop) and native.wait([stop, pulse], 0) == 0
        return 0
    finally:
        native.close(*handles)
