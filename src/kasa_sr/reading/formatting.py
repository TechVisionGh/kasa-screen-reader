"""Formatting in words, only when you ask (Kasa+F), as NVDA's report formatting does.

While you read, alignment, fonts and styles stay quiet; the words come first.
"""
from __future__ import annotations

from typing import Optional

ALIGN = {0: "left aligned", 1: "centred", 2: "right aligned", 3: "justified"}


def describe(font: Optional[str] = None, size=None, weight=None, italic=None, underline=None, style=None,
             align=None, strike=None) -> str:
    parts = []
    if style:
        parts.append(str(style))
    if font:
        parts.append(str(font))
    if isinstance(size, (int, float)) and size > 0:
        parts.append(f"{size:g} point")
    if isinstance(weight, (int, float)) and weight >= 600:
        parts.append("bold")
    if italic is True:
        parts.append("italic")
    if isinstance(underline, int) and not isinstance(underline, bool) and underline > 0:
        parts.append("underlined")
    if isinstance(strike, int) and not isinstance(strike, bool) and strike > 0:
        parts.append("crossed out")
    if isinstance(align, int) and not isinstance(align, bool) and align in ALIGN:
        parts.append(ALIGN[align])
    return ", ".join(parts) if parts else "No formatting information here."
