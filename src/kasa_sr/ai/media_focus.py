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


_TIME = re.compile(r"\b\d{1,2}:\d{2}(\s?[ap]\.?m\.?)?\b", re.IGNORECASE)
_STATUS = re.compile(r"\b(read|delivered|sent|seen|edited|forwarded|today|yesterday|you)\b", re.IGNORECASE)


def unlabelled_media(app: str, label: Optional[str], bounds: Optional[Rect]) -> str:
    """WhatsApp shows stickers and GIFs as pictures with no words at all: the message's name is only who sent it
    and when ("Kofi, 11:49"), and the picture is hidden from screen readers. A tall message with almost no words
    holds a picture, so Kasa looks at it. Returns 'Sticker or picture', or '' when the message has words."""
    if "whatsapp" not in (app or "").lower() or not bounds or bounds[3] < 140:
        return ""
    words = _STATUS.sub(" ", _TIME.sub(" ", label or ""))
    words = re.sub(r"[^\w]+", " ", words).split()
    return "Sticker or picture" if len(words) <= 4 else ""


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


STICKER_MIN_HEIGHT = 140  # a sticker message is about 190 pixels tall; a chat list row about 110


def may_hide_picture(kind: str, bounds: Optional[Rect]) -> bool:
    """The item's words name a picture it does not expose (a WhatsApp sticker message): look at the item itself.
    Only when it is tall enough to hold one. A chat list row whose last message was a sticker also says
    "Sticker", and its whole row (group name, preview, time) was described as a sticker (owner, 20 December)."""
    # Height alone tells a message from a chat list row. The width can be the whole conversation pane: on the
    # owner's screen a sticker message was 1239 wide and 496 tall, and was never described (20 December).
    return bool(kind and bounds and STICKER_MIN_HEIGHT <= bounds[3] <= 900 and bounds[2] <= 2600)


def with_kind(description: str, kind: str) -> str:
    """'Image may contain a cat' -> 'Sticker may contain a cat' when we know it is a sticker."""
    if kind and kind != "Image" and description.lower().startswith("image "):
        return kind + description[5:]
    return description
