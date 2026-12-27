"""A logical reading buffer for one WhatsApp message (third senior review, work package 1).

Once a message's text is known (the full text after Read more, or what WhatsApp shows), Kasa reads inside it by
character, word, line and paragraph from this copy, without asking WhatsApp again for every step. Lines are the
message's own lines where it has line breaks; where it has none (WhatsApp often joins them in what it tells screen
readers), a line is a sentence, so a long message is never one enormous line. Wrapped screen lines are not known
and are not pretended.

Boundaries are said only when you try to go past them: "Top of message", and "End of message" only when the text
is complete. A message still behind Read more says so instead of claiming its end. Pure logic."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Tuple

TOP = "Top of message."
END = "End of message."
MORE = "More of this message is behind Read more."

_SENTENCE_END = re.compile(r"[.!?\u2026]+[\"')\]]*\s+|\n+")


def _spans(text: str, unit: str) -> List[Tuple[int, int]]:
    """Start and end of every unit in ``text`` (end exclusive, trailing space left out)."""
    if not text:
        return []
    if unit == "char":
        return [(i, i + 1) for i in range(len(text))]
    if unit == "word":
        return [(m.start(), m.end()) for m in re.finditer(r"\S+", text)]
    if unit == "paragraph":
        parts = re.split(r"\n\s*\n", text) if "\n" in text else [text]
    elif unit == "line":
        if "\n" in text:
            out, at = [], 0
            for line in text.split("\n"):
                if line.strip():
                    start = at + len(line) - len(line.lstrip())
                    out.append((start, at + len(line.rstrip())))
                at += len(line) + 1
            return out
        unit = "sentence"
        parts = None
    else:
        parts = None
    if unit == "sentence" or parts is None:
        out, start = [], 0
        for m in _SENTENCE_END.finditer(text):
            end = m.start() + len(m.group(0).rstrip())
            if text[start:end].strip():
                s = start + len(text[start:end]) - len(text[start:end].lstrip())
                out.append((s, end))
            start = m.end()
        if text[start:].strip():
            s = start + len(text[start:]) - len(text[start:].lstrip())
            out.append((s, len(text.rstrip())))
        return out
    out, at = [], 0
    for part in parts:
        i = text.find(part, at)
        if part.strip():
            s = i + len(part) - len(part.lstrip())
            out.append((s, i + len(part.rstrip())))
        at = i + len(part)
    return out


@dataclass
class MessageBuffer:
    text: str
    complete: bool = True   # False while part of the message is still behind Read more
    pos: int = 0            # character offset of the review position
    _cache: dict = field(default_factory=dict, repr=False)

    def spans(self, unit: str) -> List[Tuple[int, int]]:
        if unit not in self._cache:
            self._cache[unit] = _spans(self.text, unit)
        return self._cache[unit]

    def _index(self, unit: str) -> int:
        spans = self.spans(unit)
        for i, (s, e) in enumerate(spans):
            if self.pos < e or (i + 1 < len(spans) and self.pos < spans[i + 1][0]):
                return i
        return max(0, len(spans) - 1)

    def current(self, unit: str) -> str:
        spans = self.spans(unit)
        if not spans:
            return ""
        s, e = spans[self._index(unit)]
        return self.text[s:e]

    def move(self, unit: str, step: int) -> Tuple[str, bool]:
        """(what to say, moved). Past the first unit: "Top of message". Past the last: "End of message" if the
        message is complete, else that the rest is behind Read more. The position stays where it was."""
        spans = self.spans(unit)
        if not spans:
            return (TOP if step < 0 else (END if self.complete else MORE)), False
        i = self._index(unit) + (1 if step > 0 else -1)
        if i < 0:
            return TOP, False
        if i >= len(spans):
            return (END if self.complete else MORE), False
        self.pos = spans[i][0]
        s, e = spans[i]
        return self.text[s:e], True

    def edge(self, end: bool) -> str:
        spans = self.spans("char")
        if not spans:
            return ""
        self.pos = spans[-1][0] if end else 0
        return self.text[self.pos:self.pos + 1]

    def grown(self, text: str, complete: bool) -> "MessageBuffer":
        """The same message with more text (Read more opened): the position is kept when the old text still starts
        the new one, else it goes back to the start, never to a place in other words."""
        keep = self.pos if text.startswith(self.text[: max(0, min(len(self.text), self.pos + 1))]) else 0
        return MessageBuffer(text, complete, min(keep, max(0, len(text) - 1)))
