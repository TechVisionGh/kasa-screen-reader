"""Batch 3, ideas from the Talkative screen reader (plain logic, tested on any computer).

* Notification history (Kasa+Shift+N): the last 50 notifications, newest first; M mutes or unmutes their app.
* Clipboard history (Kasa+Alt+V): the last 30 things you copied, in memory only; Enter copies one again,
  F keeps it as a favourite (favourites are saved). Copies marked private by password managers are never kept.
* Talking clock (Kasa+Ctrl+T): off, or the time every 15, 30 or 60 minutes.
* Speech profiles per app (Kasa+Ctrl+P): your own speech rate for one program, used whenever you are in it.
* PickList: the list Kasa reads with arrows for both histories (Up, Down, Enter, a letter, Escape).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Dict, List, Optional, Sequence, Tuple


@dataclass
class Notice:
    text: str
    app: str = ""
    at: datetime = field(default_factory=datetime.now)

    def speech(self, now: Optional[datetime] = None) -> str:
        return f"{self.text}. {self.app + ', ' if self.app else ''}{when(self.at, now)}"


def when(at: datetime, now: Optional[datetime] = None) -> str:
    now = now or datetime.now()
    mins = int((now - at).total_seconds() // 60)
    if mins < 1:
        return "just now"
    if mins < 60:
        return f"{mins} minute{'s' if mins != 1 else ''} ago"
    return at.strftime("%I:%M").lstrip("0") + (" in the morning" if at.hour < 12 else " in the afternoon"
                                                if at.hour < 17 else " in the evening")


class NotificationHistory:
    MAX = 50

    def __init__(self, muted: Optional[List[str]] = None) -> None:
        self.items: List[Notice] = []
        self.muted = muted if muted is not None else []  # app names, lower case (saved in settings)

    def add(self, text: str, app: str = "", at: Optional[datetime] = None) -> bool:
        """Keep it; True when it should be spoken (its app is not muted)."""
        self.items = (self.items + [Notice(text, app, at or datetime.now())])[-self.MAX:]
        return (app or "").lower() not in self.muted

    def newest_first(self) -> List[Notice]:
        return list(reversed(self.items))

    def toggle_mute(self, app: str) -> str:
        key = (app or "").lower()
        if not key:
            return "This notification has no app name."
        if key in self.muted:
            self.muted.remove(key)
            return f"Notifications from {app} will be read again."
        self.muted.append(key)
        return f"Notifications from {app} are muted. They are still kept in this list."


class ClipboardHistory:
    MAX = 30

    def __init__(self, favourites: Optional[List[str]] = None) -> None:
        self.items: List[str] = []
        self.favourites = favourites if favourites is not None else []  # saved in settings

    def add(self, text: str) -> None:
        text = text or ""
        if not text.strip() or len(text) > 100_000:
            return
        if text in self.items:
            self.items.remove(text)
        self.items = (self.items + [text])[-self.MAX:]

    def entries(self) -> List[Tuple[str, bool]]:
        """Favourites first, then the newest copies; (text, is favourite)."""
        favs = [(t, True) for t in self.favourites]
        rest = [(t, False) for t in reversed(self.items) if t not in self.favourites]
        return favs + rest

    def toggle_favourite(self, text: str) -> str:
        if text in self.favourites:
            self.favourites.remove(text)
            return "Removed from favourites."
        self.favourites.append(text)
        del self.favourites[:-20]
        return "Added to favourites."


def clip_speech(text: str, favourite: bool = False) -> str:
    one_line = " ".join(text.split())
    short = one_line if len(one_line) <= 160 else one_line[:157] + "…"
    lines = text.count("\n") + 1
    extra = f", {lines} lines" if lines > 1 else ""
    return f"{'Favourite. ' if favourite else ''}{short}{extra}"


# ------------------------------------------------------------------------------------------- talking clock
CLOCK_STEPS = (0, 15, 30, 60)


def next_clock_step(current: int) -> int:
    i = CLOCK_STEPS.index(current) if current in CLOCK_STEPS else 0
    return CLOCK_STEPS[(i + 1) % len(CLOCK_STEPS)]


def clock_due(now: datetime, every_min: int, last_said: Optional[Tuple[int, int]]) -> bool:
    """True at each whole interval (9:00, 9:15...) once; ``last_said`` is the (hour, minute) said last."""
    if every_min <= 0 or now.minute % every_min:
        return False
    return last_said != (now.hour, now.minute)


# ------------------------------------------------------------------------------------------- app profiles
def toggle_app_profile(profiles: Dict[str, dict], app: str, rate: Optional[float]) -> Tuple[Dict[str, dict], str]:
    key = (app or "").lower()
    if not key:
        return profiles, "No program in focus."
    if key in profiles:
        del profiles[key]
        return profiles, f"{app} uses your normal speech rate again."
    profiles[key] = {"rate": rate}
    return profiles, f"Speech rate saved for {app}. Kasa uses it whenever you are in {app}."


# ------------------------------------------------------------------------------------------- pick list
class PickList:
    """A list read with arrows inside Kasa's speech. ``on_enter`` and ``on_letter`` return words to say."""

    def __init__(self, title: str, entries: Sequence[object], speak_entry: Callable[[object], str],
                 on_enter: Callable[[object], str], on_letter: Optional[Callable[[str, object], Optional[str]]] = None,
                 help_text: str = "") -> None:
        self.title, self.entries = title, list(entries)
        self.speak_entry, self.on_enter, self.on_letter = speak_entry, on_enter, on_letter
        self.help_text = help_text
        self.pos = 0

    def opening(self) -> str:
        if not self.entries:
            return f"{self.title}: empty."
        return f"{self.title}, {len(self.entries)}. {self.current()}. {self.help_text}".strip()

    def current(self) -> str:
        if not self.entries:
            return "Empty."
        return f"{self.speak_entry(self.entries[self.pos])}, {self.pos + 1} of {len(self.entries)}"

    def key(self, key: str) -> Tuple[str, bool]:
        """Handle a key; returns (words to say, whether the list closes)."""
        if key == "escape":
            return "Closed.", True
        if not self.entries:
            return f"{self.title}: empty.", key in ("enter", "space")
        if key in ("down", "up", "pagedown", "pageup", "top", "bottom"):
            step = {"down": 1, "up": -1, "pagedown": 10, "pageup": -10, "top": -10 ** 6, "bottom": 10 ** 6}[key]
            new = self.pos + step
            edge = "Top. " if new < 0 else "Bottom. " if new >= len(self.entries) else ""
            self.pos = max(0, min(len(self.entries) - 1, new))
            return edge + self.current(), False
        if key in ("enter", "space"):
            return self.on_enter(self.entries[self.pos]), True
        if len(key) == 1 and self.on_letter is not None:
            said = self.on_letter(key, self.entries[self.pos])
            if said is not None:
                return said, False
        return self.help_text or self.current(), False
