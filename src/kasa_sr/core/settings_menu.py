"""Kasa settings (Kasa+Ctrl+S), and the first-run questions, as lists you move through with the arrows.

Each line says a setting and its value ("Start Kasa when I sign in: on"); Enter changes it and the list comes
back with your place kept; Escape closes. Pure logic here, tested without Windows; the boxes are the runtime's."""
from __future__ import annotations

from typing import List, Optional, Tuple

# (setting name, label). Booleans are switched on and off; "layout" and "rate" have their own choices.
SWITCHES: List[Tuple[str, str]] = [
    ("start_at_sign_in", "Start Kasa when I sign in to Windows"),
    ("mouse_reading", "Read what is under the mouse"),
    ("usage_hints", "Usage hints, like Press Enter to open"),
    ("auto_describe_images", "Describe pictures automatically"),
    ("speak_emoji", "Read emoji by name"),
    ("echo_characters", "Speak each typed character"),
    ("echo_words", "Speak each typed word"),
    ("say_cap_before_capitals", "Say cap before capital letters"),
    ("raise_pitch_for_capitals", "Raise pitch for capital letters"),
    ("read_notifications", "Read notifications"),
    ("whatsapp_enter_replies", "WhatsApp: Enter on a message replies"),
    ("focus_mode_sounds", "Play sounds for typing and browse modes"),
    ("focus_mode_on_focus", "Start typing when the cursor lands in a text box"),
    ("speak_on_unlock", "Say Kasa is ready after you unlock the computer"),
    ("check_updates", "Look for updates (always asks before installing)"),
    ("offline_assistant", "Allow microphone for Kasa Assistant on request"),
    ("assistant_wake_phrase", "Listen for Hello Assistant or Hello Kasa"),
    ("natural_assistant_voice", "Kasa Assistant speaks with a natural female voice (one-time download)"),
    ("natural_listening", "Kasa Assistant understands speech with an accurate offline recognizer (one-time download)"),
    ("share_diagnostics", "Share a health summary with the Kasa team"),
]

LAYOUTS = {
    "desktop": ("Desktop keyboard: Insert or CapsLock is the Kasa key", "capslock,insert"),
    "laptop": ("Laptop keyboard: CapsLock is the Kasa key", "capslock"),
    "insert": ("Insert is the only Kasa key", "insert"),
}
LAYOUT_LINE = "Keyboard layout"
VDJ_LINE = "VirtualDJ connection"
CLOSE = "Close settings"


def layout_of(kasa_keys: str) -> str:
    keys = {k.strip() for k in (kasa_keys or "").split(",") if k.strip()}
    if keys == {"capslock"}:
        return "laptop"
    if keys == {"insert"}:
        return "insert"
    return "desktop"


def lines(settings) -> List[str]:
    choice = layout_of(getattr(settings, "kasa_keys", ""))
    labels = {"desktop": "Caps Lock and Insert", "laptop": "Caps Lock only", "insert": "Insert only"}
    out = [f"{LAYOUT_LINE}: {labels[choice]}"]
    for key, label in SWITCHES:
        if hasattr(settings, key):
            out.append(f"{label}: {'on' if getattr(settings, key) else 'off'}")
    if hasattr(settings, "vdj_port"):
        out.append(f"{VDJ_LINE}: port {settings.vdj_port}")
    out.append(CLOSE)
    return out


def choose(settings, line: str) -> Optional[str]:
    """Apply the change for the chosen line. Returns the setting changed, "layout", or None (close)."""
    if not line or line == CLOSE:
        return None
    if line.startswith(LAYOUT_LINE):
        return "layout"
    if line.startswith(VDJ_LINE):
        return "virtualdj"  # the runtime asks for the port and password in their own boxes
    for key, label in SWITCHES:
        if line.startswith(label + ":") and hasattr(settings, key):
            setattr(settings, key, not getattr(settings, key))
            if key == "mouse_reading" and hasattr(settings, "mouse_tracking"):
                settings.mouse_tracking = settings.mouse_reading
            return key
    return None


def index_of(all_lines: List[str], changed: Optional[str]) -> int:
    """Where your place is after a change (the list is rebuilt with new values)."""
    if changed == "layout":
        return 0
    if changed == "virtualdj":
        return next((j for j, ln in enumerate(all_lines) if ln.startswith(VDJ_LINE)), 0)
    for i, (key, label) in enumerate(SWITCHES):
        if key == changed:
            for j, ln in enumerate(all_lines):
                if ln.startswith(label + ":"):
                    return j
    return 0
