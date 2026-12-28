"""Second source of focus information: classic Windows (MSAA) focus events.

Why this exists
---------------
Some programs report focus correctly to old-style screen readers but not through UI Automation. The new
WhatsApp Desktop is the clearest case: it is a WinUI 3 window (class Microsoft.UI.Content.DesktopChildSiteBridge)
with a WebView2 web page inside. UI Automation keeps saying "focus is on the empty WinUI host" while Tab and
the arrow keys move focus around inside the web page. The web engine (Chromium) still raises the classic
EVENT_OBJECT_FOCUS WinEvent for every move, which is what NVDA listens to as well.

This module listens for that WinEvent on its own message-pumping thread and keeps only the newest one.
The UIA reader thread then turns it into a UI Automation element (IUIAutomation::ElementFromIAccessible),
so everything else in Kasa keeps working with one kind of element.

Nothing here reads names or text; it only records which window/object took focus and when.
"""
from __future__ import annotations

import sys
import threading
import time
from typing import Callable, Optional, Tuple

EVENT_OBJECT_FOCUS = 0x8005
WINEVENT_OUTOFCONTEXT = 0x0000
WINEVENT_SKIPOWNPROCESS = 0x0002
OBJID_CARET, OBJID_CURSOR = -8, -9
WM_QUIT = 0x0012

#: (hwnd, id_object, id_child, monotonic time)
FocusEvent = Tuple[int, int, int, float]


class FocusEventStore:
    """Thread-safe holder of the newest focus WinEvent (pure logic, testable anywhere)."""

    def __init__(self, max_age: float = 3.0, clock: Callable[[], float] = time.monotonic) -> None:
        self._lock = threading.Lock()
        self._latest: Optional[FocusEvent] = None
        self.max_age = max_age
        self._clock = clock
        self.count = 0

    def record(self, hwnd: int, id_object: int, id_child: int) -> bool:
        if id_object in (OBJID_CARET, OBJID_CURSOR) or not hwnd:
            return False
        with self._lock:
            self._latest = (int(hwnd), int(id_object), int(id_child), self._clock())
            self.count += 1
        return True

    def take(self) -> Optional[FocusEvent]:
        """Newest event not yet used, or None. Events older than max_age are dropped (they are stale)."""
        with self._lock:
            ev, self._latest = self._latest, None
        if ev is None or self._clock() - ev[3] > self.max_age:
            return None
        return ev


class FocusWinEvents:  # pragma: no cover - Windows only
    """Runs SetWinEventHook(EVENT_OBJECT_FOCUS) out of context on a dedicated thread."""

    EVENTS = (EVENT_OBJECT_FOCUS, EVENT_OBJECT_FOCUS)
    NAME = "focus"

    def __init__(self, on_event: Callable[[], None], log: Callable[[str], None] = lambda s: None) -> None:
        self.store = FocusEventStore()
        self._on_event = on_event
        self._log = log
        self._thread: Optional[threading.Thread] = None
        self._tid = 0
        self._stop_requested = threading.Event()
        self._lifecycle_lock = threading.Lock()
        self._proc = None  # keep the ctypes callback alive
        self.active = False

    def start(self) -> bool:
        if sys.platform != "win32":
            return False
        with self._lifecycle_lock:
            if self._thread is not None and self._thread.is_alive():
                return self.active
            self._stop_requested.clear()
            ready = threading.Event()
            self._thread = threading.Thread(target=self._run, args=(ready,), name=f"kasa-winevents-{self.NAME}",
                                            daemon=True)
            self._thread.start()
        ready.wait(2.0)
        return self.active

    def take(self) -> Optional[FocusEvent]:
        return self.store.take()

    def _run(self, ready: threading.Event) -> None:
        import ctypes
        from ctypes import wintypes

        u32 = ctypes.WinDLL("user32", use_last_error=True)
        k32 = ctypes.WinDLL("kernel32")
        proc_type = ctypes.WINFUNCTYPE(None, wintypes.HANDLE, wintypes.DWORD, wintypes.HWND,
                                       wintypes.LONG, wintypes.LONG, wintypes.DWORD, wintypes.DWORD)

        def callback(_hook, _event, hwnd, id_object, id_child, _thread, _time):
            try:
                if not self._stop_requested.is_set() and self.store.record(hwnd or 0, id_object, id_child):
                    self._on_event()
            except Exception:
                pass

        self._proc = proc_type(callback)
        u32.SetWinEventHook.restype = wintypes.HANDLE
        u32.SetWinEventHook.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.HMODULE, proc_type,
                                        wintypes.DWORD, wintypes.DWORD, wintypes.DWORD]
        u32.UnhookWinEvent.argtypes = [wintypes.HANDLE]
        u32.UnhookWinEvent.restype = wintypes.BOOL
        u32.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT,
                                    wintypes.UINT, wintypes.UINT]
        u32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
        u32.GetMessageW.restype = ctypes.c_int
        k32.GetCurrentThreadId.restype = wintypes.DWORD
        hook = None
        try:
            msg = wintypes.MSG()
            # Create this thread's queue before publishing the ID to stop().
            u32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)
            with self._lifecycle_lock:
                self._tid = k32.GetCurrentThreadId()
            if self._stop_requested.is_set():
                return
            hook = u32.SetWinEventHook(self.EVENTS[0], self.EVENTS[1], None, self._proc, 0, 0,
                                       WINEVENT_OUTOFCONTEXT | WINEVENT_SKIPOWNPROCESS)
            self.active = bool(hook)
            if not hook:
                self._log(f"{self.NAME} WinEvent hook failed: error {ctypes.get_last_error()}")
            ready.set()
            if not hook:
                return
            while not self._stop_requested.is_set() and u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                u32.TranslateMessage(ctypes.byref(msg))
                u32.DispatchMessageW(ctypes.byref(msg))
        finally:
            if hook:
                u32.UnhookWinEvent(hook)
            with self._lifecycle_lock:
                self.active = False
                self._tid = 0
                self._proc = None
            ready.set()

    def stop(self) -> None:
        with self._lifecycle_lock:
            self._stop_requested.set()
            if self._tid:
                import ctypes
                from ctypes import wintypes
                post = ctypes.WinDLL("user32").PostThreadMessageW
                post.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
                post.restype = wintypes.BOOL
                post(self._tid, WM_QUIT, 0, 0)


