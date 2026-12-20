"""The end of a drop-down list: Up, Down, Page or Home and End that do not change the choice say nothing, as in
NVDA and JAWS. Kasa read the same choice again on every press (owner, 20 December)."""
from __future__ import annotations

from typing import Optional, Tuple

MOVES = {0x21, 0x22, 0x23, 0x24, 0x26, 0x28}  # Page Up, Page Down, End, Home, Up, Down


def same_choice_again(last: Optional[Tuple[str, str]], runtime_id: str, text: str, vk: int) -> bool:
    return vk in MOVES and last is not None and last == (runtime_id, text) and bool(text)
