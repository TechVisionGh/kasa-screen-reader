"""A snapshot of visible studio and video text, not a guessed control tree.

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
    bounds: tuple[int, int, int, int] | None = None
    area: tuple[int, int, int, int] | None = None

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


def visual_entries(lines, area, limit=MAX_ITEMS, *, program="capcut_visual"):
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
        bounds = (line.x, line.y, line.width, line.height)
        # Retain only complete word-line rectangles for pointer routing; a
        # partially clipped label is still readable, but must not be targeted.
        if not _inside(bounds, area):
            bounds = None
        entries.append(VisualText(text, min(2, (cy - y) * 3 // height),
                                  min(2, (cx - x) * 3 // width), program, bounds, area))
    return entries, limited


def _inside(rect, area):
    x, y, w, h = rect
    ax, ay, aw, ah = area
    return w > 0 and h > 0 and ax <= x and ay <= y and x + w <= ax + aw and y + h <= ay + ah


def revalidated_point(item, lines, area):
    """Re-find the exact recognized text at its previous location, not a control.

    Refuse a moved/clipped/ambiguous line. Never infer a clickable target
    from the text, and tolerate only a few pixels of OCR rounding jitter.
    """
    if not item.bounds or item.area != area:
        return None
    x, y, w, h = item.bounds
    old_cx, old_cy = x + w // 2, y + h // 2
    matches = []
    for line in lines:
        if " ".join(line.text.split()) != item.name:
            continue
        rect = (line.x, line.y, line.width, line.height)
        if not _inside(rect, area):
            continue
        cx, cy = line.center
        if abs(cx - old_cx) > 4 or abs(cy - old_cy) > 4:
            continue
        overlap = max(0, min(x+w, line.x+line.width)-max(x,line.x)) * max(0,min(y+h,line.y+line.height)-max(y,line.y))
        union = w*h + line.width*line.height - overlap
        if union and overlap / union >= 0.7:
            matches.append((cx,cy))
    return matches[0] if len(matches) == 1 else None
