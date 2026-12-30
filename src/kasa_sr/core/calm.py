"""Calmer, steadier speech: ideas taken from the Talkative screen reader (Android) and made to work on Windows.

* Notification pop-ups (Windows toasts) are read without taking your place: focus, browse mode and the page you
  were reading stay as they were.
* The same words are not said twice in a row by accident (Talkative's EchoRule and LiveRepeat).
* Progress bars beep instead of reading every percent, and say "Done" at the end (ProgressBeep, ProgressCount).
* Your place on each page is remembered and found again when the page is read again (PlaceMemory).
* Battery news: charger in and out, low battery, and "unplug the charger" when full (BatteryNews).

Everything here is plain logic with no Windows calls, so it is tested on any computer.
"""
from __future__ import annotations

import json
import re
import time
from collections import OrderedDict
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

# --------------------------------------------------------------------------------------------- notifications
# Window classes of Windows notification pop-ups (toasts) and the Action Centre banners.
TOAST_CLASSES = frozenset({
    "FlexibleToastView", "ToastView", "NormalToastView", "ToastContentHost", "Windows.UI.Core.CoreWindow:toast",
})
NOTIFICATION_TITLES = ("new notification", "notification")
#: Programs that draw Windows notifications. Focus inside one of them, while another program is in front, is a
#: notification pop-up.
TOAST_HOSTS = frozenset({"shellexperiencehost", "shellhost", "explorer", "windows.ui.notifications"})


def is_notification_popup(class_name: str, role: str = "", app_name: str = "", window_title: str = "") -> bool:
    """True for a Windows notification pop-up that briefly takes focus (it must never move your place)."""
    cls = (class_name or "").strip()
    if cls in TOAST_CLASSES or "toast" in cls.lower():
        return True
    app = (app_name or "").lower()
    title = (window_title or "").strip().lower()
    return app in ("shellexperiencehost", "shellhost") and title in NOTIFICATION_TITLES


def is_notification_container_label(text: str) -> bool:
    """Internal shell class or label, rather than a notification's actual text."""
    name = re.sub(r"[^a-z]", "", (text or "").casefold())
    names = {"toastcenterscrollviewer", "postcenterscrollviewer", "notificationcenterscrollviewer",
             "toastcenterscrollview", "notificationcenterscrollview"}
    return name in names or any(name == item + "region" for item in names)


def is_tray_container_label(text: str) -> bool:
    """A Windows taskbar notification-area toolbar: the User/System Promoted Notification Area on the taskbar,
    and the Overflow Notification Area in the hidden-icons flyout behind the chevron. These container toolbars
    kept grabbing focus and talking over each icon as the user moved through with the arrows (owner, 24
    December: "Redmi 15C" cut off by "User promoted notification area, toolbar"; and in the overflow flyout the
    "Safely Remove Hardware" button was unreachable because "Overflow notification area, toolbar" was announced
    over every item). The icons and buttons carry their own names, so they are not matched."""
    name = re.sub(r"[^a-z]", "", (text or "").casefold())
    return "promotednotificationarea" in name or "overflownotificationarea" in name


