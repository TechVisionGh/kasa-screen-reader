"""Search and address bar suggestions (Windows Start search, Chrome and Edge address bar, any search box).

While you type, the program keeps focus in the typing box and only *selects* a suggestion in a list next to
it (Start search: "This PC, System"; Chrome: "chatgpt.com"). Focus never moves, so a screen reader that only
follows focus says nothing. NVDA speaks the selected suggestion from the selection event; Kasa does the same.
The arrows then move through the suggestions and each one is read, while you stay in the box.

Pure logic: the runtime gives plain values and speaks what ``to_say`` returns.
"""
from __future__ import annotations

import time
from typing import Callable, Optional

# UIA control types of things that can be a suggestion
SUGGESTION_TYPES = {50007: "list item", 50029: "data item", 50011: "menu item", 50024: "tree item",
                    50005: "link", 50000: "button"}
TYPING_ROLES = {"edit", "combobox", "document"}
#: Windows Start search. Its results are a web page drawn by Edge WebView2 in another process, and that page
#: sometimes claims focus while you are still typing in the search box (NVDA #17951). NVDA's searchui module
#: ignores that focus and accepts suggestions from the page; Kasa does the same.
START_SEARCH_APPS = frozenset({"searchhost", "searchapp", "searchui"})


def is_start_search(app_name: str) -> bool:
    return (app_name or "").lower().removesuffix(".exe") in START_SEARCH_APPS


def autofill_to_say(selected: str, typed_recently: bool) -> str:
    """The part an address bar or search box filled in after a typed letter ("tube.com" after "you").
    Typing removes any selection, so a selection right after a letter is the box's own suggestion."""
    text = " ".join((selected or "").split())
    if not typed_recently or not text or len(text) > 200:
        return ""
    return text


class SuggestionReader:
    def __init__(self, clock: Callable[[], float] = time.monotonic, repeat_gap: float = 1.2) -> None:
        self._clock = clock
        self._last = ("", 0.0)
        self.repeat_gap = repeat_gap

    def to_say(self, *, item_name: str, item_type: int, item_pid: int, item_is_focus: bool,
               focus_role: str, focus_pid: int, focus_name: str = "", any_process: bool = False) -> Optional[str]:
        """What to say for a selected item, or None when it is not a suggestion of the box you type in."""
        name = " ".join((item_name or "").split())
        if not name or item_is_focus or item_type not in SUGGESTION_TYPES:
            return None
        if (focus_role or "").lower() not in TYPING_ROLES:
            return None  # focus is on a list itself: normal focus reading already says the item
        if focus_pid and item_pid and focus_pid != item_pid and not any_process:
            return None  # a list in another program
        if name == " ".join((focus_name or "").split()):
            return None
        now = self._clock()
        if name == self._last[0] and now - self._last[1] < self.repeat_gap:
            return None  # the same suggestion reported twice (selection and selection-add events)
        self._last = (name, now)
        return name[:240]
