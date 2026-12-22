"""Keyboard-driven mouse for controls that ignore UI Automation's Invoke (custom drawn buttons, games, some
installers). Kasa only moves and clicks the real pointer when the user presses a key for it."""
from __future__ import annotations

import ctypes
import time
from typing import Optional, Tuple

Rect = Tuple[int, int, int, int]  # left, top, right, bottom

_DOWN_UP = {"left": (0x0002, 0x0004), "right": (0x0008, 0x0010)}


def centre(rect: Optional[Rect]) -> Optional[Tuple[int, int]]:
    """The middle of a rectangle on screen, or None when the object has no size (hidden or off screen)."""
    if not rect:
        return None
    left, top, right, bottom = (int(v) for v in rect)
    if right - left < 1 or bottom - top < 1:
        return None
    return (left + right) // 2, (top + bottom) // 2


def on_screen(point: Tuple[int, int]) -> bool:  # pragma: no cover - Windows only
    u32 = ctypes.WinDLL("user32")
    x0, y0 = u32.GetSystemMetrics(76), u32.GetSystemMetrics(77)  # virtual screen, all monitors
    w, h = u32.GetSystemMetrics(78), u32.GetSystemMetrics(79)
    return x0 <= point[0] < x0 + w and y0 <= point[1] < y0 + h


def position() -> Tuple[int, int]:  # pragma: no cover - Windows only
    from ctypes import wintypes
    pt = wintypes.POINT()
    ctypes.WinDLL("user32").GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def move(x: int, y: int) -> bool:  # pragma: no cover - Windows only
    return bool(ctypes.WinDLL("user32").SetCursorPos(int(x), int(y)))


def click(x: Optional[int] = None, y: Optional[int] = None, button: str = "left", count: int = 1) -> bool:
    """Click at a point (or where the pointer is). The pointer stays there, as NVDA leaves it."""
    u32 = ctypes.WinDLL("user32")  # pragma: no cover - Windows only
    if x is not None and y is not None:
        if not u32.SetCursorPos(int(x), int(y)):
            return False  # never click the old location on a failed move
        time.sleep(0.03)  # let the app see the pointer arrive (hover) before the press
    down, up = _DOWN_UP[button]
    for i in range(count):
        u32.mouse_event(down, 0, 0, 0, 0)
        u32.mouse_event(up, 0, 0, 0, 0)
        if i + 1 < count:
            time.sleep(0.05)
    return True


def point_in_foreground_window(hwnd: int, point: Tuple[int, int]) -> bool:  # pragma: no cover - Windows only
    """Check screen geometry and the top-level window under a point, including during a drag."""
    from ctypes import wintypes
    u32 = ctypes.WinDLL("user32")
    u32.GetForegroundWindow.restype = wintypes.HWND
    u32.WindowFromPoint.argtypes = [wintypes.POINT]
    u32.WindowFromPoint.restype = wintypes.HWND
    u32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    u32.GetAncestor.restype = wintypes.HWND
    if not hwnd or int(u32.GetForegroundWindow() or 0) != hwnd or not on_screen(point):
        return False
    target = u32.WindowFromPoint(wintypes.POINT(*point))
    return bool(target and int(u32.GetAncestor(target, 2) or 0) == hwnd
                and int(u32.GetForegroundWindow() or 0) == hwnd)


def pointer_target_is_safe(hwnd: int, point: Tuple[int, int]) -> bool:  # pragma: no cover - Windows only
    """Only route into the same visible foreground window; never drag a held button."""
    u32 = ctypes.WinDLL("user32")
    u32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    u32.GetAsyncKeyState.restype = ctypes.c_short
    return (not any(u32.GetAsyncKeyState(vk) & 0x8000 for vk in (1, 2, 4, 5, 6))
            and point_in_foreground_window(hwnd, point))
