"""Choices made in the installer (like NVDA's and JAWS's setup screens), applied to Kasa's settings.

The installer writes them to setup_choices.ini beside KasaScreenReader.exe. Kasa reads that file when it starts
and applies a choice only when it differs from what was applied last time, so an update (which writes the same
file again) never undoes a change you made later inside Kasa.
"""
from __future__ import annotations

import configparser
from pathlib import Path
from typing import Dict, Optional

#: ini key -> (settings field, how to read the value)
FIELDS = {
    "kasa_keys": ("kasa_keys", str),
    "keyboard_profile": ("keyboard_profile", str),
    "check_updates": ("check_updates", lambda v: v == "1"),
    "community_ai": ("community_ai", lambda v: v == "1"),
    "describe_pictures": ("auto_describe_images", lambda v: v == "1"),
    "start_at_sign_in": ("start_at_sign_in", lambda v: v == "1"),
    "speak_emoji": ("speak_emoji", lambda v: v == "1"),
    "share_diagnostics": ("share_diagnostics", lambda v: v == "1"),
}
KEY_CHOICES = {"capslock", "insert", "capslock,insert"}
PROFILE_CHOICES = {"standard", "classic", "navigator"}


def read(path: Path) -> Dict[str, str]:
    cp = configparser.ConfigParser()
    try:
        cp.read(path, encoding="utf-8")
    except (configparser.Error, OSError):
        return {}
    if not cp.has_section("choices"):
        return {}
    return {k: v.strip() for k, v in cp.items("choices") if k in FIELDS}


def apply(settings, choices: Dict[str, str]) -> Dict[str, object]:
    """Apply the installer's choices that changed since last time. Returns what was changed."""
    last: Dict[str, str] = dict(getattr(settings, "setup_applied", {}) or {})
    changed: Dict[str, object] = {}
    for key, raw in choices.items():
        if last.get(key) == raw:
            continue  # the same as last install: keep whatever you set inside Kasa since
        field, convert = FIELDS[key]
        if key == "kasa_keys" and raw not in KEY_CHOICES:
            continue
        if key == "keyboard_profile" and raw not in PROFILE_CHOICES:
            continue
        value = convert(raw)
        setattr(settings, field, value)
        changed[field] = value
        last[key] = raw
    settings.setup_applied = last
    return changed


def apply_from(exe_dir: Path, settings) -> Optional[Dict[str, object]]:
    path = exe_dir / "setup_choices.ini"
    if not path.exists():
        return None
    return apply(settings, read(path))
