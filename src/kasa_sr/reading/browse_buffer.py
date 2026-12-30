"""Browse mode: a linear, arrow-key-navigable copy of a web document (platform independent).

The Windows runtime fills a ``BrowseBuffer`` from UI Automation; everything here is pure logic
so it is unit-tested on any platform.

Keys in browse mode (the keyboard hook swallows them so the page never sees them):
  Up/Down              previous/next item          Ctrl+Home/End   top/bottom
  H 1-6 K B E F C X L I G T D   next heading, heading level, link, button, edit, form field,
                       combo box, checkbox, list, list item, graphic, table, landmark (Shift = previous)
  Enter / Space        activate: links and buttons are pressed; edit fields and combo boxes enter
                       focus mode (keys then go to the page) — nothing opens or grabs keys until then.
  Kasa+Space           switch browse/focus mode;   Escape (in focus mode) back to browse mode.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

# Item kinds
TEXT, HEADING, LINK, BUTTON, EDIT, COMBO, CHECKBOX, RADIO, LIST, LIST_ITEM, GRAPHIC, TABLE, LANDMARK, \
    SEPARATOR, OTHER = ("text", "heading", "link", "button", "edit", "combo box", "checkbox", "radio button",
                        "list", "list item", "graphic", "table", "landmark", "separator", "other")

# Number boxes (<input type="number">) and sliders (<input type="range">): typed into or moved with arrows.
SPIN, SLIDER = "spin button", "slider"

FORM_FIELD_KINDS = {EDIT, COMBO, CHECKBOX, RADIO, BUTTON, SPIN, SLIDER}
# Kinds that need focus mode to be used (typing or opening). Enter switches; arrows never do.
FOCUS_MODE_KINDS = {EDIT, COMBO, SPIN, SLIDER}

QUICK_NAV: Dict[str, Tuple[str, Optional[int]]] = {
    "h": (HEADING, None), "k": (LINK, None), "b": (BUTTON, None), "e": (EDIT, None), "f": ("form field", None),
    "c": (COMBO, None), "x": (CHECKBOX, None), "r": (RADIO, None), "l": (LIST, None), "i": (LIST_ITEM, None),
    "g": (GRAPHIC, None), "t": (TABLE, None), "d": (LANDMARK, None),
    "n": ("text after links", None), "u": ("unvisited link", None), "v": ("visited link", None),
    "q": ("block quote", None), "s": (SEPARATOR, None), "m": ("frame", None), "o": ("embedded object", None),
    "p": ("paragraph", None), ",": ("container", None), "w": ("spelling error", None),
    "z": ("division", None), ";": ("mouse over", None),
    **{str(n): (HEADING, n) for n in range(1, 10)},
}

# Kinds found by what an item starts (a container that begins at it), not by the item's own role.
CONTAINER_KINDS = {"article", "block quote", "frame", "embedded object", "tab control", "main", "paragraph",
                   "division", "mouse over"}

#: Letters the keyboard profile changes (Kasa Classic: A radio buttons, R regions), set when the profile changes.
PROFILE_QUICK_NAV: Dict[str, Tuple[str, Optional[int]]] = {}

KIND_WORDS = {HEADING: "heading", LINK: "link", BUTTON: "button", EDIT: "edit", COMBO: "combo box",
              SPIN: "spin button", SLIDER: "slider",
              CHECKBOX: "checkbox", RADIO: "radio button", LIST: "list", LIST_ITEM: "list item",
              GRAPHIC: "graphic", TABLE: "table", LANDMARK: "landmark", SEPARATOR: "separator", "form field": "form field",
              "text after links": "text after links", "unvisited link": "unvisited link", "visited link": "visited link",
              "block quote": "block quote", "frame": "frame", "embedded object": "embedded object",
              "paragraph": "paragraph", "article": "article", "main": "main region", "tab control": "tab control",
              "same": "element of the same kind", "different": "different element",
              "spelling error": "spelling error", "division": "division", "mouse over": "mouse over element"}


@dataclass
class BrowseItem:
    kind: str
    name: str = ""
    value: Optional[str] = None
    level: Optional[int] = None
    key: str = ""                 # stable id (UIA runtime id) used to sync with real focus
    states: List[str] = field(default_factory=list)  # "checked", "expanded", "required", "visited", ...
    protected: bool = False
    depth: int = 0
    handle: Any = None            # platform element (not used by the logic here)
    cell: Optional[Tuple[int, int, int]] = None  # (table number, row, column) for text inside a table cell
    line: int = -1                # items with the same number form one line, as in NVDA ("text, link, text")
    rect: Optional[Tuple[float, float, float, float]] = None  # left, top, width, height on screen (to form lines)
    starts: List[str] = field(default_factory=list)  # containers that begin here: "article", "block quote"...
    math_tree: Any = None          # local MathML tree, when exposed by the accessibility provider

    def is_kind(self, kind: str, level: Optional[int] = None) -> bool:
        if kind == "form field":
            return self.kind in FORM_FIELD_KINDS
        if self.kind != kind:
            return False
        return level is None or self.level == level

    def speech(self) -> str:
        """What is spoken for this item: text alone, other items with their role. No comma pauses."""
        name = "Protected" if self.protected else (self.name or "").strip()
        if self.kind == TEXT:
            return name or "blank"
        if self.kind == HEADING:
            parts = [name, f"heading level {self.level}" if self.level else "heading"]
        elif self.kind == GRAPHIC:
            parts = ["graphic", name or "unlabelled"]
        elif self.kind == SEPARATOR:
            return "separator"
        elif self.kind == LIST_ITEM:
            # A list item is read as its text, as NVDA and JAWS do in a web page; the list itself is announced
            # once, on entering it ("list with 3 items"). Before, every line said "list item".
            parts = [name]
        elif self.kind == LIST and self.level:
            parts = [name, f"list with {self.level} item{'s' if self.level != 1 else ''}"]
        else:
            parts = [name, KIND_WORDS.get(self.kind, "")]
        if self.value and not self.protected and self.value != name:
            parts.append(self.value)
        from ..core.models import STATE_WORDS
        parts.extend(STATE_WORDS.get(state, state) for state in self.states)  # the profile's words when spoken
        spoken = " ".join(p for p in parts if p)
        if not spoken and self.kind == LIST_ITEM:
            return ""  # the start of a long list item: its own lines follow and are read one by one
        return spoken or KIND_WORDS.get(self.kind, "blank")


class BrowseBuffer:
    def __init__(self, items: Optional[List[BrowseItem]] = None, title: str = "", doc_key: str = "") -> None:
        self.items: List[BrowseItem] = items or []
        self.title = title
        self.doc_key = doc_key
        self.index = 0
        self.built_at = time.monotonic()
        self.single_letter_navigation = True
        self.manual_focus_profile: Optional[str] = None

    # ------------------------------------------------------------- position
    @property
    def current(self) -> Optional[BrowseItem]:
        return self.items[self.index] if self.items else None

    def index_of_key(self, key: str) -> Optional[int]:
        for i, item in enumerate(self.items):
            if item.key == key:
                return i
        return None

    def sync_to_key(self, key: str) -> bool:
        i = self.index_of_key(key)
        if i is None:
            return False
        self.index = i
        return True

    # ----------------------------------------------------------- lines
    def line_bounds(self, i: int) -> Tuple[int, int]:
        """First and last item of the line holding item ``i`` (an item without a line number is a line alone)."""
        line = self.items[i].line
        if line < 0:
            return i, i
        start, end = i, i
        while start > 0 and self.items[start - 1].line == line:
            start -= 1
        while end + 1 < len(self.items) and self.items[end + 1].line == line:
            end += 1
        return start, end

    def line_speech(self, i: Optional[int] = None) -> str:
        """The whole line, as NVDA reads it: "Read the docs at example.com link for more"."""
        start, end = self.line_bounds(self.index if i is None else i)
        return " ".join(it.speech() for it in self.items[start:end + 1])

    def line_starts(self) -> List[int]:
        return [i for i, item in enumerate(self.items)
                if i == 0 or item.line < 0 or item.line != self.items[i-1].line]

    def paragraph_bounds(self, i: int) -> Tuple[int, int]:
        """Wrapped text from one provider element, stopping at explicit paragraph boundaries."""
        start, end = self.line_bounds(i)
        item = self.items[i]
        key = item.key.split("#", 1)[0]
        if item.kind != TEXT or not key:
            return start, end
        while start > 0 and "paragraph" not in self.items[start].starts:
            prev = self.items[start - 1]
            if prev.kind != TEXT or prev.key.split("#", 1)[0] != key:
                break
            start -= 1
        while end + 1 < len(self.items):
            nxt = self.items[end + 1]
            if nxt.kind != TEXT or nxt.key.split("#", 1)[0] != key or "paragraph" in nxt.starts:
                break
            end += 1
        return start, end

    def line_action_item(self) -> Optional[BrowseItem]:
        """Enter targets the current control or the single action on an inline text/label line."""
        item = self.current
        if item is None or item.kind != TEXT or _line_action(item):
            return item
        start, end = self.line_bounds(self.index)
        actions = [it for it in self.items[start:end + 1] if _line_action(it)]
        return actions[0] if len(actions) == 1 else item

    # ----------------------------------------------------------- movement
    def move(self, step: int) -> Tuple[Optional[BrowseItem], str]:
        """Up and Down: a line at a time (Page Up and Page Down ten lines)."""
        if not self.items:
            return None, "Page is empty."
        pos = self.index
        for _ in range(abs(step)):
            start, end = self.line_bounds(pos)
            if step > 0:
                if end + 1 >= len(self.items):
                    self.index = self.line_bounds(pos)[0]
                    return None, "Bottom."
                pos = end + 1
            else:
                if start == 0:
                    self.index = 0
                    return self.current, "Top. " + self.line_speech(0)
                pos = self.line_bounds(start - 1)[0]
        self.index = self.line_bounds(pos)[0]
        speech = self.line_speech()
        if not speech.strip() and step:
            # A line with nothing to say (the start of a long list item): go on to the next one, as the
            # item's own lines follow. Stop at the edges so the end of the page is still found.
            nxt = self.index + (1 if step > 0 else -1)
            if 0 <= nxt < len(self.items):
                saved = self.index
                item, words = self.move(1 if step > 0 else -1)
                if words.strip() and words not in ("Bottom.",):
                    return item, words
                self.index = saved
        return self.current, self.line_speech()

    def top(self) -> Tuple[Optional[BrowseItem], str]:
        if not self.items:
            return None, "Page is empty."
        self.index = 0
        return self.current, self.line_speech()

    def bottom(self) -> Tuple[Optional[BrowseItem], str]:
        if not self.items:
            return None, "Page is empty."
        self.index = self.line_bounds(len(self.items) - 1)[0]
        return self.current, self.line_speech()

    def matches(self, i: int, kind: str, level: Optional[int] = None, here: Optional[BrowseItem] = None) -> bool:
        """Is item ``i`` the kind a quick navigation key looks for?"""
        it = self.items[i]
        if kind == "unvisited link":
            return it.kind == LINK and "visited" not in it.states
        if kind == "visited link":
            return it.kind == LINK and "visited" in it.states
        if kind == "clickable":
            return ("disabled" not in it.states and not it.protected and
                    ("clickable" in it.starts or it.kind in (LINK, BUTTON, CHECKBOX, RADIO)))
        if kind == "spelling error":
            return "spelling error" in it.starts or "grammar error" in it.starts
        if kind == "annotation":
            return "annotation" in it.starts and not it.protected
        if kind == "main":
            return (it.kind == LANDMARK and it.level == 80002) or "main" in it.starts
        if kind == "paragraph":
            # A paragraph: marked by the page, or text that begins a new block (not the rest of a line or element).
            if "paragraph" in it.starts:
                return True
            if it.kind != TEXT or "#" in it.key or len(it.name) < 30:
                return False
            return i == 0 or self.items[i - 1].line != it.line or it.line < 0
        if kind == "text after links":
            # Text that is not a link and not on a line with a link: skips past blocks of links (menus).
            if it.kind != TEXT:
                return False
            start, end = self.line_bounds(i)
            return not any(x.kind == LINK for x in self.items[start:end + 1])
        if kind == "same":
            return here is not None and it.kind == here.kind and (here.kind != TEXT or i == 0 or self.items[i - 1].kind != TEXT)
        if kind == "different":
            return here is not None and it.kind != here.kind
        if kind in CONTAINER_KINDS:
            return kind in it.starts
        return it.is_kind(kind, level)

    def quick_nav(self, letter: str, backwards: bool = False) -> Tuple[Optional[BrowseItem], str]:
        target = (PROFILE_QUICK_NAV.get("shift+" + letter.lower()) if backwards else None)
        target = target or PROFILE_QUICK_NAV.get(letter.lower()) or QUICK_NAV.get(letter.lower())
        if target is None:
            return None, ""
        kind, level = target
        if kind == "session PlaceMarker":
            return None, "Use Classic PlaceMarker commands in a web document."
        if kind.startswith("unsupported "):
            return None, kind.removeprefix("unsupported ") + " is not available yet."
        if kind == "element":
            backwards = letter == ","  # Classic Shift+period is forward.
            # Wrapped fragments of one UIA element are not separate elements.
            here = self.current.key.split("#", 1)[0] if self.current else ""
            rng = range(self.index - 1, -1, -1) if backwards else range(self.index + 1, len(self.items))
            for i in rng:
                key = self.items[i].key.split("#", 1)[0]
                if not here or key != here:
                    while backwards and key and i > 0 and self.items[i - 1].key.split("#", 1)[0] == key:
                        i -= 1  # start of the previous element, not its last wrapped fragment
                    self.index = i
                    return self.current, self.current.speech()
            return None, "No previous element." if backwards else "No next element."
        if kind == "container":
            return self.container_edge(start=backwards)
        here = self.current
        rng = range(self.index - 1, -1, -1) if backwards else range(self.index + 1, len(self.items))
        for i in rng:
            if self.matches(i, kind, level, here):
                self.index = i
                if kind in ("paragraph", "text after links", "block quote", "article", "frame", "main",
                            "embedded object", "tab control"):
                    return self.current, self.line_speech()
                if kind == LIST_ITEM and not self.current.speech() and i + 1 < len(self.items):
                    return self.current, self.line_speech(i + 1)  # a long item: read its first line
                if kind in ("clickable", "annotation"):
                    return self.current, f"{kind.capitalize()}. {self.current.speech()}"
                if kind == "spelling error":
                    word = "Grammar error" if "grammar error" in self.current.starts else "Spelling error"
                    return self.current, f"{word}. {self.current.speech()}"
                if kind == "mouse over":
                    return self.current, f"Mouse over element. {self.current.speech()}. Press Kasa plus Control plus Enter to move the mouse over it."
                if kind == "division":
                    return self.current, self.line_speech()
                return self.current, self.current.speech()
        word = f"heading level {level}" if level else KIND_WORDS.get(kind, kind)
        return None, f"No {'previous' if backwards else 'next'} {word}."

    def activation_kind(self) -> str:
        """'focus' -> enter focus mode on this item; 'invoke' -> press it; 'none'."""
        item = self.current
        if item is None:
            return "none"
        if item.kind in FOCUS_MODE_KINDS:
            return "focus"
        if item.kind in (LINK, BUTTON, CHECKBOX, RADIO, LIST_ITEM, GRAPHIC, TEXT, HEADING):
            return "invoke"
        return "none"

    def move_cell(self, d_row: int, d_col: int) -> Tuple[Optional["BrowseItem"], str]:
        """Ctrl+Alt+arrows, like NVDA: the same column in the next row, or the next column in the same row."""
        here = self.current.cell if self.current else None
        if here is None:
            return None, "Not in a table."
        table, row, col = here
        want = (table, row + d_row, col + d_col)
        for i, it in enumerate(self.items):
            if it.cell == want:
                self.index = i
                return it, f"row {want[1] + 1}, column {want[2] + 1}. {it.speech()}"
        return None, "Edge of table."

    def container_edge(self, start: bool) -> Tuple[Optional[BrowseItem], str]:
        """NVDA's Comma: past the end of the list or table you are in; Shift+Comma: to its start."""
        it = self.current
        if it is None:
            return None, ""
        if it.cell is not None or it.kind == TABLE or self._cell_before(self.index) is not None:
            table = it.cell[0] if it.cell is not None else self._cell_before(self.index)
            if table is None:  # on the table itself: its cells follow
                nxt = next((x.cell[0] for x in self.items[self.index + 1:] if x.cell is not None), None)
                table = nxt
            cells = [i for i, x in enumerate(self.items) if x.cell is not None and x.cell[0] == table]
            if not cells:
                return None, "Not in a list or table."
            first = cells[0] - 1 if cells[0] > 0 and self.items[cells[0] - 1].kind == TABLE else cells[0]
            last = cells[-1]
            line = self.items[last].line
            while last + 1 < len(self.items) and self.items[last + 1].cell is None and line >= 0 \
                    and self.items[last + 1].line == line:
                last += 1  # the rest of the last cell, on its line
            word = "table"
        elif it.kind in (LIST_ITEM, LIST):
            i = self.index
            while i > 0 and self.items[i].kind == LIST_ITEM:
                i -= 1
            first = i if self.items[i].kind in (LIST, LIST_ITEM) else i + 1
            j = self.index
            while j + 1 < len(self.items) and self.items[j + 1].kind in (LIST_ITEM,):
                j += 1
            last = j
            word = "list"
        else:
            return None, "Not in a list or table."
        if start:
            self.index = first
            return self.current, self.current.speech()
        if last + 1 >= len(self.items):
            return None, f"End of {word}, nothing after it."
        self.index = last + 1
        return self.current, f"After the {word}. " + self.current.speech()

    def _cell_before(self, i: int) -> Optional[int]:
        """The table of the cell an item belongs to, when it is the rest of that cell's text."""
        for k in range(i - 1, max(-1, i - 30), -1):
            c = self.items[k].cell
            if c is not None:
                return c[0] if self.items[k].line == self.items[i].line and self.items[i].line >= 0 else None
            if self.items[k].kind == TABLE:
                return None
        return None

    def jump_to(self, kind: str, last: bool = False) -> Tuple[Optional[BrowseItem], str]:
        """The first (or last) item of a kind on the page: first and last form field."""
        rng = range(len(self.items) - 1, -1, -1) if last else range(len(self.items))
        for i in rng:
            if self.matches(i, kind):
                self.index = i
                return self.current, self.current.speech()
        return None, f"No {KIND_WORDS.get(kind, kind)} on this page."

    # ----------------------------------------------------------- tables
    def table_context(self, header: bool = False):
        """Return the current cell or the first cell of this table's heading, never the next table."""
        it = self.current
        if it is None:
            return None
        if it.cell is not None:
            return it.cell
        if it.kind == TABLE and header:
            for index in range(self.index + 1, min(len(self.items), self.index + 40)):
                item = self.items[index]
                if item.kind == TABLE:
                    break
                if item.cell is not None:
                    return item.cell
        if it.line >= 0:
            for index in range(self.index - 1, max(-1, self.index - 40), -1):
                item = self.items[index]
                if item.kind == TABLE or (item.line != it.line and not (
                        item.key and it.key and it.key.startswith(item.key + "#"))):
                    break
                if item.cell is not None:
                    return item.cell
        return None

    def table_span(self):
        """Conservative bounds for a table selection, excluding unrelated content after its last cell."""
        here = self.table_context(header=True)
        if here is None:
            return None
        cells = self._cells(here[0])
        first, last = min(cells.values()), max(cells.values())
        if first and self.items[first - 1].kind == TABLE:
            first -= 1
        line = self.items[last].line
        cell_key = self.items[last].key
        while last + 1 < len(self.items):
            item = self.items[last + 1]
            if (item.cell is not None or item.kind == TABLE or
                    not ((line >= 0 and item.line == line) or
                         (cell_key and item.key.startswith(cell_key + "#")))):
                break
            last += 1
        return first, last

    def table_axis(self, column: bool, step: int):
        """Move to the nearest populated row or column, using its first cell if the old axis is missing."""
        here = self.table_context(header=True)
        if here is None:
            return None, "Not in a table."
        table, row, col = here
        cells = self._cells(table)
        axis = 1 if column else 0
        coordinate = (row, col)[axis]
        options = [k for k in cells if (k[axis] - coordinate) * step > 0]
        if not options:
            return None, "Edge of table."
        target = min(options, key=lambda k: (abs(k[axis] - coordinate), abs(k[1-axis] - (row,col)[1-axis]), k))
        self.index = cells[target]
        words = self.row_or_column(column)
        return self.current, f"{'Column' if column else 'Row'} {target[axis] + 1}. " + ". ".join(words)

    def _cells(self, table: int) -> Dict[Tuple[int, int], int]:
        return {(it.cell[1], it.cell[2]): i for i, it in enumerate(self.items) if it.cell and it.cell[0] == table}

    def _cell_text(self, i: int) -> str:
        """All the items of the cell that starts at ``i`` (up to the next cell or the end of the table)."""
        parts = [self.items[i].speech()]
        line, key = self.items[i].line, self.items[i].key
        for it in self.items[i + 1:i + 30]:
            if (it.cell is not None or it.kind == TABLE or
                    not ((line >= 0 and it.line == line) or (key and it.key.startswith(key + "#")))):
                break
            parts.append(it.speech())
        return " ".join(p for p in parts if p)

    def cell_edge(self, which: str) -> Tuple[Optional[BrowseItem], str]:
        """First or last column of this row, first or last row of this column (Ctrl+Alt+Home, End, Page Up, Down)."""
        here = self.current.cell if self.current else None
        if here is None:
            return None, "Not in a table."
        table, row, col = here
        cells = self._cells(table)
        if which in ("first column", "last column"):
            options = sorted(c for (r, c) in cells if r == row)
            want = (row, options[0] if which == "first column" else options[-1])
        else:
            options = sorted(r for (r, c) in cells if c == col)
            want = (options[0] if which == "first row" else options[-1], col)
        self.index = cells[want]
        return self.current, f"row {want[0] + 1}, column {want[1] + 1}. {self._cell_text(self.index)}"

    def row_or_column(self, column: bool, from_here: bool = False) -> List[str]:
        """Every cell of this row (or column), in order: read entire row or column, say all in row or column."""
        here = self.table_context(header=True)
        if here is None:
            return []
        table, row, col = here
        cells = self._cells(table)
        keys = sorted(k for k in cells if (k[1] == col if column else k[0] == row))
        if from_here:
            keys = [k for k in keys if (k[0] >= row if column else k[1] >= col)]
        return [self._cell_text(cells[k]) for k in keys]

    def say_all_from_here(self, limit: int = 40) -> List[str]:
        out, pos = [], self.line_bounds(self.index)[0] if self.items else 0
        while pos < len(self.items) and len(out) < limit:
            out.append(self.line_speech(pos))
            pos = self.line_bounds(pos)[1] + 1
        return out


