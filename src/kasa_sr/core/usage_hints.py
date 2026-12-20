"""Usage hints: after Kasa reads an item, a short pause, then how to use it ("Press Enter to open").

JAWS calls these tutor messages and NVDA "report usage hints". They use the keys Windows already has, so a
new user learns Windows itself, not Kasa. A hint is spoken only once the item has been read and nothing else
is being said, and never if you have moved on. Kasa+Shift+H turns them off and on."""
from __future__ import annotations

import os
from typing import Optional

from .models import Role, State

HINT_PAUSE_S = 0.9  # quiet this long after the item is read before its hint (JAWS's tutor message delay)


class HintMemory:
    """A hint is not said again on the next item of the same kind: moving down a list of files says "Press Enter
    to open" once, not on every file. It comes back after another kind of item, or after a minute."""

    def __init__(self, clock=None, forget_s: float = 60.0) -> None:
        import time
        self._clock = clock or time.monotonic
        self._last = None
        self._at = -1e9
        self.forget_s = forget_s

    def should_say(self, words: str, role: str, app: str) -> bool:
        key = (words, role, (app or "").lower())
        if self._last is not None and self._last != key:
            self._last = None  # another kind of item: its hints are new again
        return not (self._last == key and self._clock() - self._at < self.forget_s)

    def said(self, words: str, role: str, app: str) -> None:
        self._last, self._at = (words, role, (app or "").lower()), self._clock()

PICTURES = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".heic", ".tif", ".tiff"}
DOCUMENTS = {".doc", ".docx", ".pdf", ".txt", ".rtf", ".odt", ".xls", ".xlsx", ".csv", ".ppt", ".pptx", ".md"}
MEDIA = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac", ".mp4", ".mkv", ".avi", ".mov", ".wmv", ".webm"}
FILE_APPS = {"explorer"}
OPENABLE_LIST_APPS = {"explorer", "whatsapp", "whatsapp.root", "outlook", "olk", "teams", "ms-teams"}
VIEWERS = {"microsoft.photos", "photos", "photosapp", "video.ui", "microsoft.media.player", "wmplayer",
           "vlc", "acrord32", "acrobat"}


def _ext(name: str) -> str:
    first = (name or "").split(",")[0].strip()  # Explorer item names can carry extra details after a comma
    return os.path.splitext(first)[1].lower()


def hint(role: Role, app_name: str = "", name: str = "", states: State = State.NONE, browse_mode: bool = False,
         has_submenu: bool = False) -> Optional[str]:
    app = (app_name or "").lower().removesuffix(".exe")
    if role in (Role.EDIT, Role.PASSWORD_EDIT):
        return "Press Enter to start typing." if browse_mode else None
    if role == Role.BUTTON:
        if states & State.COLLAPSED:
            return "Press Enter or Space to open."
        return "Press Enter or Space to activate."
    if role == Role.LINK:
        return "Press Enter to follow the link."
    if role == Role.CHECKBOX:
        return "Press Space to check or uncheck."
    if role == Role.RADIO:
        return "Use the arrow keys to choose another option."
    if role == Role.COMBOBOX:
        return "Press Alt and Down arrow to open the list, or use the arrow keys to change it."
    if role == Role.SLIDER:
        return "Use the arrow keys to change the value."
    if role == Role.TAB:
        return "Press Control and Tab to move to the next tab."
    if role == Role.MENU_ITEM:
        return "Press Right arrow to open the submenu." if has_submenu or states & State.COLLAPSED \
            else "Press Enter to choose."
    if role == Role.TREE_ITEM:
        if states & State.COLLAPSED:
            return "Press Right arrow to expand, Enter to open."
        if states & State.EXPANDED:
            return "Press Left arrow to collapse, Enter to open."
        return "Press Enter to open."
    if role == Role.LIST_ITEM:
        if app in FILE_APPS:
            ext = _ext(name)
            if ext in PICTURES:
                return "Press Enter to view the picture. Shift and F10 for more options."
            if ext in DOCUMENTS:
                return "Press Enter to open the document. Shift and F10 for more options."
            if ext in MEDIA:
                return "Press Enter to play. Shift and F10 for more options."
            return "Press Enter to open. Shift and F10 for more options."
        if app.startswith("whatsapp"):
            return "Press Enter to open."
        if app in OPENABLE_LIST_APPS:
            return "Press Enter to open."
        return None
    if app in ("vlc", "wmplayer", "video.ui", "microsoft.media.player") and role in (Role.WINDOW, Role.REGION,
                                                                                  Role.UNKNOWN):
        return "Space plays or pauses. Kasa plus Alt plus D describes the scene."
    if role in (Role.IMAGE, Role.DOCUMENT, Role.REGION) and app in VIEWERS:
        return "Press F11 for full screen, Escape to leave it."
    return None
