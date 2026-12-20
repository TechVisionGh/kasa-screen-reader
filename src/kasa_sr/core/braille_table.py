"""North American Braille Computer Code (8-dot computer braille), the table NVDA and JAWS call "computer braille".

Each character is one cell, so the cursor and routing keys line up with the text exactly. A cell is a byte:
dot n is bit n-1. Capital letters and the signs @ [ \\ ] ^ _ add dot 7; dots 7 and 8 show the cursor.
"""
from __future__ import annotations

import unicodedata
from typing import Dict, List, Optional, Tuple


def _dots(spec: str) -> int:
    return sum(1 << (int(d) - 1) for d in spec)


_SIX: Dict[str, str] = {
    " ": "", "!": "2346", '"': "5", "#": "3456", "$": "1246", "%": "146", "&": "12346", "'": "3",
    "(": "12356", ")": "23456", "*": "16", "+": "346", ",": "6", "-": "36", ".": "46", "/": "34",
    "0": "356", "1": "2", "2": "23", "3": "25", "4": "256", "5": "26", "6": "235", "7": "2356", "8": "236",
    "9": "35", ":": "156", ";": "56", "<": "126", "=": "123456", ">": "345", "?": "1456",
    "`": "4", "a": "1", "b": "12", "c": "14", "d": "145", "e": "15", "f": "124", "g": "1245", "h": "125",
    "i": "24", "j": "245", "k": "13", "l": "123", "m": "134", "n": "1345", "o": "135", "p": "1234",
    "q": "12345", "r": "1235", "s": "234", "t": "2345", "u": "136", "v": "1236", "w": "2456", "x": "1346",
    "y": "13456", "z": "1356", "{": "246", "|": "1256", "}": "12456", "~": "45", "\x7f": "456",
}
TABLE: Dict[str, int] = {ch: _dots(spec) for ch, spec in _SIX.items()}
for _lower in "`abcdefghijklmnopqrstuvwxyz{|}~\x7f":
    TABLE[chr(ord(_lower) - 32)] = TABLE[_lower] | _dots("7")  # @ A-Z [ \ ] ^ _ : the same plus dot 7
BACK: Dict[int, str] = {}
for _ch, _cell in TABLE.items():
    BACK.setdefault(_cell, _ch)
BACK[_dots("")] = " "
CURSOR = _dots("78")
UNKNOWN = TABLE["?"]


def cell_for(ch: str) -> int:
    if ch in TABLE:
        return TABLE[ch]
    plain = unicodedata.normalize("NFKD", ch).encode("ascii", "ignore").decode("ascii")
    if plain and plain[0] in TABLE:
        return TABLE[plain[0]]  # é shows as e
    if ch in "\u2018\u2019":
        return TABLE["'"]
    if ch in "\u201c\u201d":
        return TABLE['"']
    if ch in "\u2013\u2014\u2212":
        return TABLE["-"]
    if ch in "\t\r\n\u00a0":
        return 0
    return UNKNOWN


def translate(text: str, cursor: Optional[int] = None) -> List[int]:
    cells = [cell_for(ch) for ch in text]
    if cursor is not None and 0 <= cursor <= len(cells):
        if cursor == len(cells):
            cells.append(0)
        cells[cursor] |= CURSOR
    return cells


def char_for_dots(cell: int) -> Optional[str]:
    """Typing on the display's braille keys: the character of a dot pattern (dots 1 to 8)."""
    return BACK.get(cell)
