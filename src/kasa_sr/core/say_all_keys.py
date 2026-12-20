"""Keys that steer say all on a page without stopping it.

JAWS: Left and Right arrow go back or forward while it reads on, and Up and Down change the speed. Kasa Standard
has Left and Right too. Kasa Navigator keeps NVDA's behaviour, where any key stops say all.
"""
from __future__ import annotations

from typing import List, Optional

_KEYS = {
    "classic": {"browse:left": "back", "browse:right": "forward", "browse:up": "faster", "browse:down": "slower"},
    "standard": {"browse:left": "back", "browse:right": "forward"},
    "navigator": {},
}


def skip_action(profile: str, gesture: str) -> Optional[str]:
    return _KEYS.get(profile, _KEYS["standard"]).get(gesture)


def paragraph_step(items: List, index: int, step: int) -> int:
    """The start of the previous or next paragraph of readable text (wrapped lines of one paragraph count once)."""
    def starts(i: int) -> bool:
        it = items[i]
        if it.kind not in ("text", "heading"):
            return it.kind != "other" and bool(getattr(it, "name", ""))
        return "#" not in it.key or "paragraph" in it.starts
    i = index
    if step < 0:
        # back: the start of this paragraph if we are past it, then the one before
        while i > 0 and not starts(i):
            i -= 1
        i -= 1
        while i > 0 and not starts(i):
            i -= 1
        return max(0, i)
    i += 1
    while i < len(items) - 1 and not starts(i):
        i += 1
    return min(i, len(items) - 1)
