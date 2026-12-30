"""The Kasa menu (Kasa+K), laid out like NVDA's menu (NVDA+N): Preferences, Tools, Help, then Restart speech and
Exit. Under Preferences, the everyday choices take effect the moment you press Enter, with no Tab or OK (keyboard
profile, audio ducking, sound split, punctuation, typing echo); the full settings window is there too, at any
category.

Each entry is (label, action), (label, action, checked) or (label, [entries]) for a submenu. Actions are Kasa
command names, "settings:<category>", "set:<what>:<value>", "toggle:<setting>", or a few named ones."""
from __future__ import annotations

from typing import Dict, List, Tuple, Union

from .settings_menu import CATEGORIES

Entry = Tuple

PROFILES = (("standard", "Kasa &Standard (Kasa keys)"), ("navigator", "Kasa &Navigator (NVDA keys)"),
            ("classic", "Kasa &Classic (JAWS keys)"))
DUCKING = (("off", "&Off"), ("speech", "&While Kasa speaks"), ("always", "&Always while Kasa runs"))
SPLIT = (("off", "&Off: both ears"), ("speech_left", "Kasa &left, other programs right"),
         ("speech_right", "Kasa &right, other programs left"))
PUNCTUATION = (("none", "&None"), ("some", "&Some"), ("most", "&Most"), ("all", "&All"))


def _radio(prefix: str, options, current: str) -> List[Entry]:
    return [(label, f"set:{prefix}:{value}", value == current) for value, label in options]


def menu_entries(state: Dict[str, object] = None) -> List[Entry]:
    s = state or {}
    preferences: List[Entry] = [
        ("&Settings...", "settings:"),
        ("Settings &category", [(name + "...", f"settings:{name}") for name, _ in CATEGORIES]),
        ("&Keyboard profile", _radio("profile", PROFILES, str(s.get("profile", "standard")))),
        ("Audio &ducking", _radio("duck", DUCKING, str(s.get("duck", "off")))),
        ("Sound s&plit", _radio("split", SPLIT, str(s.get("split", "off")))),
        ("P&unctuation", _radio("punct", PUNCTUATION, str(s.get("punct", "some")))),
        ("Speak typed &characters", "toggle:echo_characters", bool(s.get("echo_characters"))),
        ("Speak typed &words", "toggle:echo_words", bool(s.get("echo_words"))),
        ("Download &natural voices...", "natural_voices"),
        ("Speech recognition, English or T&wi...", "speech_recognition"),
        ("T&wi voice words...", "twi_words"),
        ("Twi pronunciation &review...", "twi_review"),
        ("&Abena AI voice key...", "abena_key"),
        ("&Restore default settings...", "restore_defaults"),
    ]
    tools: List[Entry] = [
        ("Speech &history", "open_speech_history"),
        ("Speech &viewer on or off", "speech_viewer"),
        ("Connect &braille display", "braille_reconnect"),
        ("Kasa on the sign-in screen and &admin prompts...", "secure_screens"),
        ("&NVDA automatic restart diagnosis and repair...", "nvda_restart_repair"),
        ("&Windows list", "window_list"),
        ("Reload a&dd-ons", "addons_reload"),
        ("Check for &updates", "check_update"), ("&What's new in every version...", "whats_new_history"),
        ("Send a &problem report...", "send_problem_report"),
    ]
    help_: List[Entry] = [
        ("Kasa &Academy: courses and lessons...", "open_getting_started"),
        ("&Practise keys...", "lessons"),
        ("Read the &command list...", "open_help_search"),
        ("&Keyboard help on or off", "toggle_keyboard_help"),
        ("Kasa &version", "kasa_version"),
        ("&About Kasa", "about_kasa"),
    ]
    return [("&Preferences", preferences), ("&Tools", tools), ("&Help", help_),
            ("&Restart speech", "restart_speech"), ("E&xit Kasa", "quit")]


def tool_buttons() -> List[Tuple[str, str]]:
    """The Tools page of the Kasa window: each button closes the window and does it."""
    return [("Speech &history", "open_speech_history"), ("Speech &viewer on or off", "speech_viewer"),
            ("Download &natural voices...", "natural_voices"), ("Speech &recognition, English or Twi...", "speech_recognition"),
            ("Connect &braille display", "braille_reconnect"),
            ("Kasa on the sign-in screen and &admin prompts...", "secure_screens"),
            ("&NVDA automatic restart diagnosis and repair...", "nvda_restart_repair"), ("&Windows list", "window_list"),
            ("Remote &help...", "remote_menu"), ("Check for &updates", "check_update"), ("&What's new in every version...", "whats_new_history"), ("Send a &problem report...", "send_problem_report"),
            ("&Restart speech", "restart_speech"), ("E&xit Kasa", "quit")]


def help_buttons() -> List[Tuple[str, str]]:
    return [("Kasa &Academy: courses and lessons...", "open_getting_started"), ("&Practise keys...", "lessons"),
            ("Read the &command list...", "open_help_search"),
            ("&Keyboard help on or off", "toggle_keyboard_help"),
            ("Kasa &version", "kasa_version"), ("&About Kasa", "about_kasa")]


def flatten(entries: List[Entry], out=None) -> List[str]:
    out = [] if out is None else out
    for entry in entries:
        action = entry[1]
        if isinstance(action, list):
            flatten(action, out)
        else:
            out.append(action)
    return out
