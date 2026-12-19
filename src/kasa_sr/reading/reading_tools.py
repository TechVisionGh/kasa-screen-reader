"""NVDA-style reading tools (plain logic, tested on any computer).

* Say all: read on item by item (browse mode) or sentence by sentence (documents) until a key is pressed.
* Current line, word and letter (Kasa+L, Kasa+Comma, Kasa+Period); press twice to spell, or for a letter, hear it
  phonetically ("A, alpha").
* Elements list (Kasa+F7): headings, links, landmarks, form fields, buttons, graphics of the page, read and chosen
  with arrows inside Kasa's own speech, so it works with any voice and never needs a separate window.
* Find on the page (Kasa+Ctrl+F, then Kasa+F3 and Kasa+Shift+F3 for the next and previous match).
"""
from __future__ import annotations

import re
from typing import List, Optional, Sequence, Tuple

from ..core.typing_echo import speakable_char
from .browse_buffer import BUTTON, GRAPHIC, HEADING, LANDMARK, LINK, BrowseBuffer

PHONETIC = {
    "a": "alpha", "b": "bravo", "c": "charlie", "d": "delta", "e": "echo", "f": "foxtrot", "g": "golf",
    "h": "hotel", "i": "india", "j": "juliet", "k": "kilo", "l": "lima", "m": "mike", "n": "november",
    "o": "oscar", "p": "papa", "q": "quebec", "r": "romeo", "s": "sierra", "t": "tango", "u": "uniform",
    "v": "victor", "w": "whiskey", "x": "x-ray", "y": "yankee", "z": "zulu",
}


def spell(text: str, limit: int = 200) -> str:
    """Letter by letter, saying "cap" before capitals, like NVDA."""
    out = []
    for ch in (text or "")[:limit]:
        if ch.isspace():
            out.append("space")
        elif ch.isalpha() and ch.isupper():
            out.append(f"cap {ch}")
        else:
            out.append(speakable_char(ch))
    return ", ".join(out)


def phonetic(ch: str) -> str:
    if not ch:
        return ""
    word = PHONETIC.get(ch.lower())
    base = f"cap {ch}" if ch.isalpha() and ch.isupper() else speakable_char(ch)
    return f"{base}, {word}" if word else base


def word_at(text: str, pos: int) -> str:
    """The word containing position ``pos`` (the first word when pos is -1 or out of range)."""
    text = text or ""
    if not text.strip():
        return ""
    if pos < 0 or pos >= len(text):
        pos = len(text) - len(text.lstrip())
    for m in re.finditer(r"\S+", text):
        if m.start() <= pos < m.end() or m.start() > pos:
            return m.group(0)
    return text.split()[-1]


def sentence_spans(text: str) -> List[Tuple[int, int]]:
    """Sentence offsets for review navigation (not the length-limited speech chunks)."""
    spans = []
    start = 0
    for boundary in re.finditer(r"(?<=[.!?])\s+|\r?\n+", text or ""):
        end = boundary.start()
        part = text[start:end]
        if part.strip():
            spans.append((start + len(part) - len(part.lstrip()), start + len(part.rstrip())))
        start = boundary.end()
    part = (text or "")[start:]
    if part.strip():
        spans.append((start + len(part) - len(part.lstrip()), start + len(part.rstrip())))
    return spans


def sentence_index(spans: List[Tuple[int, int]], pos: int) -> int:
    """Current sentence, using the following one if at the whitespace between sentences."""
    return next((i for i, (_, end) in enumerate(spans) if pos < end), max(0, len(spans) - 1))


def sentences(text: str, longest: int = 400) -> List[str]:
    """Pieces for say all in a document: sentences, long ones cut at a space so each is heard soon."""
    out: List[str] = []
    for part in re.split(r"(?<=[.!?])\s+|\n+", text or ""):
        part = part.strip()
        while len(part) > longest:
            cut = part.rfind(" ", 0, longest)
            cut = cut if cut > longest // 2 else longest
            out.append(part[:cut])
            part = part[cut:].strip()
        if part:
            out.append(part)
    return out


def find_index(texts: Sequence[str], query: str, start: int, backwards: bool = False) -> Optional[int]:
    """The next item (after ``start``, wrapping round) whose words contain ``query``, any case."""
    q = (query or "").casefold().strip()
    n = len(texts)
    if not q or not n:
        return None
    for step in range(1, n + 1):
        i = (start - step) % n if backwards else (start + step) % n
        if q in (texts[i] or "").casefold():
            return i
    return None


