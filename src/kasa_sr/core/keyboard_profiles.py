"""Keyboard profiles: Kasa Standard, Kasa Classic (keys familiar to JAWS users) and Kasa Navigator (keys familiar
to NVDA users), each Classic and Navigator with a Desktop and a Laptop layout.

The rows below are Kasa's shortcut manifest. Every row says where the shortcut comes from (the official reference
and its section), which Kasa action it runs, how repeated presses behave, and its status:

  implemented        the shortcut runs a Kasa action whose behaviour is verified by tests
  app owned          Windows or the application handles it; Kasa passes the key through
  needs capability   Kasa cannot do this yet; the help says so
  alternative key    a Kasa shortcut exists; the reference key is left to Windows
  product specific   it belongs to the other screen reader itself (its updater, its own tools)

All descriptions are Kasa's own words, and every action is Kasa's own: the profiles work on a computer where
neither JAWS nor NVDA is installed. "Kasa" in a gesture means the profile's modifier key (Insert or Caps Lock).

Stage 1 (Kasa 0.52) holds the starter workflows: reading, help, pass-through, modes, lists, search, OCR, cursors.
The full catalogues from the references are added in later stages, each row with its own status.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Tuple

PROFILES: Dict[str, Tuple[str, str]] = {
    "standard": ("Kasa Standard", "Uses the original Kasa shortcuts."),
    "classic": ("Kasa Classic", "Uses shortcuts familiar to JAWS users."),
    "navigator": ("Kasa Navigator", "Uses shortcuts familiar to NVDA users."),
}
LAYOUTS = ("desktop", "laptop")
MODIFIERS = {"insert": "Insert modifier", "capslock": "Caps Lock modifier", "capslock,insert": "Caps Lock and Insert modifiers"}
DEFAULT_MODIFIER = {(profile, layout): "capslock,insert"
                    for profile in ("classic", "navigator") for layout in LAYOUTS}

# The references each profile is checked against (pinned releases).
SOURCES = {
    "jaws-hotkeys": "Freedom Scientific, JAWS Hotkeys (desktop and laptop tables), JAWS 2026",
    "jaws-keystrokes": "Freedom Scientific, JAWS Keystrokes reference, JAWS 2026",
    "jaws-web": "Freedom Scientific, JAWS Navigation Quick Keys, JAWS 2026",
    "nvda-quickref": "NV Access, NVDA Commands Quick Reference, NVDA 2026.3.2",
    "nvda-userguide": "NV Access, NVDA 2026.3.2 user guide, key command tables",
    "kasa": "Kasa's own features, kept in every profile",
}

# Keys every profile keeps, so changing profile can never leave you without speech or a way back.
GLOBAL = {"kasa+ctrl+shift+k": "keyboard_profile_chooser", "kasa+q": "quit", "kasa+ctrl+k": "restart_speech"}


@dataclass(frozen=True)
class Row:
    profile: str
    layout: str          # "desktop", "laptop" or "both"
    gesture: str         # "Kasa+Down", "NumpadPlus", "Kasa+Space J" (a layered sequence)
    command: str         # the Kasa action
    description: str     # Kasa's own words, said in keyboard help
    source: str
    section: str
    repeat: str = ""     # what pressing it twice or three times does
    status: str = "implemented"
    context: str = "anywhere"  # where it applies: anywhere, web page, editable text...
    test: str = ""       # the test that covers it


def _rows() -> List[Row]:
    J, JW, N = "jaws-hotkeys", "jaws-web", "nvda-quickref"
    r: List[Row] = []

    def add(profile, layout, gesture, command, description, source, section, **kw):
        r.append(Row(profile, layout, gesture, command, description, source, section, **kw))

    # ---------------------------------------------------------------- Kasa Classic (JAWS keys)
    for layout in LAYOUTS:
        lap = layout == "laptop"
        add("classic", layout, "Kasa+A" if lap else "Kasa+Down", "say_all",
            "Read continuously from here until you press a key.", J, "Reading",
            test="test_keyboard_profiles.ClassicKeys")
        add("classic", layout, "Kasa+T", "read_window_title", "Say the title of the window in front.", J, "General")
        add("classic", layout, "Kasa+Tab", "say_focus", "Say the item you are on, with its prompt and value.", J,
            "General")
        add("classic", layout, "Kasa+1", "toggle_keyboard_help",
            "Keyboard help on or off: keys say what they do instead of doing it.", J, "General")
        if lap:
            add("classic", layout, "Escape", "builtin:leave_focus_mode",
                "Leave forms mode when editing a web field; otherwise Escape remains native.", J, "Forms", context="web page")
        add("classic", layout, "Kasa+Space J", "open_help_search", "Read the list of Kasa commands.", J,
            "Layered commands", context="layer")
        add("classic", layout, "Kasa+2", "classic_typing_echo", "Cycle typing echo: characters, words, both or off.",
            "jaws-keystrokes", "Miscellaneous")
        add("classic", layout, "Kasa+3", "pass_through_next", "Send the next key straight to the program.", J,
            "General")
        add("classic", layout, "Kasa+Space H", "open_speech_history", "Speech history: what Kasa said recently.", J,
            "Layered commands", context="layer")
        add("classic", layout, "Kasa+Space O W", "ocr_focused",
            "Read the words in the window in front with text recognition.", J, "Layered commands (OCR)",
            context="layer")
        add("classic", layout, "Kasa+;" if lap else "NumpadPlus", "pc_cursor",
            "Follow Windows focus again (leave the review cursor).", J, "Cursors",
            context="anywhere" if lap else "anywhere except while typing in a text box")
        add("classic", layout, "Kasa+P" if lap else "NumpadMinus", "review_cursor",
            "Review cursor: explore the screen without moving focus.", J, "Cursors",
            context="anywhere" if lap else "anywhere except while typing in a text box")
        add("classic", layout, "Kasa+Z", "toggle_browse_focus",
            "Virtual cursor on or off: browse the page, or type in it.", JW, "Web: virtual cursor",
            context="web page")
        add("classic", layout, "Kasa+F6", "elements_headings", "List the page's headings.", JW, "Web: lists",
            context="web page")
        add("classic", layout, "Kasa+F7", "elements_links", "List the page's links.", JW, "Web: lists",
            context="web page")
        add("classic", layout, "Kasa+Ctrl+F", "find_text", "Find text on this web page (not the browser's own find).",
            JW, "Web: find", context="web page")
        add("classic", layout, "Kasa+F3", "classic_virtual_features", "List virtual page features, or continue a search outside browse mode.", JW, "Web: find",
            context="web page")

    # ---------------------------------------------------------------- Kasa Navigator (NVDA keys)
    for layout in LAYOUTS:
        lap = layout == "laptop"
        add("navigator", layout, "Kasa+A" if lap else "Kasa+Down", "say_all",
            "Read continuously from here until you press a key.", N, "Reading")
        add("navigator", layout, "Kasa+L" if lap else "Kasa+Up", "read_line_nvda",
            "Read the current line.", N, "Reading",
            repeat="twice: spell it; three times: spell it with words, as in alpha, bravo")
        add("navigator", layout, "Kasa+Shift+S" if lap else "Kasa+Shift+Up", "read_edit_selection",
            "Read the selected text.", N, "Reading")
        add("navigator", layout, "Kasa+Tab", "say_focus", "Say the item that has focus.", N, "Focus")
        add("navigator", layout, "Kasa+T", "read_window_title", "Say the title of the window in front.", N, "Focus",
            repeat="twice: spell it")
        add("navigator", layout, "Kasa+1", "toggle_keyboard_help",
            "Input help on or off: keys say what they do instead of doing it.", N, "General")
        add("navigator", layout, "Kasa+2", "toggle_echo_characters", "Toggle spoken typed characters.", N, "Keyboard")
        add("navigator", layout, "Kasa+3", "toggle_echo_words", "Toggle spoken typed words.", N, "Keyboard")
        add("navigator", layout, "Kasa+4", "navigator_command_feedback", "Toggle spoken command keys.", N, "Keyboard")
        add("navigator", layout, "Kasa+F2", "pass_through_next", "Send the next key straight to the program.", N,
            "General")
        add("navigator", layout, "Kasa+Space", "toggle_browse_focus", "Switch between browse mode and focus mode.", N,
            "Browse mode", context="web page")
        add("navigator", layout, "Kasa+F7", "elements_list",
            "Elements list: headings, links, landmarks and form fields, chosen by letter.", N, "Browse mode",
            context="web page")
        add("navigator", layout, "Kasa+Ctrl+F", "find_text", "Find text in the document.", N, "Browse mode",
            context="web page")
        add("navigator", layout, "Kasa+Shift+O" if lap else "Kasa+Numpad5", "report_navigator_object",
            "Say the object you are reviewing (the focus, or the object you explore with Kasa+N).", N,
            "Object navigation")
        add("navigator", layout, "Kasa+R", "ocr_focused", "Read the words in the item you are on with text recognition.",
            N, "OCR")
    # The JAWS radio-button list uses Control+modifier+A. Never replace that key with the assistant.
    add("classic", "laptop", "Kasa+Shift+A", "read_edit_selection", "Read selected text (alternate laptop key).", J, "Reading")
    add("classic", "laptop", "Kasa+Shift+Y", "review_top", "Review the top line (alternate laptop key).", J, "Reading")
    add("classic", "laptop", "Kasa+Shift+N", "review_bottom", "Review the bottom line (alternate laptop key).", J, "Reading")
    add("classic", "both", "Kasa+Ctrl+Alt+W", "chat_latest", "WhatsApp: read the newest message.", "kasa", "Kasa features")
    add("classic", "both", "Kasa+Ctrl+Alt+Shift+W", "chat_focus_messages", "WhatsApp: move focus to the newest message.", "kasa", "Kasa features")
    add("classic", "both", "Kasa+Alt+Shift+A", "assistant_summon", "Call Kasa Assistant.", "kasa", "Kasa features")
    add("navigator", "laptop", "Kasa+Ctrl+A", "assistant_summon", "Call Kasa Assistant.", "kasa", "Kasa features")
    # JAWS's list view columns, which NVDA has no key for: Navigator gets them on the same keys.
    for n, d in enumerate("1234567890", 1):
        add("navigator", "both", f"Kasa+Ctrl+{d}", f"list_column_{n}",
            f"List view: read column {n} of the item you are on.", "kasa", "Kasa features")
    # Settings for the program in front (JAWS's application settings, NVDA's configuration profiles).
    add("classic", "both", "Kasa+Ctrl+P", "app_profile",
        "Save or remove this program's own settings: rate, punctuation, volume, voice, typing echo, ducking.",
        "kasa", "Kasa features")
    # JAWS web tools whose own keys use the Windows key (Kasa never takes those): one Kasa key in every profile.
    for profile in ("classic", "navigator"):
        add(profile, "both", "Kasa+Ctrl+Shift+L", "cycle_live_regions",
            "Live regions: read all page announcements, only urgent ones, or none.", "kasa", "Kasa features")
        add(profile, "both", "Kasa+Ctrl+Shift+G", "drag_and_drop",
            "Web pointer drag: mark a visible item, then choose a verified destination; Escape cancels.", "kasa", "Kasa features")
    add("navigator", "both", "Kasa+Alt+Shift+X", "cycle_smart_navigation",
        "Smart navigation: how much of a row is read as one line.", "kasa", "Kasa features")
    # The magnifier, which JAWS leaves to ZoomText: Classic uses Kasa Standard's keys.
    if True:
        add("classic", "both", "Kasa+Alt+O", "magnifier_toggle", "Magnifier on or off (Windows Magnifier).", "kasa", "Kasa features")
        add("classic", "both", "Kasa+Alt+=", "magnifier_zoom_in", "Magnifier: zoom in.", "kasa", "Kasa features")
        add("classic", "both", "Kasa+Alt+-", "magnifier_zoom_out", "Magnifier: zoom out.", "kasa", "Kasa features")
        add("classic", "both", "Kasa+Alt+Shift+I", "magnifier_colours", "Magnifier: next colour filter.", "kasa", "Kasa features")
        add("classic", "both", "Kasa+Alt+Shift+O", "magnifier_overview", "Magnifier: overview of the whole screen.", "kasa", "Kasa features")
        add("classic", "both", "Kasa+Alt+Shift+Left", "magnifier_pan_left", "Magnifier: pan left.", "kasa", "Kasa features")
        add("classic", "both", "Kasa+Alt+Shift+Right", "magnifier_pan_right", "Magnifier: pan right.", "kasa", "Kasa features")
        add("classic", "both", "Kasa+Alt+Shift+Up", "magnifier_pan_up", "Magnifier: pan up.", "kasa", "Kasa features")
        add("classic", "both", "Kasa+Alt+Shift+Down", "magnifier_pan_down", "Magnifier: pan down.", "kasa", "Kasa features")
        add("classic", "desktop", "Kasa+M", "sync_view_braille_speech",  # laptop Kasa+M: prior character
            "Bring the magnifier and braille to where Kasa is reading.", "kasa", "Kasa features")
    add("navigator", "both", "Kasa+M", "sync_view_braille_speech",
        "Bring the magnifier and braille to where Kasa is reading.", "kasa", "Kasa features")
    # Picture tools NVDA has no key for: Navigator uses Kasa Standard's keys.
    add("navigator", "both", "Kasa+Alt+Shift+F", "describe_picture_file", "Describe the picture file selected in File Explorer.", "kasa", "Kasa features")
    add("navigator", "both", "Kasa+Alt+Shift+C", "describe_camera_picture", "Take a picture with the camera and describe it.", "kasa", "Kasa features")
    add("navigator", "both", "Kasa+Alt+Shift+R", "picture_to_word", "Recognize the text of the selected picture file and open it in Word.", "kasa", "Kasa features")
    for profile in ("classic", "navigator"):
        add(profile, "both", "Kasa+Ctrl+Alt+B", "braille_reconnect",
            "Connect a braille display you have just turned on or plugged in.", "kasa", "Kasa features")
    for profile in ("classic", "navigator"):
        add(profile, "both", "Kasa+Alt+PageDown", "remote_menu",
            "Remote help: get help from someone, help someone, or end the session.", "kasa", "Kasa features")
    add("classic", "both", "Kasa+Alt+PageUp", "remote_toggle_control",
        "Remote help: control the other computer (Kasa key and F11 comes back).", "kasa", "Kasa features")
    add("classic", "both", "Kasa+Shift+F10", "toggle_native_selection",
        "Native selection mode: select on the web page itself, so Ctrl+C copies with formatting.", "kasa", "Kasa features")
    add("classic", "both", "Kasa+Ctrl+Alt+M", "math_interact",
        "Equation on a page: navigate its exposed mathematical structure.", "kasa", "Kasa features")
    # The Kasa menu on Kasa+K in every profile (owner's request, 20 December), as well as on NVDA's Kasa+N and
    # JAWS's Kasa+J. Navigator's link destination (NVDA's own Kasa+K) moves to Kasa+Shift+K; Classic laptop keeps
    # JAWS's Kasa+K (read word) and opens the menu with Kasa+Ctrl+Shift+J, as JAWS does.
    for layout in LAYOUTS:
        add("navigator", layout, "Kasa+K", "kasa_menu", "Kasa menu: settings, tools, help, restart speech and exit.",
            "kasa", "Kasa features")
        add("navigator", layout, "Kasa+Shift+K", "link_destination", "Say where the link you are on goes.",
            "kasa", "Kasa features")
    add("classic", "desktop", "Kasa+K", "kasa_menu", "Kasa menu: settings, tools, help, restart speech and exit.",
        "kasa", "Kasa features")
    # NVDA's sound split, which JAWS has no key for: Classic keeps it on Kasa's own key.
    add("classic", "both", "Kasa+Alt+Shift+S", "cycle_sound_split",
        "Sound split: Kasa in one ear and other programs in the other, or off.", "kasa", "Kasa features")
    for layout in LAYOUTS:
        add("classic", layout, "Kasa+Space C", "view_clipboard", "Clipboard text in the review viewer.", J, "Layered commands")
        add("classic", layout, "Kasa+Space T", "classic_table_layer", "Open the table navigation layer.", J, "Tables")
        add("classic", layout, "Kasa+Shift+Down", "read_edit_selection", "Read selected text.", J, "Reading")
        add("classic", layout, "Kasa+8", "open_settings",
            "Open Kasa settings (requested Kasa shortcut).", "kasa", "Kasa features")
        add("classic", layout, "Kasa+Alt+8", "mouse_left_click",
            "Click the left mouse button (alternate Kasa shortcut).", "kasa", "Kasa features")
        add("classic", layout, "Kasa+F2", "open_settings", "Open Kasa settings and tools.", J, "General")
        add("navigator", layout, "Kasa+F1", "open_getting_started", "Open Kasa Academy.", "kasa", "Help")
        add("navigator", layout, "Kasa+Shift+F1", "open_help_search", "Read the list of Kasa commands.", "kasa", "Help")
        add("navigator", layout, "Kasa+Ctrl+C", "save_profile_settings", "Save current Kasa settings.", N, "Configuration")
        # Navigator keeps Kasa+Ctrl+V for speech settings, as NVDA does, so the version key moves here instead of
        # being left unreachable in this profile (owner, 24 December).
        add("navigator", layout, "Kasa+Ctrl+Shift+V", "app_version",
            "Version of the program in front (press twice quickly for Kasa's own version).", N, "Configuration")
    return r


_STATUS = {"app": "app owned", "todo": "needs capability", "product": "product specific"}
_STATUS_WORDS = {"app owned": "Windows or the program handles this key; Kasa lets it through.",
                 "needs capability": "Kasa cannot do this yet.",
                 "product specific": "This belongs to the other screen reader itself; Kasa has no such tool."}
# Kasa's own words for actions that have no Kasa Standard key to borrow a description from.
_WORDS = {"classic_restrict_review": "Toggle Classic review cursor restriction to the current window.",
          "select_speech_language": "Choose an installed language voice of the current synthesizer.",
          "classic_touch_cursor": "Touch-style keyboard review in the current window.",
          "hover_browse_item": "Move the mouse over the current visible mouse-over element without clicking.",
          "read_window": "Read the window from the top: a page from its start, a dialog's text.",
          "read_clipboard": "Say the text on the clipboard.",
          "classic_skim_read": "Read the opening line of each paragraph and headings in browse mode.",
          "ocr_selected_control": "Recognize the focused control locally, without clicking.",
          "ocr_entire_screen": "Recognize text on all monitors locally, without clicking.",
          "cancel_recognition": "Cancel local screen or PDF recognition and discard late results.",
          "cycle_mouse_echo_unit": "Cycle the mouse echo between character, word, line and paragraph.",
          "copy_last_spoken": "Copy the last thing Kasa said to the clipboard.",
          "refresh_browse": "Build the page view again, to catch what changed.",
          "elements_buttons": "List the page's buttons.", "elements_fields": "List the page's form fields.",
          "nav_parent": "Review the object that holds this one.", "nav_child": "Review the first object inside.",
          "nav_next": "Review the next object.", "nav_previous": "Review the previous object.",
          "nav_activate": "Activate the object you are reviewing.",
          "read_line_nvda": "Read the current line.", "report_navigator_object": "Say the object you are reviewing.",
          "pc_cursor": "Follow Windows focus again.", "review_cursor": "Review cursor: explore without moving focus.",
          "elements_headings": "List the page's headings.", "elements_links": "List the page's links."}
_BUILTIN_WORDS = {"math_navigation": "In equation review: arrows and Home/End move across mathematical parts; numbers enter children, Space repeats and Escape leaves.",
                  "classic_table": "Classic table command (in browser tables or table layer help).",
                  "marker_return": "In browse mode: go back to the temporary PlaceMarker set with Ctrl+Windows+K.",
                  "touch_keys": "In touch-style review: Left and Right move by object or by the type chosen with Page Up and Page Down; Ctrl+Home and Ctrl+End go to the first and last object; Up and Down go to parent and child.",
                  "stop_speech": "Stop speech.", "pause_speech": "Pause or resume speech.",
                  "quick_nav": "Browse mode letter: move to the next element of this kind (Shift: previous).",
                  "table_cells": "Move between table cells.", "activate": "Activate the item you are on.",
                  "leave_focus_mode": "Leave focus mode and go back to browsing.",
                  "select_element": "Select element: copy the whole element you are on in browse mode.",
                  "say_all_steer": "During say all on a page: Left and Right go back or forward a paragraph, "
                                   "Up and Down make the voice faster or slower; reading carries on."}


def bindable(gesture: str) -> bool:
    """Kasa takes a key from the program only with its own modifier, or on the number pad (outside text boxes)."""
    if not gesture or " to " in gesture:
        return False
    first = gesture.split(" ")[0].lower()
    return (first.startswith("kasa+") or
            (first.split("+")[-1].startswith("numpad") and "kasa+" not in first)
            or first in {"ctrl+alt+pageup", "ctrl+alt+pagedown", "ctrl+alt+win+pageup", "ctrl+alt+win+pagedown", "ctrl+win+8", "ctrl+win+9", "alt+delete"})


def _where(section: str) -> str:
    if section in ("Web", "Quick keys", "Forms", "Browse mode", "Single letters", "Elements", "Frames"):
        return "web page"
    if section in ("Tables", "Excel and Word"):
        return "tables"
    return "anywhere"


def _catalog_rows(hand: List[Row]) -> List[Row]:
    from .input_manager import InputManager
    from .keyboard_catalog import JAWS, NVDA, kasa_gesture
    standard = {}
    for b in InputManager().bindings.values():
        standard.setdefault(b.command, b.description)
    taken = {(r.profile, layout, r.gesture.lower()) for r in hand
             for layout in (LAYOUTS if r.layout == "both" else (r.layout,))}
    out: List[Row] = []
    for profile, source, entries in (("classic", "jaws-keystrokes", JAWS), ("navigator", "nvda-userguide", NVDA)):
        for section, name, desk, lap, action in entries:
            for layout, ref in (("desktop", desk), ("laptop", lap)):
                gesture = kasa_gesture(ref) or ref
                if (profile, layout, gesture.lower()) in taken:
                    continue
                taken.add((profile, layout, gesture.lower()))
                if action in _STATUS:
                    status, command, words = _STATUS[action], "", f"{name}: {_STATUS_WORDS[_STATUS[action]]}"
                elif action.startswith("builtin:"):
                    status, command, words = "implemented", action, _BUILTIN_WORDS[action[8:]]
                    if action == "builtin:classic_table":
                        words = f"{name}: {words}"
                elif bindable(gesture):
                    status, command = "implemented", action
                    words = _WORDS.get(action) or standard.get(action) or name
                    words = words if words.endswith(".") else words + "."
                elif gesture.split("+")[-1] in ("Left", "Right", "Up", "Down", "Home", "End"):
                    # Plain arrows and Home or End: Windows moves the caret and Kasa reads where it lands.
                    status, command = "app owned", ""
                    words = f"{name}: Windows moves the caret and Kasa reads where it lands."
                else:
                    # Kasa has the action on its own key, but does not take this key from Windows or the program.
                    alternatives = {
                        "drag_and_drop": "Kasa+Ctrl+Shift+G (verified visible pointer drag, not every ARIA implementation)",
                        "cycle_live_regions": "Kasa+Ctrl+Shift+L",
                        "select_speech_language": "Kasa+Ctrl+Alt+L",
                    }
                    if action in alternatives:
                        status, command = "alternative key", action
                        words = f"{name}: use {alternatives[action]}. This Windows key is not taken."
                    else:
                        status, command = "needs capability", action
                        words = f"{name}: this reference key is not taken."
                out.append(Row(profile, layout, gesture, command, words, source, section, status=status,
                               context=_where(section), test="test_keyboard_profiles.TestCatalogue"))
    return out


_HAND = _rows()
ROWS: List[Row] = _HAND + _catalog_rows(_HAND)


def _layers() -> Tuple[Dict[str, Dict[str, str]], Dict[Tuple[str, str], str]]:
    """Layered sequences, from the rows: the first key opens a layer, the next keys choose."""
    layers: Dict[str, Dict[str, str]] = {}
    openers: Dict[Tuple[str, str], str] = {}
    for r in ROWS:
        steps = r.gesture.split(" ")
        if len(steps) < 2 or r.status != "implemented" or r.command.startswith("builtin:") or not bindable(r.gesture):
            continue
        name = f"{r.profile}.{steps[0].lower().replace('kasa+', '')}"
        openers[(r.profile, steps[0].lower())] = name
        for key in steps[1:-1]:
            layers.setdefault(name, {})[key.lower()] = f"layer:{name}.{key.lower()}"
            name = f"{name}.{key.lower()}"
        layers.setdefault(name, {}).setdefault(steps[-1].lower(), r.command)
    # JAWS table mode is persistent until Escape, not a one-key sequence.
    for name in tuple(layers):
        if name == "classic.space":
            layers[name]["t"] = "layer:classic.table"
    layers["classic.table"] = {
        "up": "table_move_up", "down": "table_move_down", "left": "table_move_left", "right": "table_move_right",
        "home": "table_first_column", "end": "table_last_column",
        "ctrl+left": "table_first_column", "ctrl+right": "table_last_column",
        "ctrl+up": "table_first_row", "ctrl+down": "table_last_row",
        "ctrl+home": "table_first_cell", "ctrl+end": "table_last_cell",
        "numpad5": "table_current", "shift+up": "read_row", "shift+numpad5": "read_column",
        "ctrl+enter": "table_next", "ctrl+shift+enter": "table_previous",
    }
    return layers, openers


# Layered sequences: the first key opens a layer, the next key chooses (Escape or any other key closes it).
LAYERS, LAYER_OPENERS = _layers()

# Browse mode letters that differ from Kasa Standard (JAWS: A radio buttons, R regions; NVDA matches Standard).
QUICK_NAV_CHANGES: Dict[str, Dict[str, Tuple[str, Optional[int]]]] = {
    "classic": {"a": ("radio button", None), "r": ("landmark", None), "d": ("different", None),
                "s": ("same", None), "o": ("article", None), "q": ("main", None), "'": ("tab control", None),
                "-": ("separator", None), "k": ("session PlaceMarker", None),
                "j": ("jump to line", None), "z": ("division", None),
                "/": ("clickable", None), ";": ("mouse over", None),
                ",": ("unsupported Container quick key", None), "shift+,": ("element", None),
                "shift+.": ("element", None), "f8": ("select element", None),
                **{str(n): ("session PlaceMarker", None) for n in (7, 8, 9, 0)}},
    "navigator": {"a": ("annotation", None), "w": ("spelling error", None)},
}


def rows_for(profile: str, layout: str) -> List[Row]:
    return [r for r in ROWS if r.profile == profile and r.layout in (layout, "both")]


def bindings_for(profile: str, layout: str) -> List[Tuple[str, str, str]]:
    """(gesture, command, description) of the shortcuts a profile adds or changes; empty for Kasa Standard.
    Layered sequences appear as their first key, opening the layer."""
    out: List[Tuple[str, str, str]] = []
    seen = set()
    for row in rows_for(profile, layout):
        if row.status != "implemented":
            if (" " not in row.gesture and row.gesture.lower().startswith("kasa+")
                    and "win+" not in row.gesture.lower() and bindable(row.gesture)):
                key = row.gesture.lower()
                if key not in seen:
                    seen.add(key)
                    out.append((row.gesture, "profile_unavailable", row.description))
            continue
        if row.command.startswith("builtin:") or not bindable(row.gesture):
            continue
        first, *rest = row.gesture.split(" ")
        if rest:
            opener = LAYER_OPENERS.get((profile, first.lower()))
            if opener and first.lower() not in seen:
                seen.add(first.lower())
                out.append((first, "layer:" + opener, "Opens layered commands: press a letter next."))
            continue
        if row.gesture.lower() in seen:
            continue  # the first row for a key wins (the starter rows come first)
        out.append((row.gesture, row.command, row.description))
        seen.add(row.gesture.lower())
    return out


def announcement(profile: str, layout: str, modifier: str) -> str:
    name = PROFILES[profile][0]
    if profile == "standard":
        return f"{name}. {MODIFIERS.get(modifier, 'Caps Lock and Insert modifiers')}."
    return f"{name}, {layout.capitalize()} layout, {MODIFIERS.get(modifier, modifier)}."


def coverage(rows: Iterable[Row] = ROWS) -> Dict[Tuple[str, str], Dict[str, int]]:
    """Counts by profile and layout, and by status: the coverage report."""
    out: Dict[Tuple[str, str], Dict[str, int]] = {}
    for r in rows:
        for layout in (LAYOUTS if r.layout == "both" else (r.layout,)):
            counts = out.setdefault((r.profile, layout), {})
            counts[r.status] = counts.get(r.status, 0) + 1
    return out
