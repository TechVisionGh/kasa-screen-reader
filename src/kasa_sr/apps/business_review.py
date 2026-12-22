"""Read-only review over a finite foreground banking or telecom snapshot."""
from collections import Counter

from ..core.histories import PickList

MAX_GROUP_READ = 20
BUSINESS_HINT = ("F returns to the captured focus, M cycles marked required fields, "
                 "V cycles fields reported invalid. J cycles explicitly blank required fields. "
                 "U summarizes exposed required and invalid fields. G cycles verified grids, then leaves grid mode. "
                 "In grid mode arrows review adjacent exposed cells, H reads the visible row, "
                 "K reads the visible column. Reopen for fresh data. No changes are sent.")


class BusinessReviewPick(PickList):
    def __init__(self, title, entries, speak_entry, on_enter, on_letter=None, help_text=""):
        super().__init__(title, entries, speak_entry, on_enter, on_letter,
                         help_text + " " + BUSINESS_HINT)
        self.grids = {}
        identities = Counter(i.key for i in self.entries if i.key)
        positions = Counter((i.grid_key, i.grid_position) for i in self.entries
                            if i.grid_key and i.grid_position)
        for index, item in enumerate(self.entries):
            key, coord = item.grid_key, item.grid_position
            if (key and coord and item.key and identities[item.key] == 1
                    and positions[key, coord] == 1):
                self.grids.setdefault(key, {})[coord] = index
        self.grid = None
        self.grid_order = list(self.grids)
        focused = [i for i, item in enumerate(self.entries) if item.focused]
        self.focus = focused[0] if len(focused) == 1 else None
        if self.focus is not None:
            self.pos = self.focus

    def key(self, key):
        if not self.entries or key in ("escape", "enter", "space"):
            return super().key(key)
        if key == "f":
            self.grid = None
            if self.focus is None:
                return "No unique focused control in the snapshot.", False
            self.pos = self.focus
            return self.current(), False
        if key == "u":
            self.grid = None
            required = [item for item in self.entries if item.required is True]
            blank = sum(item.explicit_blank for item in required)
            invalid = sum(item.data_valid is False for item in self.entries)
            unknown = sum(item.data_valid is None for item in required)
            return (f"Snapshot only. {len(required)} marked required fields; "
                    f"{blank} explicitly blank required; {invalid} reported invalid; "
                    f"{unknown} required with unknown validity. "
                    "This does not establish form completeness or validity. No changes sent."), False
        if key in ("m", "v", "j"):
            self.grid = None
            matches = [i for i, item in enumerate(self.entries)
                       if (item.required is True if key == "m" else
                           item.data_valid is False if key == "v" else
                           item.required is True and item.explicit_blank)]
            description = {"m": "marked required field", "v": "field reported invalid",
                           "j": "explicitly blank required field"}[key]
            if not matches:
                return f"No {description} exposed. This does not establish form completeness or validity.", False
            self.pos = next((i for i in matches if i > self.pos), matches[0])
            return f"{description.capitalize()} {matches.index(self.pos) + 1} of {len(matches)}. " + self.current(), False
        if key == "g":
            if not self.grid_order:
                return "No grid with verified cell identity exposed.", False
            index = self.grid_order.index(self.grid) + 1 if self.grid is not None else 0
            if index == len(self.grid_order):
                self.grid = None
                return "Grid mode closed. " + self.current(), False
            self.grid = self.grid_order[index]
            cells = self.grids[self.grid]
            if self.pos not in cells.values():
                self.pos = cells[min(cells)]
            name = self.entries[self.pos].grid_name or "Unnamed grid"
            return f"Grid {index + 1} of {len(self.grid_order)}, {name}. " + self.current(), False
        if self.grid is not None:
            cells = self.grids[self.grid]
            row, col = self.entries[self.pos].grid_position
            directions = {"left": (0, -1), "right": (0, 1), "up": (-1, 0), "down": (1, 0)}
            if key in directions:
                dr, dc = directions[key]
                target = cells.get((row + dr, col + dc))
                if target is None:
                    return "Adjacent cell is not exposed unambiguously. No scrolling or change sent.", False
                self.pos = target
                return self.current(), False
            if key in ("h", "k"):
                group = [cells[c] for c in sorted(cells) if (c[0] == row if key == "h" else c[1] == col)]
                spoken = ". ".join(self.entries[i].speech() for i in group[:MAX_GROUP_READ])
                return ("Exposed row. " if key == "h" else "Exposed column. ") + spoken + (
                    ". More exposed cells; use arrows." if len(group) > MAX_GROUP_READ else ""), False
            self.grid = None
        return super().key(key)
