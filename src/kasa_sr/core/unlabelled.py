"""Buttons and controls a program draws without a name (studio, video and banking software): Kasa reads the text
shown on them from the screen, a moment after the item itself, as JAWS's labelling by OCR does. Only small controls
are read, never a whole panel, and never passwords."""

from __future__ import annotations

import re
from typing import Iterable, Optional, Sequence

#: roles that are controls you act on, or plain items with no words of their own
ROLES = {"button", "menu item", "list item", "tab item", "checkbox", "radio button", "toggle button",
         "split button", "unknown", "custom", "graphic", "image"}
MAX_W, MAX_H = 700, 160      # bigger than this is a panel, not a control: reading it would be noise
MIN_SIDE = 8


def worth_reading(role: str, name: str, rect: Optional[Sequence[float]], protected: bool = False,
                  browser: bool = False) -> bool:
    if protected or browser or (name or "").strip():
        return False  # it has words already; web pages label pictures their own way
    if (role or "").casefold() not in ROLES or not rect or len(rect) != 4:
        return False
    w, h = rect[2], rect[3]
    return MIN_SIDE <= w <= MAX_W and MIN_SIDE <= h <= MAX_H


_JUNK = re.compile(r"^[\W_]{0,2}$")


def words_on_it(lines: Iterable[str], limit: int = 80) -> str:
    """The text read from the control, tidied: one line, no stray symbols, at most `limit` letters."""
    kept = [" ".join(str(t).split()) for t in lines]
    kept = [t for t in kept if t and not _JUNK.match(t)]
    text = " ".join(kept)
    return text[:limit].rstrip() if len(text) > limit else text
