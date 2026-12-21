"""A snapshot of visible CapCut text, not a guessed control tree.

OCR coordinates are screen coordinates. Keep distinct occurrences, including repeated
labels in different areas. No guessed control type, selection, or editable state.
"""
from dataclasses import dataclass

from .studio_review import MAX_ITEMS, section_for


@dataclass(frozen=True)
class VisualText:
    name: str
    row: int
    column: int
    program: str = "capcut_visual"

    @property
    def section(self):
        return section_for(self.name, (), self.program)

    @property
    def can_focus(self):
        return False

    def speech(self):
        vertical = ("top", "middle", "bottom")[self.row]
        horizontal = ("left", "centre", "right")[self.column]
        return f"{self.name}, visible text, {vertical} {horizontal}"


def visible_area(target, screen):
    """Intersect the window and virtual desktop. Do not scan beyond the window."""
    _, x, y, w, h = target
    sx, sy, sw, sh = screen
    left, top = max(x, sx), max(y, sy)
    right, bottom = min(x + w, sx + sw), min(y + h, sy + sh)
    if right - left < 4 or bottom - top < 4:
        return None
    return left, top, right - left, bottom - top


def visual_entries(lines, area, limit=MAX_ITEMS):
    x, y, width, height = area
    if width <= 0 or height <= 0:
        return [], False
    entries = []
    limited = False
    # Preserve reading order by position rather than assuming which panel is in each region.
    for line in sorted(lines, key=lambda ln: (ln.y, ln.x)):
        text = " ".join(line.text.split())
        cx, cy = line.center
        if not text or not (x <= cx < x + width and y <= cy < y + height):
            continue
        if len(entries) >= limit:
            limited = True
            break
        entries.append(VisualText(text, min(2, (cy - y) * 3 // height),
                                  min(2, (cx - x) * 3 // width)))
    return entries, limited
