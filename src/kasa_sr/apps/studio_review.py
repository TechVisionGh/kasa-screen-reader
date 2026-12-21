"""Read-only review of controls a supported studio application exposes through UI Automation.

No inferred mixer values, simulated clicks, shortcuts or background polling. This is a
snapshot of the foreground window, not a complete DAW project or an audio-engine bridge.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import re

# UIA ControlType IDs. Keep labels even for unsupported custom controls, but do not
# interpret their names as a state or write to any property.
ROLES = {
    50000: "button", 50002: "check box", 50003: "combo box", 50004: "edit",
    50007: "list item", 50011: "menu item", 50012: "progress bar",
    50013: "radio button", 50015: "slider", 50016: "spin button",
    50019: "tab", 50020: "text", 50024: "tree item",
    50025: "custom control", 50029: "row", 50031: "split button",
    50035: "column header", 50036: "table",
}
CONTAINERS = {50008, 50009, 50010, 50018, 50023, 50026, 50028, 50032, 50033, 50036}
MAX_NODES = 1000
MAX_ITEMS = 160
MAX_DEPTH = 32
SECTIONS = ("Tracks and channels", "Mixer and effects", "Transport and timeline", "Other controls")
SECTION_KEYS = dict(zip("tmro", SECTIONS))


def clean(value) -> str:
    return " ".join(value.split())[:160] if isinstance(value, str) else ""


def section_for(name: str, context: tuple[str, ...]) -> str:
    """Categories are navigation aids only. Never turn an ambiguous label into a control name."""
    words = " ".join((*context, name)).casefold()
    if re.search(r"\b(play|stop|record|cycle|metronome|tempo|transport|locator|playhead|timecode|timeline|position)\b", words):
        # A track's Record Enable is not the transport's Record control.
        if not re.search(r"\b(record enable|record arm|record ready|track|channel)\b", words):
            return SECTIONS[2]
    if re.search(r"\b(mixconsole|mixer|fader|pan|panning|volume|gain|mute|solo|routing|inserts?|sends?|eq|"
                 r"equalizer|effect|effects|plugin|plug-in|channel settings|monitor|record enable|record arm)\b", words):
        return SECTIONS[1]
    if re.search(r"\b(track|tracks|channel|channels|inspector)\b", words):
        return SECTIONS[0]
    if re.search(r"\b(transport|timeline|locator|tempo|playhead|timecode|play|stop|record)\b", words):
        return SECTIONS[2]
    return SECTIONS[3]


def value_text(value, numeric) -> str:
    if isinstance(value, str) and clean(value):
        return clean(value)
    if type(numeric) in (int, float) and math.isfinite(numeric):
        return format(numeric, ".8g")
    return ""


@dataclass(frozen=True)
class ReviewItem:
    key: tuple[int, ...]
    role: int
    name: str
    context: tuple[str, ...] = ()
    value: str = ""
    toggle: int | None = None
    selected: bool | None = None
    enabled: bool = False
    focusable: bool = False
    focused: bool = False

    @property
    def section(self) -> str:
        return section_for(self.name, self.context)

    def speech(self) -> str:
        label = self.name or f"Unnamed {ROLES.get(self.role, 'control')}"
        parts = [self.section, *self.context, label]
        if self.name:
            parts.append(ROLES.get(self.role, "control"))
        if self.value and self.value.casefold() != label.casefold():
            parts.append(self.value)
        # Zero is only supplied when the provider explicitly supplies ToggleState.
        state = {0: "not checked", 1: "checked", 2: "mixed"}.get(self.toggle)
        if state:
            parts.append(state)
        if self.selected is True:
            parts.append("selected")
        if self.focused:
            parts.append("focused")
        if not self.enabled:
            parts.append("unavailable")
        elif not self.focusable:
            parts.append("review only")
        return ", ".join(parts)

    @property
    def can_focus(self) -> bool:
        return bool(self.key and self.enabled and self.focusable and self.name)

    def same_control(self, other: ReviewItem) -> bool:
        return (bool(self.key) and self.key == other.key and self.role == other.role
                and self.name == other.name and self.context == other.context)


def ordered(items):
    """Preserve document order within each section; do not deduplicate identically named tracks."""
    return sorted(items, key=lambda item: SECTIONS.index(item.section))