EVENT_OBJECT_SELECTION, EVENT_OBJECT_SELECTIONADD = 0x8006, 0x8007


class SelectionWinEvents(FocusWinEvents):  # pragma: no cover - Windows only
    """An item was selected without focus moving: Chrome's and Edge's address bar suggestions, which the
    browser reports this classic way (NVDA reads them from the same event)."""

    EVENTS = (EVENT_OBJECT_SELECTION, EVENT_OBJECT_SELECTIONADD)
    NAME = "selection"


def root_window(hwnd: int) -> int:  # pragma: no cover - Windows only
    import ctypes
    from ctypes import wintypes
    u32 = ctypes.WinDLL("user32")
    u32.GetAncestor.restype = wintypes.HWND
    u32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    return int(u32.GetAncestor(hwnd, 2) or 0)  # GA_ROOT


def foreground_window() -> int:  # pragma: no cover - Windows only
    """The window in front. A window that an app's web engine (WebView2) brings to the front counts as that
    app's own window: after Read more in WhatsApp, msedgewebview2 came to the front and Kasa took it for
    another program, switched to browse mode and cut off the message (owner, 25 December)."""
    import ctypes
    from ctypes import wintypes
    if not hasattr(ctypes, "windll"):
        return 0
    get_foreground = ctypes.windll.user32.GetForegroundWindow
    get_foreground.restype = wintypes.HWND
    hwnd = int(get_foreground() or 0)
    if not hwnd:
        return 0
    try:
        return app_window_of(hwnd)
    except Exception:
        return hwnd


_HOST_OF_HWND: dict = {}
_LAST_WINDOW_OF_PID: dict = {}
_HOST_PID: dict = {}


def host_process_id(pid: int) -> int:  # pragma: no cover - Windows only
    """For a WebView2 process (msedgewebview2), the app that hosts it (WhatsApp.Root, Teams...): its parent
    processes are followed past the web engine's own. Any other process is its own host."""
    if pid in _HOST_PID:
        return _HOST_PID[pid]
    from .uia_adapter import process_name
    host = pid
    if (process_name(pid) or "").lower() == "msedgewebview2":
        parents = _parent_pids()
        cur = pid
        for _ in range(6):
            cur = parents.get(cur, 0)
            if not cur:
                break
            if (process_name(cur) or "").lower() != "msedgewebview2":
                host = cur
                break
    if len(_HOST_PID) > 512:
        _HOST_PID.clear()
    _HOST_PID[pid] = host
    return host


def _parent_pids() -> dict:  # pragma: no cover - Windows only
    import ctypes
    from ctypes import wintypes

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_void_p), ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                    ("szExeFile", ctypes.c_wchar * 260)]
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snap = k32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    out = {}
    if not snap or snap == wintypes.HANDLE(-1).value:
        return out
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        ok = k32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            out[int(entry.th32ProcessID)] = int(entry.th32ParentProcessID)
            ok = k32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        k32.CloseHandle(snap)
    return out


def app_window_of(hwnd: int) -> int:  # pragma: no cover - Windows only
    """``hwnd``, or, for a window of a web engine process, the host app's window it belongs to."""
    hit = _HOST_OF_HWND.get(hwnd)
    if hit is not None:
        return hit
    import ctypes
    from ctypes import wintypes
    u32 = ctypes.windll.user32
    pid = wintypes.DWORD()
    u32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
    host = host_process_id(int(pid.value))
    result = hwnd
    if host != pid.value:
        u32.GetAncestor.restype = wintypes.HWND
        owner = int(u32.GetAncestor(wintypes.HWND(hwnd), 3) or 0)  # GA_ROOTOWNER
        opid = wintypes.DWORD()
        if owner and owner != hwnd:
            u32.GetWindowThreadProcessId(wintypes.HWND(owner), ctypes.byref(opid))
        if owner and opid.value == host:
            result = owner
        else:
            result = _LAST_WINDOW_OF_PID.get(host, hwnd)
        if len(_HOST_OF_HWND) > 256:
            _HOST_OF_HWND.clear()
        _HOST_OF_HWND[hwnd] = result
    else:
        _LAST_WINDOW_OF_PID[int(pid.value)] = hwnd  # the app's own window, for its web engine's windows
    return result


