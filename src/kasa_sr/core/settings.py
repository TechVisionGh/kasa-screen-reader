"""Persistent user settings with versioned migration (stored as JSON in the user's profile)."""

from __future__ import annotations

import copy
import math
import tempfile
import time

import json
import os
import sys
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any, Dict, Optional

SETTINGS_VERSION = 10


def default_config_dir() -> Path:
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        new, old = Path(base) / "KasaScreenReader", Path(base) / "FilipikaAccess"
        if not new.exists() and old.exists():  # carry settings and barrier log over from the old name
            try:
                import shutil
                shutil.copytree(old, new)
            except OSError:
                pass
        return new
    return Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config"))) / "kasa-screen-reader"


def default_speech_driver() -> str:
    """Eloquent is Kasa's preferred first-run Windows synthesizer, bundled in official installers."""
    return "eloquence" if sys.platform == "win32" else "sapi5"


@dataclass
class UserSettings:
    version: int = SETTINGS_VERSION
    voice_preset: str = "studio_kwame_gh_en"
    rate_multiplier: Optional[float] = None
    punctuation: str = "some"
    kasa_keys: str = "capslock,insert"  # which keys act as the Kasa modifier (Kasa Standard)
    audio_ducking_mode: str = "off"     # off, speech (while Kasa speaks) or always (as NVDA's ducking modes)
    secure_update_asked: str = ""       # the Kasa version we last offered to copy to the secure screens
    braille: bool = True                # use a connected braille display (USB or Bluetooth HID braille)
    live_regions: str = "all"           # all, alerts (urgent ones only) or off: web page announcements
    smart_navigation: str = "text"      # text, controls or off (JAWS's smart navigation, Insert+X)
    sound_split: str = "off"            # off, speech_left or speech_right (as NVDA's sound split)
    output_device: str = ""             # winmm name of the card Kasa's voice plays to ("" = system default)
    keyboard_profile: str = "standard"  # standard, classic (JAWS keys) or navigator (NVDA keys)
    classic_layout: str = "desktop"     # each profile keeps its own layout and modifier
    classic_modifier: str = "capslock,insert"
    navigator_layout: str = "desktop"
    navigator_modifier: str = "capslock,insert"
    announce_window_changes: bool = True
    lower_priority_policy: str = "wait"
    record_control_names_in_barrier_log: bool = True
    reaper_dialog_bookmarks: dict = field(default_factory=dict)  # user-saved stable dialog control identities
    classic_escape_feedback: bool = True  # speak Escape without changing its routing
    navigator_command_feedback: bool = False  # NVDA-style optional command-key echo
    echo_characters: bool = True
    echo_words: bool = False            # like NVDA: typed letters are spoken, the whole word is not repeated
    say_cap_before_capitals: bool = True  # "cap A" when typing or reading by letter
    raise_pitch_for_capitals: bool = True  # capital letters a little higher (NVDA's default)
    skip_sponsored_posts: bool = True   # leave out posts marked Sponsored, Promoted or Ad on social sites
    browse_line_length: int = 100       # like NVDA: browse mode lines hold at most this many characters (0: no limit)
    system_voice: Optional[str] = None  # exact installed voice picked with Kasa+Shift+V
    pitch: int = 0          # -10..10, added to the voice's natural pitch
    volume: int = 100       # 0..100
    # Eloquence is much quieter than NVDA and Narrator at the same volume (owner, 25 December): it is made louder
    # by this much, with a soft limit, 100 = as Eloquence makes it.
    speech_boost: int = 250
    speech_driver: str = field(default_factory=default_speech_driver)  # preferred; fallbacks never replace it
    eloquence_dll: Optional[str] = None  # path to ECI.DLL; found automatically when empty
    africa_tts_url: str = ""  # Africa-TTS Server HTTP API; empty means http://127.0.0.1:8766
    africa_tts_token: str = ""  # bearer token when the server's API auth mode is "token"
    abena_voice: str = "abena_twi_medium"  # Abena AI voice id (online)
    africa_tts_lang: str = "twi"  # Africa-TTS language code, e.g. "twi" or "eng"
    focus_mode_on_focus: bool = True    # focus landing in a text box by itself (page or Tab) starts typing, like NVDA
    document_camera_index: int = 0
    focus_mode_sounds: bool = True      # short tones when entering and leaving keyboard input
    auto_focus_mode: bool = False       # False: fields never take the keys until you press Enter
    auto_browse_when_leaving_field: bool = True  # back to browse mode when focus leaves a field
    # Apps that start without browse mode (their own arrow keys work). Matched as part of the app name.
    # Kasa+Space still switches browse mode on when you want to read like a web page.
    browse_mode_off_apps: list = field(default_factory=lambda: [
        "Code", "Cursor", "devenv", "WindowsTerminal", "WhatsApp", "Teams", "Slack", "Discord", "Telegram",
        "Signal", "Spotify"])
    per_app_mode: dict = field(default_factory=dict)  # app -> "browse" | "focus" | "app" (Kasa+Shift+Space)
    excel_column_headers: bool = True   # say the row-1 header before each Excel cell
    # AI. Local first; cloud only for apps listed here (Kasa+Shift+C). Keys live in Windows Credential Manager.
    ai_cloud_apps: list = field(default_factory=list)
    ai_cloud_provider: str = "claude"   # "claude" | "gemini"
    ai_claude_model: str = "claude-haiku-5-5"
    ai_agent_model: str = "claude-sonnet-5-5"  # Kasa AI tasks (Kasa+Shift+G): needs a stronger model than a quick answer
    ai_gemini_model: str = "gemini-flash-latest"
    ai_ollama_model: str = ""           # empty = first vision model found in Ollama
    ai_auto_labels: bool = False        # suggest a label when focus lands on an unlabelled control
    community_ai: bool = True           # describe pictures with Kasa's shared service when you have no key of your own
    community_ai_url: str = "https://kasa-ai.netwavesolution.net/v1/describe"
    ai_cloud_for_pictures: bool = False  # set when a key is entered: describe pictures in every app (picture only)
    report_table_coordinates: bool = True  # actual table cells only, not layout grids
    classic_network_status: bool = True  # include Windows network state in Classic battery report
    report_formatting: bool = False     # Word's formatting notes while you move (alignment, style); off: text only
    speak_emoji: bool = True            # emoji by name ("face with tears of joy"); False leaves them out
    auto_describe_images: bool = True   # describe pictures as you reach them ("Image may contain ...")
    startup_sound: bool = True          # chime when Kasa starts and stops
    # WhatsApp (from the Chat Media Access add-on): read the open chat as it changes.
    beta_updates: bool = False          # also take test versions (beta.json) as soon as they are published
    check_updates: bool = True          # look for a newer Kasa on start and every few hours; asks before installing
    skip_update_version: str = ""       # "Skip this version" in the update question
    start_at_sign_in: bool = True       # Kasa starts by itself when you sign in to Windows
    setup_applied: dict = field(default_factory=dict)  # installer choices already applied (see setup_choices.py)
    welcomed: bool = False              # the first-start welcome was said
    last_run_version: str = ""          # so Kasa can say "updated to version ..." once after an update
    offline_assistant: bool = False
    assistant_wake_phrase: bool = False
    natural_assistant_voice: bool = False  # the assistant speaks with a downloaded natural voice (Kokoro)
    assistant_voice: str = "Natural Bella, US female"
    natural_listening: bool = False        # the assistant recognizes requests with the downloaded recognizer
    twi_learn_with_gemini: bool = False  # the Twi voice asks Gemini how to say new words (single words only)
    listening_language: str = "en"  # "en" or "twi": the language you talk and dictate in (Twi needs its download)
    share_diagnostics: bool = False     # send a short health summary when Kasa starts (no screen content); opt in
    diagnostics_id: str = ""            # random number for this installation, so its reports can be read together
    speech_gaps: bool = True            # pause between name, role and state, like NVDA
    interrupt_on_typing: bool = True    # typing a character stops whatever Kasa is saying (like NVDA)
    notifications_wait_for_typing: bool = True  # a notification waits while you type and is said whole after
    typing_pause_ms: int = 800          # pause in typing before waiting notifications are said (250 to 5000)
    notifications_summarize: bool = False  # two or more waiting notifications: one short summary (else from three)
    notifications_history_only: bool = False  # notifications are never spoken, only kept (Kasa+Shift+N)
    keep_reading_while_typing: bool = False  # typing does not stop Say all; letters are not echoed over it
    notification_summary_private: bool = False  # summaries of waiting notifications never read the message words
    interrupt_on_navigation: bool = True  # arrows, Tab, Enter and the like stop speech at once (like NVDA)
    whatsapp_hide_numbers: bool = True  # "Maybe Ama +233 ..." is read "Ama" (Kasa+Shift+U)
    # Before Send, Pay or Confirm on a money screen: hear the amount in words and the number in groups.
    payment_check: bool = True
    # NVDA, JAWS or Narrator running: Kasa sleeps (quiet, every key to that screen reader) until it closes.
    sleep_for_other_readers: bool = True
    announce_admin_windows: bool = True  # say once when a window runs as administrator and Kasa cannot read it
    # In password boxes, say each letter you type (heard once, kept nowhere) instead of "star". The screen still
    # shows dots. Off like NVDA and JAWS, because people near you can hear it; turn it on with headphones.
    password_letters: bool = False
    whatsapp_auto_read_more: bool = True  # press "Read more" for you and read the whole long message
    chat_announcements: bool = True
    chat_announce_outgoing: bool = True
    chat_announce_typing: bool = True
    chat_announce_recording: bool = True
    chat_background: bool = False       # also read the open chat while another app is in front
    accessibility_profiles: dict = field(default_factory=dict)
    custom_labels: dict = field(default_factory=dict)  # app -> {label_key: label} you approved
    # From the Talkative screen reader:
    read_notifications: bool = True     # read notification pop-ups without moving your place
    progress_beeps: bool = True         # progress bars beep (higher as they fill), even while an install runs
    progress_speak: bool = False        # also say the percentage every ten percent (NVDA's "speak" option)
    remember_place: bool = True         # open a page again where you were reading
    battery_alerts: bool = True         # charger in or out, battery low, battery full
    audio_device_alerts: bool = True  # confirmed playback endpoint changes
    network_alerts: bool = True         # connection, internet and mobile hotspot changes
    announce_focus_context: bool = True  # like NVDA: say the dialog, group, list or table focus moves into
    auto_read_no_text_terminals: bool = True  # Git Bash, PuTTY and the like: read with screen recognition
    mouse_tracking: bool = False        # (old setting, kept for saved files)
    mouse_echo_unit: str = "line"       # character, word, line, or paragraph
    mouse_reading: bool = True          # read what is under the mouse as it moves, like touch on a phone (Kasa+Ctrl+M)
    muted_notification_apps: list = field(default_factory=list)  # apps whose notifications are kept, not read
    notification_pitch: int = 0         # notifications in your own voice; raise it to make them sound apart
    clipboard_history: bool = True      # remember the last 30 copies in memory (never on disk)
    clipboard_favourites: list = field(default_factory=list)  # saved copies (Kasa+Alt+V, F)
    talking_clock_minutes: int = 0      # 0 off; or say the time every 15, 30 or 60 minutes (Kasa+Ctrl+T)
    app_profiles: dict = field(default_factory=dict)  # app -> {"rate": multiplier} (Kasa+Ctrl+P)
    whatsapp_enter_replies: bool = True  # Enter on a WhatsApp message replies; Shift+Enter opens its options
    speak_on_unlock: bool = True        # after you unlock the computer: speech restarted, "Kasa ready"
    vdj_port: int = 80                  # VirtualDJ Network Control plugin port (password kept in Credential Manager)
    vdj_headphone_setup_confirmed: bool = False  # user has physically tested independent master and headphone outputs
    vdj_two_deck_mode: bool = False         # opt-in Enter preparation and Shift+Space BPM match
    vdj_guard_native_load_keys: bool = True  # route Ctrl+Left/Right to Kasa's verified two-deck loader
    usage_hints: bool = False           # after an item is read: how to use it ("Press Enter to open"), Kasa+Shift+H
    read_unlabelled_controls: bool = True  # studio, video and banking programs: words on unnamed buttons, by OCR
    keep_audio_awake: bool = True       # a zero-PCM stream attempts to keep the sound device awake between phrases
    # Diagnostics: log each focus change (app, role, control class, timing; never names or typed text).
    debug_log: bool = True
    eloquence_language: int = 65536     # ECI dialect: 65536 US English (community dictionaries), 65537 British
    # Eloquence sound and voice shape, as NVDA's IBMTTS driver offers them (owner, 27 December: users found
    # Eloquence unclear). 22 kHz is clearer than Eloquence's own 11 kHz. Shape values 0 to 100; -1 = the voice's own.
    eloquence_sample_rate: int = 22050
    eloquence_head_size: int = -1
    eloquence_inflection: int = -1
    eloquence_roughness: int = -1
    eloquence_breathiness: int = -1