# ------------------------------------------------------------------------------------------- elements list
ELEMENT_KINDS: List[Tuple[str, str, str]] = [  # (key letter, kind, words)
    ("h", HEADING, "headings"), ("k", LINK, "links"), ("d", LANDMARK, "landmarks"),
    ("f", "form field", "form fields"), ("b", BUTTON, "buttons"), ("g", GRAPHIC, "graphics"),
]


class ElementsList:
    """Kasa+F7: one kind of element at a time. Up and Down move, the letters H K D F B G switch kind, Enter goes
    there on the page, Escape goes back where you were. Typing a letter that is not a kind jumps to the next entry
    starting with it is not done: letters always switch kind, so nothing is ambiguous."""

    def __init__(self, buffer: BrowseBuffer, kind: str = HEADING) -> None:
        self.buffer = buffer
        self.return_index = buffer.index
        self.kind = kind
        self.entries: List[int] = []
        self.pos = 0
        self.switch(kind)

    def kind_words(self) -> str:
        return next((w for _, k, w in ELEMENT_KINDS if k == self.kind), self.kind)

    def switch(self, kind: str) -> str:
        self.kind = kind
        self.entries = [i for i, it in enumerate(self.buffer.items)
                        if it.is_kind(kind) or kind in it.starts]
        # Start at the first one after where you were on the page, like NVDA.
        after = [n for n, i in enumerate(self.entries) if i >= self.return_index]
        self.pos = after[0] if after else 0
        if not self.entries:
            return f"Elements list, {self.kind_words()}: none on this page."
        return f"Elements list, {self.kind_words()}, {len(self.entries)}. {self.current_speech()}"

    def switch_letter(self, letter: str) -> Optional[str]:
        for key, kind, _ in ELEMENT_KINDS:
            if key == letter.lower():
                return self.switch(kind)
        return None

    def current_speech(self) -> str:
        if not self.entries:
            return f"No {self.kind_words()}."
        item = self.buffer.items[self.entries[self.pos]]
        return f"{item.speech()}, {self.pos + 1} of {len(self.entries)}"

    def move(self, step: int) -> str:
        if not self.entries:
            return f"No {self.kind_words()}."
        new = self.pos + step
        if new < 0 or new >= len(self.entries):
            return ("Top. " if new < 0 else "Bottom. ") + self.current_speech()
        self.pos = new
        return self.current_speech()

    def choose(self) -> Optional[int]:
        """Index on the page to go to (Enter), or None when the list is empty."""
        return self.entries[self.pos] if self.entries else None


# ------------------------------------------------------------------------------- copy from the review position
def copy_range(texts: Sequence[str], start: Tuple[int, int], end: Tuple[int, int]) -> str:
    """Kasa+F9 marks the start, Kasa+F10 copies to here (NVDA's select then copy). Positions are (item, letter);
    letter -1 means the whole item. The two marks may be in either order."""
    (si, sp), (ei, ep) = sorted([start, end])
    if not texts or si >= len(texts):
        return ""
    ei = min(ei, len(texts) - 1)
    if si == ei:
        t = texts[si]
        if sp < 0 or ep < 0:
            return t
        return t[min(sp, ep):max(sp, ep) + 1]
    first = texts[si][sp:] if sp >= 0 else texts[si]
    last = texts[ei][:ep + 1] if ep >= 0 else texts[ei]
    return "\n".join([first, *texts[si + 1:ei], last])


# ---------------------------------------------------------------------------------------- mouse tracking
class MouseSettle:
    """Reports where the mouse came to rest after moving (so Kasa reads what is under it once, not while it
    passes over everything on the way)."""

    def __init__(self, settle_s: float = 0.15, min_move: int = 3) -> None:
        self.settle_s, self.min_move = settle_s, min_move
        self._last: Optional[Tuple[int, int]] = None
        self._since = 0.0
        self._reported: Optional[Tuple[int, int]] = None

    def update(self, x: int, y: int, now: float) -> Optional[Tuple[int, int]]:
        if self._last is None or abs(x - self._last[0]) + abs(y - self._last[1]) >= self.min_move:
            self._last, self._since = (x, y), now
            return None
        if now - self._since < self.settle_s:
            return None
        if self._reported is not None and abs(x - self._reported[0]) + abs(y - self._reported[1]) < self.min_move:
            return None
        self._reported = (x, y)
        return (x, y)