WEB_CHILD_CLASSES = ("Chrome_RenderWidgetHostHWND", "Chrome_WidgetWin_0", "Chrome_WidgetWin_1",
                     "Intermediate D3D Window")


def wake_web_accessibility(top_hwnd: int) -> int:  # pragma: no cover - Windows only
    """Ask every embedded web engine window under top_hwnd to switch its accessibility tree on.

    Chromium/WebView2 builds its accessibility tree lazily: it starts when a client sends WM_GETOBJECT to its
    window. Inside a WinUI 3 host that request may never reach the web view, so Kasa sends it directly.
    Returns how many windows were asked.
    """
    import ctypes
    import time
    from ctypes import wintypes

    if not top_hwnd:
        return 0
    u32 = ctypes.WinDLL("user32")
    found: list = []
    enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def visit(hwnd, _lparam):
        buf = ctypes.create_unicode_buffer(128)
        u32.GetClassNameW(hwnd, buf, 128)
        if buf.value in WEB_CHILD_CLASSES:
            found.append(hwnd)
        return True

    u32.EnumChildWindows(wintypes.HWND(top_hwnd), enum_proc(visit), 0)
    u32.SendMessageTimeoutW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, ctypes.c_ssize_t,
                                        wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t)]
    result = ctypes.c_size_t()
    deadline = time.monotonic() + 0.25
    attempts = 0
    for hwnd in found:
        for objid in (-4, -25):  # OBJID_CLIENT, UiaRootObjectId
            remaining = int((deadline - time.monotonic()) * 1000)
            if remaining <= 0 or foreground_window() != top_hwnd:
                return attempts
            u32.SendMessageTimeoutW(hwnd, 0x003D, 0, objid, 0x0002, min(remaining, 75), ctypes.byref(result))
            attempts += 1
    return attempts


SHELL_CLASSES = ("Shell_TrayWnd", "Shell_SecondaryTrayWnd")


def restore_focus_after_start(log=lambda s: None) -> str:  # pragma: no cover - Windows only
    """Only when no window has focus at all, activate the top normal window, or the desktop when there is none.

    Focus on the taskbar is left alone: Kasa starts there and says "Taskbar", like NVDA, instead of moving you
    to the desktop. Returns the class name of the window activated ('' when focus was left where it was).
    """
    import ctypes
    from ctypes import wintypes

    u32 = ctypes.WinDLL("user32")
    k32 = ctypes.WinDLL("kernel32")
    u32.GetForegroundWindow.restype = wintypes.HWND
    u32.GetWindow.restype = wintypes.HWND
    u32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    u32.GetTopWindow.restype = wintypes.HWND
    u32.FindWindowW.restype = wintypes.HWND
    u32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]

    def cls(h) -> str:
        buf = ctypes.create_unicode_buffer(128)
        u32.GetClassNameW(h, buf, 128)
        return buf.value

    fg = u32.GetForegroundWindow()
    if fg:
        # Like NVDA: wherever you are (the taskbar included) is where Kasa starts, and it says so ("Taskbar").
        return ""
    dwm = ctypes.WinDLL("dwmapi")
    own_pid = k32.GetCurrentProcessId()
    target = None
    h = u32.GetTopWindow(None)
    while h:
        if u32.IsWindowVisible(h) and not u32.IsIconic(h) and not u32.GetWindow(h, 4):  # GW_OWNER: skip owned
            ex = u32.GetWindowLongW(h, -20)  # GWL_EXSTYLE
            cloaked = wintypes.DWORD()
            dwm.DwmGetWindowAttribute(h, 14, ctypes.byref(cloaked), 4)  # DWMWA_CLOAKED
            pid = wintypes.DWORD()
            u32.GetWindowThreadProcessId(h, ctypes.byref(pid))
            c = cls(h)
            if not (ex & 0x80) and not cloaked.value and pid.value != own_pid and u32.GetWindowTextLengthW(h) > 0 \
                    and c not in SHELL_CLASSES and c not in ("Progman", "WorkerW"):
                target = h
                break
        h = u32.GetWindow(h, 2)  # GW_HWNDNEXT
    if target is None:
        target = u32.FindWindowW("Progman", None)  # the desktop
    if not target:
        return ""
    # Foreground rules: join the input of the current foreground thread so Windows allows the switch.
    fg_tid = u32.GetWindowThreadProcessId(fg, None) if fg else 0
    me = k32.GetCurrentThreadId()
    attached = bool(fg_tid) and bool(u32.AttachThreadInput(me, fg_tid, True))
    try:
        u32.SetForegroundWindow(target)
    finally:
        if attached:
            u32.AttachThreadInput(me, fg_tid, False)
    name = cls(target)
    log(f"start: focus was on the taskbar; gave it back to {name}")
    return name
