"""What a page showed after you pressed something: the difference between its items before and after.

Sites often show results ("API key created", an error under a form, a pop-up) without telling screen readers.
Comparing the page before and after a press finds them, wherever they appear.
"""
from __future__ import annotations

from collections import Counter
from typing import List, Sequence

#: Items that only give the page its shape; new ones are not news.
_STRUCTURE = frozenset({"list", "landmark", "separator", "table", "frame"})
MAX_SAID_ITEMS = 6
MAX_SAID_CHARS = 400


def _sig(item) -> tuple:
    return (item.kind, (item.name or "").strip(), (item.value or "").strip() if item.value else "")


def new_items(before: Sequence, after: Sequence) -> List[int]:
    """Indexes in `after` of items that were not on the page before (counted, so a second "Copy" button is new).
    Empty when nothing worth saying appeared, or when most of the page is new: that is another page, and the
    page's own title is announced for that."""
    if not after:
        return []
    seen = Counter(_sig(i) for i in before)
    fresh = []
    for n, item in enumerate(after):
        sig = _sig(item)
        if seen[sig] > 0:
            seen[sig] -= 1
            continue
        if item.kind in _STRUCTURE or not (sig[1] or sig[2]):
            continue
        fresh.append(n)
    if not fresh or len(fresh) > 150 or (len(after) >= 10 and len(fresh) >= 0.8 * len(after)):
        return []
    return fresh


def news_speech(items: Sequence) -> str:
    """The new items read in order, briefly: the first few, enough to know what happened."""
    parts, total, used = [], 0, 0
    for item in items[:MAX_SAID_ITEMS]:
        used += 1
        if getattr(item, "protected", False):
            continue
        text = item.speech().strip()
        if not text or text in parts:
            continue
        parts.append(text)
        total += len(text)
        if total >= MAX_SAID_CHARS:
            break
    more = len(items) - used
    text = ". ".join(parts)
    if more > 0:
        text += f". And {more} more"
    return text


NEAR_PRESS_ITEMS = 20


def near_press(fresh, pressed_at: int, distance: int = NEAR_PRESS_ITEMS) -> bool:
    """True when new content appeared close to the item you pressed (a message by the button, an error by the
    form, a key above the button), which is what answers a press."""
    return any(abs(i - pressed_at) <= distance for i in fresh)
