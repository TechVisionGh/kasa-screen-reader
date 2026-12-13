"""An accessible editor for VirtualDJ keyboard mappings.

VirtualDJ's own mapper window is drawn by VirtualDJ and cannot be read by a screen reader. The mappings are kept
in a small XML file in VirtualDJ's "Mappers" folder:

    <mapper device="KEYBOARD" ...>
      <map value="SPACE" action="play_pause" />
    </mapper>

Kasa lists them, lets you add, change or remove one, and keeps a backup copy of the file first (".kasa-backup"),
so any change can be undone by restoring it. VirtualDJ reads the file when it starts, and may write its own copy
when it closes, so the runtime asks you to close VirtualDJ before saving. Pure logic, no Windows needed.
"""
from __future__ import annotations

import os
import xml.etree.ElementTree as ET
from typing import List, Optional, Tuple

Mapping = Tuple[str, str]  # (key, VDJScript action)

#: Common actions offered in a list, so nobody has to remember VDJScript. (label, action)
COMMON_ACTIONS: List[Tuple[str, str]] = [
    ("Play or pause the selected deck", "play_pause"),
    ("Cue", "cue"),
    ("Sync to the other deck", "sync"),
    ("Load the selected track", "load"),
    ("Load the selected track to deck 1", "deck 1 load"),
    ("Load the selected track to deck 2", "deck 2 load"),
    ("Pitch up a little", "pitch +0.1%"),
    ("Pitch down a little", "pitch -0.1%"),
    ("Nudge forward while held", "pitch_bend +3%"),
    ("Nudge back while held", "pitch_bend -3%"),
    ("Headphones on or off for this deck", "pfl"),
    ("Crossfader to the left", "crossfader 0%"),
    ("Crossfader to the middle", "crossfader 50%"),
    ("Crossfader to the right", "crossfader 100%"),
    ("Loop 4 beats", "loop 4"),
    ("Exit the loop", "loop_exit"),
    ("Hot cue 1", "hot_cue 1"),
    ("Hot cue 2", "hot_cue 2"),
    ("Key lock on or off", "key_lock"),
    ("Start or stop recording", "record"),
    ("Mix to the next track now (Automix)", "mix_now"),
]

KEY_NAMES = ("SPACE ENTER TAB ESCAPE BACKSPACE UP DOWN LEFT RIGHT HOME END PAGEUP PAGEDOWN INSERT DELETE "
             + " ".join(f"F{i}" for i in range(1, 13))).split()


def find_mapper_files(homes: List[str]) -> List[str]:
    """Keyboard mapping files in each VirtualDJ home folder's Mappers folder."""
    found: List[str] = []
    for home in homes:
        folder = os.path.join(home, "Mappers")
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            continue
        for name in names:
            path = os.path.join(folder, name)
            if not name.lower().endswith(".xml") or path in found:
                continue
            if "keyboard" in name.lower() or is_keyboard_mapper(_read(path)):
                found.append(path)
    return found


def _read(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read(200_000)
    except OSError:
        return ""


def is_keyboard_mapper(text: str) -> bool:
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return False
    return root.tag.lower() == "mapper" and "keyboard" in (root.get("device") or "").lower()


def normalise_key(key: str) -> str:
    """"ctrl + space" -> "CTRL+SPACE" (VirtualDJ's style)."""
    parts = [p.strip().upper() for p in (key or "").replace(" ", "").split("+") if p.strip()]
    alias = {"CONTROL": "CTRL", "RETURN": "ENTER", "ESC": "ESCAPE", "DEL": "DELETE", "PGUP": "PAGEUP",
             "PGDN": "PAGEDOWN", "PAGE_UP": "PAGEUP", "PAGE_DOWN": "PAGEDOWN"}
    return "+".join(alias.get(p, p) for p in parts)


def read_mappings(text: str) -> List[Mapping]:
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return []
    return [(m.get("value") or "", m.get("action") or "") for m in root.iter("map") if m.get("value")]


def set_mapping(text: str, key: str, action: str) -> str:
    """Add the key, or change its action if it is already mapped. Other lines are kept as they are."""
    key = normalise_key(key)
    root = ET.fromstring(text)
    for m in root.iter("map"):
        if normalise_key(m.get("value") or "") == key:
            m.set("action", action)
            break
    else:
        el = ET.SubElement(root, "map")
        el.set("value", key)
        el.set("action", action)
    ET.indent(root, space=" ")
    return ET.tostring(root, encoding="unicode") + "\n"


def remove_mapping(text: str, key: str) -> Tuple[str, bool]:
    key = normalise_key(key)
    root = ET.fromstring(text)
    for m in list(root.iter("map")):
        if normalise_key(m.get("value") or "") == key:
            root.remove(m)
            ET.indent(root, space=" ")
            return ET.tostring(root, encoding="unicode") + "\n", True
    return text, False


def conflict(mappings: List[Mapping], key: str) -> Optional[str]:
    """The action already on this key, if any (said before you replace it)."""
    k = normalise_key(key)
    for value, action in mappings:
        if normalise_key(value) == k:
            return action
    return None


def lines(mappings: List[Mapping]) -> List[str]:
    out = ["Add or change a key", "Remove a key", "Undo my last change (restore the backup)"]
    out += [f"{value}: {action}" for value, action in mappings]
    out.append("Close")
    return out


def save(path: str, text: str) -> str:
    """Write the file, keeping the previous version as <file>.kasa-backup. Returns the backup path."""
    backup = path + ".kasa-backup"
    old = _read(path)
    if old:
        with open(backup, "w", encoding="utf-8") as f:
            f.write(old)
    tmp = path + ".kasa-tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)
    return backup


def restore(path: str) -> bool:
    backup = path + ".kasa-backup"
    if not os.path.exists(backup):
        return False
    os.replace(backup, path)
    return True
