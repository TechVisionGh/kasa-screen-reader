"""Windows side of Kasa on secure screens (see core/secure_screens.py): is it set up, tell Windows that Kasa
started or stopped, and run the setup with administrator rights."""
from __future__ import annotations

import base64
import ctypes
import os
import subprocess
import time
from ctypes import wintypes
from typing import Optional

from ..core.secure_screens import FOLDER_NAME, KEY_NAME

_AT_KEY = rf"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Accessibility\ATs\{KEY_NAME}"


def secure_dir() -> str:
    return os.path.join(os.environ.get("ProgramW6432") or os.environ.get("ProgramFiles", r"C:\Program Files"),
                        FOLDER_NAME)


def is_registered() -> bool:  # pragma: no cover - Windows only
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _AT_KEY, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY):
            return True
    except OSError:
        return False


def logon_enabled() -> bool:  # pragma: no cover - Windows only
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Accessibility",
                            0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            value, _ = winreg.QueryValueEx(k, "Configuration")
            return KEY_NAME in str(value).split(",")
    except OSError:
        return False


def installed_version() -> str:  # pragma: no cover - Windows only
    try:
        with open(os.path.join(secure_dir(), "secure_version.txt"), encoding="ascii") as fh:
            return fh.read().strip()
    except OSError:
        return ""


def notify(signal: int) -> None:  # pragma: no cover - Windows only
    """Deliberately does nothing (0.55.43). Microsoft's start signal (a value under AccessibilityTemp, then
    Windows+U) made Windows start every registered screen reader on the normal screen: on the owner's computer the
    Program Files copy of Kasa and NVDA started beside his own Kasa, three voices at once (20 December). Windows
    already sees that Kasa is running from its program name (ATExe), which is what admin prompts need."""
    return


def clear_start_flag() -> None:  # pragma: no cover - Windows only
    """Remove the start flag 0.55.40 and 0.55.41 left under AccessibilityTemp, so Windows never acts on it."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows NT\CurrentVersion\AccessibilityTemp",
                            0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, KEY_NAME)
    except OSError:
        pass


def _old_notify(signal: int) -> None:  # pragma: no cover - kept for reference, never called
    if not is_registered():
        return
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows NT\CurrentVersion\AccessibilityTemp") as k:
        winreg.SetValueEx(k, KEY_NAME, 0, winreg.REG_DWORD, int(signal))
    u32 = ctypes.windll.user32
    held = [vk for vk in (0x10, 0x11, 0x12) if u32.GetAsyncKeyState(vk) & 0x8000]
    for vk in held:
        u32.keybd_event(vk, 0, 2, 0)  # never Windows+Shift+U by accident
    for vk, flags in ((0x5B, 0), (0x55, 0), (0x55, 2), (0x5B, 2)):
        u32.keybd_event(vk, 0, flags, 0)
    for vk in held:
        u32.keybd_event(vk, 0, 0, 0)


def run_elevated(script: str, timeout: float = 300) -> bool:  # pragma: no cover - Windows only
    """Run a PowerShell script with administrator rights (Windows asks first). True when it finished without error."""
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")

    class SHELLEXECUTEINFOW(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("fMask", wintypes.ULONG), ("hwnd", wintypes.HWND),
                    ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR), ("lpParameters", wintypes.LPCWSTR),
                    ("lpDirectory", wintypes.LPCWSTR), ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE),
                    ("lpIDList", ctypes.c_void_p), ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY),
                    ("dwHotKey", wintypes.DWORD), ("hIcon", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]

    sei = SHELLEXECUTEINFOW()
    sei.cbSize = ctypes.sizeof(sei)
    sei.fMask = 0x40  # SEE_MASK_NOCLOSEPROCESS
    sei.lpVerb = "runas"
    sei.lpFile = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0",
                              "powershell.exe")
    sei.lpParameters = f"-NoProfile -NonInteractive -ExecutionPolicy Bypass -EncodedCommand {encoded}"
    sei.nShow = 0
    if not ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(sei)):
        return False  # you said No, or Windows refused
    k32 = ctypes.windll.kernel32
    k32.WaitForSingleObject(sei.hProcess, int(timeout * 1000))
    code = wintypes.DWORD()
    k32.GetExitCodeProcess(sei.hProcess, ctypes.byref(code))
    k32.CloseHandle(sei.hProcess)
    return code.value == 0


def input_desktop_name() -> str:  # pragma: no cover - Windows only
    u32 = ctypes.windll.user32
    u32.OpenInputDesktop.restype = wintypes.HANDLE
    h = u32.OpenInputDesktop(0, False, 0x0001)
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(64)
        u32.GetUserObjectInformationW(h, 2, buf, ctypes.sizeof(buf), None)  # UOI_NAME
        return buf.value
    finally:
        u32.CloseDesktop(h)
