"""What the braille display shows: one line of text, a window of it as wide as the display, panned with the
display's thumb keys, and routing keys that point at a character."""
from __future__ import annotations

from typing import List, Optional

from .braille_table import translate


class BrailleView:
    def __init__(self, width: int = 40) -> None:
        self.width = max(1, int(width))
        self.text = ""
        self.cursor: Optional[int] = None
        self.offset = 0

    def show(self, text: str, cursor: Optional[int] = None) -> List[int]:
        self.text = " ".join((text or "").split())
        self.cursor = cursor
        # Keep the cursor in view; otherwise start at the beginning.
        self.offset = (cursor // self.width) * self.width if cursor is not None else 0
        return self.cells()

    def cells(self) -> List[int]:
        cells = translate(self.text, self.cursor)
        window = cells[self.offset:self.offset + self.width]
        return window + [0] * (self.width - len(window))

    def pan(self, step: int) -> Optional[List[int]]:
        """Move a whole display width back or forward. None at either end (the caller may say so)."""
        new = self.offset + step * self.width
        if new < 0 or new >= max(len(self.text), 1):
            return None
        self.offset = new
        return self.cells()

    def route(self, key: int) -> Optional[int]:
        """The text position under routing key ``key`` (0 is the leftmost cell), or None past the end."""
        pos = self.offset + key
        return pos if 0 <= pos <= len(self.text) else None
