"""Java Access Bridge client: speech for Java desktop programs (Swing/AWT), e.g. Oracle Forms clients,
Java banking and telecom back-office tools, SAP GUI for Java, IntelliJ-based IDEs.

Java programs do not use UI Automation; they expose accessibility through the Java Access Bridge DLL
(WindowsAccessBridge-64.dll, shipped with Java 7u6 and later). The bridge must be switched on once per
user with ``jabswitch -enable`` (in the Java bin folder). The bridge needs a message loop on the thread
that started it, so all calls run on one dedicated thread.
"""

from __future__ import annotations

import glob
import hashlib
import time
import os
import queue
import sys
import threading
from typing import Any, Dict, Optional

from ..core.models import Role
from ..apps.studio_review import credential_label

ROLE_MAP: Dict[str, Role] = {
    "push button": Role.BUTTON, "toggle button": Role.BUTTON, "check box": Role.CHECKBOX,
    "radio button": Role.RADIO, "text": Role.EDIT, "password text": Role.PASSWORD_EDIT,
    "combo box": Role.COMBOBOX, "list": Role.LIST, "list item": Role.LIST_ITEM, "menu": Role.MENU,
    "menu item": Role.MENU_ITEM, "check box menu item": Role.MENU_ITEM, "radio button menu item": Role.MENU_ITEM,
    "menu bar": Role.MENU, "popup menu": Role.MENU, "page tab": Role.TAB, "page tab list": Role.TAB_LIST,
    "tree": Role.TREE, "tree item": Role.TREE_ITEM, "table": Role.TABLE, "row": Role.ROW, "column header": Role.HEADER, "row header": Role.ROW_HEADER, "table cell": Role.CELL, "cell": Role.CELL, "label": Role.TEXT, "dialog": Role.DIALOG, "frame": Role.WINDOW,
    "slider": Role.SLIDER, "spin box": Role.SLIDER, "progress bar": Role.PROGRESS, "hyperlink": Role.LINK,
    "panel": Role.REGION, "scroll bar": Role.SLIDER, "icon": Role.IMAGE, "scroll pane": Role.REGION, "tool bar": Role.REGION, "status bar": Role.STATUS,
    "alert": Role.ALERT, "heading": Role.HEADING, "paragraph": Role.TEXT,
}


def sensitive_context(name: str, description: str, role_en: str) -> bool:
    return ("password" in role_en.casefold()
            or credential_label(name) or credential_label(description))


def java_states(states_en: str) -> set[str]:
    return {s.strip() for s in states_en.lower().split(",") if s.strip()}


def raw_from_info(name: str, description: str, role_en: str, states_en: str, index: int, children: int,
                  x: int, y: int, w: int, h: int, value: Optional[str] = None) -> Dict[str, Any]:
    """Translate Java accessibility information into Kasa's normal property dictionary."""
    states = java_states(states_en)
    role = ROLE_MAP.get(role_en.lower().strip(), Role.UNKNOWN)
    protected = sensitive_context(name, description, role_en)
    # Do not embed private field content directly in identifiers or speech.
    identity = hashlib.sha256(f"{role_en}:{name}:{index}:{x},{y},{w},{h}".encode("utf-8", "replace")).hexdigest()[:24]
    if protected:
        identity = hashlib.sha256(f"protected:{index}:{x},{y},{w},{h}".encode()).hexdigest()[:24]
        name, description, value = "Protected field", "", None
        role = Role.PASSWORD_EDIT
    elif role == Role.EDIT and states and "editable" not in states:
        role = Role.TEXT
    raw: Dict[str, Any] = {
        "runtime_id": f"jab:{identity}",
        "name": name, "role": role.value, "description": description or None,
        "left": x, "top": y, "width": w, "height": h,
        "disabled": "enabled" not in states and bool(states),
        "checked": "checked" in states, "expanded": "expanded" in states,
        "collapsed": "collapsed" in states and "expanded" not in states, "selected": "selected" in states,
        "readonly": role == Role.TEXT and role_en.lower().strip() == "text",
        "focused": "focused" in states,
        "visible": "visible" in states and "showing" in states,
        "check_unknown": role in (Role.CHECKBOX, Role.RADIO) and not states,
        "framework_id": "JavaAccessBridge",
        "is_password": role == Role.PASSWORD_EDIT, "localized_role": role_en,
    }
    if value is not None and not protected:
        raw["value"] = value
    return raw


