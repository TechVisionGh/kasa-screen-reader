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
# Unlike ordinary setup options, this default is only for a genuinely new user profile.
FIRST_RUN_VOICE = "first_run_speech_driver"
KEY_CHOICES = {"capslock", "insert", "capslock,insert"}
PROFILE_CHOICES = {"standard", "classic", "navigator"}


def read(path: Path) -> Dict[str, str]:
    cp = configparser.ConfigParser()
    try:
        raw = path.read_bytes()
        # Inno Setup can leave UTF-16 or UTF-8 BOMs in an INI on Windows.
        cp.read_string(raw.decode("utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff"))
                                  else "utf-8-sig"))
    except (configparser.Error, OSError, UnicodeError):
        return {}
    if not cp.has_section("choices"):
        return {}
    return {k: v.strip() for k, v in cp.items("choices") if k in FIELDS or k == FIRST_RUN_VOICE}


def apply(settings, choices: Dict[str, str], *, fresh_profile: bool = False) -> Dict[str, object]:
    """Apply the installer's choices that changed since last time. Returns what was changed."""
    last: Dict[str, str] = dict(getattr(settings, "setup_applied", {}) or {})
    changed: Dict[str, object] = {}
    for key, raw in choices.items():
        if key == FIRST_RUN_VOICE:
            if (fresh_profile and not getattr(settings, "welcomed", False)
                    and raw == "eloquence" and last.get(key) != raw):
                settings.speech_driver = "eloquence"
                settings.system_voice = "Reed"
                changed["speech_driver"] = "eloquence"
                changed["system_voice"] = "Reed"
                last[key] = raw
            continue  # no installer default may replace a saved voice on an upgrade or reinstall
        if key not in FIELDS:
            continue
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


def apply_from(exe_dir: Path, settings, *, fresh_profile: Optional[bool] = None) -> Optional[Dict[str, object]]:
    path = exe_dir / "setup_choices.ini"
    if not path.exists():
        return None
    choices = read(path)
    if fresh_profile is None and FIRST_RUN_VOICE in choices:
        from .settings import default_config_dir
        fresh_profile = not (default_config_dir() / "settings.json").exists()
    return apply(settings, choices, fresh_profile=bool(fresh_profile))
