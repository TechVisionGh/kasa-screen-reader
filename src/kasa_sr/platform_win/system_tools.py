"""Windows helpers for keyboard profile commands: the window list, a program's version, the screen curtain and
mouse button lock. Each returns plain values or words; nothing here speaks."""
from __future__ import annotations

import ctypes
import os
from typing import List, Tuple

WINDOWS_KEYS_HELP = (
    "Windows keys. Windows key alone opens Start. Windows plus D shows the desktop. Windows plus E opens File "
    "Explorer. Windows plus I opens Settings. Windows plus R opens Run. Windows plus S searches. Windows plus B "
    "goes to the notification area. Windows plus A opens quick settings. Windows plus N opens notifications. "
    "Windows plus L locks the computer. Windows plus V is the clipboard history. Windows plus period is emoji. "
    "Alt plus Tab switches window. Alt plus F4 closes the window. Control plus Shift plus Escape opens Task Manager."
)


def top_windows(limit: int = 40) -> List[Tuple[int, str]]:  # pragma: no cover - Windows only
    """Visible windows with a title, as Alt+Tab lists them (front first)."""
    from ctypes import wintypes
    u32 = ctypes.windll.user32
    out: List[Tuple[int, str]] = []
    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def each(hwnd, _):
        if len(out) >= limit or not u32.IsWindowVisible(hwnd) or u32.GetWindow(hwnd, 4):  # GW_OWNER: dialogs
            return True
        if u32.GetWindowLongW(hwnd, -20) & 0x80:  # WS_EX_TOOLWINDOW
            return True
        cloaked = wintypes.DWORD(0)
        try:
            ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), 4)  # DWMWA_CLOAKED
        except Exception:
            pass
        if cloaked.value:
            return True
        n = u32.GetWindowTextLengthW(hwnd)
        if n <= 0:
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        u32.GetWindowTextW(hwnd, buf, n + 1)
        title = buf.value.strip()
        if title and title not in ("Program Manager",):
            out.append((int(hwnd), title))
        return True
    u32.EnumWindows(proc(each), 0)
    return out


def switch_to(hwnd: int) -> bool:  # pragma: no cover - Windows only
    u32 = ctypes.windll.user32
    if u32.IsIconic(hwnd):
        u32.ShowWindow(hwnd, 9)  # SW_RESTORE
    u32.keybd_event(0x12, 0, 0, 0)  # Alt: Windows then lets Kasa bring another window forward
    u32.keybd_event(0xFF, 0, 0, 0)
    u32.keybd_event(0xFF, 0, 2, 0)
    u32.keybd_event(0x12, 0, 2, 0)
    return bool(u32.SetForegroundWindow(hwnd))


def program_path(hwnd: int) -> str:  # pragma: no cover - Windows only
    from ctypes import wintypes
    pid = wintypes.DWORD(0)
    ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    k32 = ctypes.windll.kernel32
    handle = k32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return ""
    try:
        size = wintypes.DWORD(1024)
        buf = ctypes.create_unicode_buffer(size.value)
        if k32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return buf.value
        return ""
    finally:
        k32.CloseHandle(handle)


def file_version(path: str) -> Tuple[str, str]:  # pragma: no cover - Windows only
    """(product name, version) from a program file's version information."""
    from ctypes import wintypes
    ver = ctypes.windll.version
    size = ver.GetFileVersionInfoSizeW(path, None)
    if not size:
        return "", ""
    data = ctypes.create_string_buffer(size)
    if not ver.GetFileVersionInfoW(path, 0, size, data):
        return "", ""
    ptr, length = ctypes.c_void_p(), wintypes.UINT(0)
    version = ""
    if ver.VerQueryValueW(data, "\\", ctypes.byref(ptr), ctypes.byref(length)) and length.value >= 52:
        fixed = ctypes.cast(ptr, ctypes.POINTER(wintypes.DWORD * 13)).contents
        ms, ls = fixed[4], fixed[5]  # dwFileVersionMS, dwFileVersionLS
        version = f"{ms >> 16}.{ms & 0xFFFF}.{ls >> 16}.{ls & 0xFFFF}"
    name = ""
    if ver.VerQueryValueW(data, "\\VarFileInfo\\Translation", ctypes.byref(ptr), ctypes.byref(length)) and length.value >= 4:
        lang = ctypes.cast(ptr, ctypes.POINTER(wintypes.WORD * 2)).contents
        key = f"\\StringFileInfo\\{lang[0]:04x}{lang[1]:04x}\\ProductName"
        if ver.VerQueryValueW(data, key, ctypes.byref(ptr), ctypes.byref(length)) and length.value:
            name = ctypes.wstring_at(ptr, length.value).rstrip("\0")
    return name, version


def program_version_words(hwnd: int) -> str:  # pragma: no cover - Windows only
    path = program_path(hwnd)
    if not path:
        return "Kasa cannot see which program this is."
    name, version = file_version(path)
    name = name or os.path.splitext(os.path.basename(path))[0]
    return f"{name}, version {version}." if version else f"{name}. No version information."


class ScreenCurtain:  # pragma: no cover - Windows only
    """Black out the screen for sighted onlookers while Kasa keeps reading it, with the Windows Magnification
    colour effect (screen captures and text recognition are not affected by it)."""

    def __init__(self) -> None:
        self.on = False

    @staticmethod
    def _matrix(values):
        arr = (ctypes.c_float * 25)(*values)
        return arr

    def toggle(self) -> str:
        mag = ctypes.windll.magnification
        if not self.on:
            if not mag.MagInitialize():
                return "Screen curtain could not start on this computer."
            if not mag.MagSetFullscreenColorEffect(ctypes.byref(self._matrix([0.0] * 24 + [1.0]))):
                mag.MagUninitialize()
                return "Screen curtain could not start on this computer."
            self.on = True
            return "Screen curtain on. The screen is black; Kasa still reads everything."
        identity = [1.0 if i % 6 == 0 else 0.0 for i in range(25)]
        if not mag.MagSetFullscreenColorEffect(ctypes.byref(self._matrix(identity))):
            # Do not claim the display is restored or lose the ability to retry.
            return "Windows did not confirm display restoration. Press the screen curtain shortcut again."
        mag.MagUninitialize()
        self.on = False
        return "Screen curtain off."


_MOUSE_FLAGS = {"left": (0x0002, 0x0004), "right": (0x0008, 0x0010)}


def mouse_button(button: str, down: bool) -> None:  # pragma: no cover - Windows only
    flag = _MOUSE_FLAGS[button][0 if down else 1]
    ctypes.windll.user32.mouse_event(flag, 0, 0, 0, 0)
