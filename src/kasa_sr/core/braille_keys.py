"""What a key chord on a braille display does (the HID braille standard's keys, mapped as NVDA maps them)."""
from __future__ import annotations

from typing import List, Tuple

from .braille_table import char_for_dots

VK_LEFT, VK_UP, VK_RIGHT, VK_DOWN, VK_RETURN, VK_BACK, VK_TAB = 0x25, 0x26, 0x27, 0x28, 0x0D, 0x08, 0x09
MOVES = {"joystickUp": [VK_UP], "dpadUp": [VK_UP], "rockerUp": [VK_UP],
         "joystickDown": [VK_DOWN], "dpadDown": [VK_DOWN], "rockerDown": [VK_DOWN],
         "joystickLeft": [VK_LEFT], "dpadLeft": [VK_LEFT], "joystickRight": [VK_RIGHT], "dpadRight": [VK_RIGHT],
         "joystickCenter": [VK_RETURN], "dpadCenter": [VK_RETURN], "rockerPress": [VK_RETURN]}


def braille_action(keys: List[str], routers: List[int]) -> Tuple[str, object]:
    keys = sorted(keys)
    if routers:
        return ("route", routers[0]) if len(routers) == 1 and not keys and type(routers[0]) is int and routers[0] >= 0 else ("none", None)
    if any(k.startswith("dot") and k not in {f"dot{i}" for i in range(1, 9)} for k in keys):
        return "none", None
    if keys == ["panLeft"]:
        return "pan", -1
    if keys == ["panRight"]:
        return "pan", 1
    if len(keys) == 1 and keys[0] in MOVES:
        return "keys", MOVES[keys[0]]
    spaces = [k for k in keys if k in ("space", "leftSpace", "rightSpace")]
    dots = [k for k in keys if k.startswith("dot")]
    if spaces and not dots and len(keys) == len(spaces):
        return "type", " "
    if dots and len(dots) == len(keys):
        if dots == ["dot7"]:
            return "keys", [VK_BACK]
        if dots == ["dot8"]:
            return "keys", [VK_RETURN]
        cell = sum(1 << (int(k[3:]) - 1) for k in dots)
        ch = char_for_dots(cell)
        return ("type", ch) if ch else ("none", None)
    if spaces and dots:
        # Space with dots, as in NVDA: space+dot4 down, space+dot1 up, space+dot4+dot5 Tab.
        combo = sorted(dots)
        if combo == ["dot1"]:
            return "keys", [VK_UP]
        if combo == ["dot4"]:
            return "keys", [VK_DOWN]
        if combo == ["dot3"]:
            return "keys", [VK_LEFT]
        if combo == ["dot6"]:
            return "keys", [VK_RIGHT]
        if combo == ["dot4", "dot5"]:
            return "keys", [VK_TAB]
    return "none", None


def word_at(text: str, pos: int) -> str:
    start = text.rfind(" ", 0, pos) + 1
    end = text.find(" ", pos)
    return text[start:end if end >= 0 else len(text)] or "blank"