def notification_speech(text: str, limit: int = 300) -> str:
    """The words of a notification, short enough to hear in passing (whole sentences up to ``limit``)."""
    text = re.sub(r"\s+", " ", text or "").strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    if end >= limit // 2:
        return cut[:end + 1]
    space = cut.rfind(" ")
    return (cut[:space] if space > limit // 2 else cut) + "…"


# ------------------------------------------------------------------------------------------- repeat guard
class RepeatGuard:
    """Skips the same words said again within ``window_s`` seconds (a focus event and its echo, a live region
    repeating itself). Different words, or the same words after the window, are always spoken."""

    def __init__(self, window_s: float = 1.5, clock: Callable[[], float] = time.monotonic) -> None:
        self.window_s = window_s
        self._clock = clock
        self._last: Tuple[str, str, float] = ("", "", -1e9)

    def allow(self, text: str, source: str = "") -> bool:
        words = re.sub(r"\s+", " ", (text or "").strip().lower())
        now = self._clock()
        last_words, last_source, at = self._last
        if words and words == last_words and source == last_source and now - at < self.window_s:
            return False
        self._last = (words, source, now)
        return True


# ------------------------------------------------------------------------------------------- progress bars
PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s*%?")


def parse_percent(value: str) -> Optional[float]:
    m = PERCENT.search(value or "")
    if not m:
        return None
    p = float(m.group(1))
    return p if 0 <= p <= 100 else None


PROGRESS_LIMIT = 256


class ProgressBeeper:
    """Turns a stream of progress values into at most one short beep a second (higher as it fills) and the word
    "Done" once at 100 percent. Returns ("beep", step 0 to 10), ("say", "Done") or None."""

    def __init__(self, every_s: float = 1.0, forget_s: float = 10.0,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.every_s, self.forget_s, self._clock = every_s, forget_s, clock
        self._state: OrderedDict[str, Tuple[float, bool]] = OrderedDict()  # bar id -> (last beep time, done said)

    def update(self, bar_id: str, value: str) -> Optional[Tuple[str, object]]:
        p = parse_percent(value)
        if p is None:
            return None
        now = self._clock()
        last, done = self._state.get(bar_id, (-1e9, False))
        if bar_id in self._state:
            self._state.move_to_end(bar_id)
        elif len(self._state) >= PROGRESS_LIMIT:
            self._state.popitem(last=False)
        if now - last > self.forget_s:
            done = False  # a bar quiet for a while is a new job
        if p >= 100:
            self._state[bar_id] = (now, True)
            return None if done else ("say", "Done")
        if now - last < self.every_s:
            return None
        self._state[bar_id] = (now, False)
        return ("beep", int(p // 10))


class ProgressReporter:
    """Turns a stream of a progress bar's values into beeps and/or spoken percentages, like NVDA's "report
    progress bar updates". Beeps at most once a second (higher as the bar fills); speaks each new ten percent;
    says "Done" once at 100 percent. Returns a list of ("beep", step 0-10) and ("say", text) actions. Works
    whether or not the bar has focus, so it covers installers and downloads that never take focus."""

    def __init__(self, every_s: float = 1.0, forget_s: float = 10.0,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.every_s, self.forget_s, self._clock = every_s, forget_s, clock
        self._beep = ProgressBeeper(every_s, forget_s, clock)
        self._spoken: OrderedDict[str, Tuple[int, float, bool]] = OrderedDict()  # bar id -> (last ten-percent step, time, done said)

    def update(self, bar_id: str, value: str, *, beep: bool, speak: bool) -> List[Tuple[str, object]]:
        if not (beep or speak):
            return []
        p = parse_percent(value)
        if p is None:
            return []
        actions: List[Tuple[str, object]] = []
        say_done = False
        if speak:
            now = self._clock()
            last_step, last_t, done = self._spoken.get(bar_id, (-1, -1e9, False))
            if bar_id in self._spoken:
                self._spoken.move_to_end(bar_id)
            elif len(self._spoken) >= PROGRESS_LIMIT:
                self._spoken.popitem(last=False)
            if now - last_t > self.forget_s:
                last_step, done = -1, False  # a bar quiet for a while is a new job
            if p >= 100:
                self._spoken[bar_id] = (10, now, True)
                if not done:
                    say_done = True
            else:
                step = int(p // 10)
                self._spoken[bar_id] = (step, now, False)
                if step != last_step or done:
                    actions.append(("say", f"{step * 10} percent"))
        if beep:
            step = self._beep.update(bar_id, value)
            if step and step[0] == "beep":
                actions.append(("beep", step[1]))
            elif step and step[0] == "say":
                actions.append(("beep", 10))  # a completion tone, not speech in beep-only mode
        if say_done:
            actions.append(("say", "100 percent. Done."))
        return actions


def progress_notes(step: int) -> List[Tuple[float, float]]:
    """One short note per progress step: 330 Hz empty to about 990 Hz full."""
    return [(330.0 * (2 ** (max(0, min(10, step)) * 1.585 / 10)), 0.0)]


# ------------------------------------------------------------------------------------------- place memory
class PlaceMemory:
    """Where you were on each page (by app and page title), so a page read again opens at the same place.

    Keeps the 150 most recent pages, like Talkative, in places.json beside the settings. Finds the place again by
    the words of the item you were on, nearest to where it was, so it still works when the page changed a little.
    """

    MAX_PLACES = 150

    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = path
        self._places: "OrderedDict[str, Tuple[int, str, str]]" = OrderedDict()
        if path is not None:
            try:
                for k, v in json.loads(path.read_text(encoding="utf-8")).items():
                    self._places[k] = (int(v[0]), str(v[1]), str(v[2]))
                    if len(self._places) > self.MAX_PLACES:
                        self._places.popitem(last=False)
            except (OSError, ValueError, TypeError, IndexError):
                pass

    @staticmethod
    def page_key(app: str, title: str) -> str:
        return f"{(app or '').lower()}|{(title or '').strip()}"

    def remember(self, page: str, index: int, text: str, focus_key: str = "") -> None:
        if not page.endswith("|"):  # a page with no title cannot be told apart from others
            self._places[page] = (index, text or "", focus_key or "")
            self._places.move_to_end(page)
            while len(self._places) > self.MAX_PLACES:
                self._places.popitem(last=False)

    def recall(self, page: str, texts: Sequence[str], focus_key: str = "") -> Optional[int]:
        """The index to return to on this page, or None (then the page opens where focus is)."""
        saved = self._places.get(page)
        if saved is None or not texts:
            return None
        index, text, saved_focus = saved
        if focus_key and saved_focus and focus_key != saved_focus:
            return None  # you moved focus somewhere else on the page: follow focus instead
        if text:
            hits = [i for i, t in enumerate(texts) if t == text]
            if hits:
                return min(hits, key=lambda i: abs(i - index))
        return min(index, len(texts) - 1)

    def save(self) -> None:
        if self.path is None:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._places, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.path)
        except OSError:
            pass


# ------------------------------------------------------------------------------------------- battery news
class BatteryWatcher:
    """Says what changed: charger connected or removed, battery low (once at each level), and full."""

    def __init__(self, low_levels: Sequence[int] = (20, 10, 5)) -> None:
        self.low_levels = sorted(low_levels, reverse=True)
        self._on_power: Optional[bool] = None
        self._warned: set = set()
        self._full_said = False
        self._started = False

    def update(self, b) -> Optional[str]:
        """Feed the current battery state (core.status.Battery); returns words to say, or None."""
        if b is None:
            return None
        presence = getattr(b, "has_battery", True)
        if presence is False:
            # A confirmed removed/absent battery invalidates the previous
            # charger and threshold baseline. A later battery starts quietly.
            self._started = False
            self._on_power = None
            self._warned.clear()
            self._full_said = False
            return None
        if presence is None and not self._started:
            return None  # no confirmed battery: do not invent desktop charger alerts
        # After a confirmed battery, reliable AC changes may still be used
        # when the battery flag/level temporarily cannot be read.
        percent, on_power = b.percent if presence is True else None, b.on_power
        if not self._started:
            self._started = True
            self._on_power = on_power
            # Suppress already-low startup warnings only when actually on
            # battery. Starting on a charger must not suppress a later low
            # battery warning when the user unplugs it.
            self._warned = {lvl for lvl in self.low_levels
                            if on_power is False and percent is not None and percent <= lvl}
            self._full_said = bool(on_power and percent is not None and percent >= 100)
            return None
        messages = []
        if on_power is not None:
            if self._on_power is not None and on_power != self._on_power:
                label = "Charger connected" if on_power else "Charger removed"
                messages.append(label + (f", battery {percent} percent." if percent is not None else "."))
                if on_power:
                    self._warned.clear()
                else:
                    self._full_said = False
            self._on_power = on_power
        # A missing charge percentage or unknown power state is not a change.
        if percent is not None and on_power is True:
            if percent >= 100 and not self._full_said:
                self._full_said = True
                messages.append("Battery 100 percent, unplug the charger.")
        elif percent is not None and on_power is False:
            due = [lvl for lvl in self.low_levels if percent <= lvl and lvl not in self._warned]
            if due:
                self._warned.update(due)
                messages.append(f"Battery low, {percent} percent. Connect the charger." if percent > 5
                                else f"Battery very low, {percent} percent. Connect the charger now.")
        return " ".join(messages) or None