INLINE_KINDS = (TEXT, LINK)


#: What social sites write on an advert post: Facebook and Instagram "Sponsored", X "Ad" or "Promoted", TikTok
#: "Sponsored" or "Ad", LinkedIn "Promoted", YouTube "Sponsored".
AD_LABELS = frozenset({"sponsored", "promoted", "ad", "ads", "paid partnership", "promoted by", "sponsored post"})


def is_ad_label(text: str) -> bool:
    words = " ".join((text or "").replace("·", " ").split()).strip(" .:").lower()
    return words in AD_LABELS


def drop_sponsored(items: List[BrowseItem], posts) -> int:
    """Remove the posts that say they are adverts. ``posts`` are the screen boxes (left, top, width, height) of
    the page's posts (ARIA articles); an item belongs to a post when its box lies inside. Returns how many posts
    were removed. Items without a box are kept."""
    def inside(rect, box):
        x, y, w, h = rect
        bx, by, bw, bh = box
        return w > 0 and h > 0 and x >= bx - 1 and y >= by - 1 and x + w <= bx + bw + 1 and y + h <= by + bh + 1

    ads = []
    for box in posts:
        if not box or box[2] <= 0 or box[3] <= 0:
            continue
        if any(item.rect and inside(item.rect, box) and item.kind in (TEXT, LINK) and is_ad_label(item.name)
               for item in items):
            ads.append(box)
    if not ads:
        return 0
    items[:] = [item for item in items if not (item.rect and any(inside(item.rect, box) for box in ads))]
    return len(ads)


