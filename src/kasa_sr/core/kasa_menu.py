"""The Kasa menu (Kasa+K), like NVDA's menu (NVDA+N): settings, tools, help, restart speech and exit.

Each entry is (label, action) or (label, [entries]) for a submenu. An action is a Kasa command name, or
"settings:<category>" to open Kasa settings at that category, or "natural_voices"."""
from __future__ import annotations

from typing import List, Tuple, Union

from .settings_menu import CATEGORIES

Entry = Tuple[str, Union[str, list]]


def menu_entries() -> List[Entry]:
    settings: List[Entry] = [("&All settings...", "settings:")]
    settings += [(name + "...", f"settings:{name}") for name, _ in CATEGORIES]
    settings += [("&Keyboard profile...", "keyboard_profile_chooser")]
    tools: List[Entry] = [
        ("Speech &history", "open_speech_history"),
        ("Speech &viewer on or off", "speech_viewer"),
        ("Download &natural voices...", "natural_voices"),
        ("&Braille display: find it again", "braille_reconnect"),
        ("Kasa on the sign-in screen and &admin prompts...", "secure_screens"),
        ("&Windows list", "window_list"),
        ("Check for &updates", "check_update"),
        ("Send a &problem report...", "send_problem_report"),
    ]
    help_: List[Entry] = [
        ("&Search Kasa commands...", "open_help_search"),
        ("&Keyboard help on or off", "toggle_keyboard_help"),
        ("Kasa &version", "app_version"),
    ]
    return [("&Settings", settings), ("&Tools", tools), ("&Help", help_),
            ("&Restart speech", "restart_speech"), ("E&xit Kasa", "quit")]


def flatten(entries: List[Entry], out=None) -> List[str]:
    out = [] if out is None else out
    for _, action in entries:
        if isinstance(action, list):
            flatten(action, out)
        else:
            out.append(action)
    return out