def migrate(data: Dict[str, Any]) -> Dict[str, Any]:
    # Existing profiles predating the synthesizer field used Windows voices. Keep that
    # implicit choice; only a genuinely new, missing settings file uses the new default.
    if data and "speech_driver" not in data:
        data["speech_driver"] = "sapi5"
    v = int(data.get("version", 1))
    if v < 2:
        # v1 used "nvda_key"; v2 renames it to the product's own Kasa key.
        if "nvda_key" in data:
            data["kasa_keys"] = data.pop("nvda_key")
        data["version"] = 2
    if int(data.get("version", 2)) < 3:
        # v3: product renamed to Kasa; the modifier key setting is now "kasa_keys".
        if "filipika_keys" in data:
            data["kasa_keys"] = data.pop("filipika_keys")
        data["version"] = 3
    if int(data.get("version", 3)) < 4:
        # v4: Eloquence defaults to US English, the language the community dictionaries are written for.
        if data.get("eloquence_language") == 65537:
            data["eloquence_language"] = 65536
        data["version"] = 4
    if int(data.get("version", 4)) < 5:
        # v5: chat apps start in focus mode; refresh the default list (keeps any apps the user added).
        defaults = UserSettings().browse_mode_off_apps
        data["browse_mode_off_apps"] = sorted(set(data.get("browse_mode_off_apps", [])) | set(defaults))
        data["version"] = 5
    if int(data.get("version", 5)) < 6:
        # v6: typing sounds like NVDA: the typed word is no longer repeated after space (it can be switched back
        # on in Kasa settings).
        data["echo_words"] = False
        data["version"] = 6
    if int(data.get("version", 6)) < 7:
        # v7: like NVDA, Kasa speaks only what you do or ask for: no usage hints after each item and no AI label
        # guesses on unlabelled controls (both still available: Kasa+Shift+H, Kasa+Ctrl+L).
        data["usage_hints"] = False
        data["ai_auto_labels"] = False
        data["version"] = 7
    if int(data.get("version", 7)) < 8:
        # Enable both modifier keys after reports of familiar shortcuts failing on different keyboards.
        # Users may still explicitly select one modifier in Keyboard settings.
        data["classic_modifier"] = data["navigator_modifier"] = "capslock,insert"
        data["version"] = 8
    if int(data.get("version", 8)) < 9:
        # v9: one voice. Notifications were read at a higher pitch, which members heard as a second voice
        # (19 December). The old default goes back to your own voice; a pitch you picked yourself is kept.
        if data.get("notification_pitch") == 4:
            data["notification_pitch"] = 0
        data["version"] = 9
    if int(data.get("version", 9)) < 10:
        # v10: the pause before waiting notifications are read is 800 ms (senior engineering decision 3); 1500 ms
        # was 0.56.78's first default. A pause you set yourself is kept.
        if data.get("typing_pause_ms") == 1500:
            data["typing_pause_ms"] = 800
        data["version"] = 10
    return data