#: Smart navigation keeps a single inline action with genuinely adjacent prose or a label.
#: Even the optional controls mode never combines two independent actions into one arrow-key stop.
SMART_NAV_MODES = ("text", "controls", "off")
SMART_NAV_WORDS = {"off": "Smart navigation off: one element per line.",
                   "text": "Smart navigation: inline text and its link together, separate links on their own lines.",
                   "controls": "Smart navigation with controls: nearby labels and their control together, one control per line."}
SMART_NAV = {"mode": "text"}

_LINE_ACTION_KINDS = FORM_FIELD_KINDS | {LINK}
_LINE_STARTS = CONTAINER_KINDS - {"mouse over"}


def _line_action(item: BrowseItem) -> bool:
    # Some providers expose clickable custom elements as text instead of a link/button.
    return item.kind in _LINE_ACTION_KINDS or "clickable" in item.starts


def _standalone(item: BrowseItem) -> bool:
    # Never group protected fields, cells, math or text which is itself a custom action.
    return (item.protected or item.cell is not None or "math" in item.starts
            or (item.kind == TEXT and _line_action(item)))


def group_lines(items: List[BrowseItem], line_length: int = 100, mode: Optional[str] = None) -> None:
    """Build reading lines without using visual row alignment as proof of one semantic line.

    Allow adjacent text and a single inline link (or one labelled control in explicit controls mode).
    Never skip separate controls just because CSS places them on the same row. Honour new blocks,
    table cells, protected fields, horizontal whitespace and the requested length. No tree calls.
    """
    mode = mode or SMART_NAV.get("mode", "text")
    inline = INLINE_KINDS + tuple(FORM_FIELD_KINDS) if mode == "controls" else INLINE_KINDS
    line, length, prev, has_action = 0, 0, None, False
    for item in items:
        action = _line_action(item)
        spoken_length = len(item.speech())
        joins = (mode != "off" and prev is not None and item.kind in inline and prev.kind in inline
                 and not _standalone(prev) and not _standalone(item)
                 and not _LINE_STARTS.intersection(item.starts)
                 and not (has_action and action)
                 and _adjacent_on_row(prev.rect, item.rect)
                 and (line_length <= 0 or length + 1 + spoken_length <= line_length))
        if joins:
            length += 1 + spoken_length
            has_action = has_action or action
        else:
            line += 1
            length = spoken_length
            has_action = action
        item.line = line
        prev = item


