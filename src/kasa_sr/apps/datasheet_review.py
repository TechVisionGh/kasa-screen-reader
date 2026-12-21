"""Read-only review cursor over exposed, visible cells; no native navigation."""
from dataclasses import dataclass, field

from ..core.histories import PickList

MAX_CELLS = 160
MAX_GROUP_READ = 20


@dataclass(frozen=True)
class DatasheetCell:
    row: int
    column: int
    header: str = field(repr=False)
    display: str = field(repr=False)
    focused: bool = False

    def speech(self):
        return f"Row {self.row}, column {self.column}, {self.header}: {self.display}" + (
            ", focused" if self.focused else "")


class DatasheetPick(PickList):
    def __init__(self, entries, limited=False):
        entries = sorted(entries, key=lambda c: (c.row, c.column))
        hint = ("Partial visible grid snapshot. " if limited else "Visible grid snapshot. ") + (
            "Left and Right review columns, Up and Down review rows, Home and End "
            "review row edges, R reads the current visible row, C reads the current visible column, "
            "F returns to the captured focus, Escape closes. No edits or scrolling. Reopen to refresh.")
        super().__init__("Access datasheet review", entries, lambda item: item.speech(),
                         lambda item: "Read only.", help_text=hint)
        focused = [i for i, item in enumerate(entries) if item.focused]
        self.focus = focused[0] if len(focused) == 1 else None
        if self.focus is not None:
            self.pos = self.focus

    def key(self, key):
        if not self.entries or key == "escape":
            return super().key(key)
        active = self.entries[self.pos]
        if key == "f":
            if self.focus is None:
                return "No unique focused cell in the snapshot.", False
            self.pos = self.focus
            return self.current(), False
        if key in ("enter", "space"):
            return self.current(), False
        if key in ("r", "c"):
            cells = [c for c in self.entries if (c.row == active.row if key == "r" else c.column == active.column)]
            shown = cells[:MAX_GROUP_READ]
            words = ". ".join(c.speech() for c in shown)
            return ("Snapshot visible row. " if key == "r" else "Snapshot visible column. ") + words + (
                ". More exposed cells; use the arrows." if len(cells) > len(shown) else ""), False
        if key in ("left", "right", "up", "down", "home", "end"):
            # Never skip an unexposed adjacent record/cell and claim it was adjacent.
            direction = {"left": (0, -1), "right": (0, 1), "up": (-1, 0), "down": (1, 0)}
            if key in direction:
                dr, dc = direction[key]
                matches = [i for i, c in enumerate(self.entries)
                           if (c.row, c.column) == (active.row + dr, active.column + dc)]
            else:
                matches = [i for i, c in enumerate(self.entries) if c.row == active.row]
                matches = matches[:1] if key == "home" else matches[-1:]
            if not matches:
                return "Adjacent cell is not exposed in this snapshot. Escape, navigate in Access and reopen.", False
            self.pos = matches[0]
            return self.current(), False
        if key in ("top", "bottom", "pageup", "pagedown"):
            return super().key(key)
        return self.help_text, False