#: Kept by "Restore default settings": what you made or what describes this installation, not preferences.
KEEP_ON_RESTORE = ("eloquence_dll", "setup_applied", "welcomed", "last_run_version", "diagnostics_id",
                   "accessibility_profiles", "custom_labels", "clipboard_favourites", "reaper_dialog_bookmarks",
                   "start_at_sign_in", "share_diagnostics", "skip_update_version")


def restored_defaults(current: UserSettings, speech_driver: Optional[str] = None) -> UserSettings:
    """Default settings, keeping your own labels, favourites and the facts about this installation."""
    fresh = UserSettings()
    for name in KEEP_ON_RESTORE:
        if hasattr(current, name):
            setattr(fresh, name, copy.deepcopy(getattr(current, name)))
    if speech_driver is not None:
        fresh.speech_driver = speech_driver
    return fresh


def _safe_settings_values(data: dict) -> dict:
    """Keep well-formed preferences even if one saved field is damaged."""
    defaults = UserSettings()
    clean = {}
    for f in fields(defaults):
        if f.name not in data:
            continue
        value, default = data[f.name], getattr(defaults, f.name)
        if default is None:
            if f.name == "rate_multiplier":
                valid = value is None or (type(value) in (int, float) and
                                          0.1 <= value <= 10 and math.isfinite(value))
            else:
                valid = value is None or isinstance(value, str)
        else:
            valid = type(value) is type(default)
        if not valid:
            continue
        # These lists are used as strings (application names and copied text).
        if isinstance(value, list):
            value = [entry for entry in value if isinstance(entry, str)]
        clean[f.name] = value
    return clean