def find_bridge_dll() -> Optional[str]:
    from ..core.arch import process_bits
    # A DLL must match Kasa's own bitness: the 32-bit Kasa loads WindowsAccessBridge-32.dll (its System32 is the
    # 32-bit one), the 64-bit Kasa WindowsAccessBridge-64.dll. Both use 64-bit Java object handles.
    name = "WindowsAccessBridge-32.dll" if process_bits() == 32 else "WindowsAccessBridge-64.dll"
    win = os.environ.get("WINDIR", r"C:\Windows")
    candidates = [os.path.join(win, "System32", name)]
    for base in (os.environ.get("JAVA_HOME", ""), os.environ.get("ProgramFiles", r"C:\Program Files")):
        if base:
            candidates += glob.glob(os.path.join(base, "bin", name))
            candidates += glob.glob(os.path.join(base, "*", "*", "bin", name))
            candidates += glob.glob(os.path.join(base, "*", "bin", name))
    for c in candidates:
        if os.path.isfile(c):
            return c
    return None


def collect_snapshot(root, get_info, get_raw, get_child, release, valid,
                     max_nodes=180, max_items=120, max_depth=20):
    """Enumerate visible Java objects. Each acquired child cookie is released
    exactly once even on failure or cancellation; the caller owns root."""
    result = []
    visited = attempts = 0
    limited = False

    def visit(ac, depth, path, context):
        nonlocal visited, attempts, limited
        if not valid():
            limited = True
            return
        if visited >= max_nodes or len(result) >= max_items or depth > max_depth:
            limited = True
            return
        visited += 1
        info = get_info(ac)
        if info is None:
            limited = True
            return
        states = java_states(info.states_en_US)
        if (not {"visible", "showing"}.issubset(states)
                or sensitive_context(info.name, info.description, info.role_en_US)):
            return  # exclude protected or nonvisible subtrees before reading text
        raw = get_raw(ac, info)
        if not valid():
            limited = True
            return
        if depth and (raw["name"] or raw.get("value") is not None or raw.get("description") or raw.get("focused")):
            result.append((path, context, raw))
        next_context = context
        if info.name and ROLE_MAP.get(info.role_en_US.lower().strip()) in (Role.REGION, Role.TABLE, Role.TREE, Role.LIST, Role.TAB, Role.WINDOW, Role.DIALOG):
            next_context = (*context, info.name[:200])[-2:]
        count = max(0, info.childrenCount)
        for index in range(count):
            if not valid() or attempts >= max_nodes or visited >= max_nodes or len(result) >= max_items or depth >= max_depth:
                limited = True
                break
            attempts += 1
            child = get_child(ac, index)
            if not child:
                limited = True
                continue
            try:
                visit(child, depth + 1, (*path, index + 1), next_context)
            finally:
                release(child)

    visit(root, 0, (1,), ())
    return (result, limited) if valid() else None


