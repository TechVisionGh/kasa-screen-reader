"""Kasa settings (Kasa+K), and the first-run questions, as lists you move through with the arrows.

Each line says a setting and its value ("Start Kasa when I sign in: on"); Enter changes it and the list comes
back with your place kept; Escape closes. Pure logic here, tested without Windows; the boxes are the runtime's."""
from __future__ import annotations

from typing import List, Optional, Tuple

# Kasa's own categories: everyday settings first; application tools and help live in the menu bar.
# (setting name, label) pairs; persisted keys stay unchanged when moving between pages.
CATEGORIES: List[Tuple[str, List[Tuple[str, str]]]] = [
    ("General", [
        ("start_at_sign_in", "Start Kasa when I sign in to Windows"),
        ("check_updates", "Look for updates (always asks before installing)"),
        ("beta_updates", "Get test versions (beta) before everyone else"),
        ("sleep_for_other_readers", "Sleep while NVDA, JAWS or Narrator is running"),
        ("announce_admin_windows", "Say when a window runs as administrator and Kasa cannot read it"),
        ("startup_sound", "Play a sound when Kasa starts and stops"),
        ("speak_on_unlock", "Say Kasa is ready after you unlock the computer"),
    ]),
    ("Speech", [
        ("say_cap_before_capitals", "Say cap before capital letters"),
        ("raise_pitch_for_capitals", "Raise pitch for capital letters"),
        ("speak_emoji", "Read emoji by name"),
        ("speech_gaps", "Short pause between name, role and state"),
        ("interrupt_on_navigation", "Stop speech when you press a navigation key"),
    ]),
    ("Audio and headset", [
        ("audio_device_alerts", "Announce audio output connections and disconnections"),
        ("keep_audio_awake", "Keep the sound device awake between phrases (silent audio; restart Kasa after changing)"),
    ]),
    ("Keyboard", [
        ("echo_characters", "Speak typed characters"),
        ("echo_words", "Speak typed words"),
        ("classic_escape_feedback", "Classic: announce Escape"),
        ("navigator_command_feedback", "Navigator: speak command keys"),
        ("interrupt_on_typing", "Stop speech when you type"),
        ("keep_reading_while_typing", "Typing does not stop Say all"),
    ]),
    ("Notifications", [
        ("read_notifications", "Read notifications"),
        ("battery_alerts", "Say when the charger or battery changes"),
        ("network_alerts", "Say when the network, internet or mobile hotspot changes"),
        ("classic_network_status", "Classic: include network and internet status in battery report"),
        ("notifications_wait_for_typing", "Notifications wait while I type, then are read whole"),
        ("notifications_summarize", "Several notifications while I type: one short summary"),
        ("notifications_history_only", "Never read notifications aloud, only keep them (Kasa plus Shift plus N)"),
        ("notification_summary_private", "Notification summaries do not read the message"),
    ]),
    ("Browse mode", [
        ("focus_mode_on_focus", "Start typing when the cursor lands in a text box"),
        ("auto_browse_when_leaving_field", "Back to browse mode when you leave a text box"),
        ("focus_mode_sounds", "Play sounds for typing and browse modes"),
        ("remember_place", "Open a page again where you were reading"),
        ("skip_sponsored_posts", "Skip adverts: leave out posts marked Sponsored, Promoted or Ad"),
    ]),
    ("Object presentation", [
        ("announce_window_changes", "Say the window title when you switch windows"),
        ("announce_focus_context", "Say the dialog, group or list that focus moves into"),
        ("usage_hints", "Usage hints, like Press Enter to open"),
        ("read_unlabelled_controls", "Read the words on buttons a program leaves unnamed"),
        ("progress_beeps", "Beep for progress bars (during installs too)"),
        ("progress_speak", "Say progress bar percentages"),
    ]),
    ("Documents and Office", [
        ("report_formatting", "Report formatting while moving in documents"),
        ("report_table_coordinates", "Say row and column in real table focus announcements"),
        ("excel_column_headers", "Excel: say the column header before each cell"),
    ]),
    ("WhatsApp", [
        ("whatsapp_enter_replies", "Enter on a message replies"),
        ("whatsapp_auto_read_more", "Open Read more and read the whole long message"),
        ("whatsapp_hide_numbers", "Say only the name of senders not in your contacts, not their phone number"),
        ("chat_announcements", "Read new messages in the open chat"),
        ("chat_announce_outgoing", "Say when my message is sent"),
        ("chat_announce_typing", "Say when someone is typing"),
        ("chat_announce_recording", "Say when someone is recording"),
        ("chat_background", "Read the open chat while another app is in front"),
    ]),
    ("Assistant", [
        ("offline_assistant", "Allow microphone for Kasa Assistant on request"),
        ("assistant_wake_phrase", "Hands-free listening: Hey Kasa, Hi Kasa, or Hello Kasa"),
        ("natural_listening", "Accurate offline speech recognition (one-time download)"),
    ]),
    ("Privacy", [
        ("payment_check", "Read the amount and number before Send or Pay"),
        ("share_diagnostics", "Share a health summary with the Kasa team"),
        ("password_letters", "In password boxes, say the letters I type instead of star"),
        ("ai_cloud_for_pictures", "Describe pictures with my AI key in every app"),
        ("community_ai", "Describe pictures with Kasa's shared service when I have no key"),
        ("clipboard_history", "Remember my last copies (in memory only)"),
    ]),
    ("Mouse", [
        ("mouse_reading", "Read what is under the mouse"),
    ]),
    ("Pictures and AI", [
        ("auto_describe_images", "Describe pictures automatically"),
        ("ai_auto_labels", "Suggest names for unlabelled buttons"),
        ("auto_read_no_text_terminals", "Read terminals that show no text with screen recognition"),
    ]),
    ("Voice tuning", [
    ]),
    ("Studio", [
        ("vdj_headphone_setup_confirmed", "VirtualDJ: I tested separate headphone and master outputs"),
        ("vdj_two_deck_mode", "VirtualDJ: two-deck Enter and Shift Space workflow"),
        ("vdj_guard_native_load_keys", "VirtualDJ: protect Control Left and Right when loading decks"),
    ]),
    ("Advanced", [
    ]),
]

SWITCHES: List[Tuple[str, str]] = [pair for _, pairs in CATEGORIES for pair in pairs]
PUNCTUATION_LEVELS = ["none", "some", "most", "all"]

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
