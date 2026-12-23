"""Kasa add-ons: small data files that teach Kasa about one program, without changing Kasa itself.

An add-on is a JSON file in %APPDATA%\\KasaScreenReader\\app_addons (name ends with .kasa.json). It holds only
data, never program code, so it cannot run anything, read your files or send anything anywhere: anyone can
write one for the app they know (a school's records program, a bank's desktop app), and it is safe to share.

    {
      "name": "Better labels for My Shop",
      "version": "1.0",
      "author": "Tech Vision",
      "apps": ["myshop"],
      "labels": [
        {"automation_id": "btnSave", "say": "Save sale"},
        {"name": "Button 12", "say": "Print receipt"},
        {"name_pattern": "^img_\\\\d+$", "say": "Product picture"}
      ],
      "silence": [
        {"name_pattern": "^Advertisement"}
      ]
    }

"apps" are program names without .exe. A label rule renames the focused control; a silence rule keeps Kasa
quiet on it. Rules match the automation id, the exact name, or a short pattern. The first match wins.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

MAX_FILE_BYTES = 128 * 1024
MAX_RULES = 500
MAX_PATTERN = 200
MAX_MATCH_INPUT = 4096  # a pattern never runs against more than this many characters of a name
# Catastrophic backtracking (a "ReDoS": a short pattern that can freeze Kasa for minutes on some names) needs a
# quantifier applied to a GROUP, e.g. (a+)+, (ab)*, (a|b)+, (.*)*. A quantifier on a single character or class
# (a+, \d*, .*, [x-z]{2,5}) runs in linear time and is safe. So add-ons may not put *, + or {...} right after a
# ")". An optional group ")?" is bounded and allowed. This forbids the whole catastrophic class without having
# to run an untrusted pattern to time it.
_GROUP_REPEAT = re.compile(r"\)[*+]|\)\{")
_NESTED_REPEAT = re.compile(r"[*+]\s*[*+]|[*+]\{")  # a+*, a*+, a+{2}: a repeat straight after a repeat


@dataclass
class Rule:
    automation_id: Optional[str] = None
    name: Optional[str] = None
    pattern: Optional["re.Pattern[str]"] = None
    say: Optional[str] = None   # None for a silence rule

    def matches(self, automation_id: str, name: str) -> bool:
        if self.automation_id is not None:
            return automation_id == self.automation_id
        if self.name is not None:
            return name == self.name
        return bool(self.pattern and self.pattern.search((name or "")[:MAX_MATCH_INPUT]))


@dataclass
class AppAddon:
    name: str
    version: str
    author: str
    apps: Tuple[str, ...]
    labels: List[Rule] = field(default_factory=list)
    silence: List[Rule] = field(default_factory=list)


class AddonError(ValueError):
    pass


def addon_folder() -> Path:
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return Path(base) / "KasaScreenReader" / "app_addons"


def _text(value, what: str, limit: int = 200) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise AddonError(f"{what} must be text of 1 to {limit} characters")
    return value.strip()


def _rule(data, silence: bool) -> Rule:
    if not isinstance(data, dict):
        raise AddonError("each rule must be an object")
    keys = [k for k in ("automation_id", "name", "name_pattern") if k in data]
    if len(keys) != 1:
        raise AddonError("each rule needs exactly one of automation_id, name or name_pattern")
    rule = Rule()
    if keys[0] == "automation_id":
        rule.automation_id = _text(data["automation_id"], "automation_id")
    elif keys[0] == "name":
        rule.name = _text(data["name"], "name", 400)
    else:
        source = _text(data["name_pattern"], "name_pattern", MAX_PATTERN)
        if _GROUP_REPEAT.search(source) or _NESTED_REPEAT.search(source):
            raise AddonError("name_pattern repeats a group (such as \"(ab)+\" or \"(a+)+\"), which can freeze "
                             "Kasa; repeat a single character or class instead, such as \"\\d+\" or \".*\"")
        try:
            rule.pattern = re.compile(source, re.IGNORECASE)
        except re.error as exc:
            raise AddonError(f"name_pattern is not valid: {exc}") from None
    if not silence:
        rule.say = _text(data.get("say"), "say", 300)
    return rule


def parse_addon(raw: str) -> AppAddon:
    """Check one add-on file. Anything unexpected is refused with a reason, never half-loaded."""
    if len(raw.encode("utf-8")) > MAX_FILE_BYTES:
        raise AddonError("the file is too large")
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise AddonError(f"not valid JSON: {exc}") from None
    if not isinstance(data, dict):
        raise AddonError("the file must be one JSON object")
    allowed = {"name", "version", "author", "apps", "labels", "silence", "description"}
    unknown = set(data) - allowed
    if unknown:
        raise AddonError("unknown field: " + ", ".join(sorted(unknown)))
    apps = data.get("apps")
    if not isinstance(apps, list) or not apps or not all(isinstance(a, str) and a.strip() for a in apps):
        raise AddonError("apps must list at least one program name")
    labels, silence = data.get("labels", []), data.get("silence", [])
    if not isinstance(labels, list) or not isinstance(silence, list):
        raise AddonError("labels and silence must be lists")
    if len(labels) + len(silence) > MAX_RULES:
        raise AddonError(f"at most {MAX_RULES} rules")
    return AppAddon(
        name=_text(data.get("name"), "name"),
        version=_text(str(data.get("version", "1.0")), "version", 40),
        author=_text(str(data.get("author", "unknown")), "author"),
        apps=tuple(a.strip().casefold().removesuffix(".exe") for a in apps),
        labels=[_rule(r, False) for r in labels],
        silence=[_rule(r, True) for r in silence],
    )


class AddonSet:
    """All add-ons that loaded, by program."""

    def __init__(self, addons: List[AppAddon] = ()) -> None:
        self.addons = list(addons)
        self.by_app: Dict[str, List[AppAddon]] = {}
        for addon in self.addons:
            for app in addon.apps:
                self.by_app.setdefault(app, []).append(addon)

    def apply(self, app: str, automation_id: str, name: str) -> Tuple[bool, Optional[str]]:
        """(silent, new name). New name is None when no label rule matched."""
        for addon in self.by_app.get((app or "").casefold().removesuffix(".exe"), ()):
            if any(rule.matches(automation_id or "", name or "") for rule in addon.silence):
                return True, None
            for rule in addon.labels:
                if rule.matches(automation_id or "", name or ""):
                    return False, rule.say
        return False, None


def load_addons(folder: Optional[Path] = None) -> Tuple[AddonSet, List[str]]:
    """(the add-ons that loaded, one line per file that did not: name and reason)."""
    folder = folder or addon_folder()
    loaded, problems = [], []
    if not folder.is_dir():
        return AddonSet(), problems
    for path in sorted(folder.glob("*.kasa.json"))[:100]:
        try:
            loaded.append(parse_addon(path.read_text(encoding="utf-8")))
        except (OSError, UnicodeDecodeError, AddonError) as exc:
            problems.append(f"{path.name}: {exc}")
    return AddonSet(loaded), problems
