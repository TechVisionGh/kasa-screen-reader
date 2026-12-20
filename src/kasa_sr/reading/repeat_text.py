"""Text a web page repeats inside its own link, button, heading or list item: read once, as NVDA and JAWS do.

20 December 2026 (owner): on websites Kasa read things twice, "Home, Home". The text inside a link was skipped
only when it matched the link's name exactly, so a different capital letter, an extra space or full stop, or the
text split in pieces made it read again; and a list item named like the link inside it was read, then the link.
"""

from __future__ import annotations

import re
from typing import Optional, Sequence

_PUNCT = re.compile(r"[\s\u00a0\u200b.,:;!?|·•\-–—()\[\]\"'’“”]+")


def norm(text: Optional[str]) -> str:
    return _PUNCT.sub(" ", (text or "").casefold()).strip()


def inside(inner: Optional[Sequence[float]], outer: Optional[Sequence[float]], slack: float = 2.0) -> bool:
    """True when rectangle (left, top, width, height) `inner` lies within `outer`."""
    if not inner or not outer or len(inner) != 4 or len(outer) != 4 or outer[2] <= 0 or outer[3] <= 0:
        return False
    return (inner[0] >= outer[0] - slack and inner[1] >= outer[1] - slack
            and inner[0] + inner[2] <= outer[0] + outer[2] + slack
            and inner[1] + inner[3] <= outer[1] + outer[3] + slack)


def repeats_container(text: str, container: str, text_rect=None, container_rect=None,
                      heading: bool = False) -> bool:
    """The text says again what its container (just read) said: all of it, or a piece of it inside it."""
    t, c = norm(text), norm(container)
    if not t or not c:
        return False
    if t == c:
        return True
    if len(t) < len(c) and (f" {t} " in f" {c} "):
        return heading or inside(text_rect, container_rect)
    return False


def same_as_before(name: str, rect, prev_name: str, prev_rect) -> bool:
    """The same words at the same place on the page as the item just before: one thing reported twice."""
    if not norm(name) or norm(name) != norm(prev_name) or not rect or not prev_rect:
        return False
    return inside(rect, prev_rect) or inside(prev_rect, rect)
