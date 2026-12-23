"""Browser tabs (Chrome, Edge, Firefox, Brave, Opera, Vivaldi and the browsers built on them), the way NVDA and JAWS users expect.

* Ctrl+T, Ctrl+N, Ctrl+L, Alt+D, F6, Ctrl+F, Ctrl+K, Ctrl+E, Ctrl+D: the cursor goes to a box you type in, so
  browse mode lets go at once. Before, the first letters you typed could be taken as browse mode quick keys
  while the page was still in front, so the address bar or new tab seemed not to work.
* Ctrl+T says "New tab", Ctrl+Shift+T "Tab reopened", Ctrl+W "Tab closed"; then the new place is read.
  Switching tabs (Ctrl+Tab, Ctrl+Page Up or Down, Ctrl+1 to 9) reads the new tab's title when the page itself
  says nothing.
* Kasa+F11 lists the tabs of the window; Enter goes to one.
"""
from __future__ import annotations

import re
from typing import FrozenSet, Optional, Tuple

#: Firefox and the browsers built on it (same keys, same accessibility).
FIREFOX_FAMILY = frozenset({"firefox", "waterfox", "librewolf", "floorp", "zen", "palemoon", "mullvadbrowser"})
#: Chrome and the browsers built on Chromium.
CHROMIUM_FAMILY = frozenset({"chrome", "chromium", "msedge", "brave", "opera", "vivaldi", "arc", "thorium",
                             "supermium", "whale", "maxthon", "slimjet", "kasabrowser"})
#: The one list of web browsers every part of Kasa uses (by process name, without .exe).
BROWSERS = FIREFOX_FAMILY | CHROMIUM_FAMILY | frozenset({"iexplore"})
#: Processes that draw web pages, including WebView2 inside apps such as WhatsApp and Claude.
WEB_ENGINES = BROWSERS | frozenset({"msedgewebview2"})

_TITLE_TAIL = re.compile(
    r"\s+[-–—]\s+(?:(?:Google Chrome|Chromium|Microsoft​? Edge|Microsoft Edge|Mozilla Firefox|Firefox|Brave|"
    r"Opera|Vivaldi|Arc|Waterfox|LibreWolf|Floorp|Zen Browser|Pale Moon|Mullvad Browser|Thorium|Supermium)(?:\s+[-–—]\s+.*)?|(?:Personal|Work|Profile \d+)\s+[-–—]\s+.*)$")

#: (vk, modifiers) -> (what happened, the cursor goes to a typing box)
TAB_KEYS = {
    (0x54, frozenset({"Ctrl"})): ("new tab", True),
    (0x4E, frozenset({"Ctrl"})): ("new window", True),
    (0x4E, frozenset({"Ctrl", "Shift"})): ("new private window", True),
    (0x54, frozenset({"Ctrl", "Shift"})): ("tab reopened", False),
    (0x57, frozenset({"Ctrl"})): ("tab closed", False),
    (0x73, frozenset({"Ctrl"})): ("tab closed", False),  # Ctrl+F4
    (0x09, frozenset({"Ctrl"})): ("tab", False),
    (0x09, frozenset({"Ctrl", "Shift"})): ("tab", False),
    (0x21, frozenset({"Ctrl"})): ("tab", False),
    (0x22, frozenset({"Ctrl"})): ("tab", False),
    (0x4C, frozenset({"Ctrl"})): ("address", True),
    (0x44, frozenset({"Alt"})): ("address", True),
    (0x75, frozenset()): ("address", True),  # F6
    (0x46, frozenset({"Ctrl"})): ("find", True),
    (0x4B, frozenset({"Ctrl"})): ("search", True),
    (0x45, frozenset({"Ctrl"})): ("search", True),
    (0x44, frozenset({"Ctrl"})): ("bookmark", True),
    (0x74, frozenset()): ("reload", False),  # F5
    (0x74, frozenset({"Ctrl"})): ("reload", False),
    (0x74, frozenset({"Shift"})): ("reload", False),
    (0x52, frozenset({"Ctrl"})): ("reload", False),
    (0x52, frozenset({"Ctrl", "Shift"})): ("reload", False),
    (0x25, frozenset({"Alt"})): ("history", False),
    (0x27, frozenset({"Alt"})): ("history", False),
}
for _d in range(0x31, 0x3A):  # Ctrl+1 to Ctrl+9
    TAB_KEYS[(_d, frozenset({"Ctrl"}))] = ("tab", False)

SAY_FIRST = {"new tab": "New tab", "new window": "New window", "new private window": "New private window",
             "tab reopened": "Tab reopened", "tab closed": "Tab closed"}


def is_browser(app: Optional[str]) -> bool:
    return (app or "").lower().removesuffix(".exe") in BROWSERS


def is_browser_frame_flicker(app: Optional[str], role_value: str, class_name: str, name: str) -> bool:
    """A contentless focus on the browser's own window frame, which flickers in while a page re-renders. It has
    no name, and it is either the Chrome top-level window (class Chrome_WidgetWin...) or a bare region/window/
    unknown with no class. A real page control always carries a name or a page class, so this never matches one.
    Used only while a page is already open in browse mode, to keep the page and the reading place."""
    if (name or "").strip() or not is_browser(app):
        return False
    cls = class_name or ""
    # Top-level window frame classes of the common browsers: Chrome and Edge (Chromium) use Chrome_WidgetWin;
    # Firefox uses MozillaWindowClass. Any browser whose frame carries no class is caught by the clause below.
    if cls.startswith(("Chrome_WidgetWin", "MozillaWindowClass")):
        return True
    return role_value in ("region", "window", "unknown") and not cls.strip()


def classify(vk: int, mods, app: str = "") -> Optional[Tuple[str, bool]]:
    mods = frozenset(mods)
    if not mods <= {"Ctrl", "Shift", "Alt"}:
        return None
    if app.lower().removesuffix(".exe") in FIREFOX_FAMILY and mods == {"Ctrl", "Shift"}:
        if vk == 0x50:
            return "new private window", True
        if vk == 0x4E:
            return "window reopened", False
    return TAB_KEYS.get((vk, mods))


def tab_title(window_title: str) -> str:
    """'Inbox (3) - Gmail - Google Chrome' -> 'Inbox (3) - Gmail'."""
    title = (window_title or "").strip()
    return _TITLE_TAIL.sub("", title).strip() or title


def tab_names(names) -> list:
    """Tab strip names, without the extra words some browsers add."""
    out = []
    for n in names:
        n = re.sub(r"\s*[-–]\s*(?:Memory usage|Audio playing|Muted)\b.*$", "", (n or "").strip())
        if n:
            out.append(n)
    return out


def ok_keys() -> FrozenSet:
    return frozenset(TAB_KEYS)