def load_settings(path: Optional[Path] = None) -> UserSettings:
    path = path or default_config_dir() / "settings.json"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return UserSettings()
        # Validate fields before migration, but retain old modifier aliases for legacy installations.
        data = _safe_settings_values(raw)
        for alias in ("nvda_key", "filipika_keys"):
            if isinstance(raw.get(alias), str):
                data[alias] = raw[alias]
        if "version" in raw:
            try:
                data["version"] = int(raw["version"])
            except (TypeError, ValueError, OverflowError):
                data["version"] = SETTINGS_VERSION  # don't reset good preferences on a damaged version
        data = migrate(data)
    except (OSError, ValueError, TypeError, RecursionError, OverflowError):
        return UserSettings()
    return UserSettings(**_safe_settings_values(data))


def save_settings(settings: UserSettings, path: Optional[Path] = None) -> Path:
    path = path or default_config_dir() / "settings.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    # A different temp file for each writer: settings dialog, profile changes and background saves
    # may overlap. A fixed settings.tmp could be replaced while a second writer was still using it.
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    tmp = Path(temporary)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(asdict(settings), stream, indent=2, allow_nan=False)
        # Windows can transiently deny an atomic replacement while another writer,
        # reader or antivirus has the destination open. Keep the old file intact and
        # retry briefly; persistent permission failures still propagate to the caller.
        for attempt in range(5):
            try:
                os.replace(tmp, path)
                break
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.015 * (2 ** attempt))
    finally:
        tmp.unlink(missing_ok=True)
    return path