class JavaAccessBridge:  # pragma: no cover - needs Windows + Java
    def __init__(self) -> None:
        if sys.platform != "win32":
            raise RuntimeError("Java Access Bridge needs Windows")
        self.dll_path = find_bridge_dll()
        if not self.dll_path:
            raise RuntimeError("Java Access Bridge not found (install Java 8 or later)")
        self._requests: "queue.Queue[tuple]" = queue.Queue(maxsize=1)
        self._busy = threading.Lock()
        self._ready = threading.Event()
        self.error: Optional[str] = None
        threading.Thread(target=self._run, name="kasa-java-bridge", daemon=True).start()
        # The worker may spend seconds loading/negotiating the DLL. Never make
        # the UIA focus watcher wait for startup.


    def _run(self) -> None:
        import ctypes
        import time
        from ctypes import wintypes
        try:
            jobject = ctypes.c_int64
            dll = ctypes.CDLL(self.dll_path)

            class ContextInfo(ctypes.Structure):
                _fields_ = [("name", ctypes.c_wchar * 1024), ("description", ctypes.c_wchar * 1024),
                            ("role", ctypes.c_wchar * 256), ("role_en_US", ctypes.c_wchar * 256),
                            ("states", ctypes.c_wchar * 256), ("states_en_US", ctypes.c_wchar * 256),
                            ("indexInParent", ctypes.c_int), ("childrenCount", ctypes.c_int),
                            ("x", ctypes.c_int), ("y", ctypes.c_int), ("width", ctypes.c_int), ("height", ctypes.c_int),
                            ("accessibleComponent", wintypes.BOOL), ("accessibleAction", wintypes.BOOL),
                            ("accessibleSelection", wintypes.BOOL), ("accessibleText", wintypes.BOOL),
                            ("accessibleInterfaces", wintypes.BOOL)]

            class TextInfo(ctypes.Structure):
                _fields_ = [("charCount", ctypes.c_int), ("caretIndex", ctypes.c_int), ("indexAtPoint", ctypes.c_int)]

            dll.Windows_run.argtypes = []
            dll.Windows_run.restype = None
            dll.isJavaWindow.argtypes = [wintypes.HWND]
            dll.isJavaWindow.restype = wintypes.BOOL
            dll.getAccessibleContextWithFocus.argtypes = [wintypes.HWND, ctypes.POINTER(ctypes.c_long), ctypes.POINTER(jobject)]
            dll.getAccessibleContextWithFocus.restype = wintypes.BOOL
            dll.getAccessibleContextInfo.argtypes = [ctypes.c_long, jobject, ctypes.POINTER(ContextInfo)]
            dll.getAccessibleContextInfo.restype = wintypes.BOOL
            dll.getAccessibleTextInfo.argtypes = [ctypes.c_long, jobject, ctypes.POINTER(TextInfo), ctypes.c_int, ctypes.c_int]
            dll.getAccessibleTextInfo.restype = wintypes.BOOL
            dll.getAccessibleTextRange.argtypes = [ctypes.c_long, jobject, ctypes.c_int, ctypes.c_int, ctypes.c_wchar_p, ctypes.c_short]
            dll.getAccessibleTextRange.restype = wintypes.BOOL
            dll.getAccessibleContextFromHWND.argtypes = [wintypes.HWND, ctypes.POINTER(ctypes.c_long), ctypes.POINTER(jobject)]
            dll.getAccessibleContextFromHWND.restype = wintypes.BOOL
            dll.getAccessibleChildFromContext.argtypes = [ctypes.c_long, jobject, ctypes.c_int]
            dll.getAccessibleChildFromContext.restype = jobject
            dll.releaseJavaObject.argtypes = [ctypes.c_long, jobject]
            dll.releaseJavaObject.restype = None
            dll.Windows_run()
        except Exception as exc:
            self.error = f"Java Access Bridge failed to load: {exc}"
            self._ready.set()
            return
        user32 = ctypes.WinDLL("user32")
        msg = wintypes.MSG()

        def pump(seconds: float) -> None:
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                    user32.TranslateMessage(ctypes.byref(msg))
                    user32.DispatchMessageW(ctypes.byref(msg))
                time.sleep(0.01)

        def read_info(vm, ac):
            info = ContextInfo()
            return info if dll.getAccessibleContextInfo(vm, ac, ctypes.byref(info)) else None

        def read_raw(vm, ac, info, allow_text):
            value = None
            if (allow_text and info.accessibleText
                    and not sensitive_context(info.name, info.description, info.role_en_US)):
                ti = TextInfo()
                if dll.getAccessibleTextInfo(vm, ac, ctypes.byref(ti), 0, 0):
                    if ti.charCount == 0:
                        value = ""
                    elif ti.charCount > 0:
                        n = min(ti.charCount, 500)
                        buf = ctypes.create_unicode_buffer(n + 2)
                        if dll.getAccessibleTextRange(vm, ac, 0, n - 1, buf, n + 1):
                            value = buf.value
            return raw_from_info(info.name, info.description, info.role_en_US, info.states_en_US,
                                 info.indexInParent, info.childrenCount, info.x, info.y, info.width, info.height, value)

        def focus(hwnd, valid, allow_text):
            vm, ac = ctypes.c_long(), jobject()
            if not valid() or not dll.getAccessibleContextWithFocus(hwnd, ctypes.byref(vm), ctypes.byref(ac)):
                return None
            try:
                info = read_info(vm, ac)
                if info is not None and valid():
                    return read_raw(vm, ac, info, allow_text)
            finally:
                if ac.value:
                    dll.releaseJavaObject(vm, ac)

        def snapshot(hwnd, valid):
            vm, root = ctypes.c_long(), jobject()
            if not valid() or not dll.getAccessibleContextFromHWND(hwnd, ctypes.byref(vm), ctypes.byref(root)):
                return None
            try:
                def children(ac, i):
                    return dll.getAccessibleChildFromContext(vm, ac, i)
                return collect_snapshot(root, lambda ac: read_info(vm, ac),
                                        lambda ac, info: read_raw(vm, ac, info, True),
                                        children, lambda ac: dll.releaseJavaObject(vm, ac), valid)
            finally:
                if root.value:
                    dll.releaseJavaObject(vm, root)

        try:
            pump(0.5)  # connection is established through Windows messages
        except Exception as exc:
            self.error = type(exc).__name__
            self._ready.set()
            return
        self._ready.set()
        while True:
            pump(0.02)
            try:
                op, hwnd, reply, valid, allow_text = self._requests.get_nowait()
            except queue.Empty:
                continue
            result = None
            try:
                if valid() and dll.isJavaWindow(hwnd):
                    if op == "is_java":
                        result = True
                    elif op == "focus":
                        result = focus(hwnd, valid, allow_text)
                    elif op == "snapshot":
                        result = snapshot(hwnd, valid)
                elif op == "is_java" and valid():
                    result = False
            except Exception:
                result = None
            finally:
                reply.put_nowait(result)
                self._busy.release()

    def _call(self, op: str, hwnd: int, timeout: float = 0.18, valid=lambda: True, allow_text=True):
        # A slow or hung native call owns the only in-flight slot. Timeout never
        # creates another worker or queues an unbounded backlog.
        if not self._ready.is_set() or self.error or not valid():
            return None
        deadline = time.monotonic() + timeout
        if not self._busy.acquire(timeout=min(0.25, timeout) if op == "snapshot" else 0):
            return None
        if not valid() or time.monotonic() >= deadline:
            self._busy.release()
            return None
        reply: "queue.Queue[Any]" = queue.Queue(maxsize=1)
        request_valid = lambda: time.monotonic() < deadline and valid()
        try:
            self._requests.put_nowait((op, hwnd, reply, request_valid, allow_text))
        except queue.Full:
            self._busy.release()
            return None
        try:
            result = reply.get(timeout=max(0, deadline - time.monotonic()))
            return result if request_valid() else None
        except queue.Empty:
            return None

    def is_java_window(self, hwnd: int) -> bool:
        return self._call("is_java", hwnd) is True

    def focused_raw(self, hwnd: int, valid=lambda: True, allow_text=True) -> Optional[Dict[str, Any]]:
        return self._call("focus", hwnd, valid=valid, allow_text=allow_text)

    def snapshot_raw(self, hwnd: int, valid=lambda: True):
        return self._call("snapshot", hwnd, timeout=2.8, valid=valid)


def foreground_window_class():  # pragma: no cover - Windows only
    import ctypes
    from ctypes import wintypes
    u32 = ctypes.WinDLL("user32")
    u32.GetForegroundWindow.restype = wintypes.HWND
    hwnd = u32.GetForegroundWindow()
    buf = ctypes.create_unicode_buffer(256)
    u32.GetClassNameW(hwnd, buf, 256)
    return hwnd, buf.value
