"""Pictures inside whatever has focus: a WhatsApp message with a sticker, photo or GIF, a post or link on a
website, a card in any app. The picture itself rarely gets focus; the row or link around it does. Kasa looks
inside for the main picture and describes it, so stickers, photos and GIFs are heard everywhere, not only
when an image control is focused.
"""
from __future__ import annotations

import re
from typing import Iterable, Optional, Tuple

Rect = Tuple[int, int, int, int]  # left, top, width, height

#: Roles that can hold a picture you would want described (not editors, documents or whole windows).
HOLDERS = frozenset({"region", "list item", "button", "link", "cell", "unknown", "text", "tree item",
                     "menu item", "row", "landmark", "heading"})
MIN_SIDE = 64  # profile pictures and icons are smaller; stickers (about 190) and photos are larger

_KIND = re.compile(r"\b(sticker|gif|photo|image|picture|video)\b(?!\s+call)", re.IGNORECASE)
_TITLE = {"sticker": "Sticker", "gif": "GIF", "photo": "Photo", "image": "Image", "picture": "Picture",
          "video": "Video"}


def media_kind(label: Optional[str]) -> str:
    """'Sticker', 'GIF', 'Photo' ... when the item's own words name a kind of picture, else ''."""
    m = _KIND.search(label or "")
    return _TITLE[m.group(1).lower()] if m else ""


def worth_looking(role: str, bounds: Optional[Rect], screen: Rect = (0, 0, 1920, 1080)) -> bool:
    """Only items that can hold a picture, and never something nearly the size of the screen."""
    if role not in HOLDERS or not bounds:
        return False
    _, _, w, h = bounds
    sw, sh = max(1, screen[2]), max(1, screen[3])
    return w >= MIN_SIDE and h >= MIN_SIDE and w * h < 0.6 * sw * sh


def main_picture(pictures: Iterable[Tuple[str, Rect]], inside: Optional[Rect] = None) -> Optional[Tuple[str, Rect]]:
    """The largest picture big enough to matter (and on screen inside the item when its bounds are known)."""
    best, best_area = None, 0
    for name, rect in pictures:
        x, y, w, h = rect
        if w < MIN_SIDE or h < MIN_SIDE:
            continue
        if inside is not None:
            ix, iy, iw, ih = inside
            if x + w <= ix or y + h <= iy or x >= ix + iw or y >= iy + ih:
                continue  # scrolled out of the item
        if w * h > best_area:
            best, best_area = (name, rect), w * h
    return best


def with_kind(description: str, kind: str) -> str:
    """'Image may contain a cat' -> 'Sticker may contain a cat' when we know it is a sticker."""
    if kind and kind != "Image" and description.lower().startswith("image "):
        return kind + description[5:]
    return description
