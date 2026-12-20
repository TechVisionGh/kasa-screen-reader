"""Small web tools: the live region filter and where to grab an item for drag and drop."""
from __future__ import annotations

from typing import Optional, Tuple

LIVE_MODES = ("all", "alerts", "off")
LIVE_WORDS = {"all": "Live regions: every page announcement is read.",
              "alerts": "Live regions: only urgent page announcements are read.",
              "off": "Live regions off: page announcements are not read."}


def item_point(rect: Optional[Tuple[float, float, float, float]]) -> Optional[Tuple[int, int]]:
    """The middle of a browse item's box on screen (left, top, width, height), or None when it has no size."""
    if not rect or rect[2] < 1 or rect[3] < 1:
        return None
    return int(rect[0] + rect[2] / 2), int(rect[1] + rect[3] / 2)