def _same_row(a, b) -> bool:
    if not a or not b or a[3] <= 0 or b[3] <= 0:
        return False
    overlap = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return overlap >= 0.5 * min(a[3], b[3])


def _adjacent_on_row(a, b) -> bool:
    if not _same_row(a, b) or a[2] <= 0 or b[2] <= 0:
        return False
    # Measure the horizontal gap in either reading direction. A small overlap from
    # font metrics is fine; coincident/contained boxes and widely spaced columns are not.
    gap = max(a[0], b[0]) - min(a[0] + a[2], b[0] + b[2])
    limit = max(6.0, min(32.0, 1.5 * min(a[3], b[3])))
    return -2.0 <= gap <= limit


def hint_for(item: BrowseItem) -> str:
    """Tell the user how to use a field without entering it automatically."""
    if item.kind in (EDIT, SPIN):
        return "Press Enter to type."
    if item.kind == SLIDER:
        return "Press Enter, then use the arrow keys."
    if item.kind == COMBO:
        return "Press Enter to choose."
    return ""


def wrap_line(text: str, width: int = 100) -> list:
    """Split a long paragraph into lines of at most ``width`` characters, between words, as NVDA's browse
    mode does ("Maximum number of characters on one line", 100 by default). A single word longer than the
    line (a long link address) stays whole. ``width`` 0 keeps the paragraph on one line."""
    text = " ".join(text.split())
    if width <= 0 or len(text) <= width:
        return [text]
    lines, line = [], ""
    for word in text.split(" "):
        if line and len(line) + 1 + len(word) > width:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}" if line else word
    if line:
        lines.append(line)
    return lines
