"""Moving, selecting and copying in browse mode, as in NVDA and JAWS.

* Left and Right: by letter; Ctrl+Left and Ctrl+Right: by word; at the end of a line they go on to the next.
* Ctrl+Up and Ctrl+Down: by paragraph (one item of the page).
* Shift with any of these selects; Shift+Home and Shift+End select to the start or end of the line;
  Ctrl+Shift+Home and Ctrl+Shift+End to the top or bottom of the page.
* Ctrl+C copies what is selected, with a line break between lines.

Positions are (item index, character index) in the text Kasa reads for each item. Pure logic, unit tested.
"""
from __future__ import annotations

import re
from typing import Callable, List, Optional, Tuple

Pos = Tuple[int, int]
_WORD = re.compile(r"\S+")


class BrowseCaret:
    def __init__(self, texts: Callable[[], List[str]], line_bounds: Optional[Callable[[int], Pos]] = None) -> None:
        self.texts = texts  # the page's lines, read fresh each time (the page can grow while you read)
        self.line_bounds = line_bounds or (lambda i: (i, i))
        self.pos: Pos = (0, 0)
        self.anchor: Optional[Pos] = None
        self._fixed_selection: Optional[Tuple[Pos, Pos]] = None

    # ------------------------------------------------------------------ helpers
    def _text(self, i: int) -> str:
        t = self.texts()
        return t[i] if 0 <= i < len(t) else ""

    def _count(self) -> int:
        return len(self.texts())

    def place(self, item: int, char: int = 0) -> None:
        """Follow the browse cursor when it moves by other keys (arrows, quick keys)."""
        self.pos = (item, max(0, char))
        self.anchor = None
        self._fixed_selection = None

    @property
    def selecting(self) -> bool:
        return self._fixed_selection is not None or (self.anchor is not None and self.anchor != self.pos)

    def _begin(self, select: bool) -> None:
        if self._fixed_selection is not None:
            self._fixed_selection = None
            self.anchor = None
        if select and self.anchor is None:
            self.anchor = self.pos
        elif not select:
            self.anchor = None

    # ------------------------------------------------------------------ moves
    def char(self, step: int, select: bool = False) -> Tuple[str, bool]:
        """(what to say, moved). Crossing into the next or previous line says the new line's first letter."""
        self._begin(select)
        i, c = self.pos
        text = self._text(i)
        c += step
        if c < 0:
            if i == 0:
                return "Top", False
            i -= 1
            c = max(0, len(self._text(i)) - 1)
        elif c >= max(1, len(text)):
            if i + 1 >= self._count():
                if select and self.pos[1] < len(text):
                    self.pos = (i, len(text))
                    return "", True
                return "Bottom", False
            i, c = i + 1, 0
        self.pos = (i, c)
        t = self._text(i)
        return (t[c] if c < len(t) else ""), True

    def word(self, step: int, select: bool = False) -> Tuple[str, bool]:
        self._begin(select)
        i, c = self.pos
        while True:
            starts = [m.start() for m in _WORD.finditer(self._text(i))]
            found = [x for x in starts if x > c] if step > 0 else [x for x in starts if x < c]
            if found:
                c = found[0] if step > 0 else found[-1]
                break
            if step > 0:
                if i + 1 >= self._count():
                    return "Bottom", False
                i, c = i + 1, -1
            else:
                if i == 0:
                    return "Top", False
                i -= 1
                c = len(self._text(i)) + 1
        self.pos = (i, c)
        m = _WORD.match(self._text(i), c)
        return (m.group(0) if m else ""), True

    def line(self, step: int, select: bool = False) -> Tuple[str, bool]:
        self._begin(select)
        i, _ = self.pos
        start, end = self.line_bounds(i)
        j = end + 1 if step > 0 else start - 1
        if j < 0:
            return "Top", False
        if j >= self._count():
            if select:  # Shift+Down on the last line selects to its end
                self.pos = (end, len(self._text(end)))
                return self._text(end), True
            return "Bottom", False
        j = self.line_bounds(j)[0]
        self.pos = (j, 0)
        return self._text(j), True

    def edge(self, to_end: bool, whole_page: bool = False, select: bool = False) -> Tuple[str, bool]:
        self._begin(select)
        i, _ = self.pos
        if whole_page:
            i = self._count() - 1 if to_end else 0
        else:
            start, end = self.line_bounds(i)
            i = end if to_end else start
        self.pos = (i, len(self._text(i)) if to_end else 0)
        return self._text(i), True

    # ------------------------------------------------------------------ selection
    def _text_between(self, first: Pos, last: Pos) -> str:
        (i1, c1), (i2, c2) = sorted((first, last))
        lines = self.texts()
        if i1 == i2:
            return lines[i1][c1:c2] if 0 <= i1 < len(lines) else ""
        start = lines[i1][c1:] if 0 <= i1 < len(lines) else ""
        end = lines[i2][:c2] if 0 <= i2 < len(lines) else ""
        parts = [start, *lines[i1 + 1:i2], end]
        result = [parts[0]]
        for offset, part in enumerate(parts[1:], i1 + 1):
            # A line assembled from several accessibility elements is still one line.
            separator = " " if self.line_bounds(offset)[0] < offset else "\n"
            result.extend((separator, part))
        return "".join(result)

    def select_all(self) -> None:
        self._fixed_selection = None
        self.anchor = (0, 0)
        last = max(0, self._count() - 1)
        self.pos = (last, len(self._text(last)))

    def select_marked(self, first: Pos, last: Pos) -> None:
        """Select an inclusive review range without changing what was marked."""
        first, last = sorted((first, last))
        self._fixed_selection = None
        self.anchor = first
        self.pos = (last[0], min(len(self._text(last[0])), last[1] + 1))

    def selection_edge(self, end: bool) -> Optional[Pos]:
        if not self.selecting:
            return None
        first, last = sorted(self._fixed_selection or (self.anchor, self.pos))
        if not end:
            return first
        i, c = last
        if c == 0 and i > first[0]:
            i -= 1
            c = len(self._text(i))
        return i, max(0, c - 1)

    def move_to_selection_edge(self, end: bool) -> Optional[Pos]:
        edge = self.selection_edge(end)
        if edge is not None:
            self._fixed_selection = self._fixed_selection or (self.anchor, self.pos)
            self.pos = edge
        return edge

    def selected_text(self) -> str:
        if self._fixed_selection is not None:
            return self._text_between(*self._fixed_selection)
        if not self.selecting or self.anchor is None:
            return ""
        return self._text_between(self.anchor, self.pos)

    @staticmethod
    def _speak_selection(text: str, state: str) -> str:
        if not text:
            return ""
        words = text.strip()
        if not words:
            words = "blank line" if "\n" in text else "space"
        if len(words) > 1200:
            words = f"{words[:880].rstrip()} … {words[-280:].lstrip()}"
        return f"{words} {state}"

    def selection_words(self, previous: Optional[Pos] = None) -> str:
        """Read the part added to or removed from the selection by the latest Shift move."""
        if previous is None or self.anchor is None:
            return self._speak_selection(self.selected_text(), "selected") or "Nothing selected"
        anchor = self.anchor
        if previous == self.pos:
            return "Selection unchanged" if self.selecting else "Nothing selected"
        if min(previous, self.pos) < anchor < max(previous, self.pos):
            removed = self._speak_selection(self._text_between(previous, anchor), "unselected")
            added = self._speak_selection(self._text_between(anchor, self.pos), "selected")
            return ". ".join(part for part in (removed, added) if part) or "Nothing selected"
        shrinking = previous != anchor and min(previous, anchor) <= self.pos <= max(previous, anchor)
        return self._speak_selection(
            self._text_between(previous, self.pos), "unselected" if shrinking else "selected"
        ) or "Nothing selected"
