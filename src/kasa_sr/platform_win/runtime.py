"""Live Windows screen reader runtime.

Threads (each isolated so a slow part cannot freeze another):
  main        – low-level keyboard hook + message pump (never speaks, never calls UIA)
  dispatcher  – runs commands produced by key chords
  focus       – UI Automation focus/value watcher (COM MTA); hung apps stall only this thread
  speech      – SAPI5 backend inside BackendWorker
  watchdog    – restarts speech if the synthesizer hangs
"""

from __future__ import annotations

import os
import queue
import re
import sys
from pathlib import Path
import threading
import time
import traceback
from collections import deque
from contextlib import contextmanager
from typing import TYPE_CHECKING, Optional

from ..core.event_pipeline import AccessibilityEvent, EventType
from ..core.models import AccessibleNode, CursorKind, Role
from ..core.screen_diff import new_lines, preview_lines, split_lines
from ..core.typing_echo import (
    UNIT_LINE, VK_BACK, VK_DOWN, VK_END, VK_HOME, VK_LEFT, VK_RIGHT, VK_UP, VK_TAB,
    TypingEcho, describe_selection, speakable_char, speakable_text,
)
from ..reading.browse_buffer import FOCUS_MODE_KINDS, hint_for
from ..speech.speech_engine import SpeechPriority, UtteranceRecord
from .keyboard_hook import KASA_KEY_CHOICES, LOCK_KEY_NAMES, VK_CAPITAL, VK_INSERT, ChordTracker

if TYPE_CHECKING:  # pragma: no cover
    from ..__main__ import KasaScreenReader

_VALUE_ROLES = {Role.SLIDER, Role.COMBOBOX, Role.PROGRESS, Role.EDIT}
# Kasa Assistant replies with this when it has handed the request to a Kasa command or to typing: the
# conversation ends at once, so the microphone is closed before the command speaks.
ASSISTANT_DONE = "\x00assistant-done"
from ..core.models import is_spin_field  # noqa: E402
_TEXT_ROLES = {Role.EDIT, Role.DOCUMENT, Role.COMBOBOX, Role.TERMINAL} if hasattr(Role, "TERMINAL") else \
    {Role.EDIT, Role.DOCUMENT, Role.COMBOBOX}



# Key actions handled on their own thread so they always work at once.
from ..core.calm import is_notification_popup

URGENT_ACTIONS = frozenset({"stop_speech", "pause_resume_speech", "toggle_capslock"})




# A WhatsApp message whose label is this long may be cut by WhatsApp's Read more: Kasa checks before reading it.
LONG_MESSAGE = 700

_TAIL_TIME = re.compile(r"[\s,…]*(?:\bread more\b[\s,.…]*)?(?:\b[0-2]?\d:[0-5]\d(?:\s*[AP]M)?"
                        r"(?:[\s,]+(?:read|delivered|sent|seen|edited|pending)\b)*)?[\s,.…]*$", re.IGNORECASE)


def _without_tail_time(text: str) -> str:
    """The start of a cut message without the time and ticks WhatsApp puts after "Read more": the rest follows
    straight on and the time is said once, at the end (owner, 26 December, 21:30)."""
    return _TAIL_TIME.sub("", text or "").rstrip()



def download_problem(exc: BaseException) -> str:
    """Why a download failed, in a few plain words a user can act on (friends could not download the natural
    voices or update, 27 December, and nobody could tell why: every failure said the same thing)."""
    import errno
    import urllib.error
    name = type(exc).__name__
    if isinstance(exc, urllib.error.HTTPError):
        if exc.code in (401, 403):
            return f"the download site refused it (error {exc.code}); a firewall or network filter may block it."
        if exc.code == 404:
            return "the file was not found on the download site."
        if exc.code == 429:
            return "the download site is busy; try again in a few minutes."
        return f"the download site answered with error {exc.code}."
    if isinstance(exc, urllib.error.URLError):
        why = str(getattr(exc, "reason", "") or "")
        if "CERTIFICATE" in why.upper() or "SSL" in why.upper():
            return "a secure connection could not be made; the computer's date and time, or a network filter, may be wrong."
        return "the computer could not reach the download site; check the internet connection."
    if isinstance(exc, TimeoutError) or "timeout" in name.lower():
        return "the connection was too slow and timed out."
    if isinstance(exc, OSError) and getattr(exc, "errno", None) == errno.ENOSPC:
        return "the disk is full."
    if isinstance(exc, PermissionError):
        return "Windows did not allow Kasa to save the file; an antivirus program may be blocking it."
    if "sha" in str(exc).lower() or "checksum" in str(exc).lower() or "damaged" in str(exc).lower():
        return "the downloaded file was damaged on the way; try again."
    return f"an error happened ({name})."

def _same_message_wrapper(row_name: str, container_name: str) -> bool:
    """True when a container focused after a message holds only that message (WhatsApp's wrapper around it),
    not the list of messages: it is about as long as the message and contains its text."""
    row, box = " ".join((row_name or "").split()), " ".join((container_name or "").split())
    if not row or not box:
        return False
    if len(box) > len(row) * 1.3 + 150:
        return False  # many messages: the real message list
    probe = row[:120]
    return probe in box or box[:120] in row

def ps_quote(text: str) -> str:
    """Text made safe inside PowerShell single quotes. PowerShell also ends such a string at the curly quotes
    ‘ ’ ‚ ‛, so each of those is doubled too: "Manage this screen’s labels" broke the accessibility recovery
    menu on 14 December 2026, before it could open."""
    return re.sub("([\'\u2018\u2019\u201a\u201b])", r"\1\1", str(text))


def clipboard_has_text() -> bool:  # pragma: no cover - Windows only
    """Whether Ctrl+V will paste text (not a picture or a file)."""
    try:
        import ctypes
        return bool(ctypes.WinDLL("user32").IsClipboardFormatAvailable(13))  # CF_UNICODETEXT
    except Exception:
        return True


def deleted_tail(old: Optional[str], new: Optional[str]) -> str:
    """What Backspace removed, from the text before the caret before and after it: "hello" then "hell" is "o".
    Both are windows of the last few characters, so after a deletion an earlier letter can come into view at the
    start of ``new``; only their ends are compared. '' when it cannot be told."""
    if not old or new is None or old == new:
        return ""
    if new == "":
        return old
    for k in range(1, len(old) + 1):
        rest = old[:-k]
        m = min(len(rest), len(new), 20)
        if m == 0:
            return old[-k:] if not rest else ""
        if rest[-m:] == new[-m:]:
            return old[-k:]
    return ""


def wa_options_open(node) -> bool:
    """True when WhatsApp's options for a message have focus: a menu, its items, or the row of option buttons
    some versions show. Not the message box or a chat or message row, where Enter opening a group lands."""
    from ..core.models import Role as _Role
    return node is not None and (node.role in (_Role.MENU, _Role.MENU_ITEM, _Role.BUTTON) or bool(node.dialog_title))


def state_change_words(before, after) -> str:
    """Speak actual changes, not duplicate or unrelated selection flags."""
    from ..core.models import Role as _Role, State as _State
    words = []
    on = lambda node, flag: bool(node.states & flag)  # noqa: E731
    if after.role in (_Role.CHECKBOX, _Role.RADIO):
        label = after.check_state_word()
        # A state Kasa could not read is not a change: NVDA only says states the control reports.
        if label != before.check_state_word() and label != "check state unavailable":
            words.append(label)
    else:
        if on(before, _State.CHECKED) != on(after, _State.CHECKED):
            if after.role == _Role.BUTTON:
                words.append("pressed" if on(after, _State.CHECKED) else "not pressed")
            else:
                words.append("checked" if on(after, _State.CHECKED) else "not checked")
        if not on(before, _State.SELECTED) and on(after, _State.SELECTED):
            words.append("selected")
    if on(before, _State.EXPANDED) != on(after, _State.EXPANDED) or \
            on(before, _State.COLLAPSED) != on(after, _State.COLLAPSED):
        if on(after, _State.EXPANDED):
            words.append("expanded")
        elif on(after, _State.COLLAPSED):
            words.append("collapsed")
    return " ".join(words)



BOX_PULL_LIMIT = 3      # times focus is brought back to a Kasa box ...
BOX_PULL_WINDOW = 15.0  # ... within this many seconds, before Kasa stops pulling


def box_should_pull(recent_pulls, now: float, last_pull: float, gave_up: bool = False) -> bool:
    """Whether focus outside a Kasa box should be brought back to it now. After BOX_PULL_LIMIT tries Kasa gives
    up until you return to the box yourself."""
    return not gave_up and now - last_pull > 1.0 and len(recent_pulls) < BOX_PULL_LIMIT

_LISTEN_TURNS_LOCK = threading.Lock()  # guards the count of assistant listening turns

class WindowsRuntime:  # pragma: no cover - drives real Windows APIs
    def __init__(self, sr: "KasaScreenReader", log=None) -> None:
        self.sr = sr
        self.log = log or (lambda msg: None)
        self._stop = threading.Event()
        self._commands: "queue.Queue[tuple]" = queue.Queue()
        self._urgent: "queue.Queue[str]" = queue.Queue()
        self._last_window = ""
        from ..core.calm import BatteryWatcher, PlaceMemory, ProgressReporter, RepeatGuard
        from ..core.settings import default_config_dir
        self.places = PlaceMemory(default_config_dir() / "places.json")
        self._repeat = RepeatGuard(1.5)
        self._progress = ProgressReporter()
        self._progress_lock = threading.Lock()
        self._battery = BatteryWatcher()
        from ..core.status import NetworkWatcher
        self._network_watcher = NetworkWatcher()
        self._buffer_page = ""       # page key of the browse buffer (app|title), for remembering your place
        self._buffer_focus_key = ""  # real focus on that page when you were last there
        from ..core.histories import ClipboardHistory, NotificationHistory
        self.notice_history = NotificationHistory(sr.settings.muted_notification_apps)
        self.clip_history = ClipboardHistory(sr.settings.clipboard_favourites)
        self.hook = None
        self._wake = threading.Event()  # set on every key so focus is checked immediately
        self._speech_restart_lock = threading.Lock()
        from ..core.speech_output import SpeechOutput
        # Braille should follow the latest item; remote help retains a short
        # ordered backlog but may not freeze local speech on a slow connection.
        self._braille_output = SpeechOutput(self._deliver_braille, capacity=1, name="kasa-braille-output",
                                            on_error=self.log)
        self._remote_speech_output = SpeechOutput(self._deliver_remote_speech, capacity=16,
                                                  name="kasa-remote-speech", on_error=self.log)
        self._braille_io_lock = threading.Lock()
        self._braille_connect_lock = threading.Lock()
        self._braille_session = None
        self._wa_close_lock = threading.Lock()
        self._offline_assistant_lock = threading.Lock()
        self._assistant_summoned = threading.Event()
        self._assistant_manual_session = False
        self._assistant_busy = False
        self._tab_wake = threading.Event()
        self._tab_request = None
        self._document_lock = threading.Lock()
        self._ocr_init_lock = threading.Lock()
        self._recognition_lock = threading.RLock()
        self._recognition_generation = 0
        self._ocr_active = False
        self._pdf_starting = False
        self._caret_requests: deque[tuple] = deque(maxlen=1)
        self._last_edit_selection: str | None = None
        self._live_events: deque[tuple] = deque(maxlen=32)
        self.echo = TypingEcho(sr.settings.echo_characters, sr.settings.echo_words)
        self.echo.password_letters = bool(getattr(sr.settings, "password_letters", False))
        # Browse mode state. Written by the focus thread, read by the keyboard hook (simple attributes).
        self.mode = "app"          # "browse" | "focus" (inside a web page) | "app"
        self.buffer = None         # BrowseBuffer of the current page
        self._uia_requests: "queue.Queue[tuple]" = queue.Queue()
        self._autofill_lock = threading.Lock()
        self._pending_autofill = None
        self._char_pos = -1
        self._override_text: Optional[str] = None
        from ..enterprise.office_headers import OfficeHeaders
        self._office_headers = OfficeHeaders()
        sr.typing_echo = self.echo

    # ------------------------------------------------------------------ helpers
    def say(self, text: str, priority: SpeechPriority = SpeechPriority.DIRECT_REQUEST, app: str = "",
            key_feedback: bool = False) -> None:
        if text:
            # A single capital letter: "cap A" and/or a higher pitch, as you chose in Kasa settings (like NVDA).
            delta = 0
            if len(text) == 1 and text.isupper():
                st = self.sr.settings
                if getattr(st, "raise_pitch_for_capitals", True):
                    delta = self.sr.speech.capital_pitch
                if getattr(st, "say_cap_before_capitals", True):
                    text = f"cap {text}"
            if key_feedback:  # a typed letter: what this key causes waits for it instead of cutting it off
                self.sr.speech.speak(text, priority=priority, app_name=app, pitch_delta=delta, key_feedback=True)
            else:
                self.sr.speech.speak(text, priority=priority, app_name=app, pitch_delta=delta)

    def _register_runtime_handlers(self) -> None:
        im = self.sr.input_manager
        im.register_handler("classic_typing_echo", self._classic_typing_echo)
        im.register_handler("continue_reading", self._continue_reading)
        im.register_handler("recover_helper", self._recover_helper_request)
        im.register_handler("navigator_command_feedback", self._toggle_navigator_command_feedback)
        im.register_handler("toggle_single_letter_navigation", self._toggle_single_letter_navigation)
        im.register_handler("quit", self._quit)
        im.register_handler("restart_speech", self._restart_speech_request)
        im.register_handler("toggle_start_at_sign_in", self._start_at_sign_in_toggle)
        im.register_handler("send_problem_report", self._problem_report_request)
        im.register_handler("offline_assistant", self._offline_assistant_request)
        im.register_handler("assistant_wake_phrase", self._assistant_wake_toggle)
        im.register_handler("assistant_summon", self._assistant_summon)
        im.register_handler("sound_recorder", self._recorder_request)
        im.register_handler("studio_review", self._studio_review_request)
        im.register_handler("access_field_navigation", self._access_field_navigation_request)
        im.register_handler("access_object_navigation", lambda: self._access_field_navigation_request(catalog=True))
        im.register_handler("access_datasheet_review", lambda: self._studio_review_request("access_datasheet"))
        im.register_handler("capcut_visual_review", lambda: self._studio_review_request("capcut_visual"))
        im.register_handler("banking_review", lambda: self._studio_review_request("banking"))
        im.register_handler("payment_check", self._payment_check_now)
        im.register_handler("lessons", self._lessons_request)
        im.register_handler("addons_reload", lambda: self._load_app_addons(say=True))
        self._load_app_addons()
        im.register_handler("telecom_review", lambda: self._studio_review_request("telecom"))
        im.register_handler("live_music_review", lambda: self._studio_review_request("live_music"))
        im.register_handler("watchdog_status", lambda: self._watch_health().summary())
        im.register_handler("vdj_load_1", lambda: self._vdj_load_request(1))
        im.register_handler("vdj_load_2", lambda: self._vdj_load_request(2))
        im.register_handler("vdj_help", self._vdj_help_request)
        im.register_handler("vdj_two_deck_toggle", self._vdj_two_deck_toggle)
        im.register_handler("vdj_audio_setup", self._vdj_audio_setup)
        im.register_handler("open_dictionary", self._dictionary_request)
        im.register_handler("open_community", self._open_community)
        for cmd, op in (("wa_answer_call", "answer"), ("wa_end_call", "end"), ("wa_play_voice", "play"),
                        ("wa_record_voice", "record"), ("wa_send_voice", "send")):
            im.register_handler(cmd, lambda op=op: (threading.Thread(
                target=self._wa_action, args=(op,), name="kasa-wa", daemon=True).start(), "")[1])
        im.register_handler("toggle_usage_hints", self._usage_hints_toggle)
        im.register_handler("toggle_whatsapp_numbers", self._whatsapp_numbers_toggle)
        im.register_handler("keyboard_profile_chooser", self._keyboard_profile_request)
        im.register_handler("read_line_nvda", self._read_line_nvda)
        im.register_handler("report_navigator_object", self._report_navigator_object)
        im.register_handler("elements_headings", lambda: self._elements_of("heading"))
        im.register_handler("elements_links", lambda: self._elements_of("link"))
        im.register_handler("elements_buttons", lambda: self._elements_of("button"))
        im.register_handler("elements_fields", lambda: self._elements_of("form field"))
        im.register_handler("nav_parent", lambda: (self._request("navigator", "up"), "")[1])
        im.register_handler("nav_child", lambda: (self._request("navigator", "down"), "")[1])
        im.register_handler("nav_next", lambda: (self._request("navigator", "right"), "")[1])
        im.register_handler("nav_previous", lambda: (self._request("navigator", "left"), "")[1])
        im.register_handler("nav_activate", lambda: (self._request("navigator", "enter"), "")[1])
        im.register_handler("read_clipboard", self._read_clipboard)
        im.register_handler("copy_last_spoken", self._copy_last_spoken)
        im.register_handler("read_window", lambda: (self._request("read_window"), "")[1])
        im.register_handler("refresh_browse", self._refresh_browse)
        im.register_handler("pc_cursor", self._pc_cursor)
        im.register_handler("review_cursor", self._review_cursor)
        im.register_handler("classic_restrict_review", self._classic_restrict_review_request)
        im.register_handler("classic_touch_cursor", self._classic_touch_cursor_request)
        im.register_handler("select_speech_language", self._select_speech_language_request)
        im.register_handler("vdj_install_bridge", self._vdj_install_request)
        im.register_handler("vdj_mapper", lambda: (threading.Thread(
            target=self._vdj_mapper, name="kasa-vdj-map", daemon=True).start(), "")[1])
        im.register_handler("open_settings", lambda: (threading.Thread(
            target=self._settings_menu, name="kasa-settings", daemon=True).start(), "")[1])
        im.register_handler("kasa_menu", lambda: (threading.Thread(
            target=self._kasa_menu, name="kasa-menu", daemon=True).start(), "")[1])
        im.register_handler("describe_scene", lambda: self._ai_start(self._describe_scene, "Looking at the video."))
        im.register_handler("toggle_share_diagnostics", self._share_diagnostics_toggle)
        im.register_handler("read_pdf", self._read_pdf_request)
        im.register_handler("report_formatting", lambda: (self._request("formatting"), "")[1])
        im.register_handler("read_window_title", self._read_window_title)
        im.register_handler("name_control", self._name_control_request)
        im.register_handler("say_all", self._say_all_request)
        im.register_handler("say_all_review", self._say_all_review_request)
        im.register_handler("notification_history", self._notification_history)
        im.register_handler("clipboard_history", self._clipboard_history)
        im.register_handler("tab_list", self._tab_list_request)
        im.register_handler("app_profile", self._app_profile_toggle)
        im.register_handler("explore_objects", self._explore_request)
        im.register_handler("mouse_tracking", self._mouse_toggle)
        im.register_handler("mouse_left_click", lambda: self._mouse_request("left"))
        im.register_handler("mouse_right_click", lambda: self._mouse_request("right"))
        im.register_handler("mouse_to_focus", lambda: self._mouse_request("to_focus"))
        im.register_handler("hover_browse_item", self._hover_browse_request)
        im.register_handler("copy_mark", self._copy_mark)
        im.register_handler("copy_to_here", self._copy_to_here)
        im.register_handler("read_line", lambda: self._read_unit_request("line"))
        im.register_handler("read_word", lambda: self._read_unit_request("word"))
        im.register_handler("read_char", lambda: self._read_unit_request("char"))
        im.register_handler("elements_list", self._elements_request)
        im.register_handler("find_text", self._find_request)
        im.register_handler("find_next", lambda: self._find_again(False))
        im.register_handler("find_previous", lambda: self._find_again(True))
        im.register_handler("toggle_browse_focus", self._toggle_mode_request)
        im.register_handler("access_recovery", self._access_recovery_request)
        im.register_handler("terminal_search", self._terminal_search_request)
        im.register_handler("terminal_review_previous", lambda: self._terminal_review_scoped(-1))
        im.register_handler("terminal_review_next", lambda: self._terminal_review_scoped(1))
        im.register_handler("terminal_review_last", lambda: self._terminal_review_scoped(0))
        im.register_handler("ocr_focused", self._ocr_review_request)
        im.register_handler("ocr_selected_control", lambda: self._ocr_review_request("control"))
        im.register_handler("ocr_entire_screen", lambda: self._ocr_review_request("screen"))
        im.register_handler("cancel_recognition", self._cancel_recognition)
        im.register_handler("cycle_mouse_echo_unit", self._cycle_mouse_echo_unit)
        im.register_handler("classic_skim_read", self._classic_skim_request)
        im.register_handler("classic_text_colour", lambda: self._profile_control_request("colour"))
        im.register_handler("classic_virtual_control", lambda: self._profile_control_request("virtual"))
        im.register_handler("view_clipboard", self._view_clipboard)
        im.register_handler("classic_rate_temp_up", lambda: self._classic_temp_rate(1))
        im.register_handler("classic_rate_temp_down", lambda: self._classic_temp_rate(-1))
        im.register_handler("profile_general_settings", lambda: self._profile_settings_request("General"))
        im.register_handler("profile_speech_settings", lambda: self._profile_settings_request("Speech"))
        im.register_handler("profile_keyboard_settings", lambda: self._profile_settings_request("Keyboard"))
        im.register_handler("profile_document_settings", lambda: self._profile_settings_request("Document formatting"))
        im.register_handler("profile_browse_settings", lambda: self._profile_settings_request("Browse mode"))
        im.register_handler("profile_mouse_settings", lambda: self._profile_settings_request("Mouse"))
        im.register_handler("profile_object_settings", lambda: self._profile_settings_request("Object presentation"))
        im.register_handler("classic_rate_save_up", lambda: self._classic_save_rate(1))
        im.register_handler("classic_rate_save_down", lambda: self._classic_save_rate(-1))
        im.register_handler("navigator_containing_document", lambda: self._profile_control_request("containing"))
        im.register_handler("classic_element_display", lambda: self._classic_element_info(False))
        im.register_handler("classic_element_details", lambda: self._classic_element_info(True))
        im.register_handler("kasa_modifier_settings", self._kasa_modifier_request)
        im.register_handler("read_paper", self._document_reader_request)
        im.register_handler("ocr_watch", self._ocr_watch_toggle)
        im.register_handler("remember_app_mode", self._remember_app_mode)
        im.register_handler("excel_formula", self._excel_formula)
        im.register_handler("office_column_headers", lambda: self._office_header_request("column"))
        im.register_handler("office_row_headers", lambda: self._office_header_request("row"))
        im.register_handler("read_edit_selection", self._edit_selection_request)
        im.register_handler("office_context", self._office_context_request)
        im.register_handler("ai_recognize", lambda: self._ai_start(self._ai_recognize, "Looking at the screen."))
        im.register_handler("ai_describe", lambda: self._ai_start(self._ai_describe, "Describing."))
        im.register_handler("ai_ask", lambda: self._ai_start(self._ai_ask, ""))
        im.register_handler("ai_agent", lambda: self._ai_start(self._ai_agent, ""))
        im.register_handler("transcribe_audio", lambda: self._ai_start(self._transcribe_audio, ""))
        im.register_handler("translate_twi", lambda: self._ai_start(self._translate_twi, ""))
        im.register_handler("transcribe_all_voice", lambda: self._ai_start(self._transcribe_all_voice, ""))
        im.register_handler("ai_accept_label", self._ai_accept_label)
        im.register_handler("ai_cloud_toggle", self._ai_cloud_toggle)
        im.register_handler("ai_set_key", lambda: self._ai_start(self._ai_set_key, ""))
        from ..core.settings import default_config_dir
        im.register_handler("speech_viewer", lambda: self.sr.speech.toggle_speech_viewer(
            default_config_dir() / "speech_viewer.txt"))
        im.register_handler("open_speech_history", lambda: (
            "Use Kasa plus Shift plus Up arrow and Down arrow to step through speech history."))
        # These features exist only as tested models so far. In the live reader they must never claim
        # to have done something they did not do (for example, darkening the screen for privacy).
        im.register_handler("check_update", self._update_request)
        im.register_handler("review_chat_messages", lambda: self._chat_request("inbox"))
        im.register_handler("chat_latest", lambda: self._chat_request("latest"))
        im.register_handler("chat_focus_messages", lambda: self._chat_request("focus_messages"))
        im.register_handler("chat_history", lambda: self._chat_request("history"))
        im.register_handler("chat_toggle", lambda: self._chat_toggle("chat_announcements", "WhatsApp announcements"))
        im.register_handler("chat_background", lambda: self._chat_toggle("chat_background",
                                                                         "WhatsApp reading in the background"))
        im.register_handler("describe_chat_media", lambda: self._ai_start(self._ai_describe, "Describing."))
        im.register_handler("toggle_screen_curtain", self._screen_curtain_toggle)
        im.register_handler("cycle_audio_ducking", self._cycle_audio_ducking)
        im.register_handler("cycle_sound_split", self._cycle_sound_split)
        im.register_handler("cycle_live_regions", self._cycle_live_regions)
        im.register_handler("cycle_smart_navigation", self._cycle_smart_navigation)
        im.register_handler("drag_and_drop", self._drag_and_drop)
        im.register_handler("list_column_1", lambda: (self._request("list_column", 1), "")[1])
        im.register_handler("list_column_2", lambda: (self._request("list_column", 2), "")[1])
        im.register_handler("list_column_3", lambda: (self._request("list_column", 3), "")[1])
        im.register_handler("list_column_4", lambda: (self._request("list_column", 4), "")[1])
        im.register_handler("list_column_5", lambda: (self._request("list_column", 5), "")[1])
        im.register_handler("list_column_6", lambda: (self._request("list_column", 6), "")[1])
        im.register_handler("list_column_7", lambda: (self._request("list_column", 7), "")[1])
        im.register_handler("list_column_8", lambda: (self._request("list_column", 8), "")[1])
        im.register_handler("list_column_9", lambda: (self._request("list_column", 9), "")[1])
        im.register_handler("list_column_10", lambda: (self._request("list_column", 10), "")[1])
        self._register_profile_commands(im)
        im.register_handler("sync_view_braille_speech", self._sync_view)

    # ------------------------------------------------------------------ updates
    def _update_check_later(self) -> None:
        """When Kasa starts, and every 30 minutes while it runs (beta testers) or every six hours: look for a newer
        Kasa and ask before installing. Beta builds come out several times a day, and six hours was too slow."""
        def run():
            time.sleep(10)  # after the first announcement
            while not self._stop.is_set():
                self._check_and_ask()
                hours = 0.5 if getattr(self.sr.settings, "beta_updates", False) else 6
                if self._stop.wait(hours * 3600):
                    return
        threading.Thread(target=run, name="kasa-update-check", daemon=True).start()

    def _check_and_ask(self) -> None:
        try:
            from .. import __version__
            from ..core.updater import check
            info = check(__version__, beta=bool(getattr(self.sr.settings, 'beta_updates', False)))
        except Exception as exc:
            self.log(f"update check skipped: {type(exc).__name__}")
            return
        st = self.sr.settings
        if not info or info.version == st.skip_update_version or getattr(self, "_asked_version", "") == info.version:
            return
        if getattr(self, "_updating", ""):
            return
        self._update = info
        self._asked_version = info.version  # asked once per run; "Remind me later" asks again next start
        while self.mode == "focus" or (time.monotonic() - getattr(self, "_last_key_time", 0.0)) < 20:
            if self._stop.wait(15):  # never in the middle of typing: wait for a quiet moment
                return
        notes = f" What is new: {info.notes}" if info.notes else ""
        answer = self._ask_user(f"Kasa version {info.version} is available.{notes} Install it now? Kasa restarts by "
                                "itself after the update.", "Kasa update",
                                choices=["Install now", "Remind me later", "Skip this version"])
        if answer.startswith("Install"):
            self.say(self._update_request(), SpeechPriority.DIRECT_REQUEST)
        elif answer.startswith("Skip"):
            st.skip_update_version = info.version
            self._save_settings_soon()
            self._say_after_box(f"Kasa will not ask about version {info.version} again. Kasa plus U still installs it.")
        else:
            self._say_after_box("Kasa will ask again next time it starts. Kasa plus U installs it any time.")

    def _apply_setup_choices(self) -> bool:
        """Choices from the installer's setup screens, and starting at sign in kept as you chose."""
        st = self.sr.settings
        changed = None
        try:
            from pathlib import Path
            from ..core.setup_choices import apply_from
            exe_dir = Path(sys.executable).parent if getattr(sys, "frozen", False) else None
            changed = apply_from(exe_dir, st) if exe_dir else None
            if changed:
                self.log("setup choices applied: " + ", ".join(sorted(changed)))
                self._save_settings_soon()
            if getattr(sys, "frozen", False):
                from .autostart import enabled, set_enabled
                if enabled() != st.start_at_sign_in:
                    set_enabled(st.start_at_sign_in)
        except Exception:
            self.log("setup choices:\n" + traceback.format_exc())
        return changed is not None

    def _welcome_after_setup(self, installed_setup: bool) -> None:
        st = self.sr.settings
        if st.welcomed:
            return
        st.welcomed = True
        self._save_settings_soon()
        threading.Thread(target=self._first_run_questions, args=(installed_setup,),
                         name="kasa-first-run", daemon=True).start()

    # ----------------------------------------------------------- diagnostics for the Kasa team (by consent)
    def _diag_report(self, kind: str, description: str = "") -> dict:
        from .. import __version__
        from ..core import diagnostics
        from ..core.settings import default_config_dir
        lines = diagnostics.read_log_tail(default_config_dir() / "kasa.log")
        speech = ""
        try:
            speech = self.sr.speech.backend_name
            speech = speech() if callable(speech) else speech
        except Exception:
            pass
        crashed = bool(getattr(self, "startup_notice", "")) if kind == "health" else None
        report = diagnostics.build_report(kind, __version__, self.sr.settings, lines, str(speech), description, crashed)
        self._save_settings_soon()  # keeps the installation's random number
        return report

    def _problem_report_request(self) -> str:
        threading.Thread(target=self._problem_report, name="kasa-report", daemon=True).start()
        return ""

    def _problem_report(self) -> None:
        from .. import __version__
        from ..core import diagnostics
        send, copy = "Send a report", "Copy a report to the clipboard"
        answer = self._ask_user("Create a problem report? It includes a summary of your computer and a "
                                "sanitized excerpt of Kasa's recent log. You can send it to the Kasa team "
                                "or copy it to share yourself.", "Kasa problem report",
                                choices=[send, copy, "Cancel"], restore=False)
        if answer not in (send, copy):
            self._say_after_box("Report canceled.")
            return
        words = self._ask_user("What went wrong? Avoid names, passwords and sensitive information. You can leave this empty.",
                               "Kasa problem report")
        report = self._diag_report("problem", words)
        if answer == copy:
            self._copy_problem_report(report)
            return
        try:
            ok = diagnostics.send(report, __version__)
        except Exception as exc:
            self.log(f"problem report not sent: {type(exc).__name__}")
            ok = False
        if ok:
            self._say_after_box("Your report was sent to the Kasa team.")
        elif self._ask_user("The report could not be sent. Copy it to share yourself?",
                            "Kasa problem report", choices=[copy, "Cancel"]) == copy:
            self._copy_problem_report(report)

    def _copy_problem_report(self, report: dict) -> None:
        import json
        payload = json.dumps(report, ensure_ascii=False, indent=2)
        self._clip_skip = payload
        self._say_after_box("Report copied. Paste it where you want to share it." if set_clipboard_text(payload)
                            else "Kasa could not copy the report.")

    def _offline_assistant_request(self) -> str:
        if not self._assistant_microphone_allowed():
            return "Kasa Assistant is unavailable in this session or protected field."
        if not self.sr.settings.offline_assistant:
            return "Enable the Kasa Assistant microphone in Kasa settings. Press Kasa plus K."
        from ..apps.whatsapp import is_whatsapp
        node = self._focus_node()
        if node is None or not is_whatsapp(node.app_name) or not self._keyboard_focus_is_current():
            return "Open WhatsApp Desktop before starting a draft."
        if not self._offline_assistant_lock.acquire(blocking=False):
            return "Kasa Assistant is already listening or reviewing a draft."
        threading.Thread(target=self._offline_assistant_draft, name="kasa-offline-assistant", daemon=True).start()
        return ""

    def _offline_assistant_draft(self) -> None:
        import subprocess
        from .offline_dictation import listen

        try:
            self.sr.speech.stop()
            def canceled():
                return (getattr(self, "_stop", None) is not None and self._stop.is_set()
                        or not self.sr.settings.offline_assistant or self._focus_state()[0])
            self.say(self._assistant_make_draft(self._assistant_turn_listener(
                lambda prompt, **kwargs: listen(prompt, canceled=canceled, **kwargs))))
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            self.log(f"offline assistant unavailable: {type(exc).__name__}")
            self.say("Kasa Assistant could not use offline speech recognition. Check your microphone and "
                     "installed Windows speech language.")
        finally:
            self._offline_assistant_lock.release()

    def _assistant_make_draft(self, listen) -> str:
        draft = listen("What would you like your WhatsApp message to say?")
        if not draft:
            return "I did not catch a message."
        if self._focus_state()[0] or not self.sr.settings.offline_assistant:
            return ""
        decision = listen(f"Your draft says. {draft} . Say copy draft or cancel.", confirm=True)
        if (decision.casefold().strip() != "copy draft" or self._focus_state()[0]
                or not self.sr.settings.offline_assistant):
            return "Draft discarded."
        self._clip_skip = draft
        if set_clipboard_text(draft):
            return "Draft copied. Paste it into the WhatsApp chat you want to use."
        return "Kasa could not copy your draft."

    def _assistant_send_whatsapp(self, listen) -> str:
        chat, hook = getattr(self, "chat", None), self.hook
        if chat is None or hook is None:
            return "WhatsApp Desktop support is unavailable."
        sequence = getattr(self, "_key_event_sequence", 0)

        def canceled():
            return (self._assistant_wake_canceled()
                    or sequence != getattr(self, "_key_event_sequence", 0))

        input_tick = hook.last_input_tick()
        if input_tick is None:
            return "I could not verify keyboard and mouse activity. No message sent."

        def unchanged_input():
            return canceled() or hook.last_input_tick() != input_tick

        initial = chat.composer_step(unchanged_input)
        if initial is None or initial[1]:
            return "Focus an empty message box in the WhatsApp Desktop chat you want to use."
        identity, _ = initial
        recipient = identity[-1]
        draft = " ".join(listen(f"What would you like to say to {recipient}?", canceled=unchanged_input).split())
        if not draft or len(draft) > 2000 or not draft.isprintable() or unchanged_input():
            return "No message sent."
        if not chat.composer_step(unchanged_input, lambda: hook.send_text(draft), initial):
            return "I could not verify the chat and enter the draft. No message sent."
        staged = chat.composer_step(canceled)
        if staged != (identity, draft):
            return "I could not verify the draft. Check the message box. No message sent."
        input_tick = hook.last_input_tick()
        if input_tick is None:
            return "I could not verify input activity. Your draft was left in the message box."
        answer = listen(f"Your draft to {recipient} says: {draft}. Say send message or cancel.",
                        confirm=True, confirmation="send_message", canceled=unchanged_input)
        if " ".join(answer.casefold().strip(" .!?").split()) != "send message" or unchanged_input():
            return "No message sent. Check the message box for your draft."

        def send():
            if unchanged_input() or any(hook.u32.GetAsyncKeyState(vk) & 0x8000
                                       for vk in (0x10, 0x11, 0x12, 0x5B, 0x5C)):
                return False
            hook.send_key(0x0D)
            return True

        if not chat.composer_step(unchanged_input, send, staged):
            return "The chat or draft could not be verified. No message sent."
        return "I pressed Enter in the verified WhatsApp message box."

    def _alog(self, message: str) -> None:
        """An assistant line in Kasa's log (never what the member said); quiet when there is no log yet."""
        log = getattr(self, "log", None)
        if callable(log):
            log(message)

    def _assistant_mic_blocked(self) -> str:
        """What to tell the member when Windows' privacy settings keep the microphone from Kasa, or ''."""
        from .offline_dictation import RecognitionUnavailable, microphone_block
        stage = microphone_block()
        if stage:
            self._alog(f"assistant microphone blocked by Windows privacy settings: {stage}")
            return RecognitionUnavailable(stage).spoken
        return ""

    def _assistant_summon(self) -> str:
        settings = self.sr.settings
        if not self._assistant_microphone_allowed():
            return "Kasa Assistant is unavailable in this session or protected field."
        if not settings.offline_assistant:
            # Pressing the assistant key is asking for it: allow the microphone for the assistant now.
            settings.offline_assistant = True
            self._save_settings_soon()
        blocked = self._assistant_mic_blocked()
        if blocked:
            return blocked
        if self._assistant_busy:
            self._assistant_restart_requested = True
            self._assistant_summoned.set()
            return "Restarting Kasa Assistant."
        if getattr(self, "_assistant_action_pending", False):
            return "Kasa Assistant is finishing a command."
        from ..speech.natural_voices import unsupported_reason
        if (not self._accurate_listening() and not getattr(self, "_accurate_offered", False)
                and not unsupported_reason()):
            # Windows' desktop recognizer understood very little; offer the accurate one once per session.
            self._accurate_offered = True
            threading.Thread(target=self._offer_accurate_then_summon, name="kasa-assistant-setup",
                             daemon=True).start()
            return ""
        self._assistant_summoned.set()
        return ""

    def _offer_accurate_then_summon(self) -> None:
        st = self.sr.settings
        from ..speech import natural_voices as nv
        if not nv.unsupported_reason() and not self._natural_installed("listening"):
            if self._offer_natural("listening", "Kasa Assistant understands people much better with its accurate "
                                                "speech recognizer. It"):
                st.natural_listening = True
        elif self._natural_installed("listening"):
            st.natural_listening = True
        self._save_settings_soon()
        self._sync_assistant_voice()
        self._assistant_summoned.set()

    def _assistant_wake_toggle(self) -> str:
        settings = self.sr.settings
        if settings.assistant_wake_phrase:
            settings.assistant_wake_phrase = False
            self._save_settings_soon()
            return "Hands-free listening off."
        if not self._assistant_microphone_allowed():
            return "Kasa Assistant is unavailable in this session or protected field."
        blocked = self._assistant_mic_blocked()
        if blocked:   # say why now, instead of listening to silence for Hello Kasa
            return blocked
        # This explicit hands-free toggle authorizes microphone access and background wake listening.
        settings.offline_assistant = True
        settings.assistant_wake_phrase = True
        self._save_settings_soon()
        return "Hands-free listening on. Say Hey Kasa, Hi Kasa, or Hello Kasa to start."

    def _assistant_microphone_allowed(self) -> bool:
        security = self.sr.security
        return not (security.safe_mode or getattr(self, "secure", False) or self._focus_state()[0] or getattr(self, "_mic_test_active", False) or
                    (security.managed and not security.policy.allow_microphone_voice_control))

    def _assistant_wake_canceled(self) -> bool:
        settings = self.sr.settings
        return (self._stop.is_set() or getattr(self, "_assistant_restart_requested", False)
                or not settings.offline_assistant or (not settings.assistant_wake_phrase
                    and not getattr(self, "_assistant_manual_session", False))
                or not self._assistant_microphone_allowed())

    def _assistant_wake_worker(self) -> None:
        from .offline_dictation import RecognitionUnavailable, listen

        retry_at = 0.0
        last_error = ""
        while not self._stop.wait(0.10):
            manual = self._assistant_summoned.is_set()
            if getattr(self, "_assistant_action_pending", False):
                continue
            if not self._offline_assistant_lock.acquire(blocking=False):
                continue
            self._assistant_manual_session = manual
            try:
                if self._assistant_wake_canceled() or (not manual and time.monotonic() < retry_at):
                    if manual:
                        self._assistant_summoned.clear()
                    continue
                from . import offline_dictation as _od
                if manual:
                    self._assistant_summoned.clear()
                    _od.reset_mic_failure()  # explicit retry uses the current default device
                    self._alog("assistant opened from the keyboard")
                blocked = _od.microphone_block()
                if blocked:
                    raise RecognitionUnavailable(blocked)
                first = None
                if not manual:
                    utterance = getattr(self.sr.speech, "current_utterance", None)
                    words = str(getattr(utterance, "original_text", "") or "").casefold()
                    if "hello assistant" in words or "hello kasa" in words:
                        continue  # don't listen to Kasa's own wake-phrase instruction
                    def stop_waiting():
                        # Prevent a wake phrase spoken by Kasa itself from starting a session.
                        reading = getattr(self.sr.speech, "current_utterance", None)
                        spoken = str(getattr(reading, "original_text", "") or "").casefold()
                        self_wake = any(f"{greeting} {name}" in spoken for greeting in ("hello", "hi", "hey")
                                        for name in ("kasa", "assistant"))
                        return self._assistant_summoned.is_set() or self._assistant_wake_canceled() or self_wake
                    from . import offline_dictation as _od
                    if self._accurate_listening() and _od.accurate_mic_usable():
                        # The accurate recognizer hears "Hello Kasa" far better than Windows' desktop recognizer
                        # (which heard 1 to 8 percent of requests on 14 December 2026), and takes a request said in
                        # the same breath: "Hey Kasa, what time is it?"
                        from ..speech import natural_listen
                        try:
                            first = natural_listen.listen_for_wake(stop_waiting)
                        except OSError as exc:
                            _od.note_mic_failure(exc)
                            continue
                        except Exception as exc:
                            _od.note_recognizer_failure(exc)
                            continue
                        if first is None or stop_waiting():
                            continue
                    else:
                        heard = listen("", wake=True, canceled=stop_waiting)
                        if stop_waiting():
                            continue
                        from ..speech.natural_listen import wake_words
                        if not heard or wake_words(heard) != "":
                            continue
                    self._alog("assistant woke on the wake phrase")
                if self._assistant_wake_canceled():
                    continue
                if not manual and first is not None:
                    _od.reset_mic_failure()  # the accurate recognizer captured a confirmed wake
                self._assistant_busy = True
                self.sr.speech.stop(clear_pending=True)
                if first:
                    self._assistant_conversation(listen, first)
                else:
                    self._assistant_conversation(listen)
                last_error = ""
                retry_at = 0.0
            except Exception as exc:
                stage = exc.stage if isinstance(exc, RecognitionUnavailable) else type(exc).__name__
                self._alog(f"assistant recognition unavailable: {stage}")  # never log transcript/child output
                transient = stage in ("microphone", "recognizer-response")
                retry_at = time.monotonic() + (2 if transient else 5)
                if manual or stage != last_error:
                    if transient and self.sr.settings.assistant_wake_phrase:
                        self.say("Kasa Assistant lost the listening session. I will try the microphone again.")
                    else:
                        self.say(exc.spoken if isinstance(exc, RecognitionUnavailable) else
                                 "Kasa Assistant could not complete listening. Check the microphone or use the assistant shortcut.")
                last_error = stage
            finally:
                self._assistant_busy = self._assistant_manual_session = False
                self._assistant_restart_requested = False
                self._offline_assistant_lock.release()

    def _accurate_listening(self) -> bool:
        return bool(getattr(self.sr.settings, "natural_listening", False) and self._natural_installed("listening"))

    def _assistant_turn_listener(self, listen):
        """Only suppress automatic narration during an intentional prompt/listening turn, not idle wake listening."""
        def run(prompt, **kwargs):
            engine = getattr(getattr(self, "sr", None), "speech", None)
            if engine is None:
                return listen(prompt, **kwargs)
            # Count listening turns instead of saving and restoring the flag: two overlapping turns once could
            # leave it on, and every navigation announcement stayed silent until Kasa restarted.
            with _LISTEN_TURNS_LOCK:
                self._listen_turns = getattr(self, "_listen_turns", 0) + 1
                engine.assistant_listening = True
            try:
                quiet = (SpeechPriority.KEYBOARD_NAV, SpeechPriority.CONTINUOUS_READING, SpeechPriority.BACKGROUND)
                for priority in quiet:
                    engine.drop_stale(priority)
                current = getattr(engine, "current_utterance", None)
                if current is not None and getattr(current, "priority", None) in quiet:
                    engine.stop()
                from .offline_dictation import RecognitionUnavailable, reset_mic_failure
                try:
                    return listen(prompt, **kwargs)
                except RecognitionUnavailable as exc:
                    canceled = kwargs.get("canceled") or (lambda: False)
                    if exc.stage not in ("microphone", "recognizer-response") or canceled():
                        raise
                    self._alog("assistant retrying a fresh recognition session")
                    if exc.stage == "microphone":
                        reset_mic_failure()
                    # A failed recognizer may have failed before speaking the question. Repeat
                    # the actual prompt, especially if the next answer is consent to an action.
                    return listen(prompt, **kwargs)
            finally:
                with _LISTEN_TURNS_LOCK:
                    self._listen_turns = max(0, getattr(self, "_listen_turns", 1) - 1)
                    engine.assistant_listening = self._listen_turns > 0
        return run

    def _assistant_target(self):
        from .winevents import foreground_window
        node = self._focus_node()
        return foreground_window(), getattr(node, "runtime_id", None)

    def _assistant_target_current(self, context, *, editor=False):
        if self._assistant_wake_canceled():
            return False
        from .winevents import foreground_window
        hwnd, rid = context
        if hwnd != foreground_window():
            return False
        if editor:
            node = self._focus_node()
            return (node is not None and node.runtime_id == rid and self._assistant_focus_verified()
                    and not self._focus_state()[0])
        return True

    def _assistant_focus_verified(self) -> bool:
        reader = getattr(self, "_uia_reader", None)
        observed = getattr(self, "_focus_observed_event_count", None)
        return (self._keyboard_focus_is_current()
                and (reader is None or observed is None or observed == getattr(reader, "focus_event_count", 0)))

    def _assistant_focus_after_tab(self, before) -> str:
        """Report a newly observed control before the next listening cue, not stale focus."""
        from .winevents import foreground_window
        hwnd, rid = before
        deadline = time.monotonic() + 0.9
        self._wake.set()
        while time.monotonic() < deadline and not self._assistant_wake_canceled():
            if foreground_window() != hwnd:
                return "The window changed. Ask where am I to read the new window."
            node = self._focus_node()
            if node is not None and node.runtime_id != rid and self._assistant_focus_verified():
                if node.is_protected or self._focus_state()[0]:
                    return "Protected field. Use the keyboard to enter private information."
                return node.to_summary()
            time.sleep(0.04)
        return "I pressed Tab but could not confirm the new control. Ask where am I."

    @staticmethod
    def _assistant_yes(answer):
        return " ".join((answer or "").casefold().strip(" .!?").split()) == "yes"

    def _assistant_conversation(self, listen, first_request: str | None = None) -> None:
        from ..speech.assistant_commands import control_target, interpret_request, is_negative_command

        from .offline_dictation import last as heard_info

        from .offline_dictation import ATTENTION
        prompt = ATTENTION  # greet once, then use the ready tone when the recording device is open
        listen = self._assistant_turn_listener(listen)
        from ..speech.assistant_actions import typed_text, wants_dictation
        retry = False
        had_request = False
        while not self._assistant_wake_canceled():
            heard_info.update(heard=False, words=0, conf=None, unsure=False)
            if first_request:
                request, first_request = first_request, None  # said together with the wake phrase
                heard_info.update(heard=True, words=len(request.split()))
            else:
                request = listen(prompt, command=True, canceled=self._assistant_wake_canceled)
                if request:
                    from ..speech.assistant_commands import without_prompt_echo
                    cleaned = without_prompt_echo(request, prompt)
                    if cleaned != request:
                        self._alog(f"assistant removed its own prompt from the start: "
                                   f"{len(request.split()) - len(cleaned.split())} words")
                        request = cleaned
                        heard_info.update(heard=bool(request), words=len(request.split()))
            # A trace of every attempt for problem reports: whether words came, how many and how sure Windows
            # was. Never the words themselves.
            self._alog(f"assistant heard: words={heard_info.get('words', 0)} sure={heard_info.get('conf')} "
                     f"unsure={bool(heard_info.get('unsure'))}")
            if self._assistant_wake_canceled():
                return
            if not request:
                from . import offline_dictation as _od
                mic_failed = bool(_od.MIC_PROBLEM) and not _od.accurate_mic_usable()
                if not heard_info.get("words") and (retry or mic_failed):
                    # No words at all, twice, or the microphone just failed: say what is wrong, not "try again".
                    # Checked afresh each time: on 15 December Kasa kept naming the USB microphone after the user
                    # had switched Windows to the laptop's own microphone.
                    try:
                        from . import microphone_check as _mc
                        problem = _mc.diagnose()
                        if not mic_failed and problem not in (_mc.PRIVACY_ALL, _mc.PRIVACY_APPS, _mc.PRIVACY_DESKTOP,
                                                              _mc.NO_DEVICE):
                            problem = ""  # only sure causes here: staying quiet twice is not a broken microphone
                    except Exception:
                        problem = ""
                    if problem:
                        self._alog(f"assistant microphone problem: {problem}")
                        self.say("I can't hear any sound from your microphone. " + problem)
                        return
                settings = getattr(getattr(self, "sr", None), "settings", None)
                hands_free = getattr(settings, "assistant_wake_phrase", True)
                # After a completed turn, ordinary silence means the user is done.
                # Keep the retry for an unclear answer or the initial greeting.
                if retry or (had_request and hands_free and not heard_info.get("unsure") and not mic_failed):
                    if not hands_free:
                        self.say("Listening ended. Press the Kasa Assistant shortcut to start again.")
                    # In hands-free mode return silently to the wake listener. Do not speak the
                    # wake phrase, create more echo, or keep reopening command recognition.
                    return
                retry = True
                prompt = ("I didn't catch that. Try a short command after the tone."
                          if heard_info.get("unsure") else "I'm listening. Please speak after the tone.")
                continue
            had_request = True
            inline = typed_text(request)
            if wants_dictation(request) or inline is not None:
                reply = self._assistant_dictation_turn(listen, inline)
                if self._assistant_wake_canceled():
                    return
                prompt, retry = f"{reply} Anything else?", False
                continue
            intent = interpret_request(request)
            self._alog(f"assistant understood: {intent or 'no built-in intent'}")  # the intent's name, never words
            if intent == "cancel":
                self.say("Okay.")
                return
            if intent is None and is_negative_command(request):
                prompt, retry = "Okay, I will not do that. Anything else?", False
                continue
            if intent == "whatsapp_voice_send":
                reply = self._assistant_send_whatsapp(listen)
                if self._assistant_wake_canceled():
                    return
                prompt, retry = f"{reply} Anything else?", False
                continue
            if intent and intent.startswith("edit_"):
                problem = self._assistant_edit_problem(intent)
                if problem:
                    prompt, retry = problem + " Anything else?", False
                    continue
                context = self._assistant_target()
                if intent in self._EDIT_CONFIRM:
                    answer = listen(self._EDIT_CONFIRM[intent], confirm=True,
                                    confirmation="yes_no", canceled=self._assistant_wake_canceled)
                    if not self._assistant_yes(answer):
                        prompt, retry = "I left the text as it was. Anything else?", False
                        continue
                if not self._assistant_target_current(context, editor=intent not in ("edit_tab", "edit_previous_tab", "edit_escape", "edit_save")):
                    if self._assistant_wake_canceled():
                        return
                    prompt, retry = "The focused field changed. Nothing was edited. Anything else?", False
                    continue
                reply = self._assistant_edit(intent)
                prompt, retry = (f"{reply} Anything else?" if reply else "Anything else?"), False
                continue
            if intent and intent.startswith("pc_"):
                context = self._assistant_target()
                if intent in self._PC_CONFIRM:
                    answer = listen(self._PC_CONFIRM[intent], confirm=True, confirmation="yes_no",
                                    canceled=self._assistant_wake_canceled)
                    if not self._assistant_yes(answer):
                        prompt, retry = "Okay, I left it. Anything else?", False
                        continue
                if not self._assistant_target_current(context, editor=intent in ("pc_close_tab", "pc_reload")):
                    if self._assistant_wake_canceled():
                        return
                    prompt, retry = "The window or focused control changed. I left it alone. Anything else?", False
                    continue
                reply = self._assistant_pc(intent)
                if intent in ("pc_lock", "pc_mute"):
                    return  # no listening cues on a locked desktop or muted output
                prompt, retry = (f"{reply} Anything else?" if reply else "Anything else?"), False
                continue
            if intent in ("download_media", "inspect_controls"):
                from .uia_adapter import foreground_process_id, process_name
                if process_name(foreground_process_id()).casefold() != "kasabrowser" or self.hook is None:
                    self.say("Open the page in Kasa Browser first.")
                elif not self._assistant_wake_canceled():
                    self.hook.send_key(0x77 if intent == "download_media" else 0x78)
                return
            if intent is None:
                closing = self._assistant_close_named(request)
                if closing is not None:
                    if closing == "pc_close_window":
                        context = self._assistant_target()
                        answer = listen(self._PC_CONFIRM[closing], confirm=True, confirmation="yes_no",
                                        canceled=self._assistant_wake_canceled)
                        if self._assistant_yes(answer) and self._assistant_target_current(context):
                            reply = self._assistant_pc(closing)
                            prompt = f"{reply} Anything else?" if reply else "Anything else?"
                        else:
                            prompt = "Okay, I left it. Anything else?"
                    else:
                        prompt = f"{closing} Anything else?"
                    retry = False
                    continue
            activation_target = control_target(request, activate=True)
            if intent == "activate_control" or activation_target:
                self._assistant_confirm_activation(listen, activation_target)
                return
            reply = self._assistant_do_request(request)
            if reply == ASSISTANT_DONE:
                return  # a Kasa command or typing runs now that the microphone is closed
            if reply is None and self._ai_agent_ready():
                # Anything Kasa has no built-in answer for goes to Kasa AI, which can look at the screen and do
                # the task, asking out loud before anything that sends, pays or deletes.
                self._alog("assistant: handed to Kasa AI")
                reply = self._ai_agent(request, listen) or "Done."
                if self._assistant_wake_canceled():
                    return
                retry = False
                prompt = f"{reply} Anything else?"
                continue
            if reply is None:
                from ..speech.assistant_commands import is_question
                if is_question(request):
                    # A question Kasa has no answer for: say how to look it up instead of "I didn't recognize".
                    retry = False
                    prompt = ("I can't answer that myself. To look it up, say search for, then your question. "
                              "Anything else?")
                    continue
                if retry:
                    self.say("I don't know how to do that yet. Say Hello Assistant and ask what I can do.")
                    return
                retry = True
                prompt = "I didn't recognize that request. Try another request or ask what I can do."
                continue
            if self._assistant_wake_canceled():
                return
            retry = False
            prompt = f"{reply} Anything else?"

    def _assistant_dictation_turn(self, listen, inline: str | None) -> str:
        """Keep instructions separate from the dictated payload and pin the destination."""
        protected, editable = self._focus_state()
        if protected or not editable or not self._assistant_focus_verified():
            return "Move to a verified, unprotected text box first."
        context = self._assistant_target()
        if context[1] is None or not self._assistant_target_current(context, editor=True):
            return "I couldn't confirm the text box. Nothing was typed."
        sequence = getattr(self, "_key_event_sequence", 0)
        hook = getattr(self, "hook", None)
        input_tick = hook.last_input_tick() if hook is not None else None
        injecting = False

        def still_target():
            # Last-input time includes our own injected keystrokes, so check it until injection
            # begins. During injection use the real keyboard-event sequence and current focus.
            return (sequence == getattr(self, "_key_event_sequence", 0)
                    and (injecting or input_tick is None or hook.last_input_tick() == input_tick)
                    and self._assistant_target_current(context, editor=True)
                    and self._focus_state() == (False, True))

        text = inline
        if text is None:
            question = "What do you want to type?"
            text = listen(question, canceled=lambda: not still_target())
            # Dictation is content, not another command; preserve even words like "type" and "please".
            # Reject only an exact echo of the prompt, not a fuzzy partial match that could eat real words.
            if not text or text.casefold().strip(" .!?") in ("cancel", "cancel dictation", "stop dictation",
                                                            question.casefold().strip(" .!?")):
                return "Nothing was typed."
        if not still_target():
            return "The focused field changed or you used the keyboard. Nothing was typed."
        if "\n" in text or "\r" in text:
            # A line break is a real Enter key in the Windows injection path. Keep dictation
            # separate from submit/send actions; a separate, confirmed Enter request is available.
            return "Nothing was typed. Dictate one line at a time, then ask me to press Enter if needed."
        injecting = True
        return self._assistant_type(text, guard=still_target)

    def _assistant_do_request(self, request: str) -> str | None:
        import datetime
        from pathlib import Path
        from ..speech.assistant_commands import control_target, interpret_request, web_search_query

        query = web_search_query(request)
        if query:
            from .web_search import open_search, search_reachable
            if not search_reachable():
                return "I couldn't reach web search. Check your Wi-Fi, wired connection, or mobile hotspot."
            if self._assistant_wake_canceled():
                return ""
            try:
                open_search(query)
            except OSError:
                return "I couldn't open the browser."
            return "Opening your search results."
        intent = interpret_request(request)
        from ..speech.assistant_commands import section_topic
        topic = section_topic(request)
        if topic or intent in ("form_needs", "form_problems", "find_upload", "latest_message"):
            return self._assistant_page_task(intent, topic)
        target = control_target(request)
        if target or intent in {"page_overview", "screen_ocr", "next_line", "previous_line",
                                "next_heading", "previous_heading", "list_controls", "list_buttons", "close_review"}:
            return self._assistant_screen_request(intent, target)
        if intent == "help":
            from ..speech.assistant_actions import help_text
            return help_text()
        if intent == "nearby_text":
            return self._assistant_nearby_text()
        if intent == "focus":
            node = self._focus_node()
            if self._focus_state()[0]:
                return "The focused control is protected."
            if node is None or not self._keyboard_focus_is_current():
                return "I haven't found the focused control yet."
            return node.to_summary()
        if intent == "window":
            return self._read_window_title()
        if intent == "sound_recorder":
            return self._open_sound_recorder()
        if intent == "date":
            today = datetime.date.today()
            return f"Today is {today:%A, %B} {today.day}, {today.year}."
        if intent == "time":
            return datetime.datetime.now().strftime("It is %I:%M %p.").replace("is 0", "is ")
        if intent == "draft":
            from ..apps.whatsapp import is_whatsapp
            from .uia_adapter import foreground_process_id, process_name
            if not is_whatsapp(process_name(foreground_process_id())):
                return "Open WhatsApp Desktop, then ask me to draft a message."
            from .offline_dictation import listen
            return self._assistant_make_draft(
                self._assistant_turn_listener(lambda prompt, **kwargs: listen(
                    prompt, canceled=self._assistant_wake_canceled, **kwargs))
            )
        shell_locations = {"downloads": ("shell:Downloads", "Downloads"),
                           "documents": ("shell:Personal", "Documents"),
                           "settings": ("ms-settings:", "Windows Settings")}
        if intent in shell_locations:
            from subprocess import Popen
            location, label = shell_locations[intent]
            try:
                if intent == "settings":
                    os.startfile(location)
                else:
                    explorer = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "explorer.exe"
                    Popen([str(explorer), location])
            except OSError:
                return f"I could not open {label}."
            return f"Opening {label}."
        apps = {"notepad": ("System32/notepad.exe", "Notepad"),
                "calculator": ("System32/calc.exe", "Calculator"),
                "explorer": ("explorer.exe", "File Explorer")}
        if intent in apps:
            path, label = apps[intent]
            try:
                os.startfile(str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / path))
            except OSError:
                return f"I could not open {label}."
            return f"Opening {label}."
        return self._assistant_more(request)

    # ------------------------------------------------------------------ assistant: commands, opening, typing
    def _assistant_close_named(self, request: str) -> str | None:
        """"Close WhatsApp": "pc_close_window" when that app is the window in front, a reply when it is not, None
        when the request names nothing to close. Kasa never closes a window you are not on."""
        from ..speech.assistant_actions import close_target
        name = close_target(request)
        if not name:
            return None
        from .uia_adapter import foreground_process_id, process_name
        try:
            front = process_name(foreground_process_id()) or ""
            title = self._read_window_title() or ""
        except Exception:
            front, title = "", ""
        plain = lambda text: "".join(ch for ch in text.casefold() if ch.isalnum())
        wanted = plain(name)
        if wanted and (wanted in plain(front) or wanted in plain(title)):
            return "pc_close_window"
        return (f"{name} is not the window in front, so I left it open. Switch to it, then say close this window.")

    def _assistant_more(self, request: str) -> str | None:
        """Kasa's own commands by voice, typing, and opening anything by name."""
        from ..speech.assistant_actions import kasa_command, open_target, split_and, typed_text
        first, rest = split_and(request)
        if rest:
            target = open_target(first)
            if target:
                reply = self._assistant_open(*target)
                # One step at a time: the second part could land in the wrong window while the first opens.
                return f"{reply} When it is open, ask me for the next part." if reply else reply
        command = kasa_command(request)
        if command:
            if command in ("mouse_left_click", "mouse_right_click"):
                return ("I will not click an unidentified screen position by voice. "
                        "Say find the button by name, then activate this control, or use the keyboard mouse commands.")
            handler = self.sr.input_manager._handlers.get(command)
            if handler is None:
                return None
            self._alog(f"assistant runs Kasa command {command}")
            # These handlers return text directly, without opening another dialog or
            # scheduling a UI operation. The previous listen call has already closed its mic.
            if getattr(self, "_assistant_busy", False) and command in (
                    "time_and_battery", "speech_rate_up", "speech_rate_down", "read_window_title"):
                if self._assistant_wake_canceled():
                    return ""
                reply = handler()
                return reply if isinstance(reply, str) and reply else "Done."
            self._assistant_later(handler)
            return ASSISTANT_DONE
        text = typed_text(request)
        if text is not None:
            if getattr(self, "_assistant_busy", False):
                if self._assistant_wake_canceled() or not self._assistant_focus_verified():
                    return "The focused field changed. I did not type anything."
                return self._assistant_type(text)
            self._assistant_later(lambda: self._assistant_type(text))
            return ASSISTANT_DONE
        target = open_target(request)
        if target:
            return self._assistant_open(*target)
        return None

    def _assistant_later(self, action) -> None:
        """Finish an action after the recognizer closes; the wake worker must not reopen it mid-command."""
        from .winevents import foreground_window
        hwnd = foreground_window()
        guarded = hasattr(self, "_stop") and hasattr(self.sr, "settings")
        target = self._assistant_target() if guarded else None
        key_time = getattr(self, "_last_key_time", 0.0)
        self._assistant_action_pending = True

        def run() -> None:
            try:
                lock = getattr(self, "_offline_assistant_lock", None)
                if lock is not None:
                    if not lock.acquire(timeout=3.0):
                        return
                    lock.release()  # handlers may themselves need the lock
                else:
                    time.sleep(0.05)
                if guarded and (self._stop.is_set() or not self.sr.settings.offline_assistant
                                or not self._assistant_microphone_allowed() or foreground_window() != hwnd
                                or self._assistant_target() != target
                                or getattr(self, "_last_key_time", 0.0) != key_time
                                or not self._keyboard_focus_is_current()):
                    return
                try:
                    said = action()
                except Exception:
                    self._alog("assistant action failed")  # never put typed content into a diagnostic
                    said = "That did not work."
                if isinstance(said, str) and said:
                    self.say(said, SpeechPriority.DIRECT_REQUEST)
            finally:
                self._assistant_action_pending = False
        try:
            threading.Thread(target=run, name="kasa-assistant-action", daemon=True).start()
        except Exception:
            self._assistant_action_pending = False
            self._alog("assistant action worker could not start")
            self.say("I could not start that command. Try again.", SpeechPriority.DIRECT_REQUEST)

    _EDIT_KEYS = {  # what each editing request presses: a list of chords
        "edit_delete_letter": [[0x08]], "edit_delete_word": [[0x11, 0x08]],
        "edit_delete_line": [[0x24], [0x10, 0x23], [0x2E]], "edit_delete_all": [[0x11, 0x41], [0x2E]],
        "edit_undo": [[0x11, 0x5A]], "edit_redo": [[0x11, 0x59]], "edit_select_all": [[0x11, 0x41]],
        "edit_copy": [[0x11, 0x43]], "edit_cut": [[0x11, 0x58]], "edit_paste": [[0x11, 0x56]],
        "edit_new_line": [[0x0D]], "edit_new_paragraph": [[0x0D], [0x0D]], "edit_end": [[0x11, 0x23]],
        "edit_start": [[0x11, 0x24]], "edit_tab": [[0x09]], "edit_previous_tab": [[0x10, 0x09]], "edit_escape": [[0x1B]], "edit_save": [[0x11, 0x53]],
    }
    _EDIT_DONE = {
        "edit_delete_letter": "Deleted the last letter.", "edit_delete_word": "Deleted the last word.",
        "edit_delete_line": "Deleted the line.", "edit_delete_all": "Deleted all the text. Say undo to bring it back.",
        "edit_undo": "Undone.", "edit_redo": "Redone.", "edit_select_all": "Selected all.", "edit_copy": "Copied.",
        "edit_cut": "Cut.", "edit_paste": "Pasted.", "edit_new_line": "New line.", "edit_new_paragraph": "New paragraph.",
        "edit_end": "At the end.", "edit_start": "At the start.", "edit_tab": "", "edit_previous_tab": "", "edit_escape": "", "edit_save": "Save requested.",
    }

    _EDIT_CONFIRM = {
        "edit_delete_all": "Delete all the text in this box? Say yes to delete, or no.",
        "edit_delete_line": "Delete this line? Say yes or no.",
        "edit_cut": "Cut the selected text? Say yes or no.",
        "edit_new_line": "Press Enter? In some apps, Enter sends a message or submits a form. Say yes or no.",
        "edit_new_paragraph": "Press Enter twice? In some apps this may send or submit. Say yes or no.",
    }

    # Everyday computer tasks the assistant does with Windows' own keys (VK codes) or its settings pages.
    _PC_KEYS = {
        "pc_volume_up": [[0xAF], [0xAF], [0xAF]], "pc_volume_down": [[0xAE], [0xAE], [0xAE]], "pc_mute": [[0xAD]],
        "pc_play_pause": [[0xB3]], "pc_next_track": [[0xB0]], "pc_previous_track": [[0xB1]],
        "pc_minimize": [[0x5B, 0x28]], "pc_maximize": [[0x5B, 0x26]], "pc_switch_window": [[0x12, 0x09]],
        "pc_show_desktop": [[0x5B, 0x44]], "pc_close_window": [[0x12, 0x73]], "pc_lock": [[0x5B, 0x4C]],
        "pc_screenshot": [[0x5B, 0x2C]], "pc_new_tab": [[0x11, 0x54]], "pc_close_tab": [[0x11, 0x57]],
        "pc_next_tab": [[0x11, 0x09]], "pc_previous_tab": [[0x11, 0x10, 0x09]], "pc_reload": [[0x74]],
        "pc_back": [[0x12, 0x25]], "pc_forward": [[0x12, 0x27]], "pc_address_bar": [[0x11, 0x4C]],
        "pc_scroll_down": [[0x22]], "pc_scroll_up": [[0x21]],
    }
    _PC_SETTINGS = {
        "pc_wifi_settings": ("ms-settings:network-wifi", "Wi-Fi settings opened."),
        "pc_bluetooth_settings": ("ms-settings:bluetooth", "Bluetooth settings opened."),
        "pc_sound_settings": ("ms-settings:sound", "Sound settings opened."),
        "pc_display_settings": ("ms-settings:display", "Display settings opened."),
        "pc_windows_update": ("ms-settings:windowsupdate", "Windows Update opened."),
    }
    _PC_DONE = {
        "pc_volume_up": "Louder.", "pc_volume_down": "Softer.", "pc_mute": "Sound muted or unmuted.",
        "pc_play_pause": "", "pc_next_track": "Next track.", "pc_previous_track": "Previous track.",
        "pc_minimize": "", "pc_maximize": "", "pc_switch_window": "", "pc_show_desktop": "", "pc_close_window": "",
        "pc_lock": "", "pc_screenshot": "Screenshot saved in Pictures, Screenshots.", "pc_new_tab": "",
        "pc_close_tab": "", "pc_next_tab": "", "pc_previous_tab": "", "pc_reload": "Reloading.", "pc_back": "",
        "pc_forward": "", "pc_address_bar": "", "pc_scroll_down": "", "pc_scroll_up": "",
    }
    _PC_CONFIRM = {
        "pc_close_window": "Close this window? Anything not saved may be lost. Say yes to close it, or no.",
        "pc_close_tab": "Close this tab? Unsaved information may be lost. Say yes or no.",
        "pc_reload": "Refresh this page? Unsaved information may be lost. Say yes or no.",
        "pc_lock": "Lock the computer? Say yes to lock it, or no.",
    }

    def _assistant_pc(self, intent: str) -> str:
        """Do an everyday computer task for the assistant: the same keys a person would press."""
        if intent in self._PC_SETTINGS:
            page, done = self._PC_SETTINGS[intent]
            os.startfile(page)  # noqa: S606 - fixed Windows settings address
            return done
        if intent == "pc_lock":
            import ctypes
            ctypes.windll.user32.LockWorkStation()  # Windows does not accept a pretend Windows+L
            return ""
        if self.hook is None:
            return "I can't press keys right now."
        if self._focus_state()[0] and intent not in ("pc_volume_up", "pc_volume_down", "pc_mute"):
            return "Not while you are in a password box."
        for chord in self._PC_KEYS[intent]:
            self.hook.send_chord(chord)
            time.sleep(0.05)
        self._alog(f"assistant pressed: {intent}")
        return self._PC_DONE.get(intent, "")

    def _assistant_edit_problem(self, intent: str) -> str:
        if intent in ("edit_tab", "edit_previous_tab", "edit_escape", "edit_save"):
            return "" if self.hook is not None else "I can't press keys right now."
        protected, editable = self._focus_state()
        if protected:
            return "I won't change a password or protected field. Please do it yourself."
        if not editable:
            return "Move to a text box first, then ask me again."
        return "" if self.hook is not None else "I can't press keys right now."

    def _assistant_edit(self, intent: str) -> str:
        """Press the keys for an editing request, then read what is left on the line, as you would hear it."""
        problem = self._assistant_edit_problem(intent)
        if problem:
            return problem
        node = self._focus_node()
        before = self._assistant_target() if intent in ("edit_tab", "edit_previous_tab") else None
        for chord in self._EDIT_KEYS[intent]:
            self.hook.send_chord(chord)
            time.sleep(0.03)
        typed = getattr(self.echo, "_typed", None)
        if intent == "edit_delete_letter" and typed:
            typed.pop()
        elif typed is not None and intent not in ("edit_copy", "edit_select_all", "edit_save", "edit_escape"):
            typed.clear()
        self._alog(f"assistant edited: {intent}")
        if before is not None:
            return self._assistant_focus_after_tab(before)
        if node is not None and intent.startswith(("edit_delete", "edit_undo", "edit_redo", "edit_paste", "edit_cut")):
            def read_line_after():
                self._caret_requests.append((node.runtime_id, UNIT_LINE, 0, False, False))
                self._wake.set()
            threading.Timer(0.35, read_line_after).start()  # what is left on the line, after the words below
        return self._EDIT_DONE[intent]

    def _assistant_type(self, text: str, *, guard=None) -> str:
        protected, editable = self._focus_state()
        if protected:
            return "I won't type into a password or protected field. Please type it yourself."
        if not editable:
            return "Move to a text box first, then ask me to type."
        if self.hook is None:
            return "I could not type that."
        if guard is not None and not guard():
            return "The text box changed. Nothing was typed."
        typed = self.hook.send_text(text, guard=guard) if guard is not None else self.hook.send_text(text)
        if not typed:
            return "Typing stopped. Some text may already have been entered. Check the text box before trying again."
        if guard is not None and not guard():
            return "Typing finished but the focus changed. Check the text box before continuing."
        if getattr(self, "echo", None) is not None:
            self.echo.note_typed(text)  # Backspace then says what it deletes, as for your own typing
        try:
            node = self._focus_node()
        except Exception:
            node = None
        if node is not None:
            def look_again():
                self._caret_requests.append((node.runtime_id, None, 0, False, False))
                self._wake.set()
            threading.Timer(0.3, look_again).start()  # and Kasa knows the character before the caret again
        self._alog(f"assistant typed {len(text)} characters")
        words = len(text.split())
        return f"Typed {words} word{'s' if words != 1 else ''}."

    @staticmethod
    def _kasa_browser() -> Path | None:
        browser = Path(sys.executable).with_name("Browser") / "KasaBrowser.exe"
        return browser if getattr(sys, "frozen", False) and browser.is_file() else None

    def _assistant_open(self, kind: str, value: str) -> str:
        import subprocess
        from ..speech.assistant_actions import FOLDERS
        try:
            if kind == "kasa_browser":
                browser = self._kasa_browser()
                if browser is None:
                    return "Kasa Browser is not installed with this copy of Kasa."
                subprocess.Popen([str(browser)])
                return "Opening Kasa Browser."
            if kind == "website":
                browser = self._kasa_browser()
                if browser is not None:
                    subprocess.Popen([str(browser), value])
                else:
                    os.startfile(value)
                from urllib.parse import urlparse
                host = urlparse(value).netloc.removeprefix("www.")
                return "Searching the web." if host == "bing.com" else f"Opening {host} in Kasa Browser."
            if kind == "folder":
                location, label = FOLDERS[value]
                explorer = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "explorer.exe"
                subprocess.Popen([str(explorer), location])
                return f"Opening {label}."
        except OSError:
            return "I could not open that."
        return self._assistant_open_named(value)

    def _start_apps(self) -> list:
        """Every app in the Start menu (desktop and Store apps), from Windows itself. Cached for ten minutes."""
        import json
        import subprocess
        cached = getattr(self, "_start_apps_cache", None)
        if cached and time.monotonic() - cached[0] < 600:
            return cached[1]
        apps: list = []
        try:
            out = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                 "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | Select-Object Name, AppID | "
                 "ConvertTo-Json -Compress"],
                capture_output=True, encoding="utf-8", timeout=20,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
            data = json.loads(out or "[]")
            for item in data if isinstance(data, list) else [data]:
                name, app_id = str(item.get("Name") or ""), str(item.get("AppID") or "")
                if name and app_id and not name.casefold().startswith("uninstall"):
                    apps.append((name, app_id))
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
        self._start_apps_cache = (time.monotonic(), apps)
        return apps

    @staticmethod
    def _personal_files(limit_s: float = 3.0, limit_n: int = 20000) -> list:
        """Files and folders in your own folders (Desktop, Documents, Downloads, Music, Pictures, Videos,
        OneDrive), three levels deep, within a few seconds. Hidden and system folders are skipped."""
        home = Path.home()
        roots = [home / name for name in ("Desktop", "Documents", "Downloads", "Music", "Pictures", "Videos")]
        onedrive = os.environ.get("OneDrive")
        if onedrive:
            roots += [Path(onedrive), Path(onedrive) / "Desktop", Path(onedrive) / "Documents"]
        found, seen, deadline = [], set(), time.monotonic() + limit_s
        for root in roots:
            if not root.is_dir():
                continue
            stack = [(root, 0)]
            while stack and len(found) < limit_n and time.monotonic() < deadline:
                folder, depth = stack.pop()
                try:
                    entries = list(os.scandir(folder))
                except OSError:
                    continue
                for entry in entries:
                    if entry.name.startswith((".", "$", "~")) or entry.path in seen:
                        continue
                    seen.add(entry.path)
                    is_dir = entry.is_dir(follow_symlinks=False)
                    stem = entry.name if is_dir else os.path.splitext(entry.name)[0]
                    found.append((stem, entry.path))
                    if is_dir and depth < 3 and entry.name.casefold() not in ("node_modules", "appdata"):
                        stack.append((Path(entry.path), depth + 1))
        return found

    def _assistant_open_named(self, name: str) -> str:
        """Open an app, or a file or folder of yours, by the name you said. Asks when several match."""
        import subprocess
        from ..speech.assistant_actions import best_matches, is_program
        explorer = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "explorer.exe"
        apps = best_matches(name, self._start_apps(), limit=5)
        exact_app = apps and " ".join(apps[0][0].casefold().split()) == " ".join(name.split())
        if apps and (exact_app or len(apps) == 1):
            subprocess.Popen([str(explorer), f"shell:AppsFolder\\{apps[0][1]}"])
            return f"Opening {apps[0][0]}."
        files = best_matches(name, self._personal_files(), limit=8)
        choices = [(f"{label}, app", ("app", value)) for label, value in apps]
        for label, path in files:
            where = Path(path).parent.name
            kind = "folder" if os.path.isdir(path) else (Path(path).suffix.lstrip(".").upper() + " file")
            choices.append((f"{label}, {kind} in {where}", ("path", path)))
        if not choices:
            return f"I couldn't find an app, file or folder called {name}."
        if len(choices) == 1:
            picked = choices[0][1]
        else:
            labels = [label for label, _ in choices][:9]
            answer = self._ask_user(f"Which one should I open for {name}?", "Kasa Assistant", choices=labels + ["Cancel"])
            if answer not in labels:
                return ""
            picked = dict(choices)[answer]
        kind, value = picked
        if kind == "app":
            subprocess.Popen([str(explorer), f"shell:AppsFolder\\{value}"])
            return "Opening it."
        if is_program(value):
            return ("That is a program file. For your safety I don't start programs found on disk. "
                    "Open it yourself if you trust it.")
        try:
            os.startfile(value)
        except OSError:
            return "I could not open that."
        return f"Opening {Path(value).name}."

    @staticmethod
    def _open_sound_recorder() -> str:
        from ..apps.sound_recorder import APP_ID
        try:
            os.startfile(APP_ID)
        except OSError:
            return "Windows Sound Recorder could not open. Check whether it is installed."
        return "Opening Windows Sound Recorder."

    def _recorder_request(self) -> str:
        lock = self.__dict__.setdefault("_recorder_dialog_lock", threading.Lock())
        if self._focus_state()[0] or getattr(self, "_mic_test_active", False) or not lock.acquire(blocking=False):
            return "Sound Recorder review is unavailable right now."
        def run():
            try:
                self._recorder_dialog()
            finally:
                lock.release()
        try:
            threading.Thread(target=run, name="kasa-recorder", daemon=True).start()
        except Exception:
            lock.release()
            raise
        return ""

    def _recorder_dialog(self) -> None:
        from ..apps.sound_recorder import is_sound_recorder, REVIEW_TYPES
        from .uia_adapter import UIAReader, foreground_process_id, foreground_window_title, process_name
        from .winevents import foreground_window

        hwnd = foreground_window()
        in_recorder = is_sound_recorder(process_name(foreground_process_id()), foreground_window_title())
        open_app, test_mic, review = "Open Windows Sound Recorder", "Record and replay a microphone sample", "Review recording controls"
        choices = [review, test_mic] if in_recorder else [open_app, test_mic]
        choice = self._ask_user("Choose a recorder action.", "Kasa Sound Recorder", choices=choices)
        if choice == open_app:
            self._say_after_box(self._open_sound_recorder())
        elif choice == test_mic:
            self._recorder_microphone_test()
        elif choice == review:
            try:
                if foreground_window() != hwnd:
                    self._say_after_box("Return to Sound Recorder and try again.")
                    return
                reader = UIAReader()
                root = reader._uia.ElementFromHandle(hwnd)
                if not root:
                    self._say_after_box("Sound Recorder is no longer available.")
                    return
                controls = reader.recorder_controls(root, REVIEW_TYPES)
                if not controls:
                    self._say_after_box("Windows exposed no available recording controls. "
                                        "You can try Tab, or use Kasa's microphone sample.")
                    return
                answer = self._ask_user("Choose a control to move focus to it.", "Sound Recorder controls",
                                        choices=list(controls) + ["Cancel"])
                if answer in controls:
                    if foreground_window() != hwnd:
                        self._say_after_box("Return to Sound Recorder and try again.")
                        return
                    element = controls[answer]
                    if not element.CurrentIsEnabled or element.CurrentIsOffscreen or not element.CurrentIsKeyboardFocusable:
                        self._say_after_box("That control is no longer available. Review the controls again.")
                        return
                    element.SetFocus()  # never invoke or start a recording on the user's behalf
                    self._say_after_box("Focus moved to " + answer.split(". ", 1)[-1])
            except Exception as exc:
                self.log(f"Sound Recorder control review failed: {type(exc).__name__}")
                self._say_after_box("Kasa could not read the recording controls. Try Tab or use Kasa's microphone sample.")

    def _recorder_microphone_test(self) -> None:
        from .microphone_check import record_and_play

        if not self._assistant_microphone_allowed():
            self._say_after_box("Microphone access is unavailable in this session.")
            return
        self._mic_test_active = True
        acquired = False
        try:
            acquired = self._offline_assistant_lock.acquire(timeout=2.0)
            if not acquired:
                self._say_after_box("The microphone is busy. Try again in a moment.")
                return
            line = "Starting a four second microphone sample. Speak after this announcement."
            self.sr.speech.stop(clear_pending=True)
            self.say(line)
            if not self._wait_spoken(getattr(self, "_say_all_run", 0), line):
                return
            if record_and_play(self._stop.wait):
                self.say("Microphone sample finished.")
        except (OSError, ValueError) as exc:
            self.log(f"microphone sample failed: {type(exc).__name__}")
            self.say("Could not record or play your sample. Check Windows microphone access and the default input.")
        finally:
            if acquired:
                self._offline_assistant_lock.release()
            self._mic_test_active = False

    def _assistant_confirm_activation(self, listen, target: tuple[str, str] | None) -> None:
        from ..speech.assistant_commands import matching_controls
        from .winevents import foreground_window

        buffer = self.buffer
        if (self._assistant_wake_canceled() or not self._keyboard_focus_is_current()
                or self.mode not in ("browse", "focus") or buffer is None):
            self.say("I can activate labeled controls on the current web page.")
            return
        item = buffer.current
        if target:
            matches = matching_controls(buffer.items, *target)
            if len(matches) != 1:
                self.say("I need one matching control. Ask me to list the controls first.")
                return
            item = buffer.items[matches[0]]
        if (item is None or item.kind not in ("button", "link", "checkbox") or not item.name.strip()
                or item.protected or item.handle is None):
            self.say("I couldn't identify an activatable control. Ask me to find a named button, link, or checkbox.")
            return
        hwnd = foreground_window()
        title = self._read_window_title()
        name, kind = item.name, item.kind
        answer = listen(f"Activate {name[:120]}, {kind}, in {title[:120]}? Say activate control or cancel.",
                        activate=True, canceled=self._assistant_wake_canceled)
        if answer.casefold().strip() != "activate control" or self._assistant_wake_canceled():
            self.say("Control activation canceled.")
            return
        self._request("voice_activate", hwnd, title, buffer, item, name, kind, time.monotonic() + 3,
                      getattr(self, "_assistant_manual_session", False))

    def _assistant_activate_now(self, reader, hwnd, title, buffer, item, name, kind, deadline, manual=False) -> None:
        from .winevents import foreground_window

        def current() -> bool:
            enabled = (self.sr.settings.offline_assistant and self._assistant_microphone_allowed()
                       and not self._stop.is_set()) if manual else not self._assistant_wake_canceled()
            return (time.monotonic() <= deadline and enabled
                    and self.mode in ("browse", "focus") and self.buffer is buffer
                    and hwnd == foreground_window() and title == self._read_window_title())

        if not current():
            self.say("The page changed or confirmation expired. Ask me to find the control again.")
            return
        try:
            doc, focused = reader.web_document_for_focus()
            el = item.handle
            expected_type = {"button": 50000, "link": 50005, "checkbox": 50002}[kind]
            if (not doc or not focused or focused.CurrentIsPassword
                    or buffer.doc_key != reader.runtime_key(doc) + "|" + (doc.CurrentName or "")
                    or el.CurrentControlType != expected_type or (el.CurrentName or "").strip() != name.strip()
                    or not el.CurrentIsEnabled
                    or el.CurrentIsPassword or not current()):
                self.say("I couldn't verify the same control is still available.")
                return
            from comtypes.gen.UIAutomationClient import IUIAutomationInvokePattern, IUIAutomationTogglePattern
            if kind == "checkbox":
                el.GetCurrentPattern(10015).QueryInterface(IUIAutomationTogglePattern).Toggle()
            else:
                el.GetCurrentPattern(10000).QueryInterface(IUIAutomationInvokePattern).Invoke()
        except Exception:
            self.say("Windows did not confirm that the control was activated. Check the page before trying again.")
            return
        self._page_changed = time.monotonic()
        self.say(f"Activated {name[:120]}.")

    def _assistant_nearby_text(self) -> str:
        from .vision_util import nearby_control_rect
        from ..vision_comm.windows_ocr import foreground_window_rect

        node = self._focus_node()
        if self._focus_state()[0] or not self._keyboard_focus_is_current() or not node or not node.bounds:
            return "I don't have a visible, unprotected control in focus."
        try:
            window = foreground_window_rect()
            area = nearby_control_rect(node.bounds, window[1:])
            if area is None:
                return "The focused control is outside the visible window."
            lines = self._get_ocr().recognize(*area)
            if (window != foreground_window_rect() or self._focus_node() is not node
                    or self._focus_state()[0]):
                return "Focus changed during recognition. Ask me to inspect the control again."
        except Exception:
            return "I couldn't read the text near this control."
        words = " ".join(line.text for line in lines)[:300]
        return f"Visible text near the focused control. {words}" if words else "I found no visible text near this control."

    def _assistant_page_task(self, intent: str | None, topic: str | None) -> str:
        """Questions about the page: its form, what stops it being sent, a section, the upload button, the latest
        message. Answers come from Kasa's copy of the page and move your reading place there; nothing is pressed."""
        from ..reading import page_tasks
        if self._focus_state()[0]:
            return "I can't look at the page while you are in a protected field."
        buffer = self.buffer
        if self.mode not in ("browse", "focus") or buffer is None or not buffer.items:
            return "I can only do that on a web page or web app. Open the page first."
        if topic:
            words, index = page_tasks.find_section(buffer.items, topic)
        else:
            task = {"form_needs": page_tasks.form_needs, "form_problems": page_tasks.form_problems,
                    "find_upload": page_tasks.find_upload, "latest_message": page_tasks.latest_message}[intent]
            words, index = task(buffer.items)
        self._alog(f"assistant page task: {topic and 'section' or intent}, found={index is not None}")
        if index is not None:
            buffer.index = index
            self.mode = "browse"
            self._typing_field = False
            self._char_pos = -1
            self._request("scroll", buffer.current)
            if buffer.current is not None and buffer.current.kind in ("edit", "combo box"):
                words += " Press Enter to type there."
        return words

    def _assistant_screen_request(self, intent: str | None, target: tuple[str, str] | None) -> str:
        from ..speech.assistant_commands import matching_controls

        if self._focus_state()[0]:
            return "Screen review is unavailable in protected input."
        if intent == "screen_ocr":
            return self._capture_ocr_review()
        if intent == "close_review":
            if self.mode != "ocr":
                return "Screen review is already closed."
            self._leave_ocr()
            return "Screen review closed."
        if not self._keyboard_focus_is_current():
            return "The active window changed. Ask again once Kasa has found focus."
        buffer = self.buffer
        if self.mode not in ("browse", "focus", "ocr") or buffer is None or not buffer.items:
            if intent == "page_overview":
                return self._capture_ocr_review()
            return "I don't have a page to navigate. Ask me to scan the screen for visible text."
        if self.mode == "ocr":
            from .winevents import foreground_window
            captured_buffer, captured_area = getattr(self, "_ocr_review_target",
                                                      getattr(self, "_ocr_capture", (None, None)))
            if buffer is not captured_buffer or not captured_area or captured_area[0] != foreground_window():
                return "This screen review is from another view. Ask me to scan the screen again."
            if target or intent in ("next_heading", "previous_heading", "list_controls", "list_buttons"):
                return "Screen recognition found text. It does not identify buttons or headings."
        if target:
            name, kind = target
            matches = matching_controls(buffer.items, name, kind)
            if not matches:
                return f"I couldn't find a {kind} labeled {name}. You can ask me to list controls or scan the screen."
            if len(matches) != 1:
                return f"I found {len(matches)} controls labeled {name}. Ask for the next heading or move through the page."
            buffer.index = matches[0]
            self.mode = "browse"
            self._char_pos = -1
            self._request("scroll", buffer.current)
            return f"At {buffer.current.speech()}."
        if intent in ("list_controls", "list_buttons", "page_overview"):
            if self.mode == "ocr":
                return f"Screen recognition found {len(buffer.items)} lines. {buffer.current.speech()[:250]}"
            kinds = {"button", "link", "edit", "checkbox", "combo box"}
            if intent == "page_overview":
                kinds.add("heading")
            elif intent == "list_buttons":
                kinds = {"button"}
            found = [item for item in buffer.items if item.kind in kinds and not item.protected]
            if not found:
                return "The page exposes no matching controls. Ask me to scan the screen for visible text."
            spoken = ", ".join(item.speech()[:75] for item in found[:6])
            return f"I found {len(found)} matching items. {spoken}."
        if intent in ("next_heading", "previous_heading"):
            item, words = buffer.quick_nav("h", backwards=intent == "previous_heading")
        else:
            item, words = buffer.move(1 if intent == "next_line" else -1)
        if item is not None:
            self._char_pos = -1
            if self.mode != "ocr":
                self.mode = "browse"
                self._request("scroll", item)
        return words[:250]

    COMMUNITY_URL = "https://chat.whatsapp.com/BhE5xVMjQtr3GaxWLgdz4w"

    def _open_community(self) -> str:
        """Kasa+Alt+J: the testers' WhatsApp community, where people send issues and ideas."""
        import os
        try:
            os.startfile(self.COMMUNITY_URL)  # opens WhatsApp or the browser
        except OSError as exc:
            self.log(f"community link not opened: {type(exc).__name__}")
            return "The community link could not be opened. It is on the Kasa website, kasa dot netwavesolution dot net."
        return "Opening the Kasa community on WhatsApp. Join it and send your issues and ideas there."

    # ------------------------------------------------------------------ WhatsApp actions
    def _wa_controls(self, reader, scopes) -> list:
        """(name, element) of buttons and menu items inside ``scopes``, at most a few hundred."""
        cond = reader._uia.CreateOrCondition(reader._uia.CreatePropertyCondition(30003, 50000),   # Button
                                             reader._uia.CreatePropertyCondition(30003, 50011))   # MenuItem
        out = []
        for scope in scopes:
            try:
                found = scope.FindAll(4, cond)
                for i in range(min(found.Length, 300)):
                    el = found.GetElement(i)
                    out.append((el.CurrentName or "", el))
            except Exception:
                continue
        return out

    def _wa_windows(self, reader) -> list:
        """WhatsApp's windows (the main one, a call window) and Windows notifications (an incoming call)."""
        from .uia_adapter import process_name
        from ..apps.whatsapp import WHATSAPP_PROCESSES
        from ..core.calm import TOAST_HOSTS
        out = []
        try:
            kids = reader._uia.GetRootElement().FindAll(2, reader._uia.CreateTrueCondition())  # top windows
            for i in range(min(kids.Length, 80)):
                w = kids.GetElement(i)
                try:
                    owner = process_name(w.CurrentProcessId).lower().removesuffix(".exe")
                except Exception:
                    continue
                if owner in WHATSAPP_PROCESSES or (owner in TOAST_HOSTS and owner != "explorer"):
                    out.append(w)
        except Exception:
            self.log("whatsapp: could not list windows:\n" + traceback.format_exc())
        return out

    def _wa_press(self, reader, scopes, wanted, label: str, guard=None) -> bool:
        from ..apps.wa_actions import best_match
        controls = self._wa_controls(reader, scopes)
        i = best_match([n for n, _ in controls], wanted)
        if i is None:
            if self.sr.settings.debug_log:
                self.log(f"whatsapp: no {label} button among {len(controls)} controls")
            return False
        if guard is not None and not guard():
            return False
        el = controls[i][1]
        from types import SimpleNamespace
        result = reader.activate(SimpleNamespace(handle=el))
        self.log(f"whatsapp: pressed {label} ({result})")
        return result != "failed"

    def _wa_close_context(self):
        node = self._focus_node()
        chat = getattr(self, "chat", None)
        return (getattr(node, "runtime_id", None), getattr(node, "name", None),
                getattr(chat, "pane_key", ""), getattr(chat, "title", ""))

    def _wa_close_chat(self, hwnd: int, requested_at=None, requested_context=None) -> None:
        from .winevents import foreground_window
        from ..apps.wa_actions import close_chat

        hook = self.hook
        if hook is None or not self._wa_close_lock.acquire(blocking=False):
            return
        try:
            original_context = self._wa_close_context() if requested_context is None else requested_context
            def still_here() -> bool:
                return bool(hwnd and hwnd == foreground_window() and not self._stop.is_set()
                            and self._wa_close_context() == original_context
                            and self._wa_chat_shortcut_context(self._focus_node())
                            and (requested_at is None or getattr(self, "_last_move_key", 0.0) <= requested_at))

            def modifiers_down() -> bool:
                return any(hook.u32.GetAsyncKeyState(vk) & 0x8000 for vk in (0x10, 0x11, 0x12, 0x5B, 0x5C))

            def in_message() -> bool:
                node = self._focus_node()
                return node is not None and self._is_wa_message(node)

            sent_at = [0.0]
            original = self._focus_node()
            def in_chat() -> bool:
                node = self._focus_node()
                return (getattr(self, "_focus_observed_at", 0.0) > sent_at[0] and node is not None
                        and original is not None and node.runtime_id == original.runtime_id
                        and node.name == original.name and self._is_wa_message(node))

            def escape():
                sent_at[0] = time.monotonic()
                hook.send_key(0x1B)
                self._wake.set()
                chat = getattr(self, "chat", None)
                if chat is not None:
                    chat.invalidate()
                else:
                    self._chat_changed("", "")
            close_chat(still_here, modifiers_down, escape, in_message, in_chat, self._stop.wait)
        finally:
            self._wa_close_lock.release()

    def _wa_popup_check(self, hwnd: int, pressed_at: float) -> None:
        from .winevents import foreground_window
        if self._stop.wait(0.7):
            return
        if hwnd != foreground_window() or getattr(self, "_last_move_key", 0.0) > pressed_at + 0.05:
            return
        node = self._focus_node()
        if node is not None and (node.role in (Role.MENU, Role.MENU_ITEM) or wa_options_open(node) and
                                 node.role != Role.BUTTON):
            return  # focus went into it: it was read
        self._request("wa_popup", hwnd, pressed_at)

    def _wa_look_later(self, req) -> None:
        if getattr(self, "_wa_look_busy", False):
            return  # one search at a time: a new key press makes the old one pointless anyway
        self._wa_look_busy = True
        threading.Thread(target=self._wa_look, args=(req,), name="kasa-wa-look", daemon=True).start()

    def _wa_look(self, req) -> None:
        from .winevents import foreground_window
        op = req[0]
        try:
            reader = self.sr_reader()
            pressed_at = req[2] if op == "wa_popup" else req[3]

            def still_here():
                return req[1] == foreground_window() and getattr(self, "_last_move_key", 0.0) <= pressed_at + 0.05

            if not still_here():
                return
            if op == "wa_popup":
                found = reader.wa_open_popup()
                if found is None or not still_here():
                    return
                kind, first = found
                # The reaction row goes left and right (Up and Down did nothing, owner 20 December).
                self.say("Reactions. Left and Right arrows choose, Enter reacts, Escape closes."
                         if kind == "Reactions" else "Menu. Up and Down arrows choose, Enter selects.",
                         SpeechPriority.KEYBOARD_NAV)
                try:
                    first.SetFocus()  # its focus announcement reads the first item
                except Exception:
                    self.say("Use the arrow keys to choose.", SpeechPriority.KEYBOARD_NAV)
            else:
                row = reader.wa_chat_list_row(req[2])
                if not still_here():
                    return
                if row is not None:
                    try:
                        row.SetFocus()  # the focus announcement reads the chat, as an arrow key would
                    except Exception:
                        row = None
                if row is None:
                    self.say("Chat list. Use the arrow keys to move through your chats.", SpeechPriority.KEYBOARD_NAV)
        except Exception:
            self.log("whatsapp look:\n" + traceback.format_exc())
        finally:
            self._wa_look_busy = False

    def _wa_after_escape(self, hwnd: int, pressed_at: float, title: str = "") -> None:
        """Back from a chat to the chat list: WhatsApp leaves focus on an unnamed part of the window, so nothing
        was said until an arrow key (owner, 20 December: "a blind person will feel the speech has stopped").
        If focus is still on nothing readable a moment later, Kasa puts it on the chat you left and reads it."""
        from .winevents import foreground_window
        if self._stop.wait(0.9):
            return
        if hwnd != foreground_window() or getattr(self, "_last_move_key", 0.0) > pressed_at + 0.05:
            return  # you have moved on yourself
        node = self._focus_node()
        if node is not None and (node.name or "").strip() and node.role != Role.UNKNOWN:
            return  # focus is on something that was read
        self._request("wa_list_focus", hwnd, title, pressed_at)

    def _wa_action(self, op: str, context=None) -> None:
        from ..apps import wa_actions as wa
        try:
            if op.startswith("close:"):
                if context is not None and self._focus_node() is not context[1]:
                    return
                self._wa_close_chat(int(op.partition(":")[2]), context[2] if context else None,
                                    self._wa_close_context())
                return
            from .winevents import foreground_window
            def still_here():
                if context is None:
                    return True
                hwnd, original, received = context
                return (hwnd == foreground_window() and original is not None
                        and getattr(self, "_last_move_key", 0.0) <= received
                        and self._focus_node() is original)
            if not still_here():
                return
            node = self._focus_node()
            if op == "copy":
                if node is not None and self._is_wa_message(node, self._wa_in_conversation(node)) and not self._focus_state()[0]:
                    self._copy_text(wa.message_text(node.name))
                return
            reader = self.sr_reader()
            if op in ("home", "row_end"):
                kind, target = self._wa_edge_row(reader, getattr(reader, "last_focus_el", None), op == "row_end")
                if not still_here():
                    return
                if kind == "move":
                    target.SetFocus()  # the focus announcement reads the chat
                elif kind == "edge":
                    self.say("Top." if op == "home" else "Bottom.", SpeechPriority.KEYBOARD_NAV)
                # "unknown": the list could not be read, so say nothing rather than claim a false edge.
                return
            if op in ("menu", "reply"):
                if not still_here():
                    return
                if not self._wa_open_options(node, context):
                    self.say("This message's options did not open.", SpeechPriority.DIRECT_REQUEST)
                    return
                if op == "menu":
                    here = self._focus_node()
                    if here is None or here.role not in (Role.MENU, Role.MENU_ITEM):
                        found = reader.wa_open_popup()  # open but without focus: go into it, so arrows choose
                        if found is not None:
                            try:
                                found[1].SetFocus()
                            except Exception:
                                pass
                    return  # the options are open: WhatsApp reads them as you arrow
            if op == "reply":
                deadline = time.monotonic() + 2.0
                hwnd = foreground_window()
                first = True
                while time.monotonic() < deadline:
                    if not first:
                        time.sleep(0.08)
                    first = False
                    if hwnd != foreground_window() or (context and getattr(self, "_last_move_key", 0.0) > context[2]):
                        return
                    menus = reader.wa_open_menus()
                    if not menus and not wa_options_open(self._focus_node()):
                        continue  # the options are not open (yet): never press a Reply elsewhere in the chat
                    # Inside the open menu when there is one: quick, and never a Reply elsewhere in the chat.
                    root = None if menus else reader.foreground_root()
                    scopes = menus or ([root] if root is not None else [])
                    if scopes and self._wa_press(reader, scopes, wa.REPLY, "reply",
                            guard=lambda: hwnd == foreground_window() and
                            (not context or getattr(self, "_last_move_key", 0.0) <= context[2])):
                        self.say("Replying. Type your message and press Enter to send.", SpeechPriority.DIRECT_REQUEST)
                        return
                # Only when the message's options really opened. Enter on a chat or group in the list opens it
                # instead, and "Reply was not found" two seconds later, while you sat in the group, made no sense
                # (owner, 20 December): then Kasa says nothing, and the focus announcement says where you are.
                if wa_options_open(self._focus_node()):
                    self.say("Reply was not found in this message's options. They are open: arrow to choose.",
                             SpeechPriority.DIRECT_REQUEST)
                return
            windows = self._wa_windows(reader)
            if not windows:
                self.say("WhatsApp is not open.", SpeechPriority.DIRECT_REQUEST)
                return
            if op in ("answer", "end"):
                def title(w):
                    try:
                        return (w.CurrentName or "").strip().lower()
                    except Exception:
                        return ""
                main = [w for w in windows if title(w) == "whatsapp"]
                calls = [w for w in windows if w not in main]  # call windows and call notifications
                wanted, safe = (wa.ANSWER, wa.ANSWER_MAIN) if op == "answer" else (wa.END, wa.END_MAIN)
                ok = self._wa_press(reader, calls, wanted, op) or self._wa_press(reader, main, safe, op)
                if op == "answer":
                    self.say("Answered." if ok else "No incoming call to answer.", SpeechPriority.DIRECT_REQUEST)
                else:
                    self.say("Call ended." if ok else "No call to end.", SpeechPriority.DIRECT_REQUEST)
            elif op == "play":
                el = getattr(reader, "last_focus_el", None)
                ok = el is not None and self._wa_press(reader, [el], wa.PLAY, "play voice")
                if not ok:
                    self.say("Move to a voice message first, then press Kasa Alt Space.", SpeechPriority.DIRECT_REQUEST)
            elif op == "record":
                ok = self._wa_press(reader, windows, wa.RECORD, "record voice")
                self.say("Recording. Kasa Alt Enter sends it." if ok else
                         "Open a chat first: the record button is beside the message box.", SpeechPriority.DIRECT_REQUEST)
            elif op == "send":
                ok = self._wa_press(reader, windows, wa.SEND, "send voice")
                self.say("Sent." if ok else "Nothing to send.", SpeechPriority.DIRECT_REQUEST)
        except Exception:
            self.log(f"whatsapp {op} failed:\n" + traceback.format_exc())
            self.say("That did not work in WhatsApp.", SpeechPriority.DIRECT_REQUEST)

    # ------------------------------------------------------------------ settings (Kasa+K)
    def _settings_menu(self, focus: str = "") -> None:
        from ..core.settings_menu import CATEGORIES, LAYOUTS, PUNCTUATION_LEVELS, layout_of
        from ..speech.drivers import NATURAL_LABEL, available_driver_names
        from ..speech.eloquence import ELOQUENCE_VOICES
        from .settings_dialog import open_settings

        settings = self.sr.capture_settings()
        engine = self.sr.speech
        drivers = []
        for name in available_driver_names(settings):
            voices = engine.installed_voice_names() if engine.backend_name == name else ()
            if name == "eloquence":
                voices = ELOQUENCE_VOICES
            if name == "natural":
                from ..speech.natural_voices import VOICES, voices_installed
                # Downloaded voices first, so the voice the list lands on is one that works at once (owner,
                # 25 December: the Twi voice was downloaded, but the list started on Linda, which was not, so
                # Kasa offered a download instead of switching to Twi). The rest can still be chosen: that
                # offers their download.
                have = [v.name for v in voices_installed()]
                voices = have + [v.name for v in VOICES if v.name not in have]
            if name == "abena":
                from ..speech.abena_backend import VOICES as ABENA_VOICES
                voices = [n for _, n in ABENA_VOICES]
            drivers.append({"id": name, "label": {"sapi5": "Windows voices", "eloquence": "Eloquence", "natural": NATURAL_LABEL,
                                                  "abena": "Abena AI (online Twi, uses credits)",
                                                  "africa_tts": "Africa-TTS Server program (separate AfriSpeech app; "
                                                                "the downloaded Africa voices are under natural voices)"}.get(name, name),
                            "voices": list(voices), "selected": settings.system_voice if name == settings.speech_driver else ""})
        if not any(d["id"] == settings.speech_driver for d in drivers):
            drivers.insert(0, {"id": settings.speech_driver, "label": f"{settings.speech_driver} (unavailable)",
                               "voices": [], "selected": ""})
        choices = tuple(LAYOUTS)
        rate = round((settings.rate_multiplier or engine.studio.get_active_voice().default_rate) * 100)
        preferred = next((d["label"] for d in drivers if d["id"] == settings.speech_driver), None)
        data = {"drivers": drivers, "synth": preferred, "rate": rate, "volume": engine.volume,
                "boost": int(getattr(settings, "speech_boost", 250) or 100),
                **self._eloquence_choices(settings),
                "layouts": [LAYOUTS[key][0] for key in choices], "layout": LAYOUTS[layout_of(settings.kasa_keys)][0],
                **self._keyboard_choices_data(),
                "focus": focus,
                "categories": [{"name": name, "items": [{"label": label, "key": key,
                                                          "checked": bool(getattr(settings, key))}
                                                         for key, label in pairs]}
                               for name, pairs in CATEGORIES],
                "punctuation_levels": PUNCTUATION_LEVELS, "punctuation": engine.punctuation.value,
                "line_length": int(getattr(settings, "browse_line_length", 100) or 0),
                **self._audio_mix_choices(),
                **self._menu_buttons(),
                "category": getattr(self, "_settings_category", "General")}
        if getattr(self, "_box_title", ""):
            self.say("Close the current Kasa dialog first.")
            return
        self._box_title = "Kasa settings"
        import ctypes as _ct
        settings_before = _ct.windll.user32.GetForegroundWindow()
        configure_virtualdj = False
        after_dialog = None
        try:
            for draft in open_settings(data):
                if draft.get("virtualdj"):
                    configure_virtualdj = True
                    break
                if draft.get("natural_download") or draft.get("restore_defaults"):
                    after_dialog = "natural_download" if draft.get("natural_download") else "restore_defaults"
                    break
                if draft.get("action"):
                    after_dialog = "action:" + str(draft["action"])  # a Tools or Help button
                    break
                self._apply_settings_draft(draft, choices, rate)
                rate = draft["rate"]
        except (OSError, ValueError) as exc:
            self.log(f"settings dialog failed: {type(exc).__name__}")
            self.say("Kasa could not open the settings dialog.")
        finally:
            self._box_title = ""
            self._box_pulls, self._box_left_said = [], ""  # the next box starts afresh
            if settings_before:
                self._return_to(settings_before)
        if configure_virtualdj:
            self._vdj_setup()
        elif after_dialog == "natural_download":
            threading.Thread(target=self._natural_voices_menu, name="kasa-natural-download", daemon=True).start()
        elif after_dialog == "restore_defaults":
            threading.Thread(target=self._restore_defaults, name="kasa-restore-defaults", daemon=True).start()
        elif after_dialog and after_dialog.startswith("action:"):
            threading.Thread(target=self._kasa_menu_action, args=(after_dialog[7:],), name="kasa-menu-action",
                             daemon=True).start()

    # ------------------------------------------------------------------ secure screens (sign-in, admin prompts)
    def _lock_down(self) -> None:
        """On a secure screen Kasa runs with system rights: only reading and moving work (NVDA's secure mode)."""
        from ..core.secure_screens import LOCKED_WORDS, SECURE_COMMANDS
        handlers = self.sr.input_manager._handlers
        for command in list(handlers):
            if command not in SECURE_COMMANDS:
                handlers[command] = lambda: LOCKED_WORDS
        self.log("secure screen: locked down")

    def _secure_screens_started(self) -> None:
        from .. import __version__
        from . import secure_screens as ss
        try:
            ss.clear_start_flag()
            if ss.is_registered() and ss.installed_version() != __version__:
                self.log("secure reader: update with the all-users installer")
        except Exception:
            self.log("secure screens:\n" + traceback.format_exc())

    def _secure_screens_menu(self) -> None:
        from . import secure_screens as ss
        if not ss.reader_installed() or not ss.is_registered():
            self.say("Kasa's secure-screen reader is not registered. Open the latest Kasa installer, "
                     "choose Install for all users, and review the Windows permission prompt with Narrator "
                     "if needed. Kasa never changes your security settings.", SpeechPriority.DIRECT_REQUEST)
            return
        choices = ["Admin prompts only", "Sign-in screen and admin prompts", "Disable secure-screen reader"]
        answer = self._ask_user("The separate Kasa reader is installed for Windows permission prompts. "
                                "You can also enable it at sign-in.", "Kasa on secure screens",
                                choices=choices, selected=1 if ss.logon_enabled() else 0)
        if answer == choices[2]:
            self._secure_screens_remove()
        elif answer in choices[:2]:
            self._secure_screens_setup(answer == choices[1])

    def _uac_hint(self) -> None:
        self.sr.speech.speak("Windows will ask for administrator permission. Review the request before "
                             "deciding. If Kasa is silent, start Windows Narrator with Windows Control Enter.",
                             priority=SpeechPriority.URGENT_ALERT)
        time.sleep(5.5)

    def _secure_screens_setup(self, logon: bool) -> None:
        from . import secure_screens as ss
        from ..core.secure_screens import KEY_NAME
        if not ss.is_registered():
            self.say("Install Kasa for all users to enable secure screens.", SpeechPriority.DIRECT_REQUEST)
            return
        # Only the all-users installer supplies the protected executable. Change just the sign-in preference.
        flag = "$true" if logon else "$false"
        script = fr"""$ErrorActionPreference = 'Stop'
$acc = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Accessibility'
$conf = @(((Get-ItemProperty -Path $acc -Name Configuration -ErrorAction SilentlyContinue).Configuration -split ',') |
          Where-Object {{ $_ -and $_ -ne '{KEY_NAME}' }})
if ({flag}) {{ $conf += '{KEY_NAME}' }}
Set-ItemProperty -Path $acc -Name Configuration -Value ($conf -join ',')
"""
        self._uac_hint()
        ok = ss.run_elevated(script)
        self.say("Secure-screen sign-in preference updated." if ok else
                 "The secure-screen preference was not changed.", SpeechPriority.DIRECT_REQUEST)

    def _secure_screens_remove(self) -> None:
        from . import secure_screens as ss
        from ..core.secure_screens import KEY_NAME
        script = fr"""$ErrorActionPreference = 'Stop'
$acc = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Accessibility'
$conf = @(((Get-ItemProperty -Path $acc -Name Configuration -ErrorAction SilentlyContinue).Configuration -split ',') |
          Where-Object {{ $_ -and $_ -ne '{KEY_NAME}' }})
Set-ItemProperty -Path $acc -Name Configuration -Value ($conf -join ',')
Remove-Item -LiteralPath ($acc + '\ATs\{KEY_NAME}') -Recurse
"""
        self._uac_hint()
        ok = ss.run_elevated(script)
        self.say("Secure-screen reader disabled." if ok else
                 "The secure-screen reader was not disabled.", SpeechPriority.DIRECT_REQUEST)

    def _kasa_menu_choice(self, action: str) -> str:
        """A choice in the Kasa menu's Preferences: takes effect at once, as NVDA's menu toggles do."""
        from ..core.audio_mix import DUCK_WORDS, SPLIT_WORDS
        st = self.sr.settings
        kind, _, rest = action.partition(":")
        if kind == "toggle" and rest in ("echo_characters", "echo_words"):
            value = not getattr(self.echo, rest)
            setattr(self.echo, rest, value)
            setattr(st, rest, value)
            what = "typed characters" if rest == "echo_characters" else "typed words"
            return f"Speak {what} {'on' if value else 'off'}."
        what, _, value = rest.partition(":")
        if what == "profile":
            if value == "standard":
                draft = {"profile": "standard", "profile_layout": "desktop", "modifier": st.kasa_keys}
            else:
                from ..core.keyboard_profiles import DEFAULT_MODIFIER
                layout = getattr(st, f"{value}_layout", "desktop") or "desktop"
                modifier = getattr(st, f"{value}_modifier", "") or DEFAULT_MODIFIER.get((value, layout), "capslock,insert")
                draft = {"profile": value, "profile_layout": layout, "modifier": modifier}
            return self._apply_keyboard_draft(draft) or "That profile is already in use."
        if what == "duck":
            st.audio_ducking_mode = value
            self._apply_audio_mix()
            return DUCK_WORDS.get(value, "")
        if what == "split":
            st.sound_split = value
            self._apply_audio_mix()
            return SPLIT_WORDS.get(value, "")
        if what == "punct":
            from ..speech.ghana_lexicon import PunctuationLevel
            self.sr.speech.punctuation = PunctuationLevel(value)
            st.punctuation = value
            return f"Punctuation {value}."
        return ""

    def _menu_buttons(self) -> dict:
        from ..core.kasa_menu import help_buttons, tool_buttons
        return {"tool_buttons": [{"label": l, "action": a} for l, a in tool_buttons()],
                "help_buttons": [{"label": l, "action": a} for l, a in help_buttons()]}

    def _kasa_menu(self) -> None:
        """Kasa+K: one Kasa window, as the owner asked (20 December). Categories on the left, each with its
        position ("Speech, 2 of 14"); Tab and Shift+Tab move through the page's settings to OK, Cancel and Apply;
        the last two pages, Tools and Help, hold buttons that do things at once (restart speech, exit and more)."""
        self._settings_menu()

    def _kasa_menu_action(self, action: str) -> None:
        self.log(f"kasa menu: {action}")
        if action == "natural_voices":
            self._natural_voices_menu()
            return
        if action == "secure_screens":
            self._secure_screens_menu()
            return
        if action == "speech_recognition":
            self._speech_recognition_menu()
            return
        if action == "twi_words":
            self._twi_words_menu()
            return
        if action == "twi_review":
            self._twi_review_menu()
            return
        if action == "abena_key":
            self._abena_key_menu()
            return
        handler = self.sr.input_manager._handlers.get(action)
        if handler is not None:
            words = handler()
            if words:
                self.say(words, SpeechPriority.DIRECT_REQUEST)

    def _twi_pronunciations(self):
        """The native speakers' pronunciation database, shared with the Africa-TTS voices."""
        from ..core.settings import default_config_dir
        from ..speech import natural_voices as nv
        from ..speech.twi_pronunciations import TwiPronunciations
        if nv.PRONUNCIATIONS is None:
            nv.PRONUNCIATIONS = TwiPronunciations(default_config_dir() / "twi_pronunciations.json")
        return nv.PRONUNCIATIONS

    def _twi_review_menu(self) -> None:
        """Kasa menu, Twi pronunciation review: a native speaker listens to the Africa-TTS voice say test phrases
        and any text, marks each right or wrong, types how it should sound or records it, and hears the fix.
        Only approved fixes change the voice. Batch 2 of docs/TWI_PRONUNCIATION_AUDIT.md."""
        from ..speech import natural_voices as nv
        from ..speech.twi_pronunciations import BENCHMARK
        if not self._wait_for_boxes():
            return
        if not self._natural_installed("africa_voice"):
            if not self._offer_natural("africa_voice", "The Africa-TTS voices"):
                return
        db = self._twi_pronunciations()
        speakers = [v for v in nv.VOICES if v.model == "afritts"]
        current = nv.find_voice(getattr(self.sr.settings, "system_voice", "") or "")
        voice = current if current is not None and current.model == "afritts" else speakers[0]
        while True:
            left = len(db.to_review())
            review = f"Review the test phrases ({left} left)" if left else "Review the test phrases again"
            from ..speech.twi_interface import TWI_UI, ui_key
            ui_left = sum(1 for k in TWI_UI if db.status(ui_key(k)) != "approved")
            ui = f"Kasa's words in Twi, button, checked and the rest ({ui_left} to check)"
            choices = [review, ui, "Check any word or sentence", "Change the speaker (now " +
                       voice.name.split(", ", 1)[1] + ")", "Export my corrections to send", "How far we are"]
            answer = self._ask_user("Twi pronunciation review. Listen to the voice, then say if it is right. Only "
                                    "what you approve changes how Kasa speaks. " + db.summary(),
                                    "Twi pronunciation review", choices=choices)
            if not answer:
                return
            if answer == choices[0]:
                items = db.to_review() or list(BENCHMARK)
                for text in items:
                    if not self._twi_review_one(db, voice, text):
                        break
                self._say_after_box(db.summary())
            elif answer == choices[1]:
                from ..speech.twi_interface import twi_for
                todo = [k for k in TWI_UI if db.status(ui_key(k)) == "wrong"] + \
                       [k for k in TWI_UI if db.status(ui_key(k)) not in ("approved", "wrong")]
                for english in todo or list(TWI_UI):
                    shown = f"{english}, said in Twi as {twi_for(english, db.fixes())}"
                    if not self._twi_review_one(db, voice, english, key=ui_key(english), shown=shown,
                                                ask_fix=f"Type the Twi Kasa should say for {english}."):
                        break
            elif answer == choices[2]:
                text = self._ask_user("Type a Twi word or sentence to hear.", "Twi pronunciation review")
                if text and text.strip():
                    self._twi_review_one(db, voice, text.strip())
            elif answer == choices[3]:
                names = [v.name for v in speakers]
                pick = self._ask_user("Which speaker?", "Twi pronunciation review", choices=names,
                                      selected=names.index(voice.name))
                if pick in names:
                    voice = speakers[names.index(pick)]
            elif answer == choices[4]:
                self._twi_review_export(db)
            else:
                self._say_after_box(db.summary())

    def _twi_review_say(self, voice, text: str) -> None:
        from ..speech.natural_backend import NaturalSpeaker
        speakers = self.__dict__.setdefault("_twi_review_speakers", {})
        speaker = speakers.get(voice.name)
        if speaker is None:
            speaker = speakers[voice.name] = NaturalSpeaker(voice)
        self.sr.speech.stop()
        speaker.speak(text, 0)
        speaker.wait(timeout=30.0)

    def _twi_review_one(self, db, voice, text: str, key: str = "", shown: str = "", ask_fix: str = "") -> bool:
        """One phrase: hear it, judge it, fix it. False when the reviewer wants to stop. ``key`` is where the verdict
        is kept (Kasa's own words use "ui:" keys, so a fix never changes screen text)."""
        key = key or text
        right, typed, record = "Right", "Wrong: I will type how it should sound", "Wrong: I will say it myself"
        wrong, again, skip, stop = "Wrong, no fix for now", "Hear it again", "Skip", "Stop reviewing"
        self._twi_review_say(voice, text)
        while True:
            answer = self._ask_user(f"Was that right? {shown or text}", "Twi pronunciation review",
                                    choices=[right, typed, record, wrong, again, skip, stop])
            if answer == again:
                self._twi_review_say(voice, text)
                continue
            if answer == right:
                db.approve(key)
                return True
            if answer == wrong:
                db.mark_wrong(key)
                return True
            if answer == typed:
                fix = self._ask_user(ask_fix or f"Type {text} the way it should sound, in Twi letters. For example, "
                                     "write the vowel twice for a long sound.", "Twi pronunciation review")
                if not fix or not fix.strip():
                    continue
                db.approve(key, said_as=fix.strip())
                self._twi_review_say(voice, text)
                after = self._ask_user("Is it right now?", "Twi pronunciation review",
                                       choices=["Yes, keep it", "No, try another spelling", "No, undo my spelling"])
                if after == "No, undo my spelling":
                    db.mark_wrong(key)
                elif after == "No, try another spelling":
                    continue
                return True
            if answer == record:
                self._twi_review_record(db, text, key)
                continue
            return answer == skip

    def _twi_review_record(self, db, text: str, key: str = "") -> None:
        """Record the reviewer saying the phrase (4 seconds, after a beep), kept beside the entry for AfriSpeech or
        training later. Kept only on this computer unless the reviewer exports and sends it."""
        import array
        import wave
        from ..core.settings import default_config_dir
        from ..speech.twi_pronunciations import recording_name
        go = self._ask_user(f"After the beep, say: {text}. Kasa records four seconds.", "Twi pronunciation review",
                            choices=["Start recording", "Cancel"])
        if go != "Start recording":
            return
        folder = default_config_dir() / "twi_recordings"
        folder.mkdir(parents=True, exist_ok=True)
        name = recording_name(text)
        try:
            import winsound
            from .wave_in import Microphone
            samples: list = []
            with Microphone(16000) as mic:
                mic.discard_buffered()
                winsound.Beep(880, 150)
                for chunk in mic.chunks():
                    samples.extend(chunk)
                    if len(samples) >= 16000 * 4:
                        break
            pcm = array.array("h", (int(max(-1.0, min(1.0, x)) * 32767) for x in samples))
            with wave.open(str(folder / name), "wb") as out:
                out.setnchannels(1)
                out.setsampwidth(2)
                out.setframerate(16000)
                out.writeframes(pcm.tobytes())
        except Exception as exc:
            self.log(f"Twi review: recording failed ({type(exc).__name__})")
            self._say_after_box("Kasa could not record from the microphone.")
            return
        key = key or text
        db.add_recording(key, name)
        if db.status(key) != "approved":
            db.mark_wrong(key, note="recorded")
        self.log("Twi review: recording kept (4 seconds)")
        self._say_after_box("Recorded and kept. You can also type how it should sound.")

    def _twi_review_export(self, db) -> None:
        from ..core.settings import default_config_dir
        target = Path.home() / "Documents" / "Kasa Twi corrections" / time.strftime("%Y-%m-%d %H%M")
        try:
            db.export(target, default_config_dir() / "twi_recordings")
        except OSError:
            self._say_after_box("Kasa could not write the corrections folder.")
            return
        self._say_after_box(f"Saved in Documents, Kasa Twi corrections, {target.name}. Nothing was sent: send this "
                            "folder to AfriSpeech or Tech Vision when you choose.")

    def _twi_words_setup(self) -> None:
        """The Twi voice's dictionary, and (when you allowed it) learning new words from Gemini."""
        from ..core.settings import default_config_dir
        from ..speech import natural_backend
        from ..speech.twi_words import Learner, TwiWords
        if natural_backend.TWI_WORDS is None:
            natural_backend.TWI_WORDS = TwiWords(default_config_dir() / "twi_words.json")
        words = natural_backend.TWI_WORDS

        def allowed() -> bool:
            st = self.sr.settings
            node = self._focus_node()
            return (bool(getattr(st, "twi_learn_with_gemini", False)) and not self.sr.security.private_mode
                    and not (node is not None and node.is_protected) and not self._focus_state()[0])

        def ask(prompt: str) -> str:
            from ..ai.providers import GeminiProvider
            router = self._router()
            key = router.key_loader("gemini")
            if not key:
                raise RuntimeError("no Gemini key")
            return GeminiProvider(key, router.gemini_model, http=router.http).ask(prompt, None)

        natural_backend.TWI_LEARNER = Learner(words, ask, allowed)

    def _abena_key_menu(self) -> None:
        """Kasa+K, Speech, Abena AI voice key: kept in Windows Credential Manager, never in a file or the log."""
        if not self._wait_for_boxes():
            return
        from ..ai.providers import load_key, save_key
        have = bool(load_key("abena"))
        key = self._ask_user(("An Abena AI key is saved. Type a new one to replace it, or press Escape to keep it. "
                              if have else "Without a key, Abena AI gives only a small free trial, about 500 letters. "
                              "Make a free account at abena.mobobi.com, copy your API key from the dashboard, and "
                              "paste it here. ") + "Then choose Abena AI as the synthesizer in Kasa settings.",
                             "Abena AI voice key", secret=True)
        if key and key.strip():
            save_key("abena", key.strip())
            self._say_after_box("Abena AI key saved.")

    def _abena_failed(self, words: str) -> None:
        """Abena ran out of credits or lost the internet: back to the usual voice at once, never silence."""
        if getattr(self, "_abena_falling_back", False):
            return
        self._abena_falling_back = True

        def back() -> None:
            try:
                st = self.sr.settings
                from ..speech.drivers import available_driver_names
                fallback = "eloquence" if "eloquence" in available_driver_names(st) else "sapi5"
                self.log(f"Abena AI failed; back to {fallback}")
                self.sr.switch_driver(fallback)
                self.say(words, SpeechPriority.URGENT_ALERT)
            finally:
                self._abena_falling_back = False
        threading.Thread(target=back, name="kasa-abena-fallback", daemon=True).start()

    def _twi_words_menu(self) -> None:
        """Kasa+K, Speech, Twi voice words: see, add, change and remove how the Twi voice says words, and switch
        learning from Gemini on or off."""
        if not self._wait_for_boxes():
            return
        self._twi_words_setup()
        from ..speech import natural_backend
        words = natural_backend.TWI_WORDS
        st = self.sr.settings
        while True:
            entries = words.entries()
            learn = "Stop learning words from Gemini" if st.twi_learn_with_gemini else \
                "Learn new words from Gemini"
            add = "Add or change a word"
            listed = [f"{w}: said as {entries[w]}" for w in sorted(entries)][:300]
            answer = self._ask_user(f"The Twi voice knows {len(entries)} words. Choose one to remove it, or add one.",
                                    "Twi voice words", choices=[add, learn] + listed)
            if not answer:
                return
            if answer == add:
                word = self._ask_user("Type the word as it is written, for example desktop.", "Twi voice words")
                if not word or not word.strip():
                    continue
                said = self._ask_user(f"How should the Twi voice say {word}? Type it as it sounds in Twi, for example "
                                      "dɛskitɔp.", "Twi voice words")
                if said and said.strip():
                    words.set_word(word, said)
                    self._say_after_box(f"Saved. {word} is said as {said}.")
                continue
            if answer == learn:
                if st.twi_learn_with_gemini:
                    st.twi_learn_with_gemini = False
                    self._say_after_box("Kasa no longer asks Gemini about new words.")
                else:
                    router = self._router()
                    if not router.key_loader("gemini"):
                        self._say_after_box("Save your Gemini key in AI settings first.")
                        continue
                    ok = self._ask_user("When the Twi voice meets a word it does not know, such as an English word or "
                                        "a name, Kasa sends that single word to Gemini and keeps how to say it. "
                                        "Sentences are never sent, and nothing from a password box or in private "
                                        "mode. Turn this on?", "Twi voice words",
                                        choices=["Yes, learn from Gemini", "No"])
                    if ok and ok.startswith("Yes"):
                        st.twi_learn_with_gemini = True
                        self._say_after_box("Kasa now learns new Twi words from Gemini as you read.")
                self._save_settings_soon()
                continue
            word = answer.split(":", 1)[0]
            sure = self._ask_user(f"Remove {word}? Then the Twi voice says it as it is written.", "Twi voice words",
                                  choices=["Remove it", "Keep it"])
            if sure == "Remove it":
                words.remove(word)

    def _speech_recognition_menu(self) -> None:
        """Tools, Speech recognition: download English or Twi recognition (both run on this computer, with no
        internet), and choose which one Kasa listens in."""
        if not self._wait_for_boxes():
            return
        st = self.sr.settings
        english = "English" + (" (downloaded)" if self._natural_installed("listening") else ", about 128 megabytes")
        twi = "Twi" + (" (downloaded)" if self._natural_installed("twi") else ", about 318 megabytes")
        current = 1 if getattr(st, "listening_language", "en") == "twi" else 0
        answer = self._ask_user("Which language do you talk to Kasa in? Recognition runs on this computer; nothing "
                                "you say is sent anywhere. Twi is new: about two words in three come out right.",
                                "Kasa speech recognition", choices=[english, twi], selected=current)
        if not answer:
            return
        part = "twi" if answer.startswith("Twi") else "listening"
        what = "Twi speech recognition" if part == "twi" else "Accurate English speech recognition"
        if not self._offer_natural(part, what):
            return
        st.natural_listening = True
        st.listening_language = "twi" if part == "twi" else "en"
        self._save_settings_soon()
        self._sync_assistant_voice()
        words = ("Kasa now listens in Twi: dictation, voice messages and Kasa Assistant. Kasa AI understands "
                 "requests in Twi." if part == "twi" else "Kasa now listens in English.")
        if part == "twi" and not self._natural_installed("listening"):
            words += (" To have English requests understood too, such as what time is it, also download English "
                      "from this menu: Kasa then hears both and keeps the one it understands.")
        self.say(words, SpeechPriority.DIRECT_REQUEST)

    def _use_twi_voice(self, name: str = "Natural Twi, Asante Twi, fast") -> None:
        """Switch Kasa to a Twi voice now, after asking: no need to find it in the settings lists."""
        answer = self._ask_user("The Twi voice is downloaded. Use it for Kasa now? You can go back to Eloquence in "
                                "Kasa settings, Speech, Synthesizer.", "Twi voice",
                                choices=["Yes, speak in Twi now", "Not now"])
        if not answer or not answer.startswith("Yes"):
            self._say_after_box("Kept your current voice. Choose Natural Twi in Kasa settings when you want it.")
            return
        st = self.sr.settings
        before = st.speech_driver
        started = self.sr.switch_driver("natural") if before != "natural" else "natural"
        engine = self.sr.speech
        self.log(f"Twi voice: natural driver {started}; recovery: {'; '.join(list(engine.recovery_events)[-2:])}")
        if started != "natural" or name not in engine.installed_voice_names():
            self._say_after_box("The Twi voice could not start, so Kasa kept speaking with your old voice. Please send "
                                "a problem report from Kasa plus K, Tools, so the reason can be fixed.")
            return
        engine.system_voice_override = name
        st.system_voice = name
        engine._apply_voice_to_backend()
        self._save_settings_soon()
        self._say_after_box("Mepa wo kyɛw. Kasa now speaks with the Twi voice.")

    def _natural_voices_menu(self) -> None:
        """Settings, Speech, Download natural voices: choose a set, then the usual download question."""
        from ..speech import natural_voices as nv
        if not self._wait_for_boxes():
            return
        reason = nv.unsupported_reason()
        if reason:
            self.say(reason)
            return
        sets = [("more", "Quick voices: Grace, Ruth, Hannah, David, Samuel, Daniel and Cori", "More natural voices"),
                ("reading", "Quick voice: Linda", "The natural reading voice"),
                ("assistant", "Richer but slower voices: Bella, Sarah, Emma, Adam, George and five more",
                 "The Kokoro natural voices"),
                ("twi_voice", "Twi voice: Asante Twi, fast, also says English words with Twi sounds", "The Twi voice"),
                ("africa_voice", "Africa-TTS voices, preview: clearer Twi, English words said in English, six "
                 "speakers; about a second to start", "The Africa-TTS voices")]
        choices = [f"{label}{' (already downloaded)' if self._natural_installed(part) else ''}"
                   for part, label, _ in sets]
        answer = self._ask_user("Which natural voices do you want? The quick voices start at once; the richer ones "
                                "take a second or more to start on many computers.", "Kasa natural voices",
                                choices=choices)
        if answer not in choices:
            return
        part, _, what = sets[choices.index(answer)]
        if part == "twi_voice" and (self._natural_installed(part) or self._offer_natural(part, what)):
            self._use_twi_voice()
            return
        if part == "africa_voice" and (self._natural_installed(part) or self._offer_natural(part, what)):
            speakers = [v.name for v in nv.VOICES if v.model == "afritts"]
            pick = self._ask_user("Which Africa-TTS speaker? Each reads Twi and English; they differ in voice. You "
                                  "can change later with Kasa plus Shift plus V.", "Africa-TTS voices",
                                  choices=speakers)
            if pick in speakers:
                self._use_twi_voice(pick)
            return
        if self._natural_installed(part):
            self._say_after_box("These voices are already downloaded. Choose them under Synthesizer, natural voice, "
                                "in Kasa settings.")
            return
        if self._offer_natural(part, what):
            self.say("Done. To use them, open Kasa settings with Kasa plus K, choose the natural voice as the "
                     "synthesizer, then choose a voice.")

    def _restore_defaults(self) -> None:
        """Settings, Advanced, Restore default settings: everything back as it was installed, after asking.
        Your own labels, favourites and the setup of this computer are kept."""
        from dataclasses import fields
        from ..core import models
        from ..core.settings import restored_defaults
        from ..speech.drivers import audible_driver
        if not self._wait_for_boxes():
            return
        yes, no = "Restore defaults", "Cancel"
        answer = self._ask_user("Put every Kasa setting back to its default? Your voice, speed, keys and choices go "
                                "back to how Kasa was installed. Your own labels and saved clipboard items are kept.",
                                "Restore default settings", choices=[yes, no])
        if answer != yes:
            self._say_after_box("Nothing changed.")
            return
        st = self.sr.settings
        fresh = restored_defaults(st, audible_driver(None, st))
        for f in fields(fresh):
            setattr(st, f.name, getattr(fresh, f.name))
        self.sr._apply_settings()
        self.sr.switch_driver(st.speech_driver)
        self.echo.echo_characters, self.echo.echo_words = st.echo_characters, st.echo_words
        self._apply_typing_pause()
        self.echo.password_letters = bool(getattr(st, "password_letters", False))
        models.SUMMARY_SEPARATOR = ", " if st.speech_gaps else " "
        self._apply_keyboard_profile()
        self._apply_audio_mix()
        self._save_settings_soon()
        self.log("settings restored to defaults")
        self._say_after_box("Kasa settings are back to their defaults.")

    def _apply_settings_draft(self, draft: dict, choices: tuple, previous_rate: int) -> None:
        from ..core.settings_menu import LAYOUTS, SWITCHES

        settings, engine = self.sr.settings, self.sr.speech
        driver = draft["driver"]
        result = "Settings applied."
        from ..speech.natural_voices import part_for, voices_installed
        if driver == "natural" and draft.get("voice", "") in ("", "Default") and voices_installed():
            draft["voice"] = voices_installed()[0].name  # "Default" means the first downloaded natural voice
        if driver == "natural":
            self.log(f"settings: natural voice chosen, downloaded={self._natural_installed(part_for(draft.get('voice', '')))}")
        if driver == "natural" and not self._natural_installed(part_for(draft.get("voice", ""))):
            # Not downloaded yet: keep the current voice, and offer the download once this dialog is closed.
            threading.Thread(target=self._natural_driver_download, args=(draft["voice"],),
                             name="kasa-natural-download", daemon=True).start()
            driver = settings.speech_driver
            result = "Settings applied. Kasa will offer to download the natural voice next."
        if driver == "africa_tts" and self._natural_installed("africa_voice"):
            # The downloaded Africa-TTS voices run inside Kasa's natural voices; the "Africa-TTS Server" choice is
            # AfriSpeech's separate program. Choosing it with the voices downloaded means "use the Africa voices"
            # (owner, 26 December: he chose it and heard "Africa-TTS could not be started, using Eloquence").
            from ..speech.natural_voices import VOICES as _NV
            driver = "natural"
            if not draft.get("voice") or draft.get("voice") not in [v.name for v in _NV if v.model == "afritts"]:
                draft["voice"] = next(v.name for v in _NV if v.model == "afritts")
            self.log("settings: Africa-TTS chosen; using the downloaded Africa voices")
        # Stage all Eloquence construction options together. Never mutate a live
        # backend from the settings thread while its worker is speaking.
        previous_eloquence = self._stage_eloquence_draft(draft)
        if driver != settings.speech_driver or (driver == "eloquence" and previous_eloquence):
            started = self.sr.switch_driver(driver)
            self.log(f"settings: synthesizer {driver} requested, {started} started"
                     + (f" ({'; '.join(list(self.sr.speech.recovery_events)[-2:])})" if started != driver else ""))
            if started != driver and driver == "eloquence" and previous_eloquence:
                for key, value in previous_eloquence.items():
                    setattr(settings, key, value)
                restored = self.sr.switch_driver("eloquence")
                result = ("Those Eloquence settings could not start. The previous settings were restored."
                          if restored == "eloquence" else
                          "Those Eloquence settings could not start. Using fallback speech.")
            elif started != driver:
                result = {
                    "africa_tts": "Africa-TTS could not start: it needs the Africa-TTS Server program from AfriSpeech "
                                  "running on this computer, with Enable API listener ticked. Kasa kept your usual "
                                  "voice. For Twi without it, choose Natural Twi or Abena AI.",
                    "abena": "Abena AI could not start: it needs the internet. Kasa kept your usual voice.",
                    "natural": "The natural voice could not start. Kasa kept your usual voice. Please send a problem "
                               "report from Kasa plus K, Tools.",
                }.get(driver, "Settings applied. The requested synthesizer could not start. Using fallback speech.")
        voice = draft["voice"]
        if driver == engine.backend_name and (voice == "Default" or voice in engine.installed_voice_names()):
            changed_voice = voice != (engine.system_voice_override or "Default")
            engine.system_voice_override = None if voice == "Default" else voice
            engine._apply_voice_to_backend()
            from ..speech.natural_voices import find_voice
            chosen = find_voice(voice) if driver == "natural" and changed_voice else None
            if chosen is not None and chosen.model == "kokoro":
                # Measured on 20 December: Kokoro voices took 2 to 4 s to start each phrase on a Core i5 laptop.
                result += (" This voice sounds rich but starts slowly on many computers. For moving around, the"
                           " voices marked fast start at once.")
        if draft["rate"] != previous_rate:
            self.sr.__dict__.pop("_classic_temp_rate_base", None)
            engine.rate_multiplier = draft["rate"] / 100
            base = getattr(self.sr, "_speech_profile_base", None)
            if base is not None:
                self.sr._speech_profile_base = (engine.rate_multiplier, base[1])
        engine.adjust_volume(draft["volume"] - engine.volume)
        if "boost" in draft:
            self._apply_speech_boost(int(draft["boost"]))
        if draft.get("category"):
            self._settings_category = draft["category"]  # the dialog opens there next time, as NVDA's does
        punctuation = draft.get("punctuation")
        if punctuation and punctuation != engine.punctuation.value:
            from ..speech.ghana_lexicon import PunctuationLevel
            engine.punctuation = PunctuationLevel(punctuation)
            settings.punctuation = punctuation
        mix_words = self._apply_audio_mix_draft(draft)
        if mix_words:
            result = f"{result} {mix_words}".strip()
        if "line_length" in draft and draft["line_length"] != settings.browse_line_length:
            settings.browse_line_length = max(0, int(draft["line_length"]))
            self._page_changed = time.monotonic()  # pages are laid out again with the new line length
        if "profile" in draft:
            keyboard_words = self._apply_keyboard_draft(draft)
            if keyboard_words:
                result = f"{result} {keyboard_words}"
        elif "layout" in draft:
            layout = LAYOUTS[choices[draft["layout"]]][1]
            if settings.kasa_keys != layout:
                settings.kasa_keys = layout
                self._apply_setting("layout")
        had_mic = settings.offline_assistant
        had_wake = settings.assistant_wake_phrase
        for key, _ in SWITCHES:
            if key not in draft["switches"]:
                continue
            value = draft["switches"][key]
            if value != getattr(settings, key):
                setattr(settings, key, value)
                if key == "mouse_reading":
                    settings.mouse_tracking = value
                if key == "whatsapp_hide_numbers":
                    from ..apps import chat_rows
                    chat_rows.HIDE_SENDER_NUMBERS = value
                self._apply_setting(key)
            elif (key == "natural_listening" and value and not self._natural_installed("listening")
                  and not getattr(self, "_listening_setup_running", False)):
                # On already, but never downloaded (owner, 25 December: "I clicked OK and no speech recognition
                # was downloaded"): pressing OK with it on offers the download again.
                self._apply_setting(key)
        if had_mic and not settings.offline_assistant:
            settings.assistant_wake_phrase = False  # explicit microphone revocation always wins
        elif settings.assistant_wake_phrase and not had_wake:
            settings.offline_assistant = True  # explicitly enabling hands-free listening grants permission
        self._save_settings_soon()
        self.say(result)

    _KEY_IDS = ["insert", "capslock", "capslock,insert"]
    _KEY_LABELS = ["Insert", "Caps Lock", "Caps Lock and Insert"]

    def _keyboard_choices_data(self) -> dict:
        """The Keyboard page of the settings window: profile, layout and screen reader key, for each profile."""
        from ..core.keyboard_profiles import DEFAULT_MODIFIER, PROFILES
        st = self.sr.settings
        current = self._profile_choice()[0]
        order = ["standard", "classic", "navigator"]
        profiles = []
        for p in order:
            if p == "standard":
                keys = {k.strip() for k in (st.kasa_keys or "").split(",") if k.strip()}
                modifier = ",".join(k for k in ("capslock", "insert") if k in keys) or "capslock,insert"
                profiles.append({"id": p, "layout": "desktop", "modifier": modifier,
                                 "defaults": {"desktop": modifier, "laptop": modifier}})
                continue
            layout = getattr(st, f"{p}_layout", "desktop") or "desktop"
            if layout not in ("desktop", "laptop"):
                layout = "desktop"
            modifier = getattr(st, f"{p}_modifier", "")
            if modifier not in self._KEY_IDS:
                modifier = DEFAULT_MODIFIER[(p, layout)]
            profiles.append({"id": p, "layout": layout, "modifier": modifier,
                             "defaults": {lay: DEFAULT_MODIFIER[(p, lay)] for lay in ("desktop", "laptop")}})
        labels = {"standard": "Kasa Standard: Kasa's own keys", "classic": "Kasa Classic: keys familiar to JAWS users",
                  "navigator": "Kasa Navigator: keys familiar to NVDA users"}
        return {"profiles": profiles, "profile": order.index(current),
                "profile_labels": [labels.get(p, PROFILES[p][0]) for p in order],
                "layout_ids": ["desktop", "laptop"],
                "layout_labels": ["Desktop: a keyboard with a number pad", "Laptop: a keyboard without one"],
                "key_ids": self._KEY_IDS, "key_labels": self._KEY_LABELS}

    def _apply_keyboard_draft(self, draft: dict) -> str:
        """Profile, layout and screen reader key from the settings window; words to add when something changed."""
        from ..core.keyboard_profiles import announcement
        st = self.sr.settings
        profile, layout, modifier = draft["profile"], draft["profile_layout"], draft["modifier"]
        if profile not in ("standard", "classic", "navigator") or modifier not in self._KEY_IDS or layout not in ("desktop", "laptop"):
            return ""
        before = self._profile_choice()
        if profile == "standard":
            st.kasa_keys = modifier
        else:
            setattr(st, f"{profile}_layout", layout)
            setattr(st, f"{profile}_modifier", modifier)
        st.keyboard_profile = profile
        if self._profile_choice() == before:
            return ""
        self._apply_keyboard_profile()
        p, lay, mod = self._profile_choice()
        self.log(f"keyboard profile: {p} {lay} {mod}")
        return announcement(p, lay, mod)

    def _kasa_modifier_request(self) -> str:
        threading.Thread(target=self._choose_kasa_modifier, name="kasa-modifier", daemon=True).start()
        return ""

    def _choose_kasa_modifier(self) -> None:
        from ..core.settings_menu import layout_of

        choices = {"Use Caps Lock and Insert": "capslock,insert", "Use Caps Lock only": "capslock",
                   "Use Insert only": "insert"}
        profile, layout, modifier = self._profile_choice()
        current = {"desktop": 0, "laptop": 1, "insert": 2}[layout_of(modifier)]
        answer = self._ask_user("Which keys should work as the Kasa modifier?", "Kasa modifier keys",
                                choices=list(choices), selected=current)
        if answer in choices:
            self._apply_keyboard_draft({"profile": profile, "profile_layout": layout, "modifier": choices[answer]})
            self._save_settings_soon()
            self._say_after_box(answer + ". The change is active now.")

    def _apply_setting(self, changed: str) -> None:
        st = self.sr.settings
        try:
            if changed == "virtualdj":
                self._vdj_setup()
                return
            if changed == "start_at_sign_in":
                from .autostart import set_enabled
                set_enabled(st.start_at_sign_in)
            elif changed == "layout":
                self._apply_keyboard_profile()  # use the active profile's own modifier, not Standard's
            elif changed == "mouse_reading" and self._mouse_on():
                self._start_mouse_thread()
            elif changed in ("echo_characters", "echo_words"):
                setattr(self.echo, changed, getattr(st, changed))  # takes effect at once
            elif changed in ("notifications_wait_for_typing", "typing_pause_ms", "notifications_summarize",
                             "keep_reading_while_typing", "notification_summary_private"):
                self._apply_typing_pause()
            elif changed == "report_table_coordinates":
                from ..core import models
                models.REPORT_TABLE_COORDINATES = st.report_table_coordinates
            elif changed == "speech_gaps":
                from ..core import models
                models.SUMMARY_SEPARATOR = ", " if st.speech_gaps else " "
            elif changed == "natural_listening":
                if st.natural_listening:
                    threading.Thread(target=self._natural_listening_setup, name="kasa-natural-download",
                                     daemon=True).start()
                else:
                    self._sync_assistant_voice()
            elif changed == "natural_assistant_voice":
                if st.natural_assistant_voice:
                    threading.Thread(target=self._natural_assistant_setup, name="kasa-natural-download",
                                     daemon=True).start()
                else:
                    self._sync_assistant_voice()
        except Exception:
            self.log(f"setting {changed} not applied:\n" + traceback.format_exc())

    # ------------------------------------------------------------------ natural voices (downloaded on request)
    @staticmethod
    def _natural_installed(part: str) -> bool:
        from ..speech.natural_voices import installed
        try:
            return installed(part)
        except Exception:
            return False

    def _assistant_speak_and_wait(self, text: str, stop=lambda: False) -> bool:
        """Say an assistant prompt in Kasa's own voice and return once it is said, so the microphone opens after
        it. No second program and no second voice: speech starts at once (19 December: the assistant was silent
        for seconds before talking, and talked in a different voice from Kasa)."""
        engine = self.sr.speech
        record = engine.speak(text, priority=SpeechPriority.DIRECT_REQUEST)
        from .offline_dictation import ATTENTION
        budget = 5.0 if text == ATTENTION else min(30.0, 3.0 + len(text) / 6.0)
        deadline = time.monotonic() + budget
        while time.monotonic() < deadline and not stop():
            completed = engine.wait_for_utterance(record, 0.05)
            if completed is not None:
                return completed and not stop()
        engine.cancel_utterance(record)
        return False

    def _sync_assistant_voice(self) -> None:
        """The assistant speaks with its natural voice when that is switched on and downloaded."""
        try:
            self._twi_words_setup()
        except Exception:
            self.log("Twi words:\n" + traceback.format_exc())
        from . import offline_dictation
        st = self.sr.settings
        on = st.natural_assistant_voice and self._natural_installed("assistant")
        offline_dictation.NATURAL_VOICE = st.assistant_voice if on else None
        offline_dictation.SPEAK_PROMPT = self._assistant_speak_and_wait  # one voice: yours, at once
        offline_dictation.LOG = self.log
        from ..speech import natural_listen as _nl
        twi = getattr(st, "listening_language", "en") == "twi" and self._natural_installed("twi")
        _nl.LANGUAGE = "twi" if twi else "en"

        def understood(text: str) -> bool:
            from ..speech.assistant_actions import typed_text, wants_dictation
            from ..speech.assistant_commands import interpret_request, is_question
            from ..speech.natural_listen import wake_words
            try:
                return bool(interpret_request(text) or is_question(text) or wants_dictation(text)
                            or typed_text(text) is not None or wake_words(text) is not None)
            except Exception:
                return False
        _nl.CHOOSE = lambda english, twi_text: _nl.choose_heard(english, twi_text, understood)
        listening = st.natural_listening and self._natural_installed("twi" if twi else "listening")
        offline_dictation.NATURAL_LISTEN = listening

        def warm_up() -> None:  # load now (about a second each), not when the assistant first needs them
            try:
                if on:
                    from ..speech import natural_voices as nv
                    nv.engine("kokoro")
                if listening:
                    from ..speech import natural_listen
                    natural_listen._load(natural_listen.LANGUAGE)
            except Exception as exc:
                self.log(f"natural voice warm-up failed: {type(exc).__name__}")

        if on or listening:
            threading.Thread(target=warm_up, name="kasa-voice-warmup", daemon=True).start()

    def _wait_for_boxes(self) -> bool:
        """Wait (up to 10 minutes) until no Kasa dialog is open, so a question never lands behind one."""
        for _ in range(6000):
            if not getattr(self, "_box_title", "") or self._stop.is_set():
                break
            time.sleep(0.1)
        return not self._stop.is_set() and not getattr(self, "_box_title", "")

    def _offer_natural(self, part: str, what: str) -> bool:
        """Ask, then download one part of the natural voices with spoken progress. True when installed."""
        from ..speech import natural_voices as nv
        if self._natural_installed(part):
            return True
        reason = nv.unsupported_reason()
        if reason:
            self.say(reason)
            return False
        size = nv.download_megabytes(part)
        yes, no = f"Download now, about {size} megabytes", "Not now"
        answer = self._ask_user(f"{what} is a one-time download of about {size} megabytes, kept on this computer. "
                                "It runs on this computer; nothing you say or read is sent anywhere.",
                                "Kasa download", choices=[yes, no])
        if answer != yes:
            self._say_after_box(f"{what} was not downloaded.")
            return False
        self._say_after_box(f"Downloading {what[0].lower() + what[1:]}, about {size} megabytes. Kasa will tell "
                            "you when it is ready.")
        self.log(f"natural voice: download of {part} started")
        try:
            nv.install(part, progress=lambda message: self.say(message, SpeechPriority.BACKGROUND),
                       canceled=self._stop.is_set)
        except Exception as exc:
            import traceback
            self.log(f"natural voice: download failed: {type(exc).__name__}\n" + traceback.format_exc())
            self.say(f"Kasa could not download {what[0].lower() + what[1:]}: {download_problem(exc)} "
                     "Try again from Kasa plus K, Tools. If it keeps failing, Kasa plus Control plus F12 sends "
                     "the Kasa team a problem report.")
            return False
        self.log(f"natural voice: {part} installed")
        return True

    def _natural_driver_download(self, voice: str) -> None:
        if not self._wait_for_boxes():
            return
        from ..speech import natural_voices as nv
        part = nv.part_for(voice)
        what = {"more": "More natural voices", "assistant": "The Kokoro natural voices",
                "twi_voice": "The Twi voice", "africa_voice": "The Africa-TTS voices"}.get(
                    part, "The natural reading voice")
        if not self._offer_natural(part, what):
            return
        if self.sr.switch_driver("natural") != "natural":
            self.say("The natural voice could not start. Kasa keeps your current voice.")
            return
        engine = self.sr.speech
        if voice and voice != "Default" and voice in engine.installed_voice_names():
            engine.system_voice_override = voice
            engine._apply_voice_to_backend()
        self._save_settings_soon()
        self.say("Kasa now speaks with the natural voice.")

    def _natural_listening_setup(self) -> None:
        if getattr(self, "_listening_setup_running", False):
            return
        self._listening_setup_running = True
        try:
            st = self.sr.settings
            if not self._wait_for_boxes():
                return
            if not self._offer_natural("listening", "Accurate speech recognition for Kasa Assistant, dictation "
                                       "and voice message transcripts"):
                st.natural_listening = False
            self._save_settings_soon()
            self._sync_assistant_voice()
            if st.natural_listening:
                self.say("Kasa Assistant now uses the accurate recognizer. Say Hello Assistant, then your request.")
        finally:
            self._listening_setup_running = False

    def _natural_assistant_setup(self) -> None:
        from ..speech import natural_voices as nv
        st = self.sr.settings
        if not self._wait_for_boxes():
            return
        names = [v.name for v in nv.VOICES if v.model == "kokoro"]
        current = names.index(st.assistant_voice) if st.assistant_voice in names else 0
        chosen = self._ask_user("Which voice should Kasa Assistant use?", "Kasa Assistant voice",
                                choices=names, selected=current)
        if chosen in names:
            st.assistant_voice = chosen
        if not self._offer_natural("assistant", "The natural assistant voice"):
            st.natural_assistant_voice = False
            self._save_settings_soon()
            self._sync_assistant_voice()
            return
        self._save_settings_soon()
        self._sync_assistant_voice()
        from ..speech.natural_backend import say_and_wait
        if not say_and_wait(f"Hello. I am {st.assistant_voice.split(',')[0].replace('Natural ', '')}, "
                            "your Kasa Assistant.", voice_name=st.assistant_voice):
            self.say("The assistant voice is ready.")

    def _first_run_questions(self, installed_setup: bool = False) -> None:
        """Spoken first-start profile selection for installed and portable Kasa alike."""
        from ..core.keyboard_profiles import DEFAULT_MODIFIER, PROFILES, announcement
        st = self.sr.settings
        if self._stop.wait(4):
            return
        choices = ["Kasa Standard: I am new to screen readers or prefer Kasa keys",
                   "Kasa Classic: I know JAWS keyboard commands",
                   "Kasa Navigator: I know NVDA keyboard commands"]
        ids = ["standard", "classic", "navigator"]
        current = self._profile_choice()[0]
        if (getattr(st, "setup_applied", {}) or {}).get("keyboard_profile"):
            answer = None  # already chosen on the installer's Keyboard commands page: never asked twice
            self._say_after_box(announcement(*self._profile_choice()))
        else:
            answer = self._ask_user("Which screen reader's keyboard commands are familiar to you? Choose a profile.",
                                    "Kasa first-start keyboard setup", choices=choices, selected=ids.index(current))
        if answer in choices:
            profile = ids[choices.index(answer)]
            layouts = ["Desktop keyboard with a number pad", "Laptop keyboard or no number pad"]
            _, old_layout, old_modifier = self._profile_choice()
            chosen = self._ask_user("Choose the keyboard layout you normally use.", "Kasa keyboard layout",
                                    choices=layouts, selected=int(old_layout == "laptop"))
            layout = "laptop" if chosen == layouts[1] else "desktop" if chosen == layouts[0] else old_layout
            default = DEFAULT_MODIFIER.get((profile, layout), "capslock,insert" if layout == "desktop" else "capslock")
            modifier = self._ask_user("Which key should act as your screen reader modifier?",
                                      "Kasa screen reader key", choices=self._KEY_LABELS,
                                      selected=self._KEY_IDS.index(default))
            modifier = self._KEY_IDS[self._KEY_LABELS.index(modifier)] if modifier in self._KEY_LABELS else default
            self._apply_keyboard_draft({"profile": profile, "profile_layout": layout, "modifier": modifier})
            self._save_settings_soon()
            self._say_after_box(announcement(*self._profile_choice()))
        if not installed_setup:
            start = self._ask_user("Start Kasa at Windows sign in?", "Kasa setup",
                                   choices=["Yes, start Kasa when I sign in", "No, I will press Control Alt K"],
                                   selected=0 if st.start_at_sign_in else 1)
            if start:
                st.start_at_sign_in = start.startswith("Yes")
                self._apply_setting("start_at_sign_in")
        self._save_settings_soon()
        self.say("Setup complete. Hold your chosen screen reader key and press 1 for keyboard help. "
                 "Press your screen reader key, Control, Shift and K to change the profile at any time.",
                 SpeechPriority.DIRECT_REQUEST)

    # ------------------------------------------------------------------ after unlocking the computer
    def _unlock_watch(self) -> None:
        """Windows shows the lock screen on its own desktop. When you come back to yours, Kasa restarts its speech
        (the sound device may have changed while locked) and says it is ready."""
        import ctypes
        from ctypes import wintypes
        u32 = ctypes.WinDLL("user32", use_last_error=True)
        u32.OpenInputDesktop.restype = wintypes.HANDLE
        u32.OpenInputDesktop.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        u32.CloseDesktop.argtypes = [wintypes.HANDLE]
        u32.GetUserObjectInformationW.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                                  ctypes.POINTER(wintypes.DWORD)]

        def on_own_desktop() -> bool:
            h = u32.OpenInputDesktop(0, False, 0x0001)  # DESKTOP_READOBJECTS
            if not h:
                return False  # the secure desktop (lock screen, sign in, UAC) refuses us
            try:
                buf = ctypes.create_unicode_buffer(64)
                need = wintypes.DWORD()
                u32.GetUserObjectInformationW(h, 2, buf, ctypes.sizeof(buf), ctypes.byref(need))  # UOI_NAME
                return buf.value.lower() == "default"
            finally:
                u32.CloseDesktop(h)

        was_away = False
        while not self._stop.wait(1.0):
            try:
                home = on_own_desktop()
            except Exception:
                continue
            if not home:
                was_away = True
            elif was_away:
                was_away = False
                self.log("back on your desktop after the lock screen")
                self._audio_awake.refresh()
                if self.sr.settings.speak_on_unlock:
                    try:
                        self.sr.speech.restart_speech()
                    except Exception:
                        pass
                    self.say("Kasa ready.", SpeechPriority.DIRECT_REQUEST)

    # ------------------------------------------------------------------ video scenes (Kasa+Alt+D)
    def _describe_scene(self) -> None:
        from ..ai.providers import PROMPT_SCENE
        provider, _ = self._ai_provider(picture=True)
        if provider is None:
            self.say("Scene descriptions need the picture service or an AI key. Kasa plus Shift plus K adds a key.",
                     SpeechPriority.DIRECT_REQUEST)
            return
        png = self._window_shot()[0]  # the player's window as it is now: the frame you are watching
        answer = provider.ask(PROMPT_SCENE, png)
        self.say(answer or "The scene could not be described.", SpeechPriority.DIRECT_REQUEST)

    def _share_diagnostics_toggle(self) -> str:
        st = self.sr.settings
        st.share_diagnostics = not st.share_diagnostics
        self._save_settings_soon()
        return ("Kasa will share health summaries in the background. No screen content is sent."
                if st.share_diagnostics else "Kasa will not send health summaries.")

    def _health_report_later(self) -> None:
        def run():
            if self._stop.wait(90):  # after start-up settles
                return
            from .. import __version__
            from ..core import diagnostics
            while not self._stop.is_set():
                if self.sr.settings.share_diagnostics and not self.sr.security.private_mode:
                    try:
                        diagnostics.send(self._diag_report("health"), __version__)
                        self.log("health summary sent")
                    except Exception as exc:
                        self.log(f"health summary not sent: {type(exc).__name__} {getattr(exc, 'code', '')}".rstrip())
                if self._stop.wait(900):
                    break
        threading.Thread(target=run, name="kasa-health", daemon=True).start()

    def _start_at_sign_in_toggle(self) -> str:
        from .autostart import set_enabled
        st = self.sr.settings
        requested = not st.start_at_sign_in
        if not set_enabled(requested):
            return "Windows did not allow the change. Your previous startup setting was kept."
        st.start_at_sign_in = requested
        self._save_settings_soon()
        return ("Kasa will start by itself when you sign in to Windows." if st.start_at_sign_in
                else "Kasa will no longer start by itself. Press Control Alt K to start it.")

    def _update_request(self) -> str:
        if getattr(self, "_updating", ""):
            return self._updating  # already working on it: say where it is instead of starting again
        self._updating = "Still checking for updates."

        def progress(percent: int) -> None:
            self._updating = f"Downloading the update, {percent} percent."
            if percent in (25, 50, 75):
                self.sr.speech.speak(f"Update {percent} percent.", priority=SpeechPriority.BACKGROUND,
                                     defer_if_busy=True)

        def sized(total: int) -> None:
            megabytes = max(1, round(total / 1_000_000))
            self.say(f"About {megabytes} megabytes. You can keep working.", SpeechPriority.BACKGROUND)

        def run():
            try:
                work()
            finally:
                self._updating = ""

        def work():
            from .. import __version__
            from ..core import updater
            try:
                # Always look again: the version found when Kasa started may no longer be the newest.
                info = updater.check(__version__, beta=bool(getattr(self.sr.settings, 'beta_updates', False)))
            except Exception:
                info = getattr(self, "_update", None)
                if info is None:
                    self.say("Could not check for updates. Check the internet connection.", SpeechPriority.DIRECT_REQUEST)
                    return
            if not info:
                self.say(f"Kasa is up to date, version {__version__}.", SpeechPriority.DIRECT_REQUEST)
                return
            self.say(f"Downloading Kasa {info.version}.", SpeechPriority.DIRECT_REQUEST)
            try:
                self._updating = "Downloading the update."
                path = updater.download(info, progress=progress, sized=sized)
            except Exception as exc:
                import traceback
                self.log(f"update download failed: {type(exc).__name__}\n" + traceback.format_exc())
                self.say(f"The update could not be downloaded: {download_problem(exc)} Kasa was not changed.",
                         SpeechPriority.DIRECT_REQUEST)
                return
            if self._stop.is_set():
                try:
                    os.remove(path)
                except OSError:
                    pass
                return
            self._updating = "Installing the downloaded update."
            line = "Download complete. Installing now. Kasa will return when installation finishes."
            self.sr.speech.stop(clear_pending=True)
            self.say(line, SpeechPriority.URGENT_ALERT)
            self._prepare_for_close(mark_normal=False)  # keep the marker until Kasa actually stops
            self._wait_spoken(getattr(self, "_say_all_run", 0), line)
            if self._stop.is_set():
                try:
                    os.remove(path)
                except OSError:
                    pass
                return
            try:
                updater.install(path, shutdown_chime=self.sr.settings.startup_sound,
                                extra_args=self._update_installer_args())
            except OSError as exc:
                import traceback
                self.log(f"update installer launch failed: {type(exc).__name__}\n" + traceback.format_exc())
                try:
                    os.remove(path)
                except OSError:
                    pass
                self.say("Kasa could not start the update installer.", SpeechPriority.URGENT_ALERT)
        threading.Thread(target=run, name="kasa-update", daemon=True).start()
        return "Checking for updates."

    def _welcome_line(self) -> str:
        """"Kasa is ready", or, the first time after an update, which version you now have. What is new
        follows a little later, once Kasa has said where you are."""
        from .. import __version__
        st = self.sr.settings
        previous = st.last_run_version
        if previous == __version__:
            return "Welcome to Kasa. Kasa is ready."
        st.last_run_version = __version__
        self._save_settings_soon()
        if not previous and not st.welcomed:
            return "Welcome to Kasa. Kasa is ready."  # a new installation, not an update
        self.log(f"updated from {previous or 'an older version'} to {__version__}")
        from ..core.whats_new import summary
        news = summary(__version__)
        if news:
            def later() -> None:
                if self._stop.wait(7):
                    return
                self.sr.speech.speak(f"What is new in Kasa {__version__}: {news}",
                                     priority=SpeechPriority.BACKGROUND, defer_if_busy=True)
            threading.Thread(target=later, name="kasa-whats-new", daemon=True).start()
        return f"Kasa is updated to version {__version__}, and ready."

    def _update_installer_args(self) -> list:
        """So the installer speaks like Kasa did: the same Windows voice at your speed, if you use one.
        (Eloquence and the natural voices cannot run inside the installer; Windows' default voice is used.)"""
        args = []
        engine = self.sr.speech
        try:
            if engine.backend_name == "sapi5":
                voice = getattr(engine, "system_voice_override", None) or self.sr.settings.system_voice
                if voice:
                    args.append(f'/KASAVOICE={voice}')
            else:
                # Eloquence and natural voices cannot run inside the installer: rather than a second Windows
                # voice, the installer stays quiet and Kasa says it is updated in your voice when it starts.
                args.append("/KASAQUIETUPDATE")
            rate = round(max(-10, min(10, (getattr(engine, "rate_multiplier", 1.0) or 1.0) * 10 - 10)))
            args.append(f"/KASARATE={rate}")
            args.append(f"/KASAVOLUME={max(10, min(100, int(engine.volume)))}")
        except Exception:
            pass
        return args

    def _recovery_safe(self) -> bool:
        return not (self._stop.is_set() or getattr(self, "_recovery_sensitive_tokens", ())
                    or getattr(self, "_updating", "") or getattr(self, "_mouse_held", ())
                    or getattr(getattr(self, "_curtain", None), "on", False)
                    or getattr(self, "_remote", None) is not None)

    @contextmanager
    def _recovery_sensitive(self):
        # One-way inhibit before changing any OS-wide privacy or held-input state.
        # A subsequent input-pump heartbeat may re-arm only when all guards are clear.
        token = object()
        tokens = self.__dict__.setdefault("_recovery_sensitive_tokens", set())
        tokens.add(token)
        inhibit = getattr(getattr(self, "hook", None), "inhibit_recovery", None)
        if inhibit is not None:
            inhibit()
        try:
            yield
        finally:
            tokens.discard(token)

    def _prepare_for_close(self, mark_normal=True) -> None:
        """Save settings and places and note a normal close, before something outside Kasa ends it."""
        disarm = getattr(getattr(self, "hook", None), "disarm_recovery", None)
        if disarm is not None:
            disarm()
        try:
            from ..core import run_marker
            from ..core.settings import default_config_dir, save_settings
            self._remember_place()
            self.places.save()
            save_settings(self.sr.capture_settings())
            if mark_normal:
                run_marker.end(default_config_dir())
        except Exception:
            self.log("saving before close failed:\n" + traceback.format_exc())

    # ------------------------------------------------------------------ WhatsApp
    def _chat_request(self, cmd: str) -> str:
        chat = getattr(self, "chat", None)
        if chat is None:
            return "WhatsApp support is not running."
        chat.request(cmd)
        return ""

    def _chat_toggle(self, key: str, label: str) -> str:
        value = not getattr(self.sr.settings, key)
        setattr(self.sr.settings, key, value)
        if getattr(self, "chat", None) is not None:
            self.chat.invalidate()  # what is on screen now counts as read: no burst of old messages
        return f"{label} {'on' if value else 'off'}."

    def _chat_speak(self, text: str, urgent: bool) -> bool:
        """New messages and "Ama is typing" in the open WhatsApp chat. They cut into your own typing (owner, 26
        December): now they wait until you stop typing or using the computer, as NVDA and JAWS do. "Is typing"
        while you type is deferred by the monitor and retried only if the next snapshot still reports it."""
        engine = self.sr.speech
        wait = bool(getattr(self.sr.settings, "notifications_wait_for_typing", True))
        if wait and urgent and engine.typing_or_active():
            return False
        chat = getattr(self, "chat", None)
        engine.speak(text, priority=SpeechPriority.KEYBOARD_NAV, app_name="WhatsApp chat announcements",
                     defer_if_busy=not urgent, hold_while_typing=wait, notice_source="whatsapp",
                     conversation=(getattr(chat, "title", "") or "") if chat is not None else "")
        return True

    def _chat_changed(self, old: str, new: str) -> None:
        self._wa_chat_generation = getattr(self, "_wa_chat_generation", 0) + 1  # conversation identity
        controller = self.__dict__.get("_wa_expansions")
        if controller is not None:
            controller.cancel_all()  # nothing pending belongs to the new conversation
        self._wa_message_session = None  # Continue Reading never reads another chat's message
        self.__dict__.pop("_wa_full_texts", None)  # opened messages belong to their own conversation
        self.__dict__.pop("_wa_buffers", None)
        dropped = self.sr.speech.drop_from("WhatsApp chat announcements")  # never stop native focus speech
        if dropped:
            self.log(f"whatsapp: chat changed, {dropped} old announcement(s) dropped")

    def _show_lines(self, title: str, lines: list, *, newest_first: bool = True) -> None:
        """A list you arrow through (Escape to finish): chat inbox, recent announcements."""
        from ..reading.browse_buffer import TEXT, BrowseBuffer, BrowseItem
        if self.mode != "ocr":
            self._before_ocr = (self.mode, self.buffer)
        self.buffer = BrowseBuffer([BrowseItem(TEXT, ln, key=str(i)) for i, ln in enumerate(lines)], title=title)
        self.mode = "ocr"
        order = ", newest first" if newest_first else ""
        self.say(f"{title}, {len(lines)} items{order}. Arrows to read, Escape to finish. {lines[0]}",
                 SpeechPriority.DIRECT_REQUEST)

    def _keyboard_mode(self) -> str:
        mode = self.mode
        if getattr(getattr(getattr(self, "sr", None), "speech", None), "asleep", False):
            return "app"  # sleep mode: every key goes to the program
        if mode in ("browse", "focus") and (not self._keyboard_focus_is_current() or self._browser_transition_active()):
            return "app"
        if mode == "math" and not self._math_review_valid():
            return "app"
        if mode == "explore" and getattr(self, "_classic_touch", False):
            from .winevents import foreground_window
            if getattr(self, "_classic_review_window", 0) != foreground_window() or self._focus_state()[0]:
                return "app"
        if mode == "ocr":
            from .winevents import foreground_window
            captured, area = getattr(self, "_ocr_review_target", (None, None))
            if captured is self.buffer and area and foreground_window() != area[0]:
                return "app"  # never swallow keys in a different window
        buf = getattr(self, "buffer", None)
        if mode == "browse" and (buf is None or not buf.items):
            return "app"  # still reading the page: keys work in the page as usual, never "still loading"
        return mode

    def _manual_focus_mode(self) -> bool:
        return getattr(self.buffer, "manual_focus_profile", None) == self._active_profile()

    def _hook_keyboard_mode(self) -> str:
        mode = self._keyboard_mode()
        if mode == "focus":
            classic_desktop = (self._active_profile() == "classic"
                               and self.sr.input_manager.profile_layout == "desktop")
            if self._manual_focus_mode() or classic_desktop:
                return "focus_locked"  # Escape goes to the application.
        return mode

    def _single_letter_navigation_enabled(self) -> bool:
        b = self.buffer
        return (self._active_profile() != "navigator" or b is None
                or getattr(b, "single_letter_navigation", True))

    def _toggle_single_letter_navigation(self) -> str:
        b = self.buffer
        if self._active_profile() != "navigator" or self._keyboard_mode() not in ("browse", "focus") or b is None:
            return "No browse document."
        b.single_letter_navigation = not b.single_letter_navigation
        return "Single-letter navigation " + ("on." if b.single_letter_navigation else "off.")

    def _keyboard_focus_is_current(self) -> bool:
        from .winevents import foreground_window
        focused_hwnd = getattr(self, "_focused_hwnd", 0)
        return not focused_hwnd or foreground_window() == focused_hwnd

    def _intercept_key(self, vk: int, mods) -> Optional[str]:
        """Runs in the keyboard hook: must only read flags. WhatsApp keys that Kasa handles itself."""
        if vk == 0x4B and mods == {"Ctrl", "Alt"}:
            return "restart:shortcut"
        drag_lock = getattr(self, "_drag_lock", None)
        if vk == 0x1B and not mods and (getattr(self, "_drag_source", None) is not None
                                         or (drag_lock is not None and drag_lock.locked())):
            return "drag:cancel"
        if not self._keyboard_focus_is_current():
            self._wake.set()
            return None
        mode = self._keyboard_mode()
        if (mode == "focus" and vk == 0x6B and not mods and self._active_profile() == "classic"
                and self.sr.input_manager.profile_layout == "desktop" and self.buffer is not None):
            return "numpadplus"
        if mode == "browse" and self._active_profile() == "classic":
            if vk == 0x4B and mods == {"Ctrl", "Win"}:
                return "browse:marker_set"
            if vk == 0x4B and mods == {"Alt", "Win"}:
                return "browse:marker_return"  # JAWS: Alt+Windows+K, return to the temporary PlaceMarker
            if vk == 0x4B and mods == {"Ctrl", "Shift"}:
                return "browse:marker_manage"
            if vk == 0x72 and mods in (set(), {"Shift"}):  # F3 and Shift+F3
                return "browse:find_previous" if mods else "browse:find_next"
            b = self.buffer
            if (b is not None and vk in (0x77, 0x25, 0x26, 0x27, 0x28, 0xBC, 0xBE, 0x0C, 0x4A)
                    and (not mods or "Win" in mods) and not self._focus_state()[0]
                    and b.table_context(header=True) is not None):
                if vk == 0x77 and not mods and b.current.kind == "table":
                    return "browse:table_select"
                if mods == {"Win", "Alt"} and vk in (0x25, 0x26, 0x27, 0x28):
                    return "browse:table_move_" + {0x25: "left", 0x26: "up", 0x27: "right", 0x28: "down"}[vk]
                if mods == {"Win"} and vk in (0xBC, 0xBE, 0x0C):
                    return "browse:table_read_column" if vk == 0xBE else "browse:table_read_row"
                if vk == 0x4A and mods in ({"Win", "Ctrl"}, {"Win", "Ctrl", "Shift"}):
                    return "browse:table_return" if "Shift" in mods else "browse:table_jump"
            if (self.sr.input_manager.profile_layout == "laptop" and mods == {"Alt", "Shift"}
                    and b is not None and b.current is not None and b.current.cell is not None):
                cmds = {0x4D: "cell_left", 0xBE: "cell_right", 0x59: "cell_up",
                        0x4E: "cell_down", 0xBC: "cell_current"}
                if vk in cmds:
                    return "browse:" + cmds[vk]
        if "Win" in mods:
            return None  # never treat unrelated Windows shortcuts as application keys
        if (mods == {"Ctrl", "Alt"} and self._active_profile() in ("classic", "navigator")
                and self._keyboard_mode() == "app" and not self._focus_state()[0]
                and self._keyboard_focus_is_current()):
            node = self._focus_node()
            if (node is not None and not node.is_protected
                    and node.app_name.casefold().removesuffix(".exe") == "winword"
                    and node.role in (Role.DOCUMENT, Role.CELL, Role.TEXT)):
                command = {0x25: "left", 0x27: "right", 0x26: "up", 0x28: "down",
                           0x24: "first column", 0x23: "last column",
                           0x21: "first row", 0x22: "last row"}.get(vk)
                if command:
                    return "office_table:" + command
        if (mods == {"Ctrl", "Alt"} and vk in (0x26, 0x28)
                and self._active_profile() == "classic"):
            b = self.buffer
            in_table = (self._keyboard_mode() == "browse" and b is not None
                        and b.table_context(header=True) is not None)
            if not in_table:
                return "ctrl+alt+pageup" if vk == 0x26 else "ctrl+alt+pagedown"
        try:
            self._browser_key(vk, mods)
        except Exception:
            pass
        if getattr(self, "_vdj_active", False) and not ({"Ctrl", "Alt"} & set(mods)):
            from ..apps.virtualdj import BROWSE_VKS
            if vk in BROWSE_VKS:
                self._commands.put((None, ("vdjkey", vk)))  # VirtualDJ still gets the key; Kasa reads after it
                self._wake.set()
        caret = getattr(self, "_caret", None)
        if (vk == 0x43 and mods == {"Ctrl"} and self.mode in ("browse", "ocr") and caret is not None
                and not self._browser_transition_active()
                and getattr(self, "_caret_buffer", None) is self.buffer and caret.selecting):
            if getattr(self, "_native_selection", False) and self.mode == "browse":
                return None  # native selection: the page's own Ctrl+C copies it, with links and formatting
            return "browse:copy"  # Ctrl+C copies what you selected in browse mode
        if not getattr(self, "_wa_active", False) or self.mode in ("ocr", "explore", "elements", "pick", "math"):
            return None
        if (vk == 0x57 and mods == {"Ctrl"}) or (vk == 0x1B and not mods):
            node = self._focus_node()
            if not self._wa_chat_shortcut_context(node):
                return None  # search, popups, menus and unrelated fields keep their native keys
        if vk == 0x57 and mods == {"Ctrl"}:
            return f"wa:close:{self._focused_hwnd}"
        if vk == 0x1B and not mods:
            if self.mode == "focus" and getattr(self, "_wa_composer", False):
                return f"wa:close:{self._focused_hwnd}"
            if self.mode == "app":
                # Native Escape reaches WhatsApp immediately; cancel old chat speech independently.
                self._last_nav_key = self._last_move_key = self._last_key_time = time.monotonic()
                self._urgent.put(("wa_escape", getattr(self, "_focused_hwnd", 0)))
                self._wake.set()
        wa_menu_open = getattr(self, "_wa_menu_open", False)
        if vk in (0x24, 0x23) and not mods and not getattr(self, "_wa_composer", False) and not wa_menu_open:
            node = self._focus_node()
            if node is not None and self._is_wa_message(node):
                # WhatsApp does not move along its chat or message list with Home and End (focus went to the
                # page itself on 15 December): Kasa goes to the first or last row, as NVDA users expect.
                return "wa:home" if vk == 0x24 else "wa:end"
        if vk in (0x0D, 0x20) and not mods and not getattr(self, "_wa_composer", False) and not wa_menu_open:
            node = self._focus_node()
            from ..apps.wa_actions import opens_popup
            if node is not None and node.role == Role.BUTTON and opens_popup(node.name):
                # A button inside a message (React, its menu): WhatsApp opens a menu or panel but leaves focus on
                # the button, so nothing was said (owner, 20 December). Look a moment later and go into it.
                # Not after Play, Pause, Download or Close: no popup comes, and the search is slow.
                threading.Thread(target=self._wa_popup_check, args=(getattr(self, "_focused_hwnd", 0),
                                 time.monotonic()), name="kasa-wa-popup", daemon=True).start()
        if (not getattr(self, "_wa_composer", False) and not wa_menu_open
                and (vk == 0x5D and not mods or vk == 0x79 and mods == {"Shift"})):
            node = self._focus_node()
            if node is not None and self._is_wa_message(node, self._wa_in_conversation(node)):
                return "wa:menu"  # the context key or Shift+F10 on a message: its options (Reply, Copy, Forward...)
        if not getattr(self, "_wa_composer", False) and not wa_menu_open and vk in (0x43, 0x0D):
            node = self._focus_node()
            if node is not None and self._is_wa_message(node, self._wa_in_conversation(node)):
                if vk == 0x43 and mods == {"Ctrl"}:
                    return "wa:copy"       # Ctrl+C on a message: the whole message, however long
                if vk == 0x0D and not mods and self.sr.settings.whatsapp_enter_replies:
                    return "wa:reply"      # Enter on a message: reply to it, cursor in the message box
                if vk == 0x0D and mods == {"Shift"}:
                    return "wa:menu"       # Shift+Enter: WhatsApp's own options for the message
        return None

    def _wa_watch_menu_focus(self, reader, node) -> None:
        """WhatsApp opens a menu (the chat list's Right Arrow menu, a message's options), its first item takes focus,
        and a moment later WhatsApp puts focus back on the item behind it while the menu is still on screen. The
        menu item was cut off by the item behind, arrows went to the list behind, and the menu seemed not to
        work (owner, 25 December). When that happens with no key pressed, Kasa puts focus back in the menu."""
        now = time.monotonic()
        if not self._wa_active:
            self._wa_menu_seen = None
            return
        if node.role in (Role.MENU_ITEM, Role.MENU):
            self._wa_menu_seen = (getattr(reader, "last_focus_el", None), now, getattr(self, "_focused_hwnd", 0))
            return
        seen = getattr(self, "_wa_menu_seen", None)
        self._wa_menu_seen = None  # once for each menu: never a tug of war with WhatsApp
        if (seen is None or now - seen[1] > 0.9 or getattr(self, "_last_key_time", 0.0) > seen[1]
                or node.role == Role.EDIT or node.dialog_title):
            return
        threading.Thread(target=self._wa_menu_back, args=(reader, seen), name="kasa-wa-menu", daemon=True).start()

    def _wa_menu_back(self, reader, seen) -> None:
        from .winevents import foreground_window
        item, seen_at, hwnd = seen
        try:
            if hwnd and foreground_window() != hwnd or getattr(self, "_last_key_time", 0.0) > seen_at:
                return
            found = reader.wa_open_popup()
            if found is None or getattr(self, "_last_key_time", 0.0) > seen_at:
                return  # the menu really closed: what has focus now is right
            target = found[1]
            try:
                if item is not None and not item.CurrentIsOffscreen and item.CurrentName:
                    target = item
            except Exception:
                pass
            target.SetFocus()
            self._wa_menu_open = True
            self.log("whatsapp: focus slipped behind an open menu; put back on the menu")
        except Exception:
            self.log("whatsapp: menu focus:\n" + traceback.format_exc())

    @staticmethod
    def _wa_edge_row(reader, el, last: bool):
        """Where Home/End should go in a WhatsApp list. Returns ("move", row) for the first or last row to go
        to, ("edge", None) when the focused row is already that edge, or ("unknown", None) when the list could
        not be read. "unknown" must stay silent: saying "Top"/"Bottom" when we are not sure gave false edge
        announcements mid-chat (owner, 24 December)."""
        if el is None:
            return ("unknown", None)
        try:
            uia = reader._uia
            condition = uia.CreateAndCondition(uia.CreatePropertyCondition(30009, True),  # keyboard focusable
                                               uia.CreatePropertyCondition(30003, el.CurrentControlType))
            walker = uia.ControlViewWalker
            here = reader.runtime_key(el)
            cur = el
            for _ in range(8):
                cur = walker.GetParentElement(cur)
                if not cur:
                    return ("unknown", None)
                found = cur.FindAll(4, condition)
                rows = []
                for i in range(min(found.Length, 400)):
                    row = found.GetElement(i)
                    if "focusable-list-item" in (row.CurrentClassName or "").split():
                        rows.append(row)
                if len(rows) >= 2:
                    target = rows[-1] if last else rows[0]
                    return ("edge", None) if reader.runtime_key(target) == here else ("move", target)
        except Exception:
            return ("unknown", None)
        return ("unknown", None)

    def _wa_chat_shortcut_context(self, node) -> bool:
        from ..apps.whatsapp import is_composer, is_whatsapp
        if (node is None or not is_whatsapp(node.app_name) or node.is_protected
                or node.role in (Role.PASSWORD_EDIT, Role.DIALOG, Role.MENU, Role.MENU_ITEM, Role.COMBOBOX)
                or node.dialog_title):
            return False
        if node.role == Role.EDIT:
            return is_composer(node.name, node.automation_id)
        return self._is_wa_message(node) or bool(getattr(getattr(self, "chat", None), "title", ""))

    def _wa_open_options(self, node, context) -> bool:
        """Open a message's options (Reply, Copy, Forward...): WhatsApp's own Enter first; where WhatsApp ignores
        Enter on the message (rows without class names, 20 December), a right-click on it, which always works."""
        from .winevents import foreground_window
        from ..apps.wa_actions import step_outcome
        hwnd = foreground_window()
        original = self._focus_node()

        def wait(seconds, walking=False, popup=False):
            end = time.monotonic() + seconds
            looks = 0
            while time.monotonic() < end:
                time.sleep(0.06)
                if hwnd != foreground_window() or (context and getattr(self, "_last_move_key", 0.0) > context[2]):
                    return None  # you moved on
                outcome = step_outcome(self._focus_node(), original, walking)
                if outcome == "open":
                    return True
                looks += 1
                if popup and looks % 3 == 0:
                    # The menu often opens without taking focus (25 December: "options opened=False" though the
                    # menu was there, and Reply took over 3 s). Found on screen counts as open.
                    try:
                        if self.sr_reader().wa_open_menus():
                            return True
                    except Exception:
                        pass
                if outcome == "elsewhere":
                    # Something else opened (a forward or send dialog, a voice note, a picture): it is yours now.
                    # 20 December: Kasa went on pressing Right Arrow and right-clicking inside such a dialog, and
                    # WhatsApp was left where no key moved anything, so Kasa seemed to have gone silent.
                    self.log("whatsapp: Enter opened something else; Kasa stops trying to open the options")
                    return None
            return False

        def still_on_message() -> bool:
            return (hwnd == foreground_window() and self._focus_node() is original
                    and not (context and getattr(self, "_last_move_key", 0.0) > context[2]))

        # The message's own menu button, found inside the message and pressed directly: the quickest way in
        # today's WhatsApp, so it comes first (25 December: Enter first cost 0.8 s every time and never worked).
        try:
            reader = self.sr_reader()
            button, names = reader.wa_message_menu_button(getattr(reader, "last_focus_el", None))
            if button is not None:
                reader.press_element(button)
                opened = wait(0.7, popup=True)
                self.log(f"whatsapp: message menu button pressed directly, options opened={bool(opened)}")
                if opened is not False:
                    return bool(opened)
            else:
                self.log(f"whatsapp: no menu button inside the message; controls={len(names)}")
        except Exception:
            self.log("whatsapp: message menu button:\n" + traceback.format_exc())
        if not still_on_message():
            return False
        self.hook.send_key(0x0D)  # older WhatsApp: Enter on a message opens its options
        opened = wait(0.5, popup=True)
        if opened is not False:
            return bool(opened)
        # Newer WhatsApp: "For more options, press left or right arrow key to access context menu". Right arrow
        # walks the buttons inside the message; press the one that opens its menu (owner's log, 20 December).
        from ..apps.wa_actions import is_message_menu_button
        names = []
        if not still_on_message():
            return False
        for _ in range(5):
            self.hook.send_key(0x27)
            if self._stop.wait(0.22):
                return False
            here = self._focus_node()
            if here is None:
                continue
            names.append(here.role.value)
            if step_outcome(here, original, walking=True) == "elsewhere":
                self.log(f"whatsapp: Right Arrow left the message; stopped; controls={len(names)}")
                return False
            if here.role in (Role.BUTTON, Role.MENU_ITEM) and is_message_menu_button(here.name):
                self.hook.send_key(0x0D)
                opened = wait(0.9, popup=True)
                self.log(f"whatsapp: message menu button pressed, options opened={bool(opened)}")
                if opened is not False:
                    return bool(opened)
                break
        self.log(f"whatsapp: buttons passed on the way to the message menu; controls={len(names)}")
        b = getattr(node, "bounds", None)
        if b is None or b.width < 2 or b.height < 2:
            return False
        if hwnd != foreground_window() or step_outcome(self._focus_node(), original, walking=True) == "elsewhere":
            return False  # never right-click behind a dialog or after you moved on
        from . import mouse
        before = mouse.position()
        x, y = b.left + min(b.width // 2, 200), b.top + b.height // 2  # inside the bubble, away from links at its end
        self._mouse_quiet_until = time.monotonic() + 2.0  # the pointer passing over the message is not read
        mouse.click(x, y, button="right")
        opened = wait(1.2)
        if opened is False:
            # The menu may open without taking focus: find it and go into it.
            try:
                found = self.sr_reader().wa_open_popup()
                if found is not None:
                    found[1].SetFocus()
                    opened = wait(0.8)
            except Exception:
                pass
        mouse.move(*before)
        self.log(f"whatsapp: options opened by right-click={bool(opened)}")
        return bool(opened)

    @staticmethod
    def _is_wa_message(node, in_conversation: bool = False) -> bool:
        """A message row. Rows without class names count only when they are in the conversation on the right
        (``in_conversation``): the chat list's rows have none either, and in 0.55.37 Enter on a group there opened
        its options (Mute, Leave group) instead of the group (owner, 20 December)."""
        from ..apps.chat_rows import is_marked_row, is_message_row
        from ..apps.wa_actions import is_message_label
        if is_marked_row(node.class_name) or is_message_label(node.name):
            return True
        if not in_conversation:
            return False
        role = getattr(getattr(node, "role", None), "value", "") or ""
        return bool((node.name or "").strip()) and is_message_row(node.class_name, role, node.name)

    def _wa_in_conversation(self, node) -> bool:
        """True when the row sits in the conversation pane: WhatsApp shows the chat list on the left and the open
        chat on the right. In a narrow window with one pane, no: then only marked messages count, as before."""
        b = getattr(node, "bounds", None)
        hwnd = getattr(self, "_focused_hwnd", 0)
        if b is None or not hwnd:
            return False
        try:
            import ctypes
            from ctypes import wintypes
            r = wintypes.RECT()
            if not ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(r)):
                return False
        except Exception:
            return False
        from ..apps.chat_rows import in_conversation_pane
        return in_conversation_pane(b.left, r.left, r.right - r.left)

    @staticmethod
    def _focus_identity(node):
        # Runtime IDs can be recycled by virtualized lists and web frameworks. Distinguish
        # actual controls/rows, but never treat typing or checkbox state changes as focus moves.
        cell = node.table_cell
        name = node.name if node.role not in (Role.DOCUMENT, Role.REGION, Role.TEXT, Role.TERMINAL) else None
        from ..core.focus_context import stable_class
        return (node.app_name, node.window_title, node.role.value, name, stable_class(node.class_name),
                node.framework_id, node.automation_id, node.position_in_set,
                (cell.row, cell.column) if cell else None, node.is_protected)

    @staticmethod
    def _focus_signature(node):
        b = node.bounds
        return (WindowsRuntime._focus_identity(node), node.name, node.states, node.set_size,
                node.value if not node.is_protected and node.role not in _TEXT_ROLES | {Role.PASSWORD_EDIT} else None,
                (b.left, b.top, b.width, b.height) if b else None)

    def _list_edge_repeat(self, st, node) -> bool:
        """An arrow, Home, End or Page key at the end of a list: Windows reports the same item again (under a new
        id in Windows Forms boxes). NVDA says nothing there; Kasa read the whole item and "3 of 3" again on every
        press (owner, 20 December)."""
        if st.get("last_sig") is None or self._focus_signature(node) != st["last_sig"]:
            return False
        vk = getattr(self, "_last_nav_vk", 0)
        return 33 <= vk <= 40 and getattr(self, "_last_nav_key", 0.0) >= getattr(self, "_last_move_key", 0.0) - 0.05

    def _same_focus_again(self, st, node) -> bool:
        """True when focus "moved" to an item identical to the one just read, and no key was pressed since."""
        if st.get("last_sig") is None or self._focus_signature(node) != st["last_sig"]:
            return False
        return getattr(self, "_last_move_key", 0.0) < st.get("sig_time", 0.0)

    def _from_notification_host(self, reader, node) -> bool:
        """Windows draws notifications in its own program (XAML). Focus lands there while the browser or app you
        are using is still in front, so the app name looks like the browser's: check who owns the element."""
        if (node.framework_id or "") not in ("XAML", "DirectUI"):
            return False
        try:
            from .uia_adapter import process_name
            from ..core.calm import TOAST_HOSTS
            el = getattr(reader, "last_focus_el", None)
            owner = process_name(el.CurrentProcessId).lower() if el is not None else ""
        except Exception:
            return False
        return owner in TOAST_HOSTS and owner != (node.app_name or "").lower()

    def _browser_transition_active(self) -> bool:
        from .winevents import foreground_window
        transition = getattr(self, "_browser_transition", None)
        if not transition or transition[0] != foreground_window():
            return False
        if time.monotonic() < transition[1]:
            return True
        # If the browser changed title before UIA caught up, never reactivate the old page's controls.
        if len(transition) > 2:
            from .uia_adapter import foreground_window_title
            title = foreground_window_title()
            return bool(title and title != transition[2])
        return False

    def _browser_key(self, vk: int, mods) -> None:
        """In the keyboard hook: a browser tab or address key. Never swallowed; browse mode lets go at once when
        the cursor is going to a typing box, so what you type next reaches the browser."""
        from ..core.browser_tabs import classify, is_browser
        node = self._focus_node()
        if node is None or not is_browser(node.app_name):
            return
        hit = classify(vk, mods, node.app_name)
        if hit is None:
            return
        kind, to_field = hit
        self._last_field_tab = None
        from .winevents import foreground_window
        hwnd, now = foreground_window(), time.monotonic()
        self._browser_transition = (hwnd, now + 1.2, node.window_title)
        self._browse_epoch = getattr(self, "_browse_epoch", 0) + 1
        self._last_field_tab = now if to_field else None
        self._last_nav_key = self._last_move_key = self._last_key_time = now
        self._building_key = self._building_token = None
        if kind in ("reload", "history") and self.mode in ("browse", "focus"):
            old = self.buffer
            if old is not None:
                getattr(self, "_buffer_cache", {}).pop(old.doc_key, None)
            self.buffer = None
            self._browser_refresh_pending = (hwnd, now + 0.25)
            # Force a fresh document even if the browser reuses the same UIA focus ID.
        self._tab_request = (kind, node.window_title, node.runtime_id, hwnd)
        self._urgent.put(("nav_stop", time.perf_counter()))
        self._tab_wake.set()
        self._wake.set()

    def _tab_worker(self) -> None:
        """Keep tab feedback off the general command dispatcher and discard superseded titles."""
        handled = None
        while not self._stop.is_set():
            if not self._tab_wake.wait(0.2):
                continue
            self._tab_wake.clear()
            request = self._tab_request
            if request is not None and request is not handled:
                handled = request
                try:
                    self._after_tab_key(request)
                except Exception:
                    self.log("Tab feedback failed:\n" + traceback.format_exc())

    def _after_tab_key(self, request) -> None:
        from ..core.browser_tabs import SAY_FIRST, is_browser, tab_title
        from .uia_adapter import foreground_window_title

        from .winevents import foreground_window
        kind, title_before, focus_before = request[:3]
        hwnd = request[3] if len(request) > 3 else foreground_window()
        def current():
            return self._tab_request is request and hwnd == foreground_window()
        first = SAY_FIRST.get(kind)
        if first and current():
            if kind in ("tab closed", "tab reopened"):
                first = "Closing tab" if kind == "tab closed" else "Reopening tab"
            self.say(first, SpeechPriority.KEYBOARD_NAV)
        if kind not in ("tab", "tab reopened", "tab closed"):
            return
        deadline = time.monotonic() + 1.2
        while current() and time.monotonic() < deadline:
            if self._stop.wait(0.025):
                return
            node = self._focus_node()
            if node is not None and (node.runtime_id != focus_before or not is_browser(node.app_name)):
                return
            title = foreground_window_title()
            if title and title != title_before and current():
                self._tab_title_feedback = (hwnd, title, time.monotonic())
                self.say(tab_title(title), SpeechPriority.KEYBOARD_NAV)
                return

    def _tab_list_request(self) -> str:
        from ..core.browser_tabs import is_browser
        node = self._focus_node()
        if node is None or not is_browser(node.app_name):
            return "Not in a web browser."
        self._request("tab_list")
        return ""

    def _tab_list(self, reader) -> None:
        """Kasa+F11: the tabs of this browser window, read and chosen with arrows and Enter."""
        from ..core.browser_tabs import tab_names
        from ..core.histories import PickList
        import ctypes
        root = reader._uia.ElementFromHandle(ctypes.windll.user32.GetForegroundWindow())
        found = root.FindAll(4, reader._uia.CreatePropertyCondition(30003, 50019))  # TabItem
        tabs = []
        for i in range(min(found.Length, 200)):
            el = found.GetElement(i)
            names = tab_names([el.CurrentName])
            if names:
                tabs.append((names[0], el))
        if not tabs:
            self.say("No tabs found in this window.", SpeechPriority.DIRECT_REQUEST)
            return

        def choose(entry):
            self._request("select_tab", entry[1])
            return f"{entry[0]}."
        self.say(self._open_pick(PickList("Tabs", tabs, lambda t: t[0], choose,
                                          help_text="Up and Down to read, Enter goes to the tab, Escape closes.")),
                 SpeechPriority.DIRECT_REQUEST)

    @staticmethod
    def _select_tab(el) -> None:
        for pattern, method in ((10010, "Select"), (10000, "Invoke")):  # SelectionItem, Invoke
            try:
                pat = el.GetCurrentPattern(pattern)
                if pat:
                    from comtypes.gen.UIAutomationClient import (IUIAutomationInvokePattern,  # type: ignore
                                                                  IUIAutomationSelectionItemPattern)
                    iface = IUIAutomationSelectionItemPattern if pattern == 10010 else IUIAutomationInvokePattern
                    getattr(pat.QueryInterface(iface), method)()
                    return
            except Exception:
                continue

    def _reset_speech_request(self) -> str:
        if not self._speech_restart_lock.acquire(blocking=False):
            return ""
        def reset():
            try:
                self.sr.speech.reset_speech()
            except Exception:
                self.log("speech reset failed:\n" + traceback.format_exc())
            finally:
                self._speech_restart_lock.release()
                self._wake.set()
        threading.Thread(target=reset, name="kasa-reset-speech", daemon=True).start()
        return ""

    def _change_ring_value(self, step: int) -> str:
        ring = self.sr.settings_ring
        if ring.item != "synthesizer":
            return ring.change(step)
        # Driver initialization can take seconds. Never hold the keyboard dispatcher
        # for it, and don't start multiple simultaneous settings-ring changes.
        if not self._speech_restart_lock.acquire(blocking=False):
            return ""
        navigation = getattr(self, "_last_nav_key", 0.0)
        def change():
            try:
                result = ring.change(step, item="synthesizer")
                self._save_settings_soon()
                if navigation == getattr(self, "_last_nav_key", 0.0) and ring.item == "synthesizer":
                    self._speak_result(result)
            except Exception:
                self.log("synthesizer change failed:\n" + traceback.format_exc())
            finally:
                self._speech_restart_lock.release()
                self._wake.set()
        threading.Thread(target=change, name="kasa-switch-speech", daemon=True).start()
        return ""

    def _restart_speech_request(self) -> str:
        threading.Thread(target=self._restart_speech, name="kasa-restart-speech", daemon=True).start()
        return ""

    def _recover_speech_output(self) -> None:
        # The audio output device changed under the voice, which can leave it silent while it still reports
        # that it is speaking. Rebind it by restarting the engine, quietly: no earcons and no "Welcome back",
        # because this can happen whenever headphones connect or a call starts.
        threading.Thread(target=self._restart_speech, kwargs={"reason": "audio output device changed"},
                         name="kasa-recover-speech", daemon=True).start()

    def _restart_speech(self, from_shortcut: bool = False, reason: str = "") -> None:
        from ..speech.earcons import play

        if not self._speech_restart_lock.acquire(blocking=False):
            return
        try:
            speech = self.sr.speech
            nav_at_start = getattr(self, "_last_nav_key", 0.0)
            speech.stop(clear_pending=True)
            if getattr(self, "_audio_awake", None) is not None:
                self._audio_awake.refresh()
            if reason:
                # A quiet, automatic recovery: rebind the engine to the new device and say nothing of its own.
                from ..speech.drivers import audible_driver
                driver = getattr(self.sr.settings, "speech_driver", None)
                if driver is not None and audible_driver(driver, self.sr.settings) != driver:
                    name = self.sr.switch_driver(self.sr.settings.speech_driver)
                else:
                    name = speech.restart_speech()
                self.log(f"speech restarted: {reason} ({name})")
                busy = getattr(self, "_focus_busy_since", None)
                worker = getattr(self, "_focus_worker", None)
                if ((busy is not None and time.monotonic() - busy > 1.5)
                        or (worker is not None and not worker.is_alive())):
                    self._restart_focus(reason)
                return
            if self.sr.settings.startup_sound:
                play("exit", wait=True)
                if self._stop.wait(2.0):
                    return
                play("start", wait=True)
            if self._stop.is_set():
                return
            from ..speech.drivers import audible_driver
            driver = getattr(self.sr.settings, "speech_driver", None)
            if driver is not None and audible_driver(driver, self.sr.settings) != driver:
                # Set to a voice with no sound: Ctrl+Alt+K is the way back, so it brings a real voice.
                name = self.sr.switch_driver(self.sr.settings.speech_driver)
                self._save_settings_soon()
            else:
                name = speech.restart_speech()
            self.log(f"speech restarted on request: {name}" + (" (Ctrl+Alt+K)" if from_shortcut else ""))
            busy = getattr(self, "_focus_busy_since", None)
            worker = getattr(self, "_focus_worker", None)
            if ((busy is not None and time.monotonic() - busy > 1.5)
                    or (worker is not None and not worker.is_alive())):
                self._restart_focus("Ctrl+Alt+K")  # silence can be focus tracking stuck, not the voice
            if (nav_at_start != getattr(self, "_last_nav_key", 0.0)
                    or name == "none" or (sys.platform == "win32" and name == "console")):
                # Never replace freshly requested focus with a delayed welcome.
                # A silent/unavailable backend is also not a successful restart.
                if getattr(self, "_wake", None) is not None:
                    self._wake.set()
                return
            self._loading_said = time.monotonic()
            self._loading_rec = speech.speak("Loading Kasa Screen Reader, please wait.",
                                              priority=SpeechPriority.URGENT_ALERT)
            speech.speak("Welcome back. Kasa is ready.", priority=SpeechPriority.URGENT_ALERT,
                         defer_if_busy=True)
            self._ready_on_time()
        finally:
            self._speech_restart_lock.release()

    def _listen_for_restart(self) -> None:
        """Ctrl+Alt+K while Kasa runs: the new copy only signals this one (see packaging/kasa_launcher.py),
        and this copy restarts its speech."""
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateEventW.restype = wintypes.HANDLE
        k32.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
        k32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        event = k32.CreateEventW(None, False, False, "Local\\KasaScreenReaderRestartSpeech")
        if not event:
            return
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        try:
            while not self._stop.is_set():
                outcome = k32.WaitForSingleObject(event, 500)
                if outcome == 0 and not self._stop.is_set():
                    try:
                        self._restart_speech(from_shortcut=True)
                    except Exception:
                        self.log("speech restart failed:\n" + traceback.format_exc())
                elif outcome not in (0, 258):
                    break
        finally:
            k32.CloseHandle(event)

    def _payment_fields(self):
        """(label, value, protected) for the edit boxes on this screen: the web page in browse mode, else the
        window's edit controls through UI Automation. Nothing is typed or changed."""
        pairs = []
        buffer = getattr(self, "buffer", None)
        if self.mode in ("browse", "focus") and buffer is not None and getattr(buffer, "items", None):
            for item in buffer.items:
                if item.kind in ("edit", "combo box", "spin button"):
                    pairs.append((item.name or "", item.value or "", item.protected))
            return pairs
        import ctypes
        reader = self.sr_reader()
        root = reader._uia.ElementFromHandle(ctypes.windll.user32.GetForegroundWindow())
        edits = root.FindAll(4, reader._uia.CreatePropertyCondition(30003, 50004))  # Edit controls
        for i in range(min(edits.Length, 40)):
            try:
                el = edits.GetElement(i)
                protected = bool(el.GetCurrentPropertyValue(30019))  # IsPassword
                value = "" if protected else str(el.GetCurrentPropertyValue(30045) or "")
                pairs.append((str(el.CurrentName or ""), value, protected))
            except Exception:
                continue
        return pairs

    def _payment_check_text(self) -> str:
        from ..apps.payment_guard import check_payment, fields_from_pairs, looks_like_money_screen
        from .uia_adapter import foreground_window_title
        if getattr(self, "secure", False) or self.sr.security.private_mode:
            return ""
        fields = fields_from_pairs(self._payment_fields())
        if not looks_like_money_screen([foreground_window_title()] + [f.label for f in fields]):
            return ""
        check = check_payment(fields)
        return check.speech() if check else ""

    def _payment_check_later(self, runtime_id) -> None:
        """Said after the button itself, only while you are still on it."""
        try:
            text = self._payment_check_text()
        except Exception:
            self.log("payment check failed:\n" + traceback.format_exc())
            return
        last = getattr(self, "_prev_spoken_node", None)
        if text and last is not None and last.runtime_id == runtime_id:
            self.say(text, SpeechPriority.DIRECT_REQUEST)

    def _payment_check_now(self) -> str:
        try:
            return self._payment_check_text() or "No amount or recipient number found on this screen."
        except Exception:
            self.log("payment check failed:\n" + traceback.format_exc())
            return "Could not read this screen's payment fields."

    def _read_window_title(self) -> str:
        from .uia_adapter import foreground_window_title
        return foreground_window_title() or "No window title."

    def _quit(self) -> str:
        # Turning the screen reader off leaves you without speech: ask first, like NVDA's exit question.
        now = time.monotonic()
        if now - getattr(self, "_quit_asked", 0.0) > 4.0:
            self._quit_asked = now
            return "Turn Kasa off? Press Kasa plus Q again to confirm."
        self._quit_asked = 0.0
        self._stop.set()
        if self.hook is not None:
            self.hook.stop()  # stop input before optional cleanup, audio or helper shutdown
        return "Kasa Screen Reader exiting."

    # ---------------------------------------------------------------- keyboard
    def _key_feedback_mode(self) -> str:
        profile = self.sr.input_manager.profile
        settings = self.sr.settings
        if profile == "classic" and settings.classic_escape_feedback:
            return "escape"
        if profile == "navigator" and settings.navigator_command_feedback:
            return "commands"
        return "off"

    def _toggle_navigator_command_feedback(self) -> str:
        settings = self.sr.settings
        settings.navigator_command_feedback = not settings.navigator_command_feedback
        self._save_settings_soon()
        return "Speak command keys " + ("on." if settings.navigator_command_feedback else "off.")

    def _classic_typing_echo(self) -> str:
        settings = self.sr.settings
        modes = ((False, False, "Off"), (True, False, "Characters"),
                 (False, True, "Words"), (True, True, "Characters and words"))
        current = next(i for i, (c, w, _) in enumerate(modes)
                       if (settings.echo_characters, settings.echo_words) == (c, w))
        c, w, label = modes[(current + 1) % len(modes)]
        settings.echo_characters = self.echo.echo_characters = c
        settings.echo_words = self.echo.echo_words = w
        self.echo.reset()
        self._save_settings_soon()
        return "Typing echo: " + label + "."

    def _on_key_event(self, gesture: Optional[str], action) -> None:
        # Called inside the hook callback: enqueue only.
        profile_epoch = getattr(self, "_keyboard_profile_epoch", 0)
        feedback = None
        if isinstance(action, tuple) and action[0] == "command_feedback":
            _, feedback, action = action
        self._last_key_time = time.monotonic()
        # High-resolution time of the key (QueryPerformanceCounter): monotonic() on Windows ticks only every
        # 15.6 ms, too coarse to measure Kasa's own key handling (senior review, concern F).
        self._last_key_perf = time.perf_counter()
        # A toast can arrive before the keyboard dispatcher runs.
        mark_activity = getattr(getattr(getattr(self, "sr", None), "speech", None), "mark_input_activity", None)
        if mark_activity is not None:
            mark_activity()
        self._key_event_sequence = getattr(self, "_key_event_sequence", 0) + 1
        word_operation = None
        if isinstance(action, str) and action.startswith("word_feedback:"):
            marker, _, native = action.partition("|")
            word_operation = marker.partition(":")[2]
            action = native or None
        office_operation = office_app = None
        if isinstance(action, str) and action.startswith("office_feedback:"):
            marker, _, native = action.partition("|")
            _, office_app, office_operation = marker.split(":", 2)
            action = native or None
        previous_word_revision = getattr(self, "_word_revision", 0)
        if gesture or word_operation or office_operation or (action and action not in URGENT_ACTIONS and not action.startswith("lock_state:")):
            self._word_revision = previous_word_revision + 1
        if action == "nav:27" or gesture in ("browse:escape", "escape", "drag:cancel"):
            self._drag_source = None
        office_move = bool(gesture and gesture.startswith("office_table:"))
        if not office_move and (gesture or (action and action not in URGENT_ACTIONS)):
            self._office_table_epoch = getattr(self, "_office_table_epoch", 0) + 1
        if getattr(self, "_navigator_review_mode", "") == "screen" and (
                (gesture and gesture.startswith("browse:")) or (action and action not in URGENT_ACTIONS)):
            self._screen_review = self._screen_review_token = None  # underlying app navigation invalidates snapshot
        if feedback or gesture or (action and action not in URGENT_ACTIONS):
            self._last_move_key = self._last_key_time  # not Ctrl or Shift alone: those only stop or pause speech
        steer = getattr(self, "_say_all_skip_key", None)
        if steer is not None and steer(gesture):
            return  # rewind, fast forward or speed during say all (JAWS); say all carries on
        if getattr(self, "mode", "app") == "math" and action and action not in URGENT_ACTIONS and not gesture:
            self._math_invalidated = True  # a native key can move focus or change the equation
        if action != "pause_resume_speech":
            self._say_all_run = getattr(self, "_say_all_run", 0) + 1  # Shift pauses/resumes; other keys end reading
        if action and action.startswith(("char:", "nav:", "edit:")):
            self._pending_paste = None  # later typing or navigation makes a paste result ambiguous
            if action.startswith(("char:", "edit:mutation", "nav:8", "nav:46", "nav:13")):
                self._last_editor_change_key = self._last_key_time
        if action == "paste":
            self._pending_paste = None
        if action == "paste" and word_operation != "paste" and office_operation != "paste" and self._keyboard_focus_is_current() and not self._focus_state()[0]:
            state = getattr(self, "_loop_state", None)
            node = state.get("last_node") if state is not None else self._focus_node()
            if node is not None and node.role in (Role.EDIT, Role.COMBOBOX) and clipboard_has_text():
                # Only text changes the field's text: a pasted picture or file becomes an attachment, and the app
                # says so itself ("Pasted screenshot"); 'did not report a change' was wrong there (15 December).
                # Rapid typing followed by paste may precede the next editor snapshot.
                # Do not misreport the previous typing as paste success.
                baseline = node.value
                if getattr(self, "_last_editor_change_key", 0.0) > getattr(self, "_last_editor_read_at", 0.0):
                    baseline = None
                self._pending_paste = (node.runtime_id, baseline, self._last_key_time)
            self._last_editor_change_key = self._last_key_time
        if action in ("nav:9", "nav:9:shift"):
            self._last_field_tab = self._last_key_time
        if action == "nav:38" and getattr(self, "_wa_active", False) and self.mode == "app":
            from ..apps.chat_rows import is_message_row
            node = getattr(self, "_loop_state", {}).get("last_node")
            if (node is not None and node.runtime_id and
                    is_message_row(node.class_name, node.role.value, node.name)):
                self._wa_up_anchor = (self._last_key_time, getattr(self, "_wa_chat_generation", 0), node)
            else:
                self._wa_up_anchor = None
        else:
            self._wa_up_anchor = None
        if action and action.startswith("nav:"):
            self._last_nav_key = self._last_key_time  # lets the reader look for focus hidden inside a host window
            try:
                self._last_nav_vk = int(action.split(":")[1])
            except ValueError:
                pass
        if action and action.startswith("nav:") and self.sr.settings.interrupt_on_navigation:
            # Like NVDA: an arrow, Tab, Enter, Backspace, Home, End or Page key silences what is being read at
            # once, even when focus cannot move (the top or bottom of a list or a chat).
            self._urgent.put(("nav_stop", time.perf_counter()))  # precise clock: Windows' monotonic ticks 15 ms
        elif (gesture or feedback) and self.sr.settings.interrupt_on_navigation and action not in URGENT_ACTIONS:
            # Like NVDA: any Kasa command silences what is still being said, so its answer comes at once
            # instead of waiting for the last sentence to finish.
            self._urgent.put(("nav_stop", time.perf_counter()))
        if office_operation:
            from .winevents import foreground_window
            hwnd = foreground_window()
            before = self._office_feedback_before(office_app, hwnd, previous_word_revision, profile_epoch)
            if before is None and office_operation in ("ribbon", "dialog_apply"):
                origin = getattr(self, "_office_feedback_origin", None)
                if (origin and origin[:2] == (office_app, hwnd) and origin[4] == profile_epoch
                        and time.monotonic() - origin[5] <= 120):
                    before = origin[3]
            clip = clipboard_sequence() if office_operation in ("copy", "cut") else 0
            self._office_feedback_last_action = self._last_key_time
            if office_operation == "dialog_apply":
                self._office_feedback_applied = True
            self._commands.put((None, ("office_feedback", office_app, office_operation, hwnd,
                                       self._word_revision, profile_epoch, before, clip,
                                       self._key_event_sequence, self._last_key_time)))
            if self.sr.settings.interrupt_on_navigation and not (action and action.startswith("nav:")):
                self._urgent.put(("nav_stop", time.perf_counter()))
            self._wake.set()
            if not action and not gesture:
                return
        if word_operation:
            if word_operation != "activity":
                feedback = None  # speak the actual Word result instead of the shortcut name
                from .winevents import foreground_window
                hwnd = foreground_window()
                before = self._word_before(hwnd, previous_word_revision, profile_epoch)
                if before is None and word_operation in ("ribbon", "dialog_apply"):
                    origin = getattr(self, "_word_control_origin", None)
                    if (origin and origin[0] == hwnd and origin[4] == profile_epoch
                            and time.monotonic() - origin[2] <= 120):
                        before = origin[3]
                # This Win32 counter is read before the native key is delivered. No clipboard contents.
                clip = clipboard_sequence() if word_operation in ("copy", "cut") else 0
                self._word_last_action_at = self._last_key_time
                if word_operation == "dialog_apply":
                    self._word_dialog_apply = True
                self._commands.put((None, ("word_feedback", word_operation, hwnd,
                                           self._word_revision, profile_epoch, before, clip,
                                           self._key_event_sequence, self._last_key_time)))
                if self.sr.settings.interrupt_on_navigation and not (action and action.startswith("nav:")):
                    self._urgent.put(("nav_stop", time.perf_counter()))
                self._wake.set()
            if not action and not gesture and not feedback:
                return
        if action == "native_shortcut":
            if self.sr.settings.interrupt_on_navigation:
                self._urgent.put(("nav_stop", time.perf_counter()))
            self._wake.set()
            return
        if office_move:
            feedback = self._office_table_request(gesture.partition(":")[2], direct=True)
            if feedback:
                self._commands.put((None, ("command_feedback", feedback, self._key_event_sequence)))
                self._wake.set()
            return
        if feedback:
            self._commands.put((None, ("command_feedback", feedback, self._key_event_sequence)))
            self._wake.set()
            if not gesture and not action:
                return
        if action and (action in URGENT_ACTIONS or action.startswith("lock_state:")) and not gesture:
            self._urgent.put(action)  # Ctrl and Shift act at once, even while a slow command is running
        else:
            if gesture and gesture.startswith("wa:close:"):
                threading.Thread(target=self._wa_close_chat, args=(int(gesture.rsplit(":", 1)[1]), self._last_key_time, self._wa_close_context()),
                                 name="kasa-wa-close", daemon=True).start()
                return
            if gesture and gesture.startswith("reaper:"):
                from .winevents import foreground_window
                action = ("reaper_context", foreground_window(), self._key_event_sequence)
            elif gesture and gesture.startswith(("vdj:load:", "vdj:workflow:")):
                from .winevents import foreground_window
                action = ("vdj_load_context", foreground_window(), self._key_event_sequence)
            elif gesture and gesture.startswith("wa:"):
                if gesture in ("wa:reply", "wa:menu", "wa:copy"):
                    # Holding Enter repeats it about 30 times a second: each one opened the message's menu again
                    # (owner's log, 27 December 13:36: 40 presses in one second). The same command within 0.7 s is
                    # the key repeating, not a new press: it is swallowed.
                    now = time.monotonic()
                    last = getattr(self, "_wa_last_command", ("", 0.0))
                    self._wa_last_command = (gesture, now)
                    if last[0] == gesture and now - last[1] < 0.7:
                        return
                from .winevents import foreground_window
                action = ("wa_context", foreground_window(), self._focus_node(), self._last_key_time)
            elif gesture and gesture.startswith("browse:"):
                from .winevents import foreground_window
                action = ("browse_context", foreground_window(), self.buffer, self.mode,
                          getattr(self, "_browse_epoch", 0), self._key_event_sequence)
            elif action and (action == "paste" or action.startswith(("char:", "nav:", "edit:"))):
                from .winevents import foreground_window
                action = ("edit_context", action, foreground_window(), self._last_key_time,
                          getattr(self, "_last_key_perf", time.perf_counter()))
            if gesture == "kasa+f12":
                from ..core.status import clock_press_is_repeat
                previous = getattr(self, "_profile_clock_at", None)
                double = clock_press_is_repeat(previous, self._last_key_time)
                # Every press within half a second of the one before says the date, as NVDA's repeat count does
                # (globalCommands.script_dateTime). Kasa used to forget after two presses, so quick presses went
                # time, date, time, date (owner, 20 December).
                self._profile_clock_at = self._last_key_time
                action = ("clock_context", double)
            elif gesture or action:
                self._profile_clock_at = None
            self._commands.put((gesture, action, profile_epoch) if gesture else (gesture, action))
        self._wake.set()

    def _focus_state(self):
        state = getattr(self, "_loop_state", None)
        node = state["last_node"] if state is not None else self._focus_node()
        protected = (bool(getattr(self, "_secret_box_open", False)) or self.sr.security.private_mode
                     or bool(node and (node.is_protected or node.role == Role.PASSWORD_EDIT)))
        editable = bool(node and (node.role in _TEXT_ROLES or is_spin_field(node)))  # number boxes are typed in
        return protected, editable

    STATE_ROLES = (Role.CHECKBOX, Role.RADIO, Role.BUTTON, Role.TREE_ITEM, Role.MENU_ITEM, Role.LIST_ITEM,
                   Role.COMBOBOX, Role.TAB)

    def _handle_typing(self, action: str, *, key_context=None) -> None:
        if action == "paste" or action.startswith("edit:"):
            self.echo.reset()
            self._last_edit_selection = None
            self._char_before_caret = self._text_before_caret = None
            self._backspace_unsaid = False
            protected, editable = self._focus_state()
            node = self._focus_node()
            if not protected and editable and node is not None:
                # Ctrl+A passes through to the editor and reads the actual resulting selection.
                unit = UNIT_LINE if action == "edit:select_all" else None
                self._caret_requests.append((node.runtime_id, unit, VK_END if unit is not None else 0,
                                             True, unit is not None, key_context))
                self._wake.set()
            return
        if action == "nav:13" and getattr(self, "_read_more_button", None) is not None:
            self._read_more_pressed()
        protected, editable = self._focus_state()
        node = self._focus_node()
        if (action in ("char: ", "nav:13") and node is not None and not editable and self.mode not in
                ("browse", "ocr", "explore", "elements", "pick") and node.role in self.STATE_ROLES):
            # Space or Enter on a check box, radio button, toggle or expandable item: say what changed
            # ("checked", "not checked", "expanded"), as NVDA does. Many programs send no event for it.
            threading.Timer(0.15, self._request, args=("state_check", node)).start()
            if action == "char: " and node.role in (Role.CHECKBOX, Role.RADIO):
                return  # Space operates the control; it is not typed into an editor.
        if action.startswith("char:"):
            reader = getattr(self, "_uia_reader", None)
            observed = getattr(self, "_focus_observed_event_count", None)
            if (observed is not None and reader is not None
                    and observed != getattr(reader, "focus_event_count", 0)
                    and not (node is not None and not node.is_protected
                             and callable(getattr(reader, "latest_focus_event_is", None))
                             and reader.latest_focus_event_is(node.runtime_id))):
                # Focus may have moved to a protected field in the same window.
                # Never retain or speak raw keys from an unverified new focus. A new focus event for the same
                # box you are typing in is not a move: its letters are still said.
                self.echo.reset()
                self._wake.set()
                return
            self._last_edit_selection = None
            self._char_before_caret = self._text_before_caret = None
            self._backspace_unsaid = False
            self._last_char_time = time.monotonic()
            self.echo.password_letters = bool(getattr(self.sr.settings, "password_letters", False))
            res = self.echo.on_char(action[5:], protected=protected)
            if self.sr.settings.interrupt_on_typing:
                # With echo disabled, there may be no next utterance to release queued alerts.
                if not self.sr.speech.stop_for_typing(resume_pending=not bool(res.speak)):
                    res.speak = None  # Say all goes on (you chose that); the letter is not said over it
            if not protected and node is not None and node.role in (Role.EDIT, Role.COMBOBOX) \
                    and self.mode not in ("browse", "ocr"):
                # Address bars and search boxes fill in the rest and select it ("tube.com" after "you").
                # NVDA and JAWS read it; look a moment after the letter, when the box has filled it in.
                self._schedule_autofill(node.runtime_id, self._last_char_time, key_context)
        else:
            _, key, *modifiers = action.split(":")
            vk = int(key)
            ctrl, shift = "ctrl" in modifiers, "shift" in modifiers
            had_selection = bool(getattr(self, "_last_edit_selection", None))
            if not shift or protected:
                self._last_edit_selection = None
            if vk == VK_BACK and had_selection and not protected:
                self.echo.reset()
            res = self.echo.on_nav(vk, ctrl=ctrl, protected=protected, editable=editable, shift=shift)
            if vk == VK_BACK and not protected and editable and node is not None:
                if had_selection:
                    self._backspace_unsaid = False
                    self._text_before_caret = None
                    res.speak = None  # deletion of selected text is not a single character
                elif not self.echo.echo_characters:
                    res.speak = None  # typed characters are off: Backspace is quiet, as the user chose
                elif res.speak is None and not ctrl and not shift:
                    # Text that was not typed just now: say the character Kasa saw before the caret, as NVDA
                    # does. If Kasa has not looked again since the last Backspace, say nothing rather than a
                    # wrong letter.
                    known = getattr(self, "_char_before_caret", None)
                    if known and known[0] == node.runtime_id and known[1]:
                        res.speak = speakable_char(known[1])
                    else:
                        self._backspace_unsaid = True  # Kasa compares the text after the deletion instead
                elif ctrl:
                    self._backspace_unsaid = True
                self._char_before_caret = None
                self._caret_requests.append((node.runtime_id, None, vk, ctrl, shift, key_context))  # look again
                self._wake.set()
            if (vk == VK_TAB and not protected and node is not None
                    and node.app_name.casefold().removesuffix(".exe") == "winword"
                    and self._office_header_registry().has_app("winword")):
                self._caret_requests.append((node.runtime_id, None, vk, ctrl, shift, key_context))
                self._wake.set()
            if res.caret_unit is not None and node is not None:
                self._char_before_caret = self._text_before_caret = None
                self._backspace_unsaid = False
                self._caret_requests.append((node.runtime_id, res.caret_unit, vk, ctrl, shift, key_context))
                self._wake.set()
        if res.speak and key_context is not None:
            key_perf = key_context[2] if len(key_context) > 2 and key_context[2] is not None else None
            if key_perf is not None:
                self.sr.speech.note_key_latency(time.perf_counter() - key_perf, key_at=key_perf)
            else:
                self.sr.speech.note_key_latency(time.monotonic() - key_context[1])
        if res.speak and res.secret:
            self.sr.speech.speak(res.speak, priority=SpeechPriority.KEYBOARD_NAV, secret=True, key_feedback=True)
        elif res.speak:
            # Key feedback: a focus or text-change announcement caused by this key waits for the letter instead of
            # cutting it off; the next letter still replaces it at once.
            self.say(res.speak, SpeechPriority.KEYBOARD_NAV, key_feedback=True)

    def _apply_typing_pause(self) -> None:
        st = self.sr.settings
        wait = bool(getattr(st, "notifications_wait_for_typing", True))
        pause = max(250, min(5000, int(getattr(st, "typing_pause_ms", 800) or 800)))
        engine = self.sr.speech
        engine.typing_quiet_s = pause / 1000.0 if wait else 0.0
        engine.summarize_at = 2 if getattr(st, "notifications_summarize", False) else 3
        engine.summary_includes_message = not getattr(st, "notification_summary_private", False)
        engine.typing_over_reading = "keep" if getattr(st, "keep_reading_while_typing", False) else "stop"

    def _edit_selection_request(self) -> str:
        if self._focus_state()[0]:
            return "Protected input."
        if self.mode in ("browse", "ocr") and self.buffer is not None and self.buffer.items:
            from ..core.typing_echo import describe_selection
            text = self._browse_caret(self.buffer).selected_text()
            return describe_selection(None, text, False) or "Nothing selected."
        node = self._focus_node()
        if node is None:
            return "No text selection."
        self._request("edit_selection", node.runtime_id)
        return ""

    def _schedule_autofill(self, runtime_id, typed_at: float, key_context=None) -> None:
        """Replace the previous suggestion check rather than spawn a timer per character."""
        from .winevents import foreground_window
        hwnd = foreground_window()
        if key_context is not None and (key_context[0] != hwnd or
                key_context[1] != getattr(self, "_last_key_time", 0.0)):
            return  # the dispatcher was catching up to a newer key
        lock = self.__dict__.setdefault("_autofill_lock", threading.Lock())
        with lock:
            self._pending_autofill = (hwnd, runtime_id, typed_at, typed_at + .15,
                                      getattr(self, "_key_event_sequence", 0))
        self._wake.set()

    def _check_pending_autofill(self, reader, node, hwnd) -> None:
        lock = self.__dict__.setdefault("_autofill_lock", threading.Lock())
        with lock:
            pending = getattr(self, "_pending_autofill", None)
            if pending is None:
                return
            target, runtime_id, typed_at, due, sequence = pending
            if (target != hwnd or sequence != getattr(self, "_key_event_sequence", 0)
                    or time.monotonic() - typed_at >= 1.5):
                self._pending_autofill = None
                return
            if time.monotonic() < due:
                return
            self._pending_autofill = None
        if node is None or node.runtime_id != runtime_id or node.is_protected:
            return
        self._autofill_check(reader, runtime_id, typed_at, hwnd=target, sequence=sequence)

    def _autofill_check(self, reader, runtime_id, typed_at: float, *, hwnd=None, sequence=None) -> None:
        """Announce the newest suggestion only after verifying the same non-protected editor."""
        from .winevents import foreground_window
        hwnd = foreground_window() if hwnd is None else hwnd
        sequence = getattr(self, "_key_event_sequence", 0) if sequence is None else sequence
        events = getattr(reader, "focus_event_count", 0)
        gen = getattr(self, "_focus_gen", 0)
        def current():
            node = self._focus_node()
            return (hwnd == foreground_window() and self._keyboard_focus_is_current()
                    and gen == getattr(self, "_focus_gen", 0)
                    and events == getattr(reader, "focus_event_count", 0)
                    and events == getattr(self, "_focus_observed_event_count", events)
                    and sequence == getattr(self, "_key_event_sequence", 0)
                    and typed_at == getattr(self, "_last_char_time", 0.0)
                    and time.monotonic() - typed_at < 1.5
                    and not self._focus_state()[0] and node is not None
                    and node.runtime_id == runtime_id and node.role in (Role.EDIT, Role.COMBOBOX)
                    and not node.is_protected)
        if not current():
            return
        from ..core.suggestions import autofill_to_say
        app = self._focus_node().app_name
        text = autofill_to_say(reader.read_selection() or "", True)
        if not current():
            return
        if not text:
            self._last_autofill = ""
            return
        key = (hwnd, runtime_id, text)
        if key == getattr(self, "_last_autofill", None):
            return
        self._last_autofill = key
        if self.sr.settings.debug_log:
            self.log(f"autofill: {len(text)} letters")
        self.sr.speech.speak(text, priority=SpeechPriority.KEYBOARD_NAV,
                             app_name=app, after=True)

    def _read_edit_selection_now(self, reader, runtime_id) -> None:
        node = reader.focused_node()
        if node is None or node.runtime_id != runtime_id or node.is_protected or node.role == Role.PASSWORD_EDIT:
            return
        from .winevents import foreground_window
        hwnd, received = foreground_window(), getattr(self, "_last_key_time", 0.0)
        events = getattr(reader, "focus_event_count", 0)
        selected = reader.read_selection()
        if (hwnd != foreground_window() or received != getattr(self, "_last_key_time", 0.0)
                or events != getattr(reader, "focus_event_count", 0) or self._focus_state()[0]):
            return
        if not selected:
            self.say("Nothing selected." if selected == "" else "The editor did not expose its selection.")
            return
        from ..core.typing_echo import describe_selection
        self.say(describe_selection(None, selected, False))

    def _editing_request_current(self, request) -> bool:
        context = request[5] if len(request) > 5 else None
        if len(request) > 7 and getattr(request[6], "focus_event_count", 0) != request[7]:
            return False
        if context is None:
            return True
        from .winevents import foreground_window
        hwnd, received = context[0], context[1]  # (window, key time[, high-resolution key time])
        return hwnd == foreground_window() and received >= getattr(self, "_last_key_time", 0.0)

    def _read_editing_key(self, reader, node, request) -> None:
        runtime_id, unit, vk, ctrl, shift = request[:5]
        if (node is None or node.runtime_id != runtime_id or node.is_protected
                or node.role == Role.PASSWORD_EDIT or self._focus_state()[0]
                or not self._editing_request_current(request)):
            return
        from .winevents import foreground_window
        context = request[5] if len(request) > 5 else None
        context = context or (foreground_window(), getattr(self, "_last_key_time", 0.0))
        request = (*request[:5], context, reader, getattr(reader, "focus_event_count", 0))
        if unit is None:  # only note the character before the caret (after Backspace)
            if vk == VK_TAB and node.app_name.casefold().removesuffix(".exe") == "winword":
                words = self._word_header_context(context[0])
                if words and self._editing_request_current(request):
                    self.say(words, SpeechPriority.KEYBOARD_NAV)
                return
            if getattr(self, "_backspace_unsaid", False) and vk == VK_BACK:
                self._backspace_unsaid = False
                self._say_deleted_by_comparing(reader, runtime_id, request)
            if self._editing_request_current(request):
                self._remember_char_before_caret(reader, runtime_id, request)
            return
        try:
            self._say_editing_key(reader, node, request)
        finally:
            if self._editing_request_current(request):
                self._remember_char_before_caret(reader, runtime_id, request)

    def _remember_char_before_caret(self, reader, runtime_id, request=None) -> None:
        try:
            before = reader.char_before_caret()
        except Exception:
            before = None
        self._char_before_caret = (runtime_id, before) if before else None
        try:
            tail = reader.text_before_caret(40)
        except Exception:
            tail = None
        self._text_before_caret = (runtime_id, tail) if tail is not None else None
        if request is not None and not self._editing_request_current(request):
            self._char_before_caret = self._text_before_caret = None

    def _say_deleted_by_comparing(self, reader, runtime_id, request=None) -> None:
        """Backspace when Kasa had not seen the letter beforehand (text you did not type just now, or Backspace
        held down faster than Kasa looks): compare the text before the caret with what it was, and say what went
        (15 December: Backspace deleted in silence)."""
        from ..core.typing_echo import speakable_char
        old = getattr(self, "_text_before_caret", None)
        if not old or old[0] != runtime_id or not old[1]:
            return
        gone = ""
        for _ in range(4):  # the program has the key: let it delete first (web editors take a moment)
            time.sleep(0.04)
            try:
                new = reader.text_before_caret(40)
            except Exception:
                new = None
            gone = deleted_tail(old[1], new)
            if gone or new is None:
                break
        if not gone or (request is not None and not self._editing_request_current(request)):
            return
        from ..core.typing_echo import strip_placeholders
        gone = strip_placeholders(gone)  # an emoji picture or blank line in a web editor is not read out by name
        if not gone:
            return
        text = speakable_char(gone) if len(gone) == 1 else (gone if len(gone) <= 12 else f"{len(gone)} characters")
        if text:
            self.say(text, SpeechPriority.KEYBOARD_NAV)

    def _wa_arrow_watch(self, up: bool, received=None) -> None:
        """Up or Down on a WhatsApp message must always move. After Read more, WhatsApp sometimes kept keyboard
        focus nowhere and a dozen arrows did nothing until the chat was closed and opened again (owner, 26
        December). If focus has not moved half a second after the key, Kasa moves it to the next message."""
        if received is not None and received != getattr(self, "_last_key_time", 0.0):
            return  # an older queued arrow must not supersede a newer key
        reader = self.sr_reader()
        last = getattr(self, "_loop_state", {}).get("last_node")
        anchor = getattr(self, "_wa_up_anchor", None) if up else None
        # Use the snapshot taken in the hook before WhatsApp receives Up, never a newer queued focus.
        if anchor is not None and received is not None:
            if anchor[0] != received or anchor[1] != getattr(self, "_wa_chat_generation", 0):
                return
            last = anchor[2]
        else:
            anchor = None
        # Navigation supersedes a held long read and any automatic refocus transaction.
        hold = getattr(self, "_wa_hold", None)
        self._wa_hold = None
        if hold is not None:
            hold["done"].set()
        self._wa_refocus_quiet = None
        from ..apps.chat_rows import is_message_row
        if reader is None or last is None or not is_message_row(last.class_name, last.role.value, last.name):
            return  # not on a message: an edit box, a menu, the chat list keep their own arrows
        from .winevents import foreground_window
        token = object()
        self._wa_arrow_token = token
        hwnd = foreground_window()
        keys_at_start = self._last_any_key()
        chat_at_start = getattr(self, "_wa_chat_generation", 0)
        probe = " ".join((last.name or "").split())[:60]

        def same_message() -> bool:
            # WhatsApp bounces focus between copies of the message just opened by Read more (owner, 26 December):
            # focus events come, but you are still on that message. Only a different message counts as moved.
            now = getattr(self, "_loop_state", {}).get("last_node")
            if now is None:
                return True
            if now.runtime_id == last.runtime_id:
                return True
            text = " ".join((now.name or "").split())
            return bool(probe) and len(probe) >= 20 and (text.startswith(probe) or probe.startswith(text[:60]))

        def run() -> None:
            time.sleep(0.5)
            if (getattr(self, "_wa_arrow_token", None) is not token or foreground_window() != hwnd
                    or self._last_any_key() > keys_at_start
                    or getattr(self, "_wa_chat_generation", 0) != chat_at_start
                    or self.mode != "app" or (anchor is None and not same_message())):
                return  # newer key, another conversation, or ordinary native navigation succeeded
            if anchor is not None:
                # A native Up can jump to the newest row after Read more rebuilds the list. Verify the
                # adjacent older row from the original anchor, even when native focus did move.
                self._wa_move_in_helper(True, token, probe_text=last.name or "",
                                        anchor_key=last.runtime_id, verify_up=True)
                return
            self.log("whatsapp: arrow left you on the same message; moving on")
            if self._wa_move_in_helper(up, token):
                return
            # Off Windows only (tests): UI Automation must be used from Kasa's own UI Automation thread.
            self._request("wa_back", up)
        threading.Thread(target=run, name="kasa-wa-arrow", daemon=True).start()


    def _uia_helper(self):
        """The UI Automation helper process, started on first use (uia_helper.py). None if it cannot run. After it
        was turned off (three restarts in ten minutes), it is tried again ten minutes later."""
        if sys.platform != "win32" or getattr(self.sr.settings, "uia_helper", True) is False:
            return None
        client = getattr(self, "_uia_helper_client", None)
        if client is None:
            from .uia_helper_client import UiaHelperClient
            client = self._uia_helper_client = UiaHelperClient(log=self.log)
        backoff = self.__dict__.get("_uia_helper_backoff")
        if backoff is None:
            from ..core.recovery import Backoff
            backoff = self._uia_helper_backoff = Backoff()
        if client.disabled:
            # Adaptive recovery (second senior review, item 5): tried again after 5, 15, 30 and 60 seconds, then
            # less often up to every 5 minutes. Until then the safe way: arrows go to WhatsApp, no searches here.
            if getattr(self, "_uia_helper_off_since", None) is None:
                self._uia_helper_off_since = time.monotonic()
                backoff.failed()
                self.log(f"uia helper: off; trying again in {backoff.wait():.0f} s")
                return None
            if not backoff.due():
                return None
            self._uia_helper_off_since = None
            self._uia_helper_revived_at = time.monotonic()
            client.revive()
            self.log(f"uia helper: trying again (attempt {backoff.failures})")
            return client
        revived = getattr(self, "_uia_helper_revived_at", None)
        if revived is not None and client.ready.is_set() and time.monotonic() - revived > 30:
            self._uia_helper_revived_at = None
            backoff.succeeded()
            self._wa_degraded_said = False
            self.log("uia helper: working again")
        return client

    def _recover_helper_request(self) -> str:
        """Kasa+Ctrl+Alt+H: bring Kasa's WhatsApp and accessibility helper back now, without waiting."""
        if sys.platform != "win32":
            return "The helper runs on Windows only."
        client = getattr(self, "_uia_helper_client", None)
        if client is None:
            return "The helper is working." if self._uia_helper() is not None else "The helper is turned off in settings."
        if not client.disabled and client.ready.is_set():
            return "The helper is working."
        backoff = self.__dict__.get("_uia_helper_backoff")
        if backoff is not None:
            backoff.succeeded()
        self._uia_helper_off_since = None
        self._uia_helper_revived_at = time.monotonic()
        self._wa_degraded_said = False
        client.revive()
        self.log("uia helper: started again by your command")
        return "Starting the helper again." if client.start() else "The helper could not start. Your keys still work."

    def _wa_degraded(self) -> bool:
        """The helper is off: Kasa does NOT search WhatsApp itself, because one call into a slow WhatsApp cannot be
        stopped from here and froze Kasa for up to 14 seconds (senior review, concern A). Ordinary arrows
        remain quiet; native keys and explicit helper restart still work."""
        self.log("whatsapp: not moved: the helper is resting, and Kasa does not search WhatsApp itself")
        return True

    def _wa_verify_edge(self, up: bool, prev) -> bool:
        """Focus left a message for the chat around it after Up or Down. Ask the helper for the message beyond
        the one you were on: if there is one, go there; otherwise remain silent and log the reason.
        True when the
        helper took it; False (old behaviour) only where there is no helper (tests, other systems)."""
        if sys.platform != "win32":
            return False
        if self._uia_helper() is None:
            self._wa_degraded()
            return True  # no helper: no evidence, so no boundary is said (second senior review, item 3)
        self._wa_last_row_key = getattr(prev, "runtime_id", "") or getattr(self, "_wa_last_row_key", "")
        from ..apps.wa_reading import boundary_for, boundary_words
        words = boundary_words(boundary_for(up, "edge")) + "."
        return self._wa_move_in_helper(up, None, edge_words=words, probe_text=getattr(prev, "name", "") or "")

    def _wa_move_in_helper(self, up: bool, token=None, edge_words: str = "", probe_text: str = "",
                           anchor_key: str = "", verify_up: bool = False) -> bool:
        """The WhatsApp safety net, in two steps run by the helper process so a slow WhatsApp never freezes Kasa
        (senior engineering decisions, 26 December):

        1. "wa_find": the helper finds the message ``steps`` away and only remembers it.
        2. Kasa checks that nothing changed: no other key since (navigation generation), the same window still in
           front and not minimised, the same conversation, the request still within its deadline. Only then
           "wa_focus": the helper moves focus, after checking focus and window again right before it does.

        Repeated arrows while a search runs are added up (Down five times moves five messages, concern E).
        True when handled (sent, or the helper is resting); False only off Windows, where Kasa searches itself."""
        client = self._uia_helper()
        if client is None:
            return self._wa_degraded() if sys.platform == "win32" else False
        from .winevents import foreground_window
        last = getattr(self, "_loop_state", {}).get("last_node")
        probe = " ".join((probe_text or (last.name if last is not None else "") or "").split())[:60]
        direction = -1 if up else 1
        # Moves are counted from the committed position (second senior review, item 7): presses while a search
        # is still running add up as a signed total (Down, Down, Up = one Down); a search whose focus move was
        # already sent is committed and no longer counted, so a search that ends just before a newer one can
        # never move you twice.
        pending = getattr(self, "_wa_pending_steps", (0, 0))
        in_flight = getattr(self, "_wa_helper_request", None) is not None
        net = direction if verify_up else (pending[0] * pending[1] if in_flight else 0) + direction
        previous = getattr(self, "_wa_helper_request", None)
        if net == 0:
            if previous is not None:
                client.cancel(previous)
            self._wa_helper_request = None
            self._wa_pending_steps = (0, 0)
            self.log("whatsapp: presses cancelled each other out: not moved")
            return True
        up = net < 0
        steps = abs(net)
        if (-1 if up else 1) != direction:
            edge_words = ""  # the total goes the other way: this key's edge words do not apply
        self._wa_pending_steps = (-1 if up else 1, steps)
        payload = {"up": bool(up), "steps": steps,
                   "last_key": anchor_key or getattr(self, "_wa_last_row_key", "") or "",
                   "probe": probe, "verify_up": verify_up,
                   "kinds": sorted(int(k) for k in getattr(self, "_wa_row_kinds", set()) if isinstance(k, int))}
        sent_at = time.monotonic()
        keys_at_send = self._last_any_key()
        hwnd = foreground_window()
        chat_generation = getattr(self, "_wa_chat_generation", 0)
        from ..core.recovery import DEADLINES
        deadline = sent_at + DEADLINES.user_response_s  # past it, the answer may neither move focus nor speak
        if previous is not None:
            client.cancel(previous)
        mine = [None]

        def current() -> bool:
            return mine[0] is not None and getattr(self, "_wa_helper_request", None) == mine[0]

        def still_valid() -> str:
            if token is not None and getattr(self, "_wa_arrow_token", None) is not token:
                return "a newer key came"
            if self._last_any_key() > keys_at_send:
                return "you pressed another key"
            if time.monotonic() > deadline:
                return "too late"
            if not self._window_still_in_front(hwnd):
                return "the window changed or was minimised"
            if getattr(self, "_wa_chat_generation", 0) != chat_generation:
                return "the conversation changed"
            if self.mode != "app":
                return "Kasa left app mode"
            return ""

        def focused(answer: dict) -> None:
            took = int((time.monotonic() - sent_at) * 1000)
            if answer.get("moved"):
                self.log(f"whatsapp: helper moved {answer_steps[0]} message(s) ({took} ms in all)")
            else:
                self.log(f"whatsapp: helper did not move: {answer.get('reason') or answer.get('error')} ({took} ms)")

        answer_steps = [0]

        def found(answer: dict) -> None:
            took = int((time.monotonic() - sent_at) * 1000)
            if not current():
                # A newer press took over: this answer may not change the count, move focus or speak.
                self.log(f"whatsapp: an older search answered ({answer.get('reason') or 'found'}): ignored")
                return
            if not answer.get("ok"):
                self._wa_helper_request = None
                self._wa_pending_steps = (0, 0)
                self.log(f"whatsapp: helper could not search ({answer.get('error')}); waiting for the next key")
                return
            if not answer.get("found"):
                self._wa_helper_request = None
                self._wa_pending_steps = (0, 0)
                # Ordinary arrows that did not move should stay quiet; keep failure and boundary details
                # in diagnostics only. This includes timeouts at virtualized chat boundaries.
                if edge_words and answer.get("reason") == "edge" and not still_valid():
                    self.log(f"whatsapp: verified boundary ({edge_words}): nothing said")
                elif edge_words:
                    self.log(f"whatsapp: boundary not verified ({answer.get('reason')}): nothing said")
                where = f"row {answer.get('row')} of {answer.get('of')}, " if answer.get("row") else ""
                self.log(f"whatsapp: helper did not move: {answer.get('reason')} ({where}search "
                         f"{answer.get('ms')} ms, round trip {took} ms)")
                return
            why = still_valid()
            self._wa_helper_request = None
            self._wa_pending_steps = (0, 0)  # committed (or dropped): the next press counts from here
            if why:
                self.log(f"whatsapp: found the message but did not move: {why} ({took} ms)")
                return
            if verify_up and answer.get("target_key") == answer.get("start_key"):
                return  # native Up reached the verified older row; never refocus or repeat its speech
            answer_steps[0] = answer.get("steps_done", 1)
            client.request("wa_focus", {"target_key": answer.get("target_key"),
                                        "expect_key": answer.get("start_key", ""), "hwnd": int(hwnd or 0)},
                           focused, deadline_s=1.0)
        self._wa_helper_request = mine[0] = client.request("wa_find", payload, found, deadline_s=DEADLINES.request_s)
        if self._wa_helper_request is None:
            self._wa_pending_steps = (0, 0)
            return self._wa_degraded()
        return True

    #: The longest the WhatsApp arrow safety net may search. It runs on Kasa's UI Automation thread, so while it
    #: searches nothing else is read: it must never hold speech up for long.
    WA_BACK_BUDGET_S = 0.8

    def _wa_back_to_messages(self, reader, up: bool) -> bool:
        """Focus slipped from a message onto WhatsApp's conversation itself: Up and Down did nothing there and
        Kasa said "blank" until the chat was closed and opened again (owner, 25 December). Put focus back on the
        message next to the one you were on. Normally done by the helper process; this is Kasa's own fallback.
        One call into WhatsApp cannot be stopped from here (a single search took 13 and 14 seconds on 26 December),
        so after one slow search the fallback rests for 10 minutes: a stuck arrow is better than a frozen Kasa."""
        if time.monotonic() < getattr(self, "_wa_back_resting_until", 0.0):
            self.log("whatsapp: not moved: Kasa's own search is resting after a slow one")
            return False
        began = time.monotonic()
        try:
            return self._wa_back_search(reader, up)
        finally:
            if time.monotonic() - began > 1.5:
                self._wa_back_resting_until = time.monotonic() + 600
                self.log(f"whatsapp: Kasa's own search took {time.monotonic() - began:.1f} s; it rests 10 minutes")

    def _wa_back_search(self, reader, up: bool) -> bool:
        from ..apps.chat_rows import is_message_row
        from .uia_helper import sibling_find
        began = time.monotonic()
        try:
            start = getattr(reader, "last_focus_el", None) or reader._uia.GetFocusedElement()
            last = getattr(self, "_loop_state", {}).get("last_node")
            probe = " ".join(((last.name if last is not None else "") or "").split())[:60]
            quick = sibling_find(reader._uia, start, up, 1, probe, is_message_row, began + self.WA_BACK_BUDGET_S,
                                 lambda: False)
        except Exception:
            quick = None
        if quick is not None:
            took = int((time.monotonic() - began) * 1000)
            if quick.get("found") and quick.get("_el") is not None:
                try:
                    quick["_el"].SetFocus()
                except Exception:
                    quick = None
                else:
                    self.log(f"whatsapp: moved to the next message (beside it, {took} ms)")
                    return True
        if quick is not None:
            took = int((time.monotonic() - began) * 1000)
            if quick.get("reason") == "edge":
                self.log(f"whatsapp: not moved: no message beside it that way ({took} ms)")
                return False
        try:
            uia = reader._uia
            walker = uia.ControlViewWalker
            condition = uia.CreatePropertyCondition(30009, True)  # keyboard focusable
            last = getattr(self, "_wa_last_row_el", None)
            last_key = None
            if last is not None:
                try:
                    last_key = reader.runtime_key(last)
                except Exception:
                    last, last_key = None, None
            from ..apps.chat_rows import is_message_row
            # The kinds of element WhatsApp's messages have been (recorded as they are read), so buttons and
            # boxes are never taken for messages. Filtering on the kind of the element in focus missed the list
            # when focus was on WhatsApp's box around a message (owner, 26 December, 07:48).
            kinds = set(getattr(self, "_wa_row_kinds", set()))
            seen = {"levels": 0, "focusable": 0, "rows": 0}

            # One cross-process call per level: the rows' name, class, kind and runtime id come back with the
            # search. Reading each row's properties one by one took 5 to 10 seconds on a long chat and froze
            # Kasa's focus tracking 31 times on 26 December (owner's log): speech stopped until it restarted.
            cache = uia.CreateCacheRequest()
            for pid in (30000, 30003, 30005, 30012):  # runtime id, control type, name, class name
                cache.AddProperty(pid)
            deadline = time.monotonic() + self.WA_BACK_BUDGET_S

            def cached(el, pid, default=None):
                try:
                    value = el.GetCachedPropertyValue(pid)
                    return default if value is None else value
                except Exception:
                    return default

            def live_rows(top):
                """The message rows under ``top``, by Kasa's own message rule: many WhatsApp messages carry no
                class names at all, so looking only for "focusable-list-item" found no list (owner, 26 December,
                07:00). After Read more WhatsApp leaves dead copies of a message; reading one failed with COM
                error -2147220991 and stopped the whole move, so a dead copy is skipped."""
                if time.monotonic() > deadline:
                    seen["timed_out"] = 1
                    return []
                try:
                    found = top.FindAllBuildCache(4, condition, cache)
                    count = min(found.Length, 800)
                except Exception:
                    return []
                seen["levels"] += 1
                seen["focusable"] = max(seen["focusable"], count)
                rows = []
                for i in range(count):
                    try:
                        item = found.GetElement(i)
                        if kinds and cached(item, 30003) not in kinds:
                            continue
                        if is_message_row(cached(item, 30012, "") or "", "region", cached(item, 30005, "") or ""):
                            rows.append(item)
                    except Exception:
                        continue
                seen["rows"] = max(seen["rows"], len(rows))
                if found.Length > 1500:
                    seen["too_big"] = 1  # the whole window: nothing further out can help
                return rows

            def key_of(el):
                rid = cached(el, 30000)
                if rid:
                    try:
                        return ".".join(str(x) for x in rid)
                    except TypeError:
                        pass
                try:
                    return reader.runtime_key(el)
                except Exception:
                    return None

            def name_of(el) -> str:
                return " ".join((cached(el, 30005, "") or "").split())

            edge = None
            for start in (getattr(reader, "last_focus_el", None), last):
                cur = start
                seen.pop("too_big", None)
                for _ in range(20):
                    if not cur:
                        break
                    try:
                        kind = cur.CurrentControlType
                    except Exception:
                        break  # a dead element: try the next starting point
                    if kind == 50032:
                        break  # the whole window: searching all of it is what froze Kasa
                    rows = live_rows(cur)
                    node_now = getattr(self, "_loop_state", {}).get("last_node")
                    same_text = " ".join((getattr(node_now, "name", "") or "").split())[:60]

                    def other(r) -> bool:
                        text = name_of(r)
                        return bool(text) and not (len(same_text) >= 20 and text.startswith(same_text))
                    if len(rows) >= 2:
                        keys = [key_of(r) for r in rows]
                        here = keys.index(last_key) if last_key in keys else None
                        if here is None and len(same_text) >= 20:
                            # WhatsApp rebuilt the message (Read more): find it by its text.
                            for i, r in enumerate(rows):
                                if name_of(r).startswith(same_text):
                                    here = i
                                    break
                        if here is not None:
                            step = -1 if up else 1
                            at = here + step
                            while 0 <= at < len(rows) and not other(rows[at]):
                                at += step  # copies of this message, left by Read more
                            if 0 <= at < len(rows):
                                rows[at].SetFocus()
                                took = int((time.monotonic() - deadline + self.WA_BACK_BUDGET_S) * 1000)
                                self.log(f"whatsapp: moved to the next message (row {at + 1} of {len(rows)}, "
                                         f"{took} ms)")
                                return True
                            edge = (here + 1, len(rows))
                        # Not here, or nothing that way in this group: the group may be one message's own box or
                        # the chat list (owner, 26 December, 08:04). Keep looking further out.
                    if seen.get("timed_out") or seen.get("too_big"):
                        break
                    try:
                        cur = walker.GetParentElement(cur)
                    except Exception:
                        break  # a dead element: try the next starting point
                if seen.get("timed_out"):
                    break
            took = int((time.monotonic() - deadline + self.WA_BACK_BUDGET_S) * 1000)
            if seen.get("timed_out"):
                self.log(f"whatsapp: not moved: search stopped at its time limit ({took} ms, levels {seen['levels']})")
                return False
            if edge:
                self.log(f"whatsapp: not moved: row {edge[0]} of {edge[1]} is the last that way ({took} ms)")
                return False
            self.log(f"whatsapp: not moved: no list of messages found around focus (levels {seen['levels']}, "
                     f"focusable up to {seen['focusable']}, messages up to {seen['rows']}, kinds {len(kinds)})")
        except Exception:
            self.log("whatsapp: back to messages failed:\n" + traceback.format_exc())
        return False

    def _say_editing_key(self, reader, node, request) -> None:
        runtime_id, unit, vk, ctrl, shift = request[:5]
        if (vk in (VK_UP, VK_DOWN) and not ctrl and not shift and node.role == Role.DOCUMENT
                and "whatsapp" in (node.app_name or "").casefold()
                and (self._wa_move_in_helper(vk == VK_UP) or self._wa_back_to_messages(reader, vk == VK_UP))):
            return
        if shift and vk in (VK_LEFT, VK_RIGHT, VK_UP, VK_DOWN, VK_HOME, VK_END):
            selection = reader.read_selection()
            if not self._editing_request_current(request):
                return
            if selection is None:
                # Do not imply a character is selected when the app exposed no selection.
                text = "Selection unavailable."
            else:
                text = describe_selection(getattr(self, "_last_edit_selection", None), selection,
                                          vk in (VK_LEFT, VK_UP, VK_HOME))
            self._last_edit_selection = selection
        else:
            text = speakable_text(reader.read_caret(unit))
            if not text and node.role in (Role.EDIT, Role.DOCUMENT, Role.COMBOBOX):
                # The program gave no text at the caret. An empty box: say "blank", as NVDA does (Claude's
                # message box was silent on every arrow). A short single line: say it, rather than nothing.
                value = (node.value or "") if not node.is_protected else ""
                if node.value == "":
                    text = "blank"
                elif node.value is None:
                    text = "Caret text unavailable."
                elif unit == UNIT_LINE and "\n" not in value and len(value) <= 300:
                    text = speakable_text(value)
                elif value.strip():
                    text = "Caret text unavailable."
                else:
                    text = "blank"
            if text and vk in (VK_HOME, VK_END) and node.role != Role.COMBOBOX:
                edge = "Start" if vk == VK_HOME else "End"
                text = f"{edge} of {'text' if ctrl else 'line'}. {text}"
            if node.role == Role.COMBOBOX and not shift:
                from ..core.list_edges import same_choice_again
                last = getattr(self, "_combo_said", None)
                self._combo_said = (runtime_id, text)
                if same_choice_again(last, runtime_id, text, vk):
                    return  # the end of a drop-down list: NVDA and JAWS say nothing (owner, 20 December)
        if text and self._editing_request_current(request):
            if not shift and node.app_name.casefold().removesuffix(".exe") == "winword":
                from .winevents import foreground_window
                words = self._word_header_context(foreground_window())
                if words:
                    text = words + ". " + text
            if not self._editing_request_current(request):
                return
            self.say(text, SpeechPriority.KEYBOARD_NAV)
            if not shift and unit == UNIT_LINE:
                self._describe_caret_pictures(reader)

    def _announce_lock_key(self, vk: int) -> None:
        if self.hook is None or self._stop.wait(0.03):
            return
        state = "on" if self.hook.lock_key_is_on(vk) else "off"
        self.say(f"{LOCK_KEY_NAMES[vk]} {state}.", SpeechPriority.KEYBOARD_NAV)

    def _urgent_worker(self) -> None:
        """Stop and pause speech on their own thread: never queued behind OCR, AI or a slow program."""
        while not self._stop.is_set():
            try:
                action = self._urgent.get(timeout=0.2)
            except queue.Empty:
                continue
            try:
                if isinstance(action, tuple) and action[0] == "wa_escape":
                    from .winevents import foreground_window
                    if action[1] == foreground_window():
                        chat = getattr(self, "chat", None)
                        title = getattr(chat, "title", "") if chat is not None else ""
                        if chat is not None:
                            threading.Thread(target=chat.invalidate, name="kasa-chat-reset", daemon=True).start()
                        threading.Thread(target=self._wa_after_escape,
                                         args=(action[1], getattr(self, "_last_move_key", 0.0), title),
                                         name="kasa-wa-back-to-list", daemon=True).start()
                elif isinstance(action, tuple) and action[0] == "nav_stop":
                    self.sr.speech.stop_if_older(action[1])
                elif action == "stop_speech":
                    self.sr.speech.stop(clear_pending=True)
                    self._lesson_feed(None, action)
                elif action == "pause_resume_speech":
                    self.sr.speech.pause_or_resume()
                elif action == "toggle_capslock":
                    if self.hook is not None and self.hook.toggle_capslock():
                        self._announce_lock_key(VK_CAPITAL)
                    else:
                        self.say("Windows did not accept the Caps Lock key.", SpeechPriority.KEYBOARD_NAV)
                elif isinstance(action, str) and action.startswith("lock_state:"):
                    self._announce_lock_key(int(action.partition(":")[2]))
            except Exception:
                self.log("urgent key error:\n" + traceback.format_exc())

    def _speak_current_key_feedback(self, words: str, sequence: int) -> None:
        if sequence == getattr(self, "_key_event_sequence", 0):
            self.sr.speech.speak(words, priority=SpeechPriority.KEYBOARD_NAV, key_feedback=True)

    def _dispatcher(self) -> None:
        while not self._stop.is_set():
            try:
                gesture, action, *profile_epoch = self._commands.get(timeout=0.1)
            except queue.Empty:
                continue
            if profile_epoch and profile_epoch[0] != getattr(self, "_keyboard_profile_epoch", 0):
                continue  # A queued shortcut belongs to the keys active when it was pressed.
            self.sr.speech.note_activity()  # notices wait while you use the computer
            if getattr(self, "mode", "app") == "math" and getattr(self, "_math_invalidated", False):
                self._math_exit(self._keyboard_focus_is_current() and not self._browser_transition_active())
            browse_seq = None
            clock_double = None
            if isinstance(action, tuple) and action[0] == "clock_context":
                clock_double = action[1]
                action = None
            if isinstance(action, tuple) and action[0] == "browse_context":
                from .winevents import foreground_window
                _, hwnd, source_buffer, mode, epoch, browse_seq = action
                same_page = (source_buffer is self.buffer or
                             (getattr(source_buffer, "doc_key", None) and
                              source_buffer.doc_key == getattr(self.buffer, "doc_key", None)))
                if (hwnd != foreground_window() or epoch != getattr(self, "_browse_epoch", 0)
                        or mode != self.mode or not same_page or self._browser_transition_active()
                        or (gesture in ("browse:enter", "browse:space", "browse:copy")
                            and source_buffer is not self.buffer)):
                    continue
                action = None
            reaper_context = None
            if isinstance(action, tuple) and action[0] == "reaper_context":
                reaper_context = action[1:]
                action = None
            vdj_load_context = None
            if isinstance(action, tuple) and action[0] == "vdj_load_context":
                vdj_load_context = action[1:]
                action = None
            wa_context = None
            if isinstance(action, tuple) and action[0] == "wa_context":
                wa_context = action[1:]
                action = None
            key_context = None
            if isinstance(action, tuple) and action[0] == "edit_context":
                _, action, hwnd, received, *rest = action
                received_perf = rest[0] if rest else None
                from .winevents import foreground_window
                if hwnd != foreground_window() or not self._keyboard_focus_is_current():
                    continue
                if action.startswith("char:") and received < getattr(self, "_last_nav_key", 0.0):
                    continue  # never echo old typing after moving to another control
                key_context = (hwnd, received, received_perf)
            if self.sr.settings.debug_log and (gesture or (action and not str(action).startswith("char:"))):
                # A queued action can be a tuple containing typed text or a user-defined label: those are logged
                # only by shape. Navigation keys (nav:13 is Enter, nav:32 Space) and Kasa's own gestures say
                # nothing about what you type, and without them "Enter did not work" cannot be traced.
                shown_action = action if isinstance(action, str) and action.startswith("nav:") else bool(action)
                shown_gesture = gesture if isinstance(gesture, str) and not gesture.startswith("char") else bool(gesture)
                self.log(f"key dispatch: gesture={shown_gesture} action={shown_action} mode={self.mode}")
            if getattr(self, "_lesson", None) is not None and not (
                    isinstance(action, tuple) and action[0] in ("word_feedback", "office_feedback")):
                self._lesson_feed(gesture, action)
            if action in ("nav:38", "nav:40") and self.mode == "app" and getattr(self, "_wa_active", False):
                self._wa_arrow_watch(action == "nav:38", received=key_context[1] if key_context else None)
            try:
                if isinstance(action, tuple) and action[0] == "command_feedback":
                    self._speak_current_key_feedback(action[1], action[2])
                elif isinstance(action, tuple) and action[0] == "word_feedback":
                    self._word_feedback_request(*action[1:])
                elif isinstance(action, tuple) and action[0] == "office_feedback":
                    self._office_feedback_request(*action[1:])
                elif isinstance(action, tuple) and action[0] == "nav_stop":
                    self.sr.speech.stop_if_older(action[1])
                elif isinstance(action, tuple) and action[0] == "vdjkey":
                    self._vdj_after_key()
                elif action == "stop_speech":
                    self.sr.speech.stop(clear_pending=True)
                elif action == "pause_resume_speech":
                    self.sr.speech.pause_or_resume()
                elif action == "send_insert":
                    self.hook.send_key(VK_INSERT)
                elif action and (action == "paste" or action.startswith(("char:", "nav:", "edit:"))):
                    self._handle_typing(action, key_context=key_context)
                if gesture == "restart:shortcut":
                    threading.Thread(target=self._restart_speech, args=(True,), name="kasa-hotkey-restart",
                                     daemon=True).start()
                elif gesture == "drag:cancel":
                    self.say("Drag canceled.", SpeechPriority.DIRECT_REQUEST)
                elif gesture and gesture.startswith("reaper:"):
                    self._reaper_dispatch(gesture[7:], reaper_context)
                elif gesture and gesture.startswith("vdj:load:"):
                    deck = int(gesture.rsplit(":", 1)[1])
                    if vdj_load_context:
                        self._speak_result(self._vdj_load_request(deck, received=vdj_load_context))
                elif gesture and gesture.startswith("vdj:workflow:"):
                    if vdj_load_context:
                        op = gesture.rsplit(":", 1)[1]
                        self._speak_result(self._vdj_load_request(0, received=vdj_load_context, operation=op))
                elif gesture and gesture.startswith("wa:"):
                    op = "row_end" if gesture == "wa:end" else gesture[3:]
                    threading.Thread(target=self._wa_action, args=(op, wa_context), name="kasa-wa",
                                     daemon=True).start()
                elif gesture and gesture.startswith("browse:"):
                    self._last_browse_key = time.monotonic()
                    self._handle_browse(gesture[7:], sequence=browse_seq)
                elif gesture and not self._profile_owns(gesture) and getattr(self, "_vdj_active", False) and self._vdj_key_of(gesture):
                    self._vdj_command(self._vdj_key_of(gesture))
                elif (gesture and getattr(self, "_studio", None) is not None and not self._profile_owns(gesture)
                      and self._is_kasa_j(gesture)):
                    self.say(self._studio.help(), SpeechPriority.DIRECT_REQUEST)
                elif gesture and not self._profile_owns(gesture) and getattr(self, "_vmix_active", False) and self._vmix_key_of(gesture):
                    self._vmix_command(self._vmix_key_of(gesture))
                elif gesture and not self._profile_owns(gesture) and getattr(self, "_premiere_active", False) and self._premiere_key_of(gesture):
                    entry = self._premiere_key_of(gesture)
                    threading.Thread(target=self._premiere_run, args=(entry[0],), name="kasa-premiere",
                                     daemon=True).start()
                elif gesture:
                    self._profile_clock_double = clock_double
                    try:
                        result = self.sr.input_manager.process_gesture(gesture)
                    finally:
                        self._profile_clock_double = None
                    self._speak_result(result)
            except Exception:
                self.log("dispatcher error:\n" + traceback.format_exc())

    # ------------------------------------------------------------- browse mode
    def _request(self, *req) -> None:
        from .winevents import foreground_window

        hwnd = foreground_window()
        if req[0] in ("scroll", "activate", "hover_browse", "refresh", "refresh_more", "refresh_bg", "rebuild_move", "rebuild_sync", "sync"):
            hwnd = getattr(self, "_focused_hwnd", 0) or hwnd
        self._uia_requests.put((hwnd, req, getattr(self, "buffer", None)))
        self._wake.set()

    def _announce_input_mode(self, typing: bool, *, explicit: bool = False) -> bool:
        """Play one cue per transition and report whether a sound was played."""
        if getattr(self, "_input_mode_typing", False) == typing and not explicit:
            return False
        self._input_mode_typing = typing
        if self.sr.settings.focus_mode_sounds:
            from ..speech.earcons import play
            if play("focus-mode" if typing else "browse-mode"):
                return True
        if explicit:
            if self._active_profile() == "classic":
                label = ("Virtual PC Cursor off" if self._manual_focus_mode() else "Forms mode") if typing else "Virtual PC Cursor"
            else:
                label = "Focus mode" if typing else "Browse mode"
            self.say(label, SpeechPriority.KEYBOARD_NAV)
        return False

    def _toggle_mode_request(self) -> str:
        if self.mode == "app":
            node = self._focus_node()
            if getattr(self, "_suppressed_doc", None) is not None and node is not None:
                # Browse mode on request in an app that normally runs without it (e.g. read a WhatsApp chat).
                self._forced_browse_app = node.app_name
                self._request("force_browse")
                return ""
            return "Not in a web page."
        self._request("toggle_mode", getattr(self, "_keyboard_profile_epoch", 0))
        return ""

    # ------------------------------------------------------------------ OCR
    def _document_reader_request(self) -> str:
        if self._focus_state()[0] or self.sr.security.safe_mode:
            return "Document reading is unavailable in this session or protected field."
        if not self._document_lock.acquire(blocking=False):
            return "The document reader is already open."
        threading.Thread(target=self._document_reader, name="kasa-document-reader", daemon=True).start()
        return ""

    def _document_reader(self) -> None:
        from pathlib import Path
        from ..vision_comm.document_files import read_typed_file
        from .winevents import foreground_window

        actions = ["Capture a printed page", "Capture a handwritten page", "Open a Word or text file",
                   "Open a printed image or PDF", "Open a handwritten image or PDF", "Choose camera"]
        try:
            choice = self._ask_user("Choose what Kasa should read. Documents are processed on this computer.",
                                    "Kasa Document Reader", choices=actions)
            if choice not in actions:
                return
            if choice == actions[5]:
                camera = self._ask_user("Type the camera number, from 1 to 8. Camera 1 is the default.",
                                        "Kasa camera")
                if camera in {str(i) for i in range(1, 9)}:
                    self.sr.settings.document_camera_index = int(camera) - 1
                    self._save_settings_soon()
                    self._say_after_box(f"Kasa will use camera {camera}.")
                return
            handwritten = choice in (actions[1], actions[4])
            camera = choice in actions[:2]
            if camera and not self.sr.security.policy.allow_camera_read_paper:
                self.say("Camera access is disabled.")
                return
            if (camera or handwritten) and not self._vision_pack_ready():
                return
            path = None
            if not camera:
                typed = choice == actions[2]
                types = "Word and text files|*.docx;*.txt;*.md;*.csv" if typed else (
                    "Images and PDF files|*.png;*.jpg;*.jpeg;*.bmp;*.webp;*.pdf"
                )
                chosen = self._choose_document_file("Choose a document for Kasa", types)
                if not chosen:
                    return
                path = Path(chosen)
                if path.suffix.casefold() == ".pdf":
                    if self._focus_state()[0] or getattr(self, "_pdf_job", None) is not None:
                        self.say("Close the current PDF review before opening another PDF.")
                        return
                    self._read_pdf(path_override=str(path), handwritten=handwritten)
                    return
            run = getattr(self, "_say_all_run", 0)
            window = foreground_window()

            def canceled():
                return (self._stop.is_set() or getattr(self, "_say_all_run", 0) != run
                        or foreground_window() != window or self._focus_state()[0]
                        or self.sr.security.safe_mode or (camera and not self.sr.security.policy.allow_camera_read_paper))

            if self._focus_state()[0]:
                return
            if choice == actions[2]:
                lines = read_typed_file(path)
                title = "Typed document"
            else:
                if camera:
                    capture = self._camera_capture_when_ready()
                    if capture is None:
                        return
                    # The Capture dialog consumes keys and changes focus. Start from the
                    # confirmed capture baseline, not the one before the dialog.
                    pixels, run, window = capture
                else:
                    with path.open("rb") as image:
                        pixels = image.read(20 * 1024 * 1024 + 1)
                    if len(pixels) > 20 * 1024 * 1024:
                        raise ValueError("The picture is too large. Try a smaller image.")
                    if handwritten:
                        from ..vision_comm.read_paper import resize_document_image
                        pixels = resize_document_image(pixels, 1600)
                    # Printed images go straight to Windows OCR, whose helper turns and shrinks them.
                    # That needs no vision pack.
                if canceled():
                    return
                if handwritten:
                    self.say("Reading handwriting locally.")
                    lines = self._local_handwriting_reader().read_page(pixels, canceled)
                    title = "Handwritten document"
                else:
                    lines = [line.text for line in self._get_ocr().recognize_image(pixels) if line.text.strip()]
                    title = "Printed document"
            if canceled():
                return
            if not lines or not any(line.strip() for line in lines):
                self.say("No text was recognized. If using a camera, adjust the light and align the page.")
                return
            if camera or path is not None and title != "Typed document":
                self._open_scan(lines, run)
                return
            self._show_lines(title, lines, newest_first=False)
            buffer = self.buffer
            if len(lines) > 1 and self._wait_spoken(run, lines[0]) and not canceled() and self.buffer is buffer:
                buffer.index = 1
                self._say_all_browse(run)
        except Exception as exc:
            self.log(f"Document reader could not complete recognition: {type(exc).__name__}")
            self.say("Kasa could not read the document. Check that the file is readable or the camera is ready.")
        finally:
            self._document_lock.release()

    def _open_scan(self, lines, run) -> None:
        """Put what was read in a text file in Documents, Kasa Scans, open it in Notepad and read it from the top.
        A list inside Kasa was lost the moment focus went back to the browser behind the box, and the page you
        were on was read instead (15 December). In Notepad it stays, you read it with the usual keys, and you
        can save, copy or send it."""
        import subprocess
        from datetime import datetime
        from pathlib import Path
        from .uia_adapter import foreground_process_id, process_name
        if getattr(self, "_say_all_run", 0) != run:
            return
        folder = Path.home() / "Documents" / "Kasa Scans"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"Scan {datetime.now():%Y-%m-%d %H-%M-%S-%f}.txt"
        text = "\r\n".join(lines)
        path.write_bytes(text.encode("utf-8-sig"))  # exact Windows line ends, never translated twice
        subprocess.Popen(["notepad.exe", str(path)], creationflags=0x08000000)
        self.log("document reader: scan saved and opened in Notepad")
        self.say("Opened in Notepad and saved in Documents, Kasa Scans. Reading.", SpeechPriority.DIRECT_REQUEST)
        deadline = time.monotonic() + 6
        while time.monotonic() < deadline and "notepad" not in process_name(foreground_process_id()).lower():
            if getattr(self, "_say_all_run", 0) != run:
                return
            time.sleep(0.2)
        time.sleep(0.6)  # let Notepad's own window and line be read first
        if (getattr(self, "_say_all_run", 0) == run
                and "notepad" in process_name(foreground_process_id()).lower()):
            self._say_all_pieces(run, text)

    def _camera_capture_when_ready(self):
        """Open the camera and guide you while you place the page; capture only when you choose Capture
        (15 December: the picture was taken the moment you chose the kind of document, before the page was
        there). Returns the picture, or None if you cancelled."""
        from ..vision_comm.read_paper import CameraSession
        from .winevents import foreground_window
        import tempfile
        window = foreground_window()
        session = CameraSession(self.sr.settings.document_camera_index)
        session.preview_path = os.path.join(tempfile.gettempdir(), f"kasa-camera-{os.getpid()}.jpg")
        done = threading.Event()

        def guide():
            said, said_at = "", 0.0
            done.wait(1.5)  # let the box be read first
            while not done.is_set():
                text = session.guidance
                now = time.monotonic()
                # Say each change, and repeat the advice every few seconds while it stays the same.
                if text != said or now - said_at > 6.0:
                    said, said_at = text, now
                    self.sr.speech.speak(text, priority=SpeechPriority.BACKGROUND, defer_if_busy=True,
                                         app_name="Kasa camera guidance")
                    if text.startswith("Page in view"):
                        try:
                            import winsound
                            winsound.Beep(1320, 120)
                        except Exception:
                            pass
                done.wait(1.0)

        guide_thread = threading.Thread(target=guide, name="kasa-camera-guide", daemon=True)
        guide_thread.start()
        capture, cancel = "Capture", "Cancel"
        try:
            answer = self._ask_user(
                "The camera is on. Place the page under it; Kasa will tell you how it sits and beep when it is "
                "ready. Then press Enter on Capture.", "Kasa camera", choices=[capture, cancel],
                preview=session.preview_path)
            done.set()
            guide_thread.join(timeout=0.3)
            self.sr.speech.drop_from("Kasa camera guidance")
            if answer != capture:
                self._say_after_box("Camera closed.")
                return None
            run = getattr(self, "_say_all_run", 0)
            def canceled():
                return (self._stop.is_set() or foreground_window() != window
                        or getattr(self, "_say_all_run", 0) != run or self._focus_state()[0]
                        or self.sr.security.safe_mode or not self.sr.security.policy.allow_camera_read_paper)
            if canceled():
                return None
            self.sr.speech.speak("Capturing. Hold still.", priority=SpeechPriority.KEYBOARD_NAV)
            pixels = session.capture_png(1600, canceled=canceled)
            if pixels is None or canceled():
                return None
            self.say("Captured. Reading the page.")
            return pixels, run, window
        finally:
            done.set()
            session.close()

    def _vision_pack_ready(self) -> bool:
        """Camera capture and handwriting reading need the downloadable vision pack. Offer it once asked."""
        from ..vision_comm import vision_pack
        if vision_pack.ready():
            return True
        reason = vision_pack.unsupported_reason()
        if reason:
            self.say(reason)
            return False
        size = vision_pack.download_megabytes()
        yes, no = f"Download the vision pack now, about {size} megabytes", "Not now"
        answer = self._ask_user(
            "Camera capture and handwriting reading need the Kasa vision pack. It is a one-time download of "
            f"about {size} megabytes, kept on this computer for next time. Everything is still read on this "
            "computer.", "Kasa vision pack", choices=[yes, no])
        if answer != yes:
            self._say_after_box("The vision pack was not downloaded.")
            return False
        self._say_after_box(f"Downloading the vision pack, about {size} megabytes. Kasa will tell you when it is ready.")
        self.log("vision pack: download started")
        try:
            vision_pack.install(progress=lambda message: self.say(message, SpeechPriority.BACKGROUND),
                                canceled=self._stop.is_set)
        except vision_pack.PackCanceled:
            return False
        except Exception as exc:
            self.log(f"vision pack: download failed: {type(exc).__name__}")
            self.say("Kasa could not download the vision pack. Check your internet connection and try again.")
            return False
        self.log("vision pack: installed")
        return vision_pack.activate()

    def _local_handwriting_reader(self):
        if getattr(self, "_handwriting_reader", None) is None:
            from ..vision_comm.handwriting import HandwritingReader
            self._handwriting_reader = HandwritingReader()
        return self._handwriting_reader

    def _get_ocr(self):
        with self._ocr_init_lock:
            if getattr(self, "_ocr", None) is None or getattr(self._ocr, "_broken", False):
                from ..vision_comm.windows_ocr import WindowsOcr
                self._ocr = WindowsOcr()
            return self._ocr

    def _begin_recognition(self, pdf=False):
        with self._recognition_lock:
            self._recognition_generation += 1
            self._ocr_active = not pdf
            self._pdf_starting = pdf
            return self._recognition_generation

    def _cancel_recognition(self) -> str:
        """Invalidate pending results immediately; stopping the helper is not required for safe cancellation."""
        with self._recognition_lock:
            job = getattr(self, "_pdf_job", None)
            active = self._ocr_active or self._pdf_starting or job is not None
            if not active:
                return "No recognition is in progress."
            self._recognition_generation += 1
            self._ocr_active = self._pdf_starting = False
            self._pdf_job = None
        if job is not None:
            try:
                job.stop()
            except Exception:
                pass
        return "Recognition cancelled. Completed pages remain available." if job is not None else "Recognition cancelled."

    def _ocr_review_request(self, scope="window") -> str:
        if self._focus_state()[0]:
            return "Protected input. Screen recognition is unavailable here."
        from ..vision_comm.windows_ocr import foreground_window_rect
        try:
            target = foreground_window_rect()
        except Exception:
            return "The foreground window is unavailable."
        node = self._focus_node() if scope == "control" else None
        if scope == "control" and (not self._keyboard_focus_is_current() or node is None or not node.bounds):
            return "No visible control is focused."
        token = self._begin_recognition()
        threading.Thread(target=self._ocr_review, args=(scope, token, target, node),
                         name="kasa-ocr", daemon=True).start()
        return {"window": "Reading window.", "screen": "Reading entire screen locally.",
                "control": "Reading focused control."}[scope]

    def _ocr_review(self, scope="window", token=None, target=None, node=None) -> None:
        token = self._begin_recognition() if token is None else token
        result = self._capture_ocr_review(scope, token, target, node)
        if result.startswith("Screen recognition,"):
            captured, area = getattr(self, "_ocr_capture", (None, None))
            result += (" Press Enter to click the current line or Escape to finish."
                       if captured is self.buffer and area else " Use arrows to read. Escape to finish.")
        with self._recognition_lock:
            if token == self._recognition_generation and result:
                self.say(result, SpeechPriority.DIRECT_REQUEST)

    def _capture_ocr_review(self, scope="window", token=None, target=None, node=None) -> str:
        from ..reading.browse_buffer import TEXT, BrowseBuffer, BrowseItem
        from ..vision_comm.windows_ocr import foreground_window_rect, virtual_screen_rect
        from .vision_util import focused_control_rect
        from .uia_adapter import foreground_process_id, process_name
        from ..vision_comm.remote_review import remote_client_name
        token = self._begin_recognition() if token is None else token
        def valid():
            return (token == self._recognition_generation and not self._focus_state()[0]
                    and not getattr(self, "secure", False))
        try:
            if not valid():
                return ""
            target = target if target is not None else foreground_window_rect()
            if target != foreground_window_rect() or not target[0]:
                return "The screen changed during recognition. Ask me to scan again."
            remote = remote_client_name(process_name(foreground_process_id()))
            reader = getattr(self, "_uia_reader", None)
            focus_events = getattr(reader, "focus_event_count", 0)
            area = target[1:]
            if scope == "screen":
                area = virtual_screen_rect()
            elif scope == "control":
                if node is None or self._focus_node() is not node or not self._keyboard_focus_is_current():
                    return "Focus changed. Ask me to scan the control again."
                area = focused_control_rect(node.bounds, area)
            if area is None or min(area[2:]) <= 0:
                return "The requested area is not visible."
            ocr = self._get_ocr()
            if not valid() or foreground_window_rect() != target:
                return "The screen changed during recognition. Ask me to scan again." if valid() else ""
            lines = ocr.recognize(*area)
            with self._recognition_lock:
                if not valid():
                    return ""
                if (foreground_window_rect() != target
                        or (remote and (reader is not getattr(self, "_uia_reader", None)
                                        or focus_events != getattr(reader, "focus_event_count", 0)))
                        or (scope == "control" and self._focus_node() is not node)
                        or (scope == "screen" and virtual_screen_rect() != area)):
                    return "The screen changed during recognition. Ask me to scan again."
                if not lines:
                    return "No visible text found."
                # A remote surface can redraw behind the same HWND and rectangle.
                # It does not expose a verified native target for a pixel click.
                clickable = scope == "window" and not remote
                items = [BrowseItem(TEXT, ln.text, key=str(i), handle=ln.center if clickable else None)
                         for i, ln in enumerate(lines)]
                if self.mode != "ocr":
                    self._before_ocr = (self.mode, self.buffer)
                self.buffer = BrowseBuffer(items, title=f"{remote} visible text" if remote else "OCR")
                self._ocr_capture = (self.buffer, target) if clickable else (None, None)
                self._ocr_review_target = self.buffer, target
                self._ocr_remote_buffer = self.buffer if remote else None
                self.mode = "ocr"
                prefix = f"{remote} visible text, read only. " if remote else ""
                return (f"Screen recognition, {len(items)} lines. {prefix}"
                        "Say next line or use the arrow keys to read. "
                        f"{items[0].name[:250]}")
        except Exception as exc:
            if valid():
                self.log("OCR failed: " + type(exc).__name__)
                return "Screen recognition failed."
            return ""
        finally:
            with self._recognition_lock:
                if token == self._recognition_generation:
                    self._ocr_active = False

    def _browse_caret(self, b):
        """The letter and word position inside browse mode's lines (for Ctrl+arrows and selecting)."""
        from ..reading.browse_select import BrowseCaret
        caret = getattr(self, "_caret", None)
        if caret is None or getattr(self, "_caret_buffer", None) is not b:
            caret = BrowseCaret(lambda: [it.speech() for it in b.items], b.line_bounds)
            caret.place(b.index, 0)
            self._caret, self._caret_buffer = caret, b
        elif caret.pos[0] != b.index:
            caret.place(b.index, 0)  # the cursor moved another way (quick keys, find, focus)
        return caret

    def _caret_move(self, b, caret, key: str, ctrl: bool, shift: bool, announce=None) -> None:
        previous = caret.pos
        if key in ("left", "right"):
            step = 1 if key == "right" else -1
            said, moved = caret.word(step, shift) if ctrl else caret.char(step, shift)
            if not ctrl and said:
                said = speakable_char(said)
        elif key in ("up", "down"):
            step = 1 if key == "down" else -1
            if ctrl and not shift and getattr(getattr(getattr(self, "sr", None), "input_manager", None), "profile", "") == "classic":
                self._review("paragraph", step, announce=announce)
                return
            said, moved = caret.line(step, shift)
        else:
            said, moved = caret.edge(key == "end", whole_page=ctrl, select=shift)
        if moved and caret.pos[0] != b.index:
            b.index = caret.pos[0]
            if self.mode == "browse":
                self._request("scroll", b.current)
        self._char_pos = caret.pos[1]
        if shift:
            said = caret.selection_words(previous)
            if getattr(self, "_native_selection", False) and self.mode == "browse" and caret.anchor is not None:
                lo, hi = sorted((caret.anchor[0], caret.pos[0]))
                if 0 <= lo < len(b.items) and hi < len(b.items):
                    self._request("native_select", b.items[lo].handle, b.items[hi].handle)
        (announce or self.say)(said or "blank", SpeechPriority.KEYBOARD_NAV)

    def _leave_ocr(self) -> None:
        job = getattr(self, "_pdf_job", None)
        if job is not None and self.buffer is getattr(self, "_pdf_buffer", None):
            job.stop()  # you left the PDF: stop recognising the rest of it
            self._pdf_job = None
        self._ocr_capture = None, None
        self._ocr_review_target = None, None
        self._ocr_remote_buffer = None
        self.mode, self.buffer = getattr(self, "_before_ocr", ("app", None))

    # ----------------------------------------------------------- PDFs with text recognition (Kasa+Alt+P)
    def _read_pdf_request(self) -> str:
        job = getattr(self, "_pdf_job", None)
        if job is not None:
            if self.buffer is not getattr(self, "_pdf_buffer", None) and getattr(self, "_pdf_buffer", None):
                self._open_pdf_view()  # back to the PDF you were reading
                return ""
            return f"Still reading: page {job.done + 1} of {job.pages or 'the PDF'}." if job.pages else "Opening the PDF."
        if self._pdf_starting:
            return "PDF recognition is already starting."
        token = self._begin_recognition(pdf=True)
        threading.Thread(target=self._read_pdf, kwargs={"token": token}, name="kasa-pdf-start", daemon=True).start()
        return "Reading the PDF. Kasa will use embedded text or local recognition. Page 1 comes first."

    def _pdf_path(self) -> Optional[str]:
        """The PDF in front: from Word (a scanned PDF Word opened), the browser's address bar, the window
        title, or a file you choose."""
        from ..vision_comm.pdf_ocr import find_by_name, pdf_name_from_title, pdf_path_from_address, usual_folders
        from .uia_adapter import foreground_window_title
        import ctypes
        if "word" in foreground_window_title().lower():
            try:
                from ..enterprise.office_com import word_document_path
                path = word_document_path()
                if path.lower().endswith(".pdf") and os.path.exists(path):
                    return path
            except Exception:
                self.log("pdf: could not ask Word for the file:\n" + traceback.format_exc())
        try:
            reader = self.sr_reader()
            root = reader._uia.ElementFromHandle(ctypes.windll.user32.GetForegroundWindow())
            edits = root.FindAll(4, reader._uia.CreatePropertyCondition(30003, 50004))  # Edit controls
            for i in range(min(edits.Length, 15)):
                try:
                    value = edits.GetElement(i).GetCurrentPropertyValue(30045)  # Value
                except Exception:
                    continue
                path = pdf_path_from_address(str(value or ""))
                if path and os.path.exists(path):
                    return path
        except Exception:
            pass
        name = pdf_name_from_title(foreground_window_title())
        if name:
            found = find_by_name(name, usual_folders())
            if found:
                return found
        chosen = self._choose_document_file("Choose a PDF for Kasa to read", "PDF files (*.pdf)|*.pdf")
        return chosen or None

    def _choose_document_file(self, title: str, types: str) -> str:
        """A native Open dialog for local files."""
        import subprocess
        script = ("Add-Type -AssemblyName System.Windows.Forms; [Console]::OutputEncoding=[Text.Encoding]::UTF8; "
                  " $d=New-Object Windows.Forms.OpenFileDialog; "
                  f"$d.Title='{title}'; $d.Filter='{types}'; "
                  "$d.InitialDirectory=[Environment]::GetFolderPath('MyDocuments'); "
                  "if ($d.ShowDialog() -eq 'OK') { [Console]::Out.WriteLine($d.FileName) }")
        from .winevents import foreground_window
        before = foreground_window()
        self._box_title = title
        try:
            proc = subprocess.Popen(["powershell", "-NoProfile", "-STA", "-Command", script],
                                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=0x08000000)
            threading.Thread(target=self._bring_to_front, args=(title,), name="kasa-ask-front", daemon=True).start()
            try:
                out, _ = proc.communicate(timeout=600)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.communicate()
                return ""
            return out.decode("utf-8", "replace").strip()
        finally:
            self._box_title = ""
            self._box_pulls, self._box_left_said = [], ""  # the next box starts afresh
            if before:
                self._front_hwnd(before)

    def _read_pdf(self, path_override: str | None = None, handwritten: bool = False, token=None) -> None:
        from ..reading.browse_buffer import HEADING, TEXT, BrowseBuffer, BrowseItem
        from ..vision_comm.pdf_ocr import PdfReader
        token = self._begin_recognition(pdf=True) if token is None else token
        path = path_override or self._pdf_path()
        with self._recognition_lock:
            if token != self._recognition_generation:
                return
            if not path or self._focus_state()[0]:
                self._pdf_starting = False
                if not path:
                    self.say("No PDF chosen.", SpeechPriority.DIRECT_REQUEST)
                return
        name = os.path.basename(path)
        self.log("pdf: checking text layers and local recognition")
        buffer = BrowseBuffer([], title=name)
        started = time.monotonic()

        def on_page(no: int, total: int, lines) -> None:
            with self._recognition_lock:
                if self._pdf_job is not job:
                    return
                source = ("handwriting recognition" if handwritten else
                          "embedded text" if no in job.embedded_pages else "local text recognition")
                heading = BrowseItem(HEADING, f"Page {no} of {total}, {source}", key=f"pdf-page-{no}")
                heading.level = 2
                buffer.items.append(heading)
                if lines:
                    buffer.items.extend(BrowseItem(TEXT, ln, key=f"pdf-{no}-{i}") for i, ln in enumerate(lines))
                else:
                    buffer.items.append(BrowseItem(TEXT, "No text found on this page.", key=f"pdf-{no}-0"))
                if no == 1:
                    self._open_pdf_view(first=True, total=total)

        def on_end(error) -> None:
            with self._recognition_lock:
                if self._pdf_job is not job:
                    return
                self.log(f"pdf: finished pages={job.done if job else 0}/{job.pages if job else 0} "
                         f"in {int(time.monotonic() - started)} s" + (f" error={error}" if error else ""))
                if error:
                    self._pdf_job = None
                    said = (f"PDF reading stopped after {job.done} pages. You can review those pages."
                            if buffer.items else "Kasa could not read this PDF.")
                    self.say(said, SpeechPriority.DIRECT_REQUEST)
                    return
                if job.pages > 1:
                    self.sr.speech.speak(f"All {job.done} pages of {name} are ready.", priority=SpeechPriority.BACKGROUND,
                                         defer_if_busy=True)
                self._pdf_job = None

        try:
            recognizer = self._local_handwriting_reader().read_page if handwritten else None
            job = PdfReader(path, on_page, on_end, image_reader=recognizer)
        except Exception:
            with self._recognition_lock:
                if token == self._recognition_generation:
                    self._pdf_starting = False
                    self.say("Kasa could not start PDF recognition.", SpeechPriority.DIRECT_REQUEST)
            return
        with self._recognition_lock:
            if token != self._recognition_generation:
                return
            self._pdf_starting = False
            self._pdf_buffer = buffer
            self._pdf_job = job
            job.start()

    def _open_pdf_view(self, first: bool = False, total: int = 0) -> None:
        buffer = getattr(self, "_pdf_buffer", None)
        if buffer is None:
            return
        if self.mode != "ocr":
            self._before_ocr = (self.mode, self.buffer)
        if first:
            buffer.index = 0
        self.buffer, self.mode = buffer, "ocr"
        cur = buffer.current.speech() if buffer.current else ""
        nxt = buffer.items[1].name if first and len(buffer.items) > 1 else ""
        if first:
            self.say(f"{buffer.title}, {total} pages. Down Arrow reads on, H moves by page, Escape closes. "
                     f"{cur}. {nxt}", SpeechPriority.DIRECT_REQUEST)
            if len(buffer.items) > 1:
                buffer.index = 1
        else:
            self.say(f"{buffer.title}. {cur}", SpeechPriority.DIRECT_REQUEST)

    def _stop_ocr_watch(self) -> None:
        self._ocr_watch_generation = getattr(self, "_ocr_watch_generation", 0) + 1
        self._ocr_watch_hwnd = None
        self._auto_ocr = False
        terminal = getattr(getattr(self, "sr", None), "terminal", None)
        scope = getattr(terminal, "scope", None)
        if isinstance(scope, tuple) and scope[0] == "ocr":
            terminal.bind_scope(None)

    def _ocr_watch_toggle(self) -> str:
        if getattr(self, "_ocr_watch_hwnd", None):
            self._stop_ocr_watch()
            return "Automatic screen reading off."
        if self._focus_state()[0] or getattr(self, "secure", False):
            return "Protected input. Screen recognition is unavailable here."
        from ..vision_comm.windows_ocr import foreground_window_rect
        hwnd = foreground_window_rect()[0]
        if not hwnd:
            return "No foreground window is available."
        generation = getattr(self, "_ocr_watch_generation", 0) + 1
        self._ocr_watch_generation = generation
        self._ocr_watch_hwnd = hwnd
        self.sr.terminal.bind_scope(("ocr", hwnd, generation))
        threading.Thread(target=self._ocr_watch_loop, args=(hwnd, generation),
                         name="kasa-ocr-watch", daemon=True).start()
        return "Automatic screen reading on. New text in this window will be read."

    def _ocr_watch_loop(self, target, generation) -> None:
        """Monitor one visible window; never publish a capture from a retired session."""
        from ..vision_comm.windows_ocr import foreground_window_rect
        previous = None
        def active():
            return (not self._stop.is_set()
                    and self._ocr_watch_hwnd == target
                    and self._ocr_watch_generation == generation)
        def eligible():
            return (active() and not self._focus_state()[0]
                    and not getattr(self, "secure", False)
                    and not self.sr.speech.asleep
                    and self.sr.terminal.scope == ("ocr", target, generation))
        while active():
            delay = 1.5
            try:
                rect = foreground_window_rect()
                reader = getattr(self, "_uia_reader", None)
                events = getattr(reader, "focus_event_count", 0)
                def current_context():
                    return (eligible() and foreground_window_rect() == rect
                            and getattr(self, "_uia_reader", None) is reader
                            and getattr(reader, "focus_event_count", 0) == events)
                if not eligible() or rect[0] != target or min(rect[3:]) <= 0:
                    previous = None
                else:
                    ocr = self._get_ocr()
                    if not current_context():
                        previous = None
                    else:
                        current = [ln.text for ln in ocr.recognize(*rect[1:], timeout=8.0)]
                        if not current_context():
                            previous = None
                        else:
                            if previous is not None and current:
                                fresh = new_lines(previous, current, limit=None)
                                if fresh and current_context():
                                    self.sr.terminal.append_output_lines(fresh, scope=("ocr", target, generation))
                                    # Monitor speech must not queue behind newer keyboard/focus speech.
                                    if current_context():
                                        self.sr.speech.speak_if_idle("\n".join(preview_lines(fresh, 8)))
                            previous = current if current else None
            except Exception as exc:
                previous = None
                # Avoid logging OCR payloads or exception text from private windows.
                self.log("OCR watch error: " + type(exc).__name__)
                delay = 3.0
            self._stop.wait(delay)

    # ------------------------------------------------------- automatic image descriptions
    def _pictures_in_focus(self, reader, node) -> None:
        """A message, post, link or card that holds a sticker, photo or GIF: describe the picture inside it."""
        from ..ai.media_focus import media_kind, unlabelled_media, worth_looking
        if not self.sr.settings.auto_describe_images or node.is_protected or self.sr.security.private_mode:
            return
        b = node.bounds
        rect = (b.left, b.top, b.width, b.height) if b else None
        if not worth_looking(node.role.value, rect, self._screen_rect()):
            return
        el = getattr(reader, "last_focus_el", None)
        if el is None:
            return
        kind = media_kind(node.name) or unlabelled_media(node.app_name, node.name, rect)
        self._describe_image_later(node.runtime_id, "", rect, node.app_name, False, element=el, delay=0.25,
                                   inside=True, kind=kind)

    def sr_reader(self):
        """The focus thread's UI Automation reader (free threaded), for picture lookups on other threads."""
        reader = getattr(self, "_uia_reader", None)
        if reader is None:
            raise RuntimeError("UI Automation is not ready")
        try:
            import comtypes
            comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
        except Exception:
            pass  # already initialised on this thread
        return reader

    def _describe_caret_pictures(self, reader) -> None:
        """A picture on the line you just reached in a document: described when it has no useful label."""
        pictures = getattr(reader, "last_caret_pictures", None) or []
        node = self._focus_node()
        if not pictures or node is None or node.is_protected:
            return
        name, rect = max(pictures, key=lambda p: p[1][2] * p[1][3])
        self._describe_image_later(f"doc:{rect}:{name}", name, rect, node.app_name, False)

    def _screen_rect(self):
        try:
            import ctypes
            u = ctypes.windll.user32
            return (0, 0, u.GetSystemMetrics(78) or 1920, u.GetSystemMetrics(79) or 1080)  # virtual screen
        except Exception:
            return (0, 0, 1920, 1080)

    def _describe_image_later(self, key: str, name: str, bounds, app: str, protected: bool,
                              element=None, delay: float = 0.0, inside: bool = False, kind: str = "") -> None:
        """Images get described as you reach them: no key to press (see ai/auto_image.py)."""
        from ..ai.auto_image import DescriptionCache, needs_description
        if not self.sr.settings.auto_describe_images or protected or (not inside and not needs_description(name)):
            return
        self._image_target = key
        cache = self.__dict__.setdefault("_img_cache", DescriptionCache())
        hit = cache.get(key)
        if hit:
            self.sr.speech.speak(hit, priority=SpeechPriority.KEYBOARD_NAV, app_name=app, defer_if_busy=True)
            return
        if getattr(self, "_img_busy", False) and time.monotonic() - getattr(self, "_img_busy_at", 0.0) < 20.0:
            return  # one picture at a time; moving on cancels interest in the old one
        self._img_busy = True
        self._img_busy_at = time.monotonic()  # a picture lookup that never returns stops blocking the next one
        threading.Thread(target=self._describe_image, args=(key, bounds, app, element, delay, cache, inside, kind),
                         name="kasa-image", daemon=True).start()

    def _describe_image(self, key, bounds, app, element, delay, cache, inside=False, kind="") -> None:
        from ..ai.auto_image import PROMPT_AUTO_IMAGE, needs_description, ocr_sentence, tidy_description
        from ..ai.media_focus import main_picture, with_kind
        try:
            if delay:
                time.sleep(delay)  # browse mode: let the page scroll the picture into view
            if self._image_target != key:
                return
            if inside:
                pictures = self.sr_reader().pictures_in(element)
                found = main_picture(pictures, bounds)
                if self.sr.settings.debug_log:
                    biggest = max((r for _, r in pictures), key=lambda r: r[2] * r[3], default=None)
                    self.log(f"pictures in focus: {len(pictures)} found, kind={kind or '-'}, "
                             f"main={found[1][2:] if found else None} labelled={bool(found and found[0])} "
                             f"biggest={biggest} item={bounds}")
                from ..ai.media_focus import may_hide_picture
                if found is None and may_hide_picture(kind, bounds):
                    found = ("", bounds)  # the message says sticker or photo but hides the picture: look at it
                if found is None or not needs_description(found[0]) and not kind:
                    return  # no picture worth describing, or the page already labels it well
                bounds = found[1]
            elif element is not None:
                r = element.CurrentBoundingRectangle
                bounds = (r.left, r.top, r.right - r.left, r.bottom - r.top)
            x, y, w, h = bounds
            if w < 24 or h < 24:
                return  # icons and spacers: nothing worth describing
            if self._image_target != key:
                return  # you moved on while Kasa looked
            ocr = self._get_ocr()
            x, y, w, h = self._on_screen(x, y, w, h)  # a page larger than the window: read what is showing
            if w < 24 or h < 24:
                return
            if key.startswith("doc:") or w * h >= 400 * 400:
                # Scanned pages and pictures full of words: read the words themselves, line by line, as a
                # document. A description ("an old page with text") is no use when the page is the text.
                lines = [ln.text for ln in ocr.recognize(x, y, w, h)]
                from ..vision_comm.text_pictures import is_text_picture, page_text
                if is_text_picture(lines):
                    text = page_text(lines)
                    cache.put(key, text)
                    if self._image_target == key:
                        self.sr.speech.speak(text, priority=SpeechPriority.KEYBOARD_NAV, app_name=app,
                                             defer_if_busy=True)
                    self._scanned_pdf_tip(app)
                    return
            png, _ = ocr.capture_png(x, y, w, h)
            provider = self._router().choose(app, False, self.sr.security.private_mode, picture=True)
            text = ""
            if provider is not None:
                try:
                    text = tidy_description(provider.ask(PROMPT_AUTO_IMAGE, png))
                except Exception as exc:
                    self.log(f"image description by {provider.name} failed: {exc}")
            if not text:
                text = ocr_sentence(" ".join(ln.text for ln in ocr.recognize(x, y, w, h)[:12]))
                if text and kind:
                    text = f"{kind} with text: {text[len('Image contains text: '):]}"
            text = with_kind(text, kind)
            if not text and provider is None and self.sr.settings.usage_hints \
                    and not getattr(self, "_told_ai_setup", False):
                self._told_ai_setup = True  # once per run: how to hear what pictures without words show
                text = ("To hear what pictures show, set up a free AI key with Kasa plus Shift plus K, "
                        "or install a local AI model.")
                if self._image_target == key:
                    self.sr.speech.speak(text, priority=SpeechPriority.BACKGROUND, app_name=app, defer_if_busy=True)
                return
            if text:
                cache.put(key, text)
                if self._image_target == key:
                    self.sr.speech.speak(text, priority=SpeechPriority.KEYBOARD_NAV, app_name=app, defer_if_busy=True)
        except Exception:
            self.log("image description failed:\n" + traceback.format_exc())
        finally:
            self._img_busy = False

    def _on_screen(self, x, y, w, h):
        """The part of a box that is on the screen (Word shows part of a scanned page at a time)."""
        sx, sy, sw, sh = self._screen_rect()
        left, top = max(x, sx), max(y, sy)
        right, bottom = min(x + w, sx + sw), min(y + h, sy + sh)
        return left, top, max(0, right - left), max(0, bottom - top)

    def _scanned_pdf_tip(self, app: str) -> None:
        """Once per document: a PDF made of scanned pages is read best whole, every page, with Kasa+Alt+P."""
        from .uia_adapter import foreground_window_title
        title = foreground_window_title()
        if not self.sr.settings.usage_hints:
            return  # a tip nobody asked for: only with usage hints on
        if ".pdf" not in title.lower() or title == getattr(self, "_pdf_tip_for", None):
            return
        self._pdf_tip_for = title
        self.sr.speech.speak("This PDF is made of scanned pages. To read every page, press Kasa plus Alt plus P.",
                             priority=SpeechPriority.BACKGROUND, app_name=app, defer_if_busy=True)

    # ------------------------------------------------------------------- AI
    def _router(self):
        from ..ai.providers import AIRouter
        st = self.sr.settings
        if getattr(self, "_ai_router", None) is None:
            self._ai_router = AIRouter(cloud_apps=st.ai_cloud_apps, cloud_for_pictures=st.ai_cloud_for_pictures, cloud_provider=st.ai_cloud_provider,
                                       claude_model=st.ai_claude_model, gemini_model=st.ai_gemini_model,
                                       ollama_model=st.ai_ollama_model)
        self._ai_router.cloud_apps = st.ai_cloud_apps
        self._ai_router.cloud_for_pictures = st.ai_cloud_for_pictures
        self._ai_router.community_url = st.community_ai_url if st.community_ai else ""
        self._ai_router.cloud_provider = st.ai_cloud_provider
        return self._ai_router

    def _focus_node(self):
        return self.sr.place_tracker.get_cursor(CursorKind.FOCUS)

    def _ai_start(self, fn, message: str) -> str:
        threading.Thread(target=self._ai_guard, args=(fn,), name="kasa-ai", daemon=True).start()
        return message

    def _ai_guard(self, fn) -> None:
        try:
            fn()
        except Exception as exc:
            self.log("AI error:\n" + traceback.format_exc())
            self.say(f"AI could not finish: {exc}", SpeechPriority.DIRECT_REQUEST)

    def _ai_provider(self, picture: bool = False):
        node = self._focus_node()
        app = node.app_name if node else ""
        protected = bool(node and node.is_protected)
        return self._router().choose(app, protected, self.sr.security.private_mode, picture=picture), app

    def _ai_provider_asking(self):
        """Like _ai_provider, but when an AI key is saved and this app is not allowed yet, ask instead of refusing
        (on 15 December Kasa said no AI was available in places it could not read, with a Gemini key saved)."""
        provider, app = self._ai_provider()
        if provider is not None or not app:
            return provider, app
        node = self._focus_node()
        if (node is not None and node.is_protected) or self.sr.security.private_mode:
            return None, app  # never ask to send a password box or anything in private mode
        router = self._router()
        own = router.cloud()
        if own is None:
            self.log(f"AI: no {router.cloud_provider} key saved")
            return None, app
        name = router.cloud_provider.title()
        answer = self._ask_user(f"Send a picture of this {app} window to {name} so I can read it? Password fields "
                                "are never sent.", "Kasa AI",
                                choices=["Yes, this time", f"Yes, always for {app}", "No"])
        if answer.startswith("Yes, always"):
            if app not in self.sr.settings.ai_cloud_apps:
                self.sr.settings.ai_cloud_apps.append(app)
                self._save_settings_soon()
        elif not answer.startswith("Yes"):
            return None, app
        return own, app

    def _no_ai_words(self) -> str:
        from ..ai.providers import load_key
        if not load_key(self.sr.settings.ai_cloud_provider):
            return ("No AI key is saved. Press Kasa plus Shift plus K and paste your Gemini key, or install a local "
                    "AI model.")
        return "Okay, nothing was sent."

    def _window_shot(self):
        from ..vision_comm.windows_ocr import foreground_window_rect
        _, x, y, w, h = foreground_window_rect()
        png, scale = self._get_ocr().capture_png(x, y, w, h)
        return png, scale, x, y, int(w * scale), int(h * scale)

    def _show_text_for_review(self, title: str, text: str) -> None:
        """Long AI answers: spoken, and kept as lines you can arrow through (Escape to finish)."""
        from ..reading.browse_buffer import TEXT, BrowseBuffer, BrowseItem
        import re as _re
        lines = [ln.strip() for ln in _re.split(r"(?<=[.!?])\s+|\n+", text) if ln.strip()]
        if not lines:
            self.say("No answer.", SpeechPriority.DIRECT_REQUEST)
            return
        if self.mode != "ocr":
            self._before_ocr = (self.mode, self.buffer)
        self.buffer = BrowseBuffer([BrowseItem(TEXT, ln, key=str(i)) for i, ln in enumerate(lines)], title=title)
        self.mode = "ocr"
        self.say(text, SpeechPriority.DIRECT_REQUEST)

    def _describe_clipboard_image(self) -> None:
        """JAWS Picture Smart for the clipboard: describe the picture you copied."""
        from ..ai.providers import PROMPT_DESCRIBE
        from ..core.clipboard_image import clipboard_png
        png = clipboard_png()
        if png is None:
            self.say("No picture on the clipboard.", SpeechPriority.DIRECT_REQUEST)
            return
        provider, _ = self._ai_provider(picture=True)
        if provider is None:
            self.say("Describing pictures needs a local AI model or cloud AI allowed in Kasa settings.",
                     SpeechPriority.DIRECT_REQUEST)
            return
        answer = provider.ask(PROMPT_DESCRIBE, png)
        self._show_text_for_review("Description", f"{answer} (from {provider.name})")

    # ------------------------------------------------------------------ braille display
    def _start_braille(self, announce: bool = False) -> None:
        from ..braille_mag.hid_braille import find_display
        from ..core.braille_view import BrailleView
        lock = self._braille_connect_lock
        if not lock.acquire(blocking=False):
            if announce:
                self.say("Braille connection is already in progress.")
            return
        token = object()
        def on_keys(keys, routers):
            if token is getattr(self, "_braille_session", None):
                self._braille_keys(keys, routers, source_token=token)
        try:
            try:
                display = find_display(on_keys)
            except Exception:
                display = None
                self.log("braille connection failed")
            if display is None:
                if announce:
                    self.say("No braille display found. Turn on your HID braille display and try again.",
                             SpeechPriority.DIRECT_REQUEST)
                return
            if self._stop.is_set():
                display.close(blank=False)
                return
            old = getattr(self, "_braille_display", None)
            self._braille_session = None  # retire input before publishing the next display
            self._braille_output.discard()
            self._braille_route_context = None
            self._braille_view = BrailleView(display.cells)
            self._braille_display = display
            self._braille_session = token
            self.log(f"braille display: {display.cells} cells")
            self.say(f"Braille display connected, {display.cells} cells.", SpeechPriority.DIRECT_REQUEST)
            if old is not None and old is not display:
                old.close(blank=False)  # don't erase cells just sent to the newly opened physical device
        finally:
            lock.release()

    def _on_spoken(self, text: str) -> None:
        self._braille_follow(text)
        remote = getattr(self, "_remote", None)
        if (remote is not None and getattr(self, "_remote_role", "") == "controlled"
                and not self.sr.security.private_mode and not getattr(self, "_secret_box_open", False)):
            self._remote_speech_output.offer(remote, text)
        elif self.sr.security.private_mode or getattr(self, "_secret_box_open", False):
            self._remote_speech_output.discard()

    def _deliver_remote_speech(self, remote, text: str) -> None:
        # Jobs belong only to their original, explicitly authorized session.
        if (self._stop.is_set() or remote is not getattr(self, "_remote", None)
                or getattr(self, "_remote_role", "") != "controlled"
                or self.sr.security.private_mode or getattr(self, "_secret_box_open", False)):
            return
        from ..remote.session import speak_message
        remote.send(speak_message(text))

    # ------------------------------------------------------------------ remote help (as NVDA Remote)
    def _remote_menu(self) -> str:
        threading.Thread(target=self._remote_menu_box, name="kasa-remote-menu", daemon=True).start()
        return ""

    def _remote_menu_box(self) -> None:
        if getattr(self, "_remote", None) is not None:
            note = "Send a spoken note to the person you help"
            helping = getattr(self, "_remote_role", "") == "controller"
            choices = ([note] if helping else []) + ["End the session", "Keep it"]
            answer = self._ask_user("A remote help session is on.", "Kasa remote help", choices=choices, selected=0)
            if answer == "End the session":
                self._remote_end("Remote session ended.")
            elif answer == note:
                self._remote_send_note()
            return
        web, get, give = ("Get help from anyone: send a link, they see your screen and guide you",
                          "Get help: let a helper with Kasa hear and control this computer",
                          "Help someone: hear and control their computer")
        answer = self._ask_user("Kasa remote help connects you with a helper over the internet.",
                                "Kasa remote help", choices=[web, get, give], selected=0)
        if answer == web:
            self._remote_get_web_help()
        elif answer == get:
            self._remote_get_help()
        elif answer == give:
            self._remote_give_help()

    def _remote_open(self, role: str, key: str) -> bool:
        with self._recovery_sensitive():
            from ..remote.session import RemoteSession
            session = RemoteSession(role, key, self._remote_message, self._remote_ended)
            try:
                session.start()
            except Exception as exc:
                text = str(exc)
                self.log(f"remote help: could not connect ({text})")
                self.say("No session with that key. Check the key with the person you help, and that they started "
                         "Get help." if text == "404" else "Kasa could not reach the remote help service. Check the "
                         "internet connection and try again.", SpeechPriority.DIRECT_REQUEST)
                return False
            self._remote, self._remote_role = session, role
            self.log(f"remote help: {role} session started")
            return True

    def _remote_get_help(self) -> None:
        from ..remote.session import new_key, spoken_key
        key = new_key()
        if not self._remote_open("controlled", key):
            return
        set_clipboard_text(key)
        self.say(f"Your key is {spoken_key(key)}. It is copied: send it to your helper. When they join they can "
                 "hear and control this computer, until you end it with Kasa, Alt and Page Down.",
                 SpeechPriority.DIRECT_REQUEST)

    def _remote_get_web_help(self) -> None:
        """A sighted friend, teacher or family member helps from any browser, with no Kasa of their own: they see
        this screen and what Kasa says, and send tips that Kasa speaks. They can never press a key or click."""
        from ..remote.session import help_link, new_key
        share = self._ask_user("Your helper will hear what Kasa says. Should they also see your screen? Password "
                               "boxes are never shown.", "Kasa remote help",
                               choices=["Yes, share my screen", "No, only what Kasa says"], selected=0)
        if not share:
            return
        key = new_key()
        self._remote_web = True
        self._remote_share_screen = share.startswith("Yes")
        self._remote_viewers = 0
        if not self._remote_open("controlled", key):
            self._remote_web = False
            return
        link = help_link(key)
        set_clipboard_text(link)
        self.say("A help link is copied. Paste it in WhatsApp or an email to your helper and they open it in any "
                 "browser. They can " + ("see your screen, " if self._remote_share_screen else "") +
                 "hear what Kasa says and send you tips, but they cannot press anything. End it with Kasa, Alt "
                 "and Page Down.", SpeechPriority.DIRECT_REQUEST)
        threading.Thread(target=self._remote_screen_loop, args=(self._remote,), name="kasa-remote-screen",
                         daemon=True).start()

    def _remote_screen_safe(self) -> bool:
        """Never share the screen while a password box has focus, in private mode, or while Kasa's own secret box
        is open."""
        node = self._focus_node()
        return not (self.sr.security.private_mode or getattr(self, "_secret_box_open", False)
                    or (node is not None and node.is_protected) or self._focus_state()[0])

    def _remote_screen_loop(self, remote) -> None:
        """While a web helper watches: a small picture of the window you are in every two seconds (only when it
        changed), and what has focus."""
        import base64  # noqa: F401  (screen_message encodes)
        import hashlib
        from ..remote.session import focus_message, screen_message
        last_hash, last_focus = "", ""
        while not self._stop.wait(2.0):
            if remote is not getattr(self, "_remote", None) or remote.ended:
                return
            if getattr(self, "_remote_viewers", 0) <= 0:
                continue  # no one is watching: nothing is sent
            try:
                node = self._focus_node()
                safe = self._remote_screen_safe()
                words = "a password box" if not safe else (
                    f"{node.name or ''} {node.role.value}".strip() if node is not None else "")
                if words != last_focus:
                    last_focus = words
                    remote.send(focus_message(words))
                if not safe or not getattr(self, "_remote_share_screen", False):
                    continue
                from ..vision_comm.windows_ocr import foreground_window_rect
                _, x, y, w, h = foreground_window_rect()
                jpeg, _ = self._get_ocr().capture_png(x, y, w, h, max_edge=1100, jpeg=True)
                if not self._remote_screen_safe():
                    continue  # a password box came up while the picture was taken: drop it
                digest = hashlib.sha1(jpeg).hexdigest()
                if digest == last_hash:
                    continue
                message = screen_message(jpeg)
                if message:
                    last_hash = digest
                    remote.send(message)
            except Exception:
                self.log("remote help screen:\n" + traceback.format_exc())
                if self._stop.wait(5):
                    return

    def _remote_give_help(self) -> None:
        from ..remote.session import clean_key
        typed = self._ask_user("Type or paste the ten digit key the person you help gave you, then press Enter.",
                               "Kasa remote help")
        key = clean_key(typed or "")
        if key is None:
            if typed:
                self.say("That is not a ten digit key.", SpeechPriority.DIRECT_REQUEST)
            return
        if self._remote_open("controller", key):
            self.say("Connected. You hear their computer now. Press Kasa, Alt and Page Up to control it; Kasa key "
                     "and F11 brings you back to your own computer.", SpeechPriority.DIRECT_REQUEST)

    def _load_app_addons(self, say: bool = False) -> str:
        """Read the add-on files (data only: labels and quiet rules for one program each)."""
        from ..core.app_addons import AddonSet, addon_folder, load_addons
        try:
            self._app_addons, problems = load_addons()
        except Exception:
            self._app_addons, problems = AddonSet(), []
            self.log("add-ons failed to load:\n" + traceback.format_exc())
        count = len(self._app_addons.addons)
        self.log(f"add-ons: {count} loaded, {len(problems)} refused")
        for line in problems:
            self.log("add-on refused: " + line)
        if not say:
            return ""
        text = f"{count} add-on{'' if count == 1 else 's'} loaded."
        if problems:
            text += f" {len(problems)} could not be used; the reasons are in the Kasa log."
        if not count and not problems:
            text = f"No add-ons. Put add-on files in {addon_folder()}."
        return text

    # ---------------------------------------------------------------- lessons
    def _lessons_request(self) -> str:
        threading.Thread(target=self._lessons_box, name="kasa-lessons", daemon=True).start()
        return ""

    def _lessons_box(self) -> None:
        from ..core.lessons import LessonRun, by_title, titles
        if getattr(self, "_lesson", None) is not None:
            answer = self._ask_user("A lesson is running.", "Kasa lessons",
                                    choices=["Stop the lesson", "Say the step again", "Keep going"], selected=0)
            if answer == "Stop the lesson":
                self._close_practice()
                self._lesson = None
                self.say("Lesson stopped.", SpeechPriority.DIRECT_REQUEST)
            elif answer == "Say the step again" and self._lesson is not None:
                self.say(self._lesson.instruction(), SpeechPriority.DIRECT_REQUEST)
            return
        self.say(self._open_getting_started(), SpeechPriority.DIRECT_REQUEST)
        return
        answer = self._ask_user("Kasa lessons teach the keys step by step while you use the computer. "
                                "Choose a lesson.", "Kasa lessons", choices=titles(), selected=0)
        lesson = by_title(answer or "")
        if lesson is None:
            return
        self._close_practice()
        run = LessonRun(lesson, self._gesture_for_command)
        self._lesson = run
        if lesson.place == "web":
            self._open_practice_page()
        else:
            self._open_practice_window(run)
        threading.Thread(target=self._lesson_watch, args=(run,), name="kasa-lesson-watch", daemon=True).start()

    @staticmethod
    def _front_title() -> str:
        """The title of the window in front. InternalGetWindowText never waits on a busy program."""
        import ctypes
        u32 = ctypes.windll.user32
        hwnd = u32.GetForegroundWindow()
        if not hwnd:
            return ""
        buf = ctypes.create_unicode_buffer(512)
        u32.InternalGetWindowText(hwnd, buf, 512)
        return buf.value

    def _open_practice_window(self, run) -> None:
        """A real Kasa window to practise in, like the settings window: a list, a box, a check box, buttons.
        Closing it ends the lesson."""
        import subprocess
        from ..core.lessons import PRACTICE_TITLE
        script = (
            "Add-Type -AssemblyName System.Windows.Forms; [Console]::OutputEncoding=[Text.Encoding]::UTF8; "
            "$f=New-Object Windows.Forms.Form; "
            f"$f.Text='{ps_quote(PRACTICE_TITLE)}'; $f.StartPosition='CenterScreen'; "
            "$f.ClientSize=New-Object Drawing.Size(460,330); $f.MaximizeBox=$false; "
            "$l=New-Object Windows.Forms.Label; $l.SetBounds(12,10,436,36); "
            "$l.Text='Practise here. Close this window to end the lesson.'; "
            "$t=New-Object Windows.Forms.ListBox; $t.SetBounds(12,50,436,110); $t.AccessibleName='Fruits'; "
            "$t.Items.AddRange(@('Apple','Banana','Mango','Orange','Pawpaw','Pineapple')); $t.SelectedIndex=0; "
            "$e=New-Object Windows.Forms.TextBox; $e.SetBounds(12,170,436,24); $e.AccessibleName='Practice box'; "
            "$e.Text='Type anything here'; "
            "$k=New-Object Windows.Forms.CheckBox; $k.SetBounds(12,204,436,24); $k.Text='Practice check box'; "
            "$s=New-Object Windows.Forms.Button; $s.SetBounds(12,284,200,32); $s.Text='Say the step again'; "
            "$s.Add_Click({[Console]::Out.WriteLine('STEP'); [Console]::Out.Flush()}); "
            "$c=New-Object Windows.Forms.Button; $c.SetBounds(248,284,200,32); $c.Text='Close lesson'; "
            "$c.Add_Click({$f.Close()}); $f.CancelButton=$c; "
            "$f.Controls.AddRange(@($l,$t,$e,$k,$s,$c)); "
            "$f.Add_Shown({$f.Activate(); $t.Focus()}); [void]$f.ShowDialog()")
        try:
            proc = subprocess.Popen(["powershell", "-NoProfile", "-STA", "-Command", script],
                                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=0x08000000)
        except OSError as exc:
            self.log(f"lesson window failed: {type(exc).__name__}")
            self._lesson = None
            self.say("The lesson window could not open.", SpeechPriority.DIRECT_REQUEST)
            return
        self._practice_proc = proc
        threading.Thread(target=self._bring_to_front, args=(PRACTICE_TITLE,), name="kasa-lesson-front",
                         daemon=True).start()

        def wait() -> None:
            for raw in iter(proc.stdout.readline, b""):
                if raw.strip() == b"STEP" and self._lesson is run:
                    self.say(run.instruction(), SpeechPriority.DIRECT_REQUEST)
            proc.wait()
            if self._lesson is run and not run.finished:
                self._lesson = None
                self.say("Lesson closed.", SpeechPriority.DIRECT_REQUEST)

        threading.Thread(target=wait, name="kasa-lesson-window", daemon=True).start()

    def _open_getting_started(self) -> str:
        """Kasa plus F1: Kasa Academy, at the lesson where you left off."""
        try:
            return self._open_academy()
        except Exception:
            self.log("academy failed, opening the plain course:\n" + traceback.format_exc())
            return self._open_getting_started_plain()

    # ---------------------------------------------------------------- Kasa Academy
    def _academy_progress(self):
        from ..core.academy import Progress
        from ..core.settings import default_config_dir
        progress = getattr(self, "_academy_prog", None)
        if progress is None:
            progress = self._academy_prog = Progress(default_config_dir() / "academy.json")
        return progress

    def _open_academy(self) -> str:
        import os
        import subprocess
        from ..core import academy
        from . import academy_window as aw
        from .settings_dialog import powershell_file_command, script_file
        old = getattr(self, "_academy_proc", None)
        if old is not None and old.poll() is None:
            threading.Thread(target=self._bring_to_front, args=(academy.TITLE,), daemon=True).start()
            return "Kasa Academy is open."
        progress = self._academy_progress()
        start = progress.next_unit()
        self._academy_at = start
        data = academy.window_data(progress)
        data["start"] = list(start)
        self._academy_state = aw.StateFile("kasa-academy-state.json")
        env = dict(os.environ, KASA_ACADEMY_DATA=aw.write_data(data), KASA_ACADEMY_STATE=self._academy_state.path)
        proc = subprocess.Popen(powershell_file_command(script_file(aw.ACADEMY_SCRIPT, "kasa_academy")),
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env,
                                creationflags=0x08000000)
        self._academy_proc = proc
        threading.Thread(target=self._bring_to_front, args=(academy.TITLE,), name="kasa-academy-front",
                         daemon=True).start()
        threading.Thread(target=self._academy_watch, args=(proc,), name="kasa-academy", daemon=True).start()
        course, unit = academy.COURSES[start[0]], academy.COURSES[start[0]].units[start[1]]
        done = sum(progress.course_done(c) for c in academy.COURSES)
        where = (f"Carry on with {course.title}, lesson {start[1] + 1}: {unit.title}." if done or progress.data.get("last")
                 else f"{len(academy.COURSES)} courses, from your first keys to the web, typing and Kasa AI. "
                      "Start with Getting started.")
        return f"Kasa Academy. {where}"

    def _academy_unit(self):
        from ..core import academy
        c, u = getattr(self, "_academy_at", (0, 0))
        try:
            return academy.COURSES[c], academy.COURSES[c].units[u]
        except IndexError:
            return academy.COURSES[0], academy.COURSES[0].units[0]

    def _academy_push(self, select=None) -> None:
        """Tell the window what is done now, and optionally which lesson to move to."""
        from ..core import academy
        state = getattr(self, "_academy_state", None)
        if state is None:
            return
        data = academy.window_data(self._academy_progress())
        self._academy_selseq = getattr(self, "_academy_selseq", 0) + (1 if select else 0)
        state.write(courses=data["courses"], units=data["units"], select=list(select) if select else None,
                    selseq=self._academy_selseq)

    def _academy_watch(self, proc) -> None:
        for raw in iter(proc.stdout.readline, b""):
            token = raw.decode("utf-8", "replace").strip()
            if not token:
                continue
            try:
                self._academy_token(token)
            except Exception:
                self.log("academy control failed:\n" + traceback.format_exc())
        proc.wait()
        self._tutorial_stop()
        self._academy_text = None

    def _academy_token(self, token: str) -> None:
        progress = self._academy_progress()
        word, _, rest = token.partition(" ")
        if word == "UNIT":
            c, u = (int(x) for x in rest.split())
            if (c, u) != getattr(self, "_academy_at", None):
                self._academy_at = (c, u)
                self._tutorial_stop()
            course, unit = self._academy_unit()
            self._academy_text = unit.speech()
            progress.data["last"] = unit.id
            progress.save()
        elif word == "READ":
            course, unit = self._academy_unit()
            self._academy_text = unit.speech()
            if not progress.unit(unit.id).get("read"):
                progress.mark(unit.id, "read")
                self._academy_after_progress(course, unit)
        elif word in ("TOGGLE", "PLAY"):
            course, unit = self._academy_unit()
            self._academy_text = unit.speech()
            self._tutorial_toggle()
            if not progress.unit(unit.id).get("read"):
                progress.mark(unit.id, "read")
                self._academy_after_progress(course, unit)
        elif word == "BLUR":
            self._tutorial_pause()
        elif word == "CLOSED":
            self._tutorial_stop()
        elif word == "PRACTISE":
            self._tutorial_stop()
            self._academy_practise()
        elif word == "QUIZ":
            self._tutorial_stop()
            threading.Thread(target=self._academy_quiz, name="kasa-academy-quiz", daemon=True).start()
        elif word == "NEXT":
            self._tutorial_stop()
            from ..core import academy
            c, u = getattr(self, "_academy_at", (0, 0))
            course = academy.COURSES[c]
            target = (c, u + 1) if u + 1 < len(course.units) else progress.next_unit()
            self._academy_push(select=target)
        elif word == "PROGRESS":
            self.say(progress.summary(), SpeechPriority.DIRECT_REQUEST)

    def _academy_after_progress(self, course, unit) -> None:
        """Tick the lesson off in the window, and give the certificate when a course is complete."""
        progress = self._academy_progress()
        self._academy_push()
        if progress.finished(unit) and progress.course_done(course) == len(course.units) \
                and course.id not in progress.data.get("certificates", []):
            threading.Thread(target=self._academy_certificate, args=(course,), daemon=True).start()

    def _academy_certificate(self, course) -> None:
        from pathlib import Path
        from ..core.academy import certificate_text
        progress = self._academy_progress()
        time.sleep(1.5)
        name = progress.data.get("name", "")
        if not name:
            name = self._ask_user(f"Congratulations, you have finished {course.title}. Type your name for your "
                                  "certificate, then press Enter.", "Kasa Academy certificate").strip()
            if name:
                progress.data["name"] = name[:80]
        folder = Path(os.path.expanduser("~")) / "Documents" / "Kasa Academy"
        try:
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / f"Certificate - {course.title}.txt"
            path.write_text(certificate_text(name, course), encoding="utf-8")
        except OSError as exc:
            self.log(f"academy certificate failed: {type(exc).__name__}")
            path = None
        progress.data.setdefault("certificates", []).append(course.id)
        progress.save()
        where = " It is saved in Documents, Kasa Academy, to print or show your trainer." if path else ""
        self.say(f"Well done! You have completed the course {course.title}.{where}", SpeechPriority.DIRECT_REQUEST)

    def _academy_practise(self) -> None:
        from ..core.lessons import LessonRun
        course, unit = self._academy_unit()
        if unit.drill is not None:
            self._academy_drill(course, unit)
            return
        if unit.practice is None:
            what = "Press Alt plus Q for the questions." if unit.quiz else "Read the lesson, then go to the next."
            self.say(f"This lesson has no practice. {what}", SpeechPriority.DIRECT_REQUEST)
            return
        self._close_practice()
        run = LessonRun(unit.practice, self._gesture_for_command)
        run.on_done = lambda: self._academy_practice_done(course, unit)
        self._lesson = run
        if unit.practice.place == "web":
            self._open_practice_page()
        elif unit.practice.place == "window":
            self._open_practice_window(run)
        threading.Thread(target=self._lesson_watch, args=(run,), name="kasa-lesson-watch", daemon=True).start()

    def _academy_practice_done(self, course, unit) -> None:
        from ..core.academy import TITLE
        progress = self._academy_progress()
        progress.mark(unit.id, "practice")
        self._academy_after_progress(course, unit)

        def back() -> None:
            time.sleep(4)
            self._close_practice()
            self._bring_to_front(TITLE)
        threading.Thread(target=back, name="kasa-academy-back", daemon=True).start()

    def _academy_quiz(self) -> None:
        from ..core.academy import PASS
        course, unit = self._academy_unit()
        if not unit.quiz:
            self.say("This lesson has no questions." + (" Press Alt plus R to practise." if unit.parts() else ""),
                     SpeechPriority.DIRECT_REQUEST)
            return
        right, said = 0, ""
        total = len(unit.quiz)
        for k, question in enumerate(unit.quiz, 1):
            answer = self._ask_user(f"{said}Question {k} of {total}. {question.ask}", "Kasa Academy questions",
                                    choices=list(question.choices), selected=0)
            if not answer:
                self.say("Questions stopped.", SpeechPriority.DIRECT_REQUEST)
                return
            good = question.choices[question.right]
            if answer == good:
                right += 1
                said = f"Right. {question.why} "
            else:
                said = f"Not quite: the answer is {good}. {question.why} "
        score = right / total
        progress = self._academy_progress()
        progress.mark(unit.id, "quiz", round(score, 3))
        if score >= PASS:
            verdict = "Well done." + (" This lesson is complete." if progress.finished(unit) else
                                      " Now press Alt plus R to practise it." if unit.parts() != ("quiz",) else "")
        else:
            import math
            verdict = f"Read the lesson again and try once more; you need {math.ceil(PASS * total)} out of {total}."
        self.say(f"{said}You got {right} of {total}. {verdict}", SpeechPriority.DIRECT_REQUEST)
        self._academy_after_progress(course, unit)

    # Typing practice: Kasa says a line, the learner types it in Kasa's own practice box, Kasa checks it.
    def _academy_drill(self, course, unit) -> None:
        import os
        import subprocess
        from . import academy_window as aw
        from .settings_dialog import powershell_file_command, script_file
        old = getattr(self, "_drill_proc", None)
        if old is not None and old.poll() is None:
            try:
                old.kill()
            except OSError:
                pass
        state = aw.StateFile("kasa-academy-typing.json")
        lines = unit.drill.lines
        self._drill = {"index": 0, "tries": 0, "lines": lines, "letters": unit.drill.letters, "state": state,
                       "best": []}
        state.write(line=lines[0], done=False)
        env = dict(os.environ, KASA_ACADEMY_STATE=state.path)
        proc = subprocess.Popen(powershell_file_command(script_file(aw.TYPING_SCRIPT, "kasa_academy_typing")),
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env,
                                creationflags=0x08000000)
        self._drill_proc = proc
        threading.Thread(target=self._bring_to_front, args=(aw.TYPING_TITLE,), daemon=True).start()

        def watch() -> None:
            time.sleep(1.2)
            self._drill_say_line(intro=f"Typing practice: {len(lines)} lines. ")
            for raw in iter(proc.stdout.readline, b""):
                token = raw.decode("utf-8", "replace").strip()
                try:
                    if token == "AGAIN":
                        self._drill_say_line()
                    elif token.startswith("TYPED"):
                        self._drill_typed(course, unit, token)
                except Exception:
                    self.log("academy typing failed:\n" + traceback.format_exc())
            proc.wait()
        threading.Thread(target=watch, name="kasa-academy-typing", daemon=True).start()

    def _drill_say_line(self, intro: str = "") -> None:
        from ..core.academy import spoken_line
        drill = getattr(self, "_drill", None)
        if not drill:
            return
        line = drill["lines"][drill["index"]]
        self.say(f"{intro}Line {drill['index'] + 1}. Type: {spoken_line(line, drill['letters'])}",
                 SpeechPriority.DIRECT_REQUEST)

    def _drill_typed(self, course, unit, token: str) -> None:
        from ..core.academy import TITLE, score_typing, typing_feedback
        from .academy_window import typed_text
        drill = getattr(self, "_drill", None)
        got = typed_text(token)
        if not drill or got is None:
            return
        seconds, text = got
        if not text.strip():
            self._drill_say_line()
            return
        result = score_typing(drill["lines"][drill["index"]], text, seconds)
        self.log(f"academy typing: line {drill['index'] + 1}, {round(result.accuracy * 100)} percent")  # no text
        drill["tries"] += 1
        feedback = typing_feedback(result, drill["tries"])
        if result.passed or drill["tries"] >= 3:
            drill["best"].append(result.wpm if result.passed else 0)
            drill["index"] += 1
            drill["tries"] = 0
            if drill["index"] >= len(drill["lines"]):
                speeds = [w for w in drill["best"] if w]
                passed = len(speeds) >= max(1, len(drill["lines"]) - 1)
                if passed:
                    self._academy_progress().mark(unit.id, "drill")
                    self._academy_after_progress(course, unit)
                average = f" Your speed was about {round(sum(speeds) / len(speeds))} words a minute." if speeds else ""
                end = ("Typing practice complete." if passed else
                       "That was hard, which is normal. Try this practice again tomorrow.")
                self.say(f"{feedback} {end}{average}", SpeechPriority.DIRECT_REQUEST)
                drill["state"].write(line="", done=True)
                self._drill = None
                threading.Timer(3.0, lambda: self._bring_to_front(TITLE)).start()
                return
            drill["state"].write(line=drill["lines"][drill["index"]], done=False)
            self.say(feedback + " Next.", SpeechPriority.DIRECT_REQUEST)
            threading.Timer(0.3, self._drill_say_line).start()
        else:
            self.say(feedback, SpeechPriority.DIRECT_REQUEST)
            threading.Timer(0.3, self._drill_say_line).start()

    def _open_whats_new_history(self) -> str:
        """Kasa plus Alt plus U: what changed in every version, from the first to this one."""
        import os
        import subprocess
        import tempfile
        from . import academy_window as aw
        from .settings_dialog import powershell_file_command, script_file
        data = aw.whats_new_data()
        path = os.path.join(tempfile.gettempdir(), "kasa-whats-new.json")
        import json as _json
        with open(path, "w", encoding="utf-8") as fh:
            _json.dump(data, fh, ensure_ascii=True)
        env = dict(os.environ, KASA_READER_DATA=path)
        try:
            subprocess.Popen(powershell_file_command(script_file(aw.READER_SCRIPT, "kasa_reader")),
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env, creationflags=0x08000000)
        except OSError as exc:
            self.log(f"what's new window failed: {type(exc).__name__}")
            return "The What's new list could not open."
        threading.Thread(target=self._bring_to_front, args=(data["title"],), daemon=True).start()
        return f"What's new in every version: {len(data['items'])} versions, newest selected."

    def _open_getting_started_plain(self) -> str:
        # The help key opens the tutorial as a small course in its own Kasa window, like the JAWS help window and
        # unlike a web page, so Windows never asks how to open an HTML file. A lesson list sits on top; the chosen
        # lesson's text, which reads as a document with the arrow keys, sits below. The Spacebar plays, pauses and
        # resumes a spoken reading of the current lesson in a dedicated natural voice, separate from Kasa's cursor
        # speech, so the reading is never cut off by what the keys announce.
        import subprocess
        import threading
        from ..core import tutorial
        title = tutorial.TITLE
        self._tutorial_chapter = 0
        titles = ",".join(f"'{ps_quote(t)}'" for t in tutorial.chapter_titles())
        chaps = ",".join(
            "@(" + ",".join(f"'{ps_quote(line)}'" for line in tutorial.chapter_lines(i)) + ")"
            for i in range(len(tutorial.chapter_titles())))
        w = "[Console]::Out.WriteLine"
        script = (
            "Add-Type -AssemblyName System.Windows.Forms; Add-Type -AssemblyName System.Drawing; "
            "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
            f"$chaps=@({chaps}); "
            "$f=New-Object Windows.Forms.Form; "
            f"$f.Text='{ps_quote(title)}'; $f.StartPosition='CenterScreen'; $f.KeyPreview=$true; "
            "$f.ClientSize=New-Object Drawing.Size(600,520); "
            "$f.MinimumSize=New-Object Drawing.Size(440,360); "
            "$l=New-Object Windows.Forms.Label; $l.SetBounds(12,8,576,20); $l.Anchor=13; "
            "$l.Text='Choose a lesson, then Tab to the text and read with the arrow keys. Spacebar listens.'; "
            "$lc=New-Object Windows.Forms.Label; $lc.SetBounds(12,32,576,18); $lc.Anchor=13; $lc.Text='Lessons:'; "
            "$c=New-Object Windows.Forms.ListBox; $c.SetBounds(12,52,576,112); $c.Anchor=13; "
            "$c.AccessibleName='Lessons'; "
            f"$c.Items.AddRange(@({titles})); "
            "$lt=New-Object Windows.Forms.Label; $lt.SetBounds(12,170,576,18); $lt.Anchor=13; $lt.Text='Lesson:'; "
            "$r=New-Object Windows.Forms.RichTextBox; $r.SetBounds(12,190,576,278); $r.Anchor=15; "
            "$r.ReadOnly=$true; $r.Multiline=$true; $r.WordWrap=$true; $r.DetectUrls=$false; $r.HideSelection=$false; "
            f"$r.AccessibleName='{ps_quote(title)}'; $r.BackColor=[Drawing.SystemColors]::Window; "
            f"$c.Add_SelectedIndexChanged({{ $i=$c.SelectedIndex; if($i -ge 0){{ $r.Lines=$chaps[$i]; $r.Select(0,0); {w}(\"CHAP $i\"); [Console]::Out.Flush() }} }}); "
            "$play=New-Object Windows.Forms.Button; $play.SetBounds(12,478,110,34); $play.Anchor=6; $play.Text='&Play'; "
            f"$play.Add_Click({{ {w}('PLAY'); [Console]::Out.Flush() }}); "
            "$pause=New-Object Windows.Forms.Button; $pause.SetBounds(130,478,110,34); $pause.Anchor=6; $pause.Text='P&ause'; "
            f"$pause.Add_Click({{ {w}('PAUSE'); [Console]::Out.Flush() }}); "
            "$stop=New-Object Windows.Forms.Button; $stop.SetBounds(248,478,110,34); $stop.Anchor=6; $stop.Text='&Stop'; "
            f"$stop.Add_Click({{ {w}('STOP'); [Console]::Out.Flush() }}); "
            "$close=New-Object Windows.Forms.Button; $close.SetBounds(478,478,110,34); $close.Anchor=10; $close.Text='&Close'; "
            "$close.Add_Click({ $f.Close() }); $f.CancelButton=$close; "
            f"$f.Add_KeyDown({{ param($s,$e) if($e.KeyCode -eq 'Space'){{ {w}('TOGGLE'); [Console]::Out.Flush(); $e.SuppressKeyPress=$true }} }}); "
            f"$f.Add_Deactivate({{ {w}('BLUR'); [Console]::Out.Flush() }}); "
            f"$f.Add_FormClosed({{ {w}('STOP'); [Console]::Out.Flush() }}); "
            "$f.Controls.AddRange(@($l,$lc,$c,$lt,$r,$play,$pause,$stop,$close)); "
            "$c.SelectedIndex=0; "
            "$f.Add_Shown({$f.Activate(); $c.Focus()}); [void]$f.ShowDialog()")
        try:
            proc = subprocess.Popen(["powershell", "-NoProfile", "-STA", "-Command", script],
                                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                    creationflags=0x08000000)
        except OSError as exc:
            self.log(f"getting-started window failed: {type(exc).__name__}")
            return "The Getting started guide could not open."
        self._getting_started_proc = proc
        self.log("getting-started: window opened")
        threading.Thread(target=self._bring_to_front, args=(title,), name="kasa-help-front",
                         daemon=True).start()
        threading.Thread(target=self._tutorial_watch, args=(proc,), name="kasa-help-listen",
                         daemon=True).start()
        return ("Opening the Getting started course. Choose a lesson and read it, or press the Spacebar to listen.")

    def _tutorial_watch(self, proc) -> None:
        # Listen to the course window's keys and buttons, and read the current lesson in a dedicated natural voice.
        self.log("getting-started: listening for controls")
        try:
            for raw in iter(proc.stdout.readline, b""):
                token = raw.strip()
                if not token:
                    continue
                self.log(f"getting-started control: {token.decode('ascii', 'replace')}")
                try:
                    if token.startswith(b"CHAP"):
                        self._tutorial_set_chapter(int(token.split()[1]))
                    elif token == b"TOGGLE":
                        self._tutorial_toggle()
                    elif token == b"PLAY":
                        self._tutorial_play()
                    elif token == b"PAUSE":
                        self._tutorial_pause()
                    elif token == b"BLUR":
                        self._tutorial_pause()  # leaving the window pauses and holds
                    elif token == b"STOP":
                        self._tutorial_stop()
                except Exception:
                    self.log("tutorial control failed:\n" + traceback.format_exc())
        except (OSError, ValueError):
            pass
        proc.wait()
        self._tutorial_stop()

    def _tutorial_player(self):
        # A dedicated natural-voice player for the course, built once. None if no natural voice is installed.
        player = getattr(self, "_tutorial_speaker", None)
        if player is not None:
            return player
        try:
            from ..speech import natural_voices as nv
            from ..speech.natural_backend import NaturalSpeaker
            if nv.unsupported_reason():
                return None
            installed = nv.voices_installed()
            if not installed:
                return None
            voice = nv.find_voice(nv.DEFAULT_READING) or installed[0]
            player = NaturalSpeaker(voice)
            nv.engine(voice.model)  # load the model now, not on the first key press
            self._tutorial_speaker = player
            self._tutorial_paused = False
            return player
        except Exception:
            self.log("tutorial voice init failed:\n" + traceback.format_exc())
            return None

    def _tutorial_chapter_text(self) -> str:
        if getattr(self, "_academy_text", None):
            return self._academy_text
        from ..core import tutorial
        index = getattr(self, "_tutorial_chapter", 0)
        if 0 <= index < len(tutorial.CHAPTERS):
            return tutorial.chapter_speech(index)
        return ""

    def _tutorial_set_chapter(self, index: int) -> None:
        self._tutorial_chapter = index
        player = self._tutorial_player()
        if player is not None:
            player.stop()  # a new lesson: do not keep reading the old one
            self._tutorial_paused = False

    def _tutorial_toggle(self) -> None:
        player = self._tutorial_player()
        if player is None:
            self.say(self._tutorial_chapter_text(), SpeechPriority.DIRECT_REQUEST)  # no natural voice: fall back
            return
        if getattr(self, "_tutorial_paused", False):
            player.resume()
            self._tutorial_paused = False
        elif player.busy():
            player.pause()
            self._tutorial_paused = True
        else:
            player.stop()
            self._tutorial_paused = False
            player.speak(self._tutorial_chapter_text())

    def _tutorial_play(self) -> None:
        player = self._tutorial_player()
        if player is None:
            self.say(self._tutorial_chapter_text(), SpeechPriority.DIRECT_REQUEST)
            return
        if getattr(self, "_tutorial_paused", False):
            player.resume()
            self._tutorial_paused = False
        elif not player.busy():
            player.speak(self._tutorial_chapter_text())

    def _tutorial_pause(self) -> bool:
        player = self._tutorial_player()
        if player is not None and player.busy() and not getattr(self, "_tutorial_paused", False):
            player.pause()
            self._tutorial_paused = True
            return True
        return False

    def _tutorial_stop(self) -> None:
        player = getattr(self, "_tutorial_speaker", None)
        if player is not None:
            player.stop()
        self._tutorial_paused = False

    def _open_practice_page(self) -> None:
        import os
        import tempfile
        from ..core.lessons import PRACTICE_PAGE
        path = os.path.join(tempfile.gettempdir(), "kasa-lessons-practice.html")
        try:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(PRACTICE_PAGE)
            os.startfile(path)  # your usual browser
        except OSError as exc:
            self.log(f"lesson page failed: {type(exc).__name__}")
            self._lesson = None
            self.say("The practice page could not open.", SpeechPriority.DIRECT_REQUEST)
            return
        self.say("Opening the practice page in your browser.", SpeechPriority.DIRECT_REQUEST)

    def _close_practice(self) -> None:
        proc = getattr(self, "_practice_proc", None)
        self._practice_proc = None
        if proc is not None and proc.poll() is None:
            self._lesson = None  # so its closing is not announced as the new lesson closing
            try:
                proc.kill()
            except OSError:
                pass

    def _lesson_watch(self, run) -> None:
        """Start the lesson when its practice place comes to the front, wait silently while you are elsewhere,
        and say the step again when you come back."""
        from ..core.lessons import listens
        if run.lesson.place == "anywhere":
            self._lesson_watch_anywhere(run)
            return
        started, here, began = False, False, time.monotonic()
        while self._lesson is run and not run.finished:
            now_here = listens(self._front_title())
            if now_here and not here:
                time.sleep(0.6)  # after Kasa reads the window and its first control
                if self._lesson is not run:
                    break
                self.say(run.resume() if started else run.start(), SpeechPriority.DIRECT_REQUEST)
                started = True
            here = now_here
            if not started and time.monotonic() - began > 60:
                if self._lesson is run:
                    self._lesson = None
                    self.log("lesson: practice place never came to the front")
                break
            time.sleep(0.4)

    @staticmethod
    def _front_class() -> str:
        import ctypes
        u32 = ctypes.windll.user32
        hwnd = u32.GetForegroundWindow()
        buf = ctypes.create_unicode_buffer(256)
        if hwnd:
            u32.GetClassNameW(hwnd, buf, 256)
        return buf.value

    def _lesson_watch_anywhere(self, run) -> None:
        """A lesson about Windows itself: start now, and check which kind of window comes to the front."""
        from ..core.academy import front_tokens
        self.say(run.start(), SpeechPriority.DIRECT_REQUEST)
        last, began = None, time.monotonic()
        while self._lesson is run and not run.finished and time.monotonic() - began < 600:
            tokens = front_tokens(self._front_class(), self._front_title())
            key = tuple(sorted(tokens))
            if key != last:
                last = key
                if tokens:
                    reply = run.feed(tokens)
                    self._lesson_reply(run, reply, delay=1.2)
            time.sleep(0.4)
        if self._lesson is run and not run.finished:
            self._lesson = None

    def _lesson_reply(self, run, reply, delay: float = 0.8) -> None:
        if run.finished:
            if self._lesson is run:
                self._lesson = None
            done = getattr(run, "on_done", None)
            if callable(done) and not getattr(run, "_done_called", False):
                run._done_called = True
                threading.Thread(target=done, name="kasa-lesson-done", daemon=True).start()
        if reply:
            # A moment later, after what the key itself makes Kasa say.
            threading.Timer(delay, lambda: self.say(reply, SpeechPriority.DIRECT_REQUEST)).start()

    def _gesture_for_command(self, command: str):
        for binding in self.sr.input_manager.bindings.values():
            if binding.command == command:
                return binding.gesture
        return None

    def _lesson_feed(self, gesture, action) -> None:
        run = getattr(self, "_lesson", None)
        if run is None:
            return
        from ..core.lessons import listens
        if run.lesson.place != "anywhere" and not listens(self._front_title()):
            return  # you are using another program: the lesson waits instead of calling your keys wrong
        from ..core.input_manager import canonical_gesture
        from ..core.lessons import key_tokens
        command = None
        if isinstance(gesture, str) and gesture:
            binding = self.sr.input_manager.bindings.get(canonical_gesture(gesture))
            command = binding.command if binding else None
        reply = run.feed(key_tokens(gesture, action, command))
        self._lesson_reply(run, reply)

    def _remote_send_note(self) -> None:
        """Teachers: say something on the student's computer without taking over their keyboard."""
        from ..remote.session import note_message
        text = self._ask_user("Type what the person you help should hear, then press Enter.", "Kasa remote help")
        remote = getattr(self, "_remote", None)
        if text and text.strip() and remote is not None:
            remote.send(note_message(text))
            self.say("Note sent.", SpeechPriority.DIRECT_REQUEST)

    def _remote_toggle_control(self) -> str:
        if getattr(self, "_remote", None) is None or getattr(self, "_remote_role", "") != "controller":
            return "Not helping anyone. Start remote help with Kasa, Alt and Page Down."
        self._remote_control_on()
        return "Controlling the other computer. Kasa key and F11 comes back."

    def _remote_control_on(self) -> None:
        from ..remote.capture import KeyCapture
        from ..remote.session import key_message
        remote = self._remote
        capture = KeyCapture(lambda vk, sc, d, e: remote.send(key_message(vk, sc, d, e)), self._remote_control_off)
        if self.hook is not None:
            self.hook.remote_capture = capture.feed

    def _remote_control_off(self) -> None:
        if self.hook is not None:
            self.hook.remote_capture = None
        threading.Thread(target=lambda: self.say("Back on your own computer.", SpeechPriority.DIRECT_REQUEST),
                         daemon=True).start()

    def _remote_message(self, data: dict) -> None:
        kind = data.get("t")
        role = getattr(self, "_remote_role", "")
        if kind == "peer":
            web = getattr(self, "_remote_web", False)
            if data.get("who") == "viewer":
                self._remote_viewers = max(0, getattr(self, "_remote_viewers", 0) + (1 if data.get("joined") else -1))
            if data.get("joined") and role == "controlled" and data.get("who") == "viewer":
                self.say("Your helper opened the link. They can " + ("see your screen, " if getattr(
                    self, "_remote_share_screen", False) else "") + "hear what Kasa says and send you tips. They "
                    "cannot press anything.", SpeechPriority.DIRECT_REQUEST)
            elif data.get("joined"):
                self.say(("Someone joined with Kasa. In a link session they can only listen."
                          if web else "Your helper has joined. They can hear and control this computer.")
                         if role == "controlled" else "The other computer is connected.", SpeechPriority.DIRECT_REQUEST)
            else:
                if self.hook is not None:
                    self.hook.remote_capture = None
                self.say("The other person left the session." if role == "controlled"
                         else "The other computer left the session.", SpeechPriority.DIRECT_REQUEST)
        elif kind == "speak" and role == "controller":
            self.sr.speech.speak(data["text"], priority=SpeechPriority.KEYBOARD_NAV, app_name="Remote")
        elif kind == "note" and role == "controlled":
            # Only ever spoken, never acted on. Your helper's words, so you know who is talking.
            self.say("Your helper says: " + data["text"], SpeechPriority.URGENT_ALERT)
        elif kind == "key" and role == "controlled" and self.hook is not None and not getattr(self, "_remote_web", False):
            # A link session is see, hear and guide only: keys are never taken, whoever sends them.
            self.hook.send_remote_key(data["vk"], data["scan"], data["down"], data["ext"])

    def _remote_ended(self, reason: str) -> None:
        self._remote_end(reason)

    def _remote_end(self, reason: str) -> None:
        with self._recovery_sensitive():
            remote, self._remote = getattr(self, "_remote", None), None
            self._remote_web, self._remote_viewers, self._remote_share_screen = False, 0, False
            if getattr(self, "_remote_speech_output", None) is not None:
                self._remote_speech_output.discard()
            if self.hook is not None:
                self.hook.remote_capture = None
            if remote is not None:
                remote.stop()
                self.log("remote help: session ended")
                self.say(reason, SpeechPriority.DIRECT_REQUEST)

    def _braille_reconnect(self) -> str:
        threading.Thread(target=self._start_braille, args=(True,), name="kasa-braille-start", daemon=True).start()
        return "Looking for a braille display."

    def _braille_follow(self, text: str, cursor: Optional[int] = None) -> None:
        display, view = getattr(self, "_braille_display", None), getattr(self, "_braille_view", None)
        if display is not None and view is not None and text:
            from .winevents import foreground_window
            buffer = self.buffer if self.mode in ("browse", "focus") else None
            item = buffer.current if buffer is not None else None
            context = (foreground_window(), buffer, item)
            self._braille_output.offer(display, view, text, cursor, context)

    def _deliver_braille(self, display, view, text, cursor, context) -> None:
        from .winevents import foreground_window
        def target_current():
            hwnd, buffer, item = context
            return hwnd == foreground_window() and (buffer is None or (
                self.mode in ("browse", "focus") and self.buffer is buffer and buffer.current is item))
        with self._braille_io_lock:
            if (self._stop.is_set() or display is not getattr(self, "_braille_display", None)
                    or view is not getattr(self, "_braille_view", None) or not target_current()):
                return
            self._braille_route_context = None
            display.write(view.show(text, cursor))
            if (display is getattr(self, "_braille_display", None)
                    and view is getattr(self, "_braille_view", None) and target_current()):
                self._braille_route_context = (display, *context)

    def _braille_keys(self, keys, routers, source_token=None) -> None:
        """Keys on the display, as NVDA maps the HID standard: thumb keys pan, routing keys act, the joystick and
        rocker move, and the braille keyboard types (dot 7 Backspace, dot 8 Enter)."""
        from ..core.braille_keys import braille_action
        view, display = getattr(self, "_braille_view", None), getattr(self, "_braille_display", None)
        def current():
            return (not self._stop.is_set() and display is getattr(self, "_braille_display", None)
                    and view is getattr(self, "_braille_view", None)
                    and (source_token is None or source_token is getattr(self, "_braille_session", None)))
        if view is None or display is None or not current():
            return
        what, value = braille_action(keys, routers)
        if what == "pan":
            with self._braille_io_lock:
                if not current():
                    return
                cells = view.pan(value)
                if cells is not None:
                    context = getattr(self, "_braille_route_context", None)
                    self._braille_route_context = None
                    display.write(cells)
                    if current():
                        self._braille_route_context = context
        elif what == "route":
            with self._braille_io_lock:
                if not current():
                    return
                pos = view.route(value)
                text = view.text
                context = getattr(self, "_braille_route_context", None)
            if pos is None or pos >= len(text) or not current():
                return
            if self.mode in ("browse", "focus") and self.buffer is not None and self.buffer.current is not None:
                from .winevents import foreground_window
                # Do not activate a different web control just because a slow
                # physical display still shows the item that you left.
                if (context is None or context[0] is not display or context[1] != foreground_window()
                        or context[2] is not self.buffer or context[3] is not self.buffer.current):
                    return
                self._request("activate", self.buffer.line_action_item())
            elif pos is not None and pos < len(text):
                from .winevents import foreground_window
                if context is None or context[0] is not display or context[1] != foreground_window() or context[2] is not None:
                    return
                from ..core.braille_keys import word_at
                self.say(word_at(text, pos), SpeechPriority.DIRECT_REQUEST)
        elif what == "keys" and self.hook is not None and current():
            self.hook.send_chord(value)
        elif what == "type" and self.hook is not None and current():
            self.hook.send_text(value)

    def _toggle_native_selection(self) -> str:
        """NVDA's native selection mode: selecting in browse mode selects on the page itself, so Ctrl+C copies
        with links and formatting and a sighted helper sees the selection."""
        self._native_selection = not getattr(self, "_native_selection", False)
        return ("Native selection mode on: Shift and the arrows select on the page itself; Control C copies it "
                "with formatting." if self._native_selection else "Native selection mode off.")

    def _math_review_valid(self) -> bool:
        from .winevents import foreground_window
        target = getattr(self, "_math_target", None)
        if not target or getattr(self, "_math_invalidated", False):
            return False
        hwnd, buffer, item, focus = target
        return (self.mode == "math" and hwnd == foreground_window() and self.buffer is buffer
                and buffer.current is item and self._focus_node() is focus
                and not self._focus_state()[0] and not self._browser_transition_active())

    def _math_exit(self, restore=True) -> None:
        self.mode = "browse" if restore else "app"
        self._math_target = self._math_review = None
        self._math_invalidated = False

    def _math_interact(self) -> str:
        """Inspect the cached equation's actual tree, never invent structure from spoken text."""
        from .winevents import foreground_window
        from ..core.math_speech import MathNode, MathReview
        b = self.buffer
        item = b.current if self.mode == "browse" and b is not None else None
        hwnd = foreground_window()
        if (item is None or "math" not in item.starts or item.protected or not hwnd
                or self._focus_state()[0] or not self._keyboard_focus_is_current()
                or self._browser_transition_active()):
            return "Not on a current, unprotected equation. Move to one in browse mode first."
        tree = item.math_tree
        if tree is None:
            tree = MathNode("math", item.name.removeprefix("math, "), incomplete=True)
        self._math_review = MathReview(tree)
        self._math_target = (hwnd, b, item, self._focus_node())
        self._math_invalidated = False
        self.mode = "math"
        if not tree.children:
            return self._math_review.current() + " No individual mathematical parts exposed. Escape closes."
        return (self._math_review.current() + ". Down enters parts, Up goes to parent, Left and Right move "
                "between parts, Home and End move to edges, numbers choose a child, Space repeats, Escape closes.")

    def _selected_picture(self) -> Optional[str]:
        from .winevents import foreground_window
        from ..vision_comm.picture_files import is_picture, selected_explorer_file
        path = selected_explorer_file(foreground_window())
        return path if path and is_picture(path) and os.path.isfile(path) else None

    def _describe_picture_file(self) -> None:
        """JAWS Picture Smart for a file: describe the picture selected in File Explorer."""
        from ..ai.providers import PROMPT_DESCRIBE
        from ..vision_comm.picture_files import picture_png
        path = self._selected_picture()
        if path is None:
            self.say("Select a picture file in File Explorer first.", SpeechPriority.DIRECT_REQUEST)
            return
        provider, _ = self._ai_provider(picture=True)
        if provider is None:
            self.say("Describing pictures needs a local AI model or cloud AI allowed in Kasa settings.",
                     SpeechPriority.DIRECT_REQUEST)
            return
        png = picture_png(path)
        if png is None:
            self.say("Windows could not open that picture.", SpeechPriority.DIRECT_REQUEST)
            return
        answer = provider.ask(PROMPT_DESCRIBE, png)
        self._show_text_for_review("Description", f"{os.path.basename(path)}. {answer} (from {provider.name})")

    def _describe_camera_picture(self) -> None:
        """JAWS Picture Smart from a camera: take a picture with the camera and describe it."""
        from ..ai.providers import PROMPT_DESCRIBE
        from ..vision_comm.read_paper import capture_page_png
        provider, _ = self._ai_provider(picture=True)
        if provider is None:
            self.say("Describing pictures needs a local AI model or cloud AI allowed in Kasa settings.",
                     SpeechPriority.DIRECT_REQUEST)
            return
        self.say("Hold still. Taking a picture in 2 seconds.", SpeechPriority.DIRECT_REQUEST)
        time.sleep(2.5)
        try:
            png = capture_page_png(1600, self.sr.settings.document_camera_index)
        except Exception as exc:
            self.say(str(exc) or "The camera could not take a picture.", SpeechPriority.DIRECT_REQUEST)
            return
        answer = provider.ask(PROMPT_DESCRIBE, png)
        self._show_text_for_review("Description", f"{answer} (from {provider.name})")

    def _picture_to_word(self) -> None:
        """JAWS's OCR of an image into Word: the text of the selected picture, opened as a Word document."""
        from ..vision_comm.picture_files import picture_png, rtf_document
        path = self._selected_picture()
        if path is None:
            self.say("Select a picture file in File Explorer first.", SpeechPriority.DIRECT_REQUEST)
            return
        png = picture_png(path, max_edge=3000)
        lines = [ln.text for ln in self._get_ocr().recognize_image(png)] if png else []
        if not lines:
            self.say("No text found in that picture.", SpeechPriority.DIRECT_REQUEST)
            return
        folder = os.path.join(os.path.expanduser("~"), "Documents", "Kasa text from pictures")
        os.makedirs(folder, exist_ok=True)
        name = os.path.splitext(os.path.basename(path))[0]
        out = os.path.join(folder, f"{name}.rtf")
        with open(out, "w", encoding="ascii", errors="replace") as fh:
            fh.write(rtf_document(name, lines))
        os.startfile(out)  # Word opens it; WordPad where Word is not installed
        self.say(f"Opening the text of {name} in Word: {len(lines)} lines. Saved in Documents, Kasa text from "
                 "pictures.", SpeechPriority.DIRECT_REQUEST)

    def _ai_describe(self) -> None:
        from ..ai.providers import PROMPT_DESCRIBE
        provider, _ = self._ai_provider(picture=True)  # you asked for this picture: describe it
        node = self._focus_node()
        if provider is None:
            # No model: describe with what Windows OCR can see.
            from ..vision_comm.windows_ocr import foreground_window_rect
            _, x, y, w, h = foreground_window_rect()
            text = " ".join(ln.text for ln in self._get_ocr().recognize(x, y, w, h)[:25])
            self._show_text_for_review("Text on screen", text or "No text found. Install a local AI model or "
                                       "allow cloud AI for this app to get descriptions.")
            return
        picture = None
        if node is not None and node.bounds:
            from ..ai.media_focus import main_picture
            b = node.bounds
            el = getattr(self.sr_reader(), "last_focus_el", None)
            if el is not None and node.role != Role.IMAGE:
                picture = main_picture(self.sr_reader().pictures_in(el), (b.left, b.top, b.width, b.height))
        if picture is not None:
            x, y, w, h = picture[1]
            png, _ = self._get_ocr().capture_png(x, y, w, h)
        elif node is not None and node.bounds and node.bounds.width > 20 and node.bounds.height > 20:
            b = node.bounds
            png, _ = self._get_ocr().capture_png(b.left, b.top, b.width, b.height)
        else:
            png = self._window_shot()[0]
        answer = provider.ask(PROMPT_DESCRIBE, png)
        self._show_text_for_review("Description", f"{answer} (from {provider.name})")

    def _ai_recognize(self) -> None:
        """Screen recognition: turn a window that exposes nothing into buttons, fields and text you can use."""
        from ..ai.providers import parse_elements, prompt_recognize
        from ..reading.browse_buffer import (BUTTON, CHECKBOX, COMBO, EDIT, GRAPHIC, HEADING, LINK, RADIO, TEXT,
                                             BrowseBuffer, BrowseItem)
        provider, _ = self._ai_provider_asking()
        if provider is None:
            self._ocr_review()  # no model available: OCR text is the best we can do
            return
        png, scale, x, y, iw, ih = self._window_shot()
        elements = parse_elements(provider.ask(prompt_recognize(iw, ih), png), scale, x, y)
        if not elements:
            self.say("The AI found nothing it could describe.", SpeechPriority.DIRECT_REQUEST)
            return
        kinds = {"button": BUTTON, "link": LINK, "edit": EDIT, "checkbox": CHECKBOX, "radio": RADIO,
                 "combo": COMBO, "heading": HEADING, "image": GRAPHIC, "tab": BUTTON, "menu": BUTTON}
        items = [BrowseItem(kinds.get(e.kind, TEXT), e.label, key=str(i), handle=e.center)
                 for i, e in enumerate(elements)]
        if self.mode != "ocr":
            self._before_ocr = (self.mode, self.buffer)
        self.buffer = BrowseBuffer(items, title="Screen recognition")
        self.mode = "ocr"
        self.say(f"Screen recognition by {provider.name}: {len(items)} items. Arrows to read, letters to jump, "
                 f"Enter to click. Positions are estimated. {items[0].speech()}", SpeechPriority.DIRECT_REQUEST)

    def _ask_user(self, message: str, title: str = "Kasa", secret: bool = False, choices=None,
                  restore: bool = True, selected: int = 0, intro: Optional[str] = None,
                  preview: Optional[str] = None) -> str:
        """A small Windows box to type in, brought to the front at once and read by Kasa. ``secret`` hides
        what is typed (Kasa says "star" for each character). ``choices`` shows a list to pick from with the
        arrows instead of a box to type in. ``restore`` puts you back in the window you were in afterwards.
        Returns '' if cancelled."""
        import ctypes
        import subprocess
        q = ps_quote
        before = ctypes.windll.user32.GetForegroundWindow()
        if choices:
            items = ",".join(f"'{q(c)}'" for c in choices)
            visible_rows = min(len(choices), 12)
            field = (f"$t=New-Object Windows.Forms.ListBox; $t.SetBounds(12,76,436,{24 * visible_rows + 8}); "
                     f"$t.AccessibleName='{q(message)}'; $t.Items.AddRange(@({items})); "
                     f"$t.SelectedIndex={max(0, min(selected, len(choices) - 1))}; "
                     "$t.Add_DoubleClick({$f.DialogResult='OK'}); ")
            result = "$t.SelectedItem"
            height = 134 + 24 * visible_rows
        else:
            field = (f"$t=New-Object Windows.Forms.TextBox; $t.SetBounds(12,76,436,24); $t.AccessibleName='{q(message)}'; "
                     + ("$t.UseSystemPasswordChar=$true; " if secret else ""))
            result = "$t.Text"
            height = 150
        script = (
            "Add-Type -AssemblyName System.Windows.Forms; [Console]::OutputEncoding=[Text.Encoding]::UTF8; "
            "$f=New-Object Windows.Forms.Form; "
            f"$f.Text='{q(title)}'; $f.TopMost=$true; $f.StartPosition='CenterScreen'; "
            "$f.FormBorderStyle='FixedDialog'; $f.MinimizeBox=$false; $f.MaximizeBox=$false; "
            f"$f.ClientSize=New-Object Drawing.Size(460,{height}); "
            f"$l=New-Object Windows.Forms.Label; $l.Text='{q(message)}'; $l.SetBounds(12,10,436,60); "
            + field +
            f"$ok=New-Object Windows.Forms.Button; $ok.Text='OK'; $ok.SetBounds(276,{height - 38},80,28); "
            "$ok.DialogResult='OK'; "
            f"$c=New-Object Windows.Forms.Button; $c.Text='Cancel'; $c.SetBounds(368,{height - 38},80,28); "
            "$c.DialogResult='Cancel'; "
            "$f.Controls.AddRange(@($l,$t,$ok,$c)); $f.AcceptButton=$ok; $f.CancelButton=$c; "
            "$f.Add_Shown({$f.Activate(); $t.Focus()}); "
            + ("$t.Add_TextChanged({[Console]::Out.WriteLine('LEN ' + $t.TextLength + ' ' + $t.SelectionStart); "
               "[Console]::Out.Flush()}); " if secret else "") +
            f"if ($f.ShowDialog() -eq 'OK') {{ [Console]::Out.WriteLine('TEXT ' + {result}) }}")
        if preview and choices:
            # Full screen, with the live picture filling it and the choices along the bottom.
            script = script.replace(
                "$f.Controls.AddRange(@($l,$t,$ok,$c));",
                "$f.WindowState='Maximized'; $f.FormBorderStyle='Sizable'; "
                "$p=New-Object Windows.Forms.PictureBox; $p.Dock='Fill'; $p.SizeMode='Zoom'; "
                "$p.BackColor=[Drawing.Color]::Black; $p.AccessibleName='Camera view'; $p.TabStop=$false; "
                "$t.Dock='Bottom'; $t.Height=80; $t.Font=New-Object Drawing.Font('Segoe UI',20); "
                "$l.Dock='Top'; $l.Height=70; $l.Font=New-Object Drawing.Font('Segoe UI',14); "
                "$ok.Visible=$false; $c.Visible=$false; "
                "$tm=New-Object Windows.Forms.Timer; $tm.Interval=250; "
                f"$tm.Add_Tick({{ try {{ $b=[IO.File]::ReadAllBytes('{q(preview)}'); "
                "$ms=New-Object IO.MemoryStream(,$b); $old=$p.Image; $p.Image=[Drawing.Image]::FromStream($ms); "
                "if ($old) { $old.Dispose() } } catch {} }); $tm.Start(); "
                "$t.Add_KeyDown({ if ($_.KeyCode -eq 'Return') { $f.DialogResult='OK' } "
                "elseif ($_.KeyCode -eq 'Escape') { $f.DialogResult='Cancel' } }); "
                "$f.Controls.AddRange(@($p,$l,$t,$ok,$c));").replace(
                "$f.AcceptButton=$ok; $f.CancelButton=$c;", "$f.KeyPreview=$false;")
        from ..core.dialog_focus import box_intro
        self._box_title = title
        self._secret_box_open = secret
        proc = None
        answer, last_len = "", 0
        try:
            self.sr.speech.stop()
            self.say(intro if intro is not None else box_intro(title, message, choices), SpeechPriority.DIRECT_REQUEST)
            if secret:  # a hidden box keeps its own PowerShell: nothing of it can reach the log
                proc = subprocess.Popen(["powershell", "-NoProfile", "-STA", "-Command", script],
                                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=0x08000000)
            else:
                from .ps_spare import spare
                proc = spare().run(script)  # ready and waiting: the box opens without PowerShell's start-up wait
                proc.stdin.close()
            threading.Thread(target=self._bring_to_front, args=(title,), name="kasa-ask-front", daemon=True).start()
            deadline = time.monotonic() + 600
            for raw in iter(proc.stdout.readline, b""):
                line = raw.decode("utf-8", "replace").rstrip("\r\n")
                if line.startswith("TEXT "):
                    answer = line[5:]
                elif line.startswith("LEN "):  # hidden box: how many characters, never which
                    try:
                        n, pos = (int(v) for v in line[4:].split())
                    except ValueError:
                        continue
                    self.echo.secret_state(n, pos)
                    if n - last_len > 1:
                        self.say(f"Pasted. {n} characters.", SpeechPriority.KEYBOARD_NAV)
                    elif n == 0 and last_len > 1:
                        self.say("Blank.", SpeechPriority.KEYBOARD_NAV)
                    last_len = n
                if time.monotonic() > deadline:
                    break
        finally:
            self._box_title = ""
            self._box_pulls, self._box_left_said = [], ""  # the next box starts afresh
            self._secret_box_open = False
            if proc is not None:
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            if restore and before:
                self._restore_focus = (time.monotonic() + 1.5, before)  # nothing else is read on the way back
        problem = ""
        try:
            if proc.stderr is not None:
                problem = proc.stderr.read().decode("utf-8", "replace").strip()[:400]
        except Exception:
            pass
        # Never the answer itself: only whether there was one (keys and passwords stay out of the log).
        self.log(f"box closed: answered={bool(answer.strip())} exit={proc.returncode}"
                 + (" stderr present" if problem else ""))
        if restore and before:
            self._return_to(before)  # back to your window, not the next one Windows picks
        return answer.strip()

    # ------------------------------------------------------------ pronunciation dictionary
    def _dictionary_request(self) -> str:
        threading.Thread(target=self._dictionary_menu, name="kasa-dictionary", daemon=True).start()
        return ""

    def _dictionary_menu(self) -> None:
        """Kasa+Shift+D: teach Kasa how a word should sound, hear it, keep it. Or open the whole list."""
        choice = self._ask_user("Pronunciation dictionary. What would you like to do?", "Kasa dictionary",
                                choices=["Teach Kasa a word", "Open the whole dictionary in Notepad"])
        if not choice:
            self.say("Cancelled.", SpeechPriority.DIRECT_REQUEST)
        elif choice.startswith("Teach"):
            self._teach_word()
        else:
            self._open_dictionary_file()

    def _teach_word(self) -> None:
        from ..speech.dictionary_file import clean, teach
        word = clean(self._ask_user("Type the word or name Kasa says wrongly.", "Kasa dictionary", restore=False))
        if not word:
            self.say("Cancelled.", SpeechPriority.DIRECT_REQUEST)
            return
        hint = "Kwahbenyah for Kwabenya"
        while True:
            sound = clean(self._ask_user(f"Write {word} the way it should sound, in plain letters, for example "
                                         f"{hint}. Spaces make a short pause.", "Kasa dictionary", restore=False))
            if not sound:
                self.say("Cancelled. Nothing was saved.", SpeechPriority.DIRECT_REQUEST)
                return
            while True:
                self.say(sound, SpeechPriority.DIRECT_REQUEST)
                time.sleep(0.3 + 0.08 * len(sound))
                verdict = self._ask_user(f"Did {sound} sound right for {word}?", "Kasa dictionary",
                                         choices=["Yes, keep it", "Say it again", "No, let me write it again"],
                                         restore=False)
                if verdict != "Say it again":
                    break
            if not verdict:
                self.say("Cancelled. Nothing was saved.", SpeechPriority.DIRECT_REQUEST)
                return
            if verdict.startswith("Yes"):
                break
        main = self.sr
        if teach(main.generic_dictionary_path(), word, sound):
            main.speech.lexicon.add_user_entry(word, sound)
            self.say(f"Saved. Kasa will now say {word} like this: {word}.", SpeechPriority.DIRECT_REQUEST)
        else:
            self.say("That could not be saved.", SpeechPriority.DIRECT_REQUEST)

    def _open_dictionary_file(self) -> None:
        import subprocess
        main = self.sr
        if main.speech.backend_name == "eloquence":
            from ..speech.eloquence_dict import ensure_user_files
            path, _ = ensure_user_files(main.eloquence_dictionary_folder())
        else:
            from ..speech.dictionary_file import HEADER
            path = main.generic_dictionary_path()
            if not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(HEADER, encoding="utf-8")
        try:
            subprocess.Popen(["notepad.exe", str(path)])
        except OSError as exc:
            self.say(f"Could not open Notepad: {exc}", SpeechPriority.DIRECT_REQUEST)
            return
        self._front_by_title_part(path.name)

    def _front_by_title_part(self, part: str, wait: float = 6.0) -> bool:
        """Bring the first window whose title holds ``part`` to the front, so speech follows it there."""
        import ctypes
        from ctypes import wintypes
        u32 = ctypes.windll.user32
        found = []
        proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def look(hwnd, _):
            if u32.IsWindowVisible(hwnd):
                buf = ctypes.create_unicode_buffer(512)
                u32.GetWindowTextW(hwnd, buf, 512)
                if part.lower() in buf.value.lower():
                    found.append(buf.value)
                    return False
            return True

        deadline = time.monotonic() + wait
        while time.monotonic() < deadline and not found:
            u32.EnumWindows(proc(look), 0)
            if not found:
                time.sleep(0.15)
        if found:
            self._bring_to_front(found[0])
        return bool(found)

    def _return_to(self, hwnd) -> None:
        """After a Kasa box or window: straight back to the window you were in (the desktop too), as NVDA does,
        and only that one is read."""
        self._restore_focus = (time.monotonic() + 1.5, hwnd)
        self._front_hwnd(hwnd)
        self._wake.set()

    def _front_hwnd(self, hwnd) -> None:
        import ctypes
        u32 = ctypes.windll.user32
        for _ in range(3):
            if u32.GetForegroundWindow() == hwnd or not u32.IsWindow(hwnd):
                return
            u32.keybd_event(0x12, 0, 0, 0)  # Alt lets Kasa switch windows; the unused key 0xFF between
            u32.keybd_event(0xFF, 0, 0, 0)  # stops the program in front opening its menus (Word's ribbon)
            u32.keybd_event(0xFF, 0, 2, 0)
            u32.keybd_event(0x12, 0, 2, 0)
            u32.SetForegroundWindow(hwnd)
            time.sleep(0.15)

    def _bring_to_front(self, title: str) -> None:
        """Windows will not let a program in the background take the screen, so Kasa's boxes opened behind
        the window you were in. Find the box and bring it forward (the standard Alt key way)."""
        import ctypes
        u32 = ctypes.windll.user32
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            hwnd = u32.FindWindowW(None, title)
            if hwnd:
                for _ in range(3):
                    if u32.GetForegroundWindow() == hwnd:
                        return
                    u32.keybd_event(0x12, 0, 0, 0)  # Alt down and up: Windows then allows the switch
                    u32.keybd_event(0xFF, 0, 0, 0)  # with an unused key between, so no program opens its menus
                    u32.keybd_event(0xFF, 0, 2, 0)
                    u32.keybd_event(0x12, 0, 2, 0)
                    front = u32.GetForegroundWindow()
                    other = u32.GetWindowThreadProcessId(front, None) if front else 0
                    mine = ctypes.windll.kernel32.GetCurrentThreadId()
                    joined = bool(other) and other != mine and u32.AttachThreadInput(mine, other, True)
                    try:
                        # Restore only a minimised box: SW_RESTORE also un-maximised the full-screen camera box.
                        u32.ShowWindow(hwnd, 9 if u32.IsIconic(hwnd) else 5)  # SW_RESTORE or SW_SHOW
                        u32.BringWindowToTop(hwnd)
                        u32.SetForegroundWindow(hwnd)
                    finally:
                        if joined:
                            u32.AttachThreadInput(mine, other, False)
                    time.sleep(0.15)
                return
            time.sleep(0.1)

    def _ai_ask(self) -> None:
        from ..ai.providers import PROMPT_ASK
        provider, app = self._ai_provider_asking()
        if provider is None:
            self.say(self._no_ai_words(), SpeechPriority.DIRECT_REQUEST)
            return
        png = self._window_shot()[0]  # take the picture before the question box covers the screen
        question = self._ask_user("Ask about the screen:", "Kasa AI")
        if not question:
            self.say("Cancelled.", SpeechPriority.DIRECT_REQUEST)
            return
        self.say("Thinking.", SpeechPriority.DIRECT_REQUEST)
        answer = provider.ask(PROMPT_ASK + question, png)
        self._show_text_for_review("Answer", f"{answer} (from {provider.name})")

    def _ai_agent_ready(self) -> bool:
        """A Claude key is saved and chosen, so Kasa AI can do tasks (not only answer)."""
        try:
            router = self._router()
            return router.cloud_provider == "claude" and bool(router.key_loader("claude"))
        except Exception:
            return False

    def _ai_agent(self, task: Optional[str] = None, listen=None) -> Optional[str]:
        """Kasa AI does a task for you through the screen (ai/agent.py), asking first before anything that sends,
        pays, submits or deletes. Your own key press stops it. With ``listen`` (Kasa Assistant, by voice), the
        questions are asked out loud, yes or no, and the answer is returned for the assistant to say."""
        from ..ai.agent import Agent, claude_model_call
        from ..ai.providers import PROMPT_ASK
        node = self._focus_node()
        if (node is not None and node.is_protected) or self._focus_state()[0] or self.sr.security.private_mode:
            words = "Kasa AI does not work in a password box or in private mode."
            if listen is not None:
                return words
            self.say(words, SpeechPriority.DIRECT_REQUEST)
            return None
        provider, app = self._ai_provider_asking()
        if provider is None:
            if listen is not None:
                return self._no_ai_words()
            self.say(self._no_ai_words(), SpeechPriority.DIRECT_REQUEST)
            return None
        if task is None:
            task = self._ask_user("What should Kasa AI do? For example: fill in this form, find the cheapest data "
                                  "bundle, summarise this chat, open Word.", "Kasa AI")
        if not task or not task.strip():
            self.say("Cancelled.", SpeechPriority.DIRECT_REQUEST)
            return None
        router = self._router()
        key = router.key_loader("claude") if router.cloud_provider == "claude" else None
        if provider.name != "Claude" or not key:
            # Only Claude can work through the screen; the others can still look and explain.
            png = self._window_shot()[0] if self._remote_screen_safe() else None
            self.say("Thinking.", SpeechPriority.DIRECT_REQUEST)
            answer = provider.ask(PROMPT_ASK + task + " (Explain the steps; you cannot press anything.)", png)
            if listen is not None:
                return answer
            self._show_text_for_review("Kasa AI", f"{answer} (from {provider.name}. To let Kasa AI do tasks for "
                                       "you, choose Claude in AI settings.)")
            return None
        model = getattr(self.sr.settings, "ai_agent_model", "") or "claude-sonnet-5-5"
        host = _AgentHost(self, listen)
        self.say("Working on it. Press any key to stop me." if listen is None else "Working on it.",
                 SpeechPriority.DIRECT_REQUEST)
        self.log(f"AI agent: task of {len(task)} letters, model {model}")  # never the task itself
        # A follow-up within 15 minutes continues the same conversation ("now do the same for my sister").
        previous = getattr(self, "_agent_session", None)
        if previous is not None and time.monotonic() - previous[1] < 900:
            agent = previous[0]
            agent.host, agent.model = host, claude_model_call(key, model, router.http)
        else:
            agent = Agent(claude_model_call(key, model, router.http), host)
        answer = agent.run(task.strip())
        self._agent_session = (agent, time.monotonic())
        self.log(f"AI agent: finished after {len(agent.actions)} actions")
        if listen is not None:
            return answer
        self._show_text_for_review("Kasa AI", answer)
        return None

    TWI_PROMPT = ("Translate the text below into Asante Twi, the way a Ghanaian would write it. Keep names, "
                  "numbers, dates, email and web addresses as they are. Where Twi has no everyday word (computer, "
                  "desktop, email, file, button, Wi-Fi), keep the English word. Keep the paragraphs. Give only the "
                  "translation, with no notes.\n\nText:\n")

    def _translate_twi(self) -> None:
        """The selected text, or the document from the caret, translated into Twi by your AI, then read aloud in the
        Twi voice (if downloaded) and kept as lines to arrow through."""
        node = self._focus_node()
        if self.sr.security.private_mode or (node is not None and node.is_protected) or self._focus_state()[0]:
            self.say("Not in private mode or a password box.", SpeechPriority.DIRECT_REQUEST)
            return
        reader = self.sr_reader()
        text = ""
        try:
            text = reader.read_selection() or ""
        except Exception:
            text = ""
        if not text.strip():
            text = reader.text_from_caret(12000) or ""
        text = text.strip()[:12000]
        if not text:
            self.say("There is no text here to translate. Select some text, or put the cursor in a document.",
                     SpeechPriority.DIRECT_REQUEST)
            return
        provider, _ = self._ai_provider_asking()
        if provider is None or not getattr(provider, "is_cloud", False):
            self.say("Translating into Twi needs Claude or Gemini in AI settings, and the internet. A Twi translator "
                     "that works without the internet is not good enough yet.", SpeechPriority.DIRECT_REQUEST)
            return
        self.say("Translating into Twi.", SpeechPriority.DIRECT_REQUEST)
        self.log(f"translate to Twi: {len(text)} letters")  # never the text
        chunks, piece = [], ""
        for paragraph in text.split("\n"):
            if len(piece) + len(paragraph) > 3000 and piece:
                chunks.append(piece)
                piece = ""
            piece += paragraph + "\n"
        if piece.strip():
            chunks.append(piece)
        out = []
        for chunk in chunks:
            out.append(provider.ask(self.TWI_PROMPT + chunk, None).strip())
        twi = "\n".join(t for t in out if t)
        if not twi:
            self.say("The translation came back empty.", SpeechPriority.DIRECT_REQUEST)
            return
        from ..reading.browse_buffer import TEXT, BrowseBuffer, BrowseItem
        import re as _re
        lines = [ln.strip() for ln in _re.split(r"(?<=[.!?])\s+|\n+", twi) if ln.strip()]
        if self.mode != "ocr":
            self._before_ocr = (self.mode, self.buffer)
        self.buffer = BrowseBuffer([BrowseItem(TEXT, ln, key=str(i)) for i, ln in enumerate(lines)], title="Twi")
        self.mode = "ocr"
        from ..speech.natural_backend import twi_speaker
        speaker = twi_speaker()
        if speaker is None:
            self.say(twi + " To hear it in a Twi voice, download the Twi voice: Kasa plus K, Speech, Download "
                     "natural voices.", SpeechPriority.DIRECT_REQUEST)
            return
        since = time.monotonic()
        speaker.speak(twi, 0)
        speaker.wait(lambda: getattr(self, "_last_key_time", 0.0) > since or self._stop.is_set(), timeout=1800)

    def _transcriber(self, node):
        """(local recognizer ready, Gemini provider or None) for writing out speech, or None with what to say."""
        from ..speech import natural_listen
        local = natural_listen.ready("en") or natural_listen.twi_ready()
        router = self._router()
        gemini = None
        if router.cloud_provider == "gemini" and (router.cloud_allowed(node.app_name if node else "") or
                                                   getattr(self.sr.settings, "ai_cloud_for_pictures", False)):
            own = router.cloud()
            gemini = own if hasattr(own, "ask_audio") else None
        return local, gemini

    def _capture_and_write_out(self, start_sound, local, gemini, wait: float, since: float) -> tuple:
        """Play (``start_sound``), listen with Kasa quiet, and write out what was said: (text, problem)."""
        from ..speech import natural_listen
        from .loopback import loudness, record_until_quiet, wav_bytes
        engine = self.sr.speech

        def canceled():
            return getattr(self, "_last_key_time", 0.0) > since + 0.3 or self._stop.is_set()

        before_mode = engine.speech_mode
        try:
            engine.speech_mode = "off"  # Kasa must not hear (and write out) its own voice
            if start_sound is not None:
                threading.Timer(0.3, start_sound).start()
            samples = record_until_quiet(canceled, wait_for_sound=wait)
        except Exception as exc:
            self.log("transcribe: could not capture the sound:\n" + traceback.format_exc())
            return "", f"Kasa could not listen to the sound: {exc}"
        finally:
            engine.speech_mode = before_mode
        seconds = len(samples) / 16000
        self.log(f"transcribe: {seconds:.0f} s of sound captured")  # never the words
        if canceled():
            return "", "Stopped."
        if loudness(samples) < 0.001:
            return "", "I heard nothing play. Check that the sound is on and try again."
        text = ""
        if local:
            first = natural_listen.LANGUAGE if natural_listen.ready() else ("twi" if natural_listen.twi_ready() else "en")
            other = "en" if first == "twi" else "twi"
            try:
                text = natural_listen.transcribe_long(samples, language=first)
                # Little understood: maybe the other language (a Twi voice note while Kasa listens in English).
                if len(text.split()) < max(2, seconds / 6) and natural_listen.ready(other):
                    second = natural_listen.transcribe_long(samples, language=other)
                    if len(second.split()) > len(text.split()):
                        text = second
            except Exception:
                self.log("transcribe: recognizer failed:\n" + traceback.format_exc())
        if gemini is not None and (not text or len(text.split()) < max(2, seconds / 6)):
            # Little or nothing understood (often another language): Gemini listens to it instead.
            try:
                text = gemini.ask_audio("Write out exactly what is said in this voice message, in the language "
                                        "it is spoken. If it is not English, add an English translation after "
                                        "the words Translation:. Only the words, nothing else.",
                                        wav_bytes(samples)) or text
            except Exception:
                self.log("transcribe: Gemini failed:\n" + traceback.format_exc())
        return text, ("" if text else "I could not make out any words.")

    def _transcribe_ready(self):
        node = self._focus_node()
        if self.sr.security.private_mode or (node is not None and node.is_protected):
            self.say("Not in private mode or a password box.", SpeechPriority.DIRECT_REQUEST)
            return None
        local, gemini = self._transcriber(node)
        if not local and gemini is None:
            self.say("To transcribe, turn on accurate speech recognition in Kasa's speech settings, so Kasa can "
                     "recognize speech on this computer.", SpeechPriority.DIRECT_REQUEST)
            return None
        return node, local, gemini

    def _transcribe_audio(self) -> None:
        """Write out what is said in a voice message, or in whatever plays next. Kasa listens to the sound the
        computer plays (WASAPI loopback), keeps quiet meanwhile so it does not hear itself, and recognizes it on
        this computer. Languages Kasa's recognizer does not know can go to Gemini, if you chose Gemini."""
        from ..apps import wa_actions as wa
        from ..apps.whatsapp import is_whatsapp
        ready = self._transcribe_ready()
        if ready is None:
            return
        node, local, gemini = ready
        reader = self.sr_reader()
        row = getattr(reader, "last_focus_el", None)
        whatsapp = node is not None and is_whatsapp(node.app_name)
        self._assistant_speak_and_wait("Listening to the voice message. I will be quiet until it ends." if whatsapp
                                       else "Play the sound now. I will be quiet and listen until it goes quiet.")
        since = time.monotonic()
        press = (lambda: self._wa_press(reader, [row], wa.PLAY, "play")) if whatsapp and row is not None else None
        text, problem = self._capture_and_write_out(press, local, gemini, 8.0 if whatsapp else 15.0, since)
        if not text:
            self.say(problem, SpeechPriority.DIRECT_REQUEST)
            return
        self._show_text_for_review("Transcript", ("Voice message says: " if whatsapp else "Transcript: ") + text)

    def _transcribe_all_voice(self) -> None:
        """Every voice message on screen in the open WhatsApp chat, oldest first, written out one after another
        with who sent it and when."""
        from types import SimpleNamespace
        from ..apps.chat_rows import tidy_row_for_speech
        from ..apps.whatsapp import is_whatsapp
        ready = self._transcribe_ready()
        if ready is None:
            return
        node, local, gemini = ready
        if node is None or not is_whatsapp(node.app_name):
            self.say("Open a WhatsApp chat first.", SpeechPriority.DIRECT_REQUEST)
            return
        reader = self.sr_reader()
        root = reader.foreground_root()
        buttons = []
        try:
            uia = reader._uia
            found = root.FindAll(4, uia.CreatePropertyCondition(30003, 50000))
            for i in range(min(found.Length if found else 0, 800)):
                b = found.GetElement(i)
                name = " ".join((b.CurrentName or "").lower().split())
                if ("play" in name and ("voice" in name or "audio" in name)) and not b.CurrentIsOffscreen:
                    buttons.append(b)
        except Exception:
            self.log("transcribe all:\n" + traceback.format_exc())
        if not buttons:
            self.say("No voice messages are on screen in this chat.", SpeechPriority.DIRECT_REQUEST)
            return
        buttons.sort(key=lambda b: b.CurrentBoundingRectangle.top)
        self._assistant_speak_and_wait(f"{len(buttons)} voice message{'s' if len(buttons) != 1 else ''} on screen. "
                                       "I will play each one and stay quiet. Press any key to stop.")
        since = time.monotonic()
        lines = []
        for n, button in enumerate(buttons, 1):
            row = reader.message_row_of(button)
            label = ""
            try:
                label = tidy_row_for_speech(row.CurrentName or "") if row is not None else ""
            except Exception:
                pass
            press = (lambda b=button: reader.activate(SimpleNamespace(handle=b)))
            text, problem = self._capture_and_write_out(press, local, gemini, 8.0, since)
            if problem == "Stopped.":
                break
            who = label[:80] if label else f"Voice message {n}"
            lines.append(f"{who}: {text or problem}")
        if not lines:
            self.say("Stopped.", SpeechPriority.DIRECT_REQUEST)
            return
        self._show_text_for_review("Voice messages", "\n".join(lines))

    def _suggest_label(self, node: AccessibleNode) -> None:
        """Unlabelled button or field: guess a label (AI if available, else nearby OCR text)."""
        from ..ai.providers import PROMPT_LABEL, clean_label
        b = node.bounds
        if b is None or b.width < 4 or b.height < 4:
            return
        guess = ""
        provider, _ = self._ai_provider(picture=True)  # only a small crop around this one control is sent
        try:
            if provider is not None:
                pad = 40
                png, _ = self._get_ocr().capture_png(b.left - pad, b.top - pad, b.width + 2 * pad, b.height + 2 * pad)
                guess = clean_label(provider.ask(PROMPT_LABEL, png))
            else:
                lines = self._get_ocr().recognize(max(0, b.left - 300), max(0, b.top - 30), b.width + 320, b.height + 40)
                near = sorted(lines, key=lambda ln: abs((ln.y + ln.height // 2) - (b.top + b.height // 2))
                              + max(0, b.left - (ln.x + ln.width)) // 4)
                guess = near[0].text[:60] if near else ""
        except Exception:
            self.log("label suggestion failed:\n" + traceback.format_exc())
        if guess and self._focus_node() is node:
            self._pending_label = (node, guess)
            self.say(f"Possibly {guess}. Kasa plus Shift plus L to keep this label.", SpeechPriority.BACKGROUND)

    def _ai_accept_label(self) -> str:
        pending = getattr(self, "_pending_label", None)
        if not pending:
            return "No suggested label."
        node, label = pending
        self._pending_label = None
        from ..core.access_recovery import ProfileTarget
        target = ProfileTarget.from_node(node)
        if self._focus_state()[0] or self._focus_node() is not node or target is None:
            return "This suggestion no longer matches a control Kasa can safely name."
        profile = self.sr.settings.accessibility_profiles.setdefault(target.screen, {"labels": {}, "disabled": False})
        profile["labels"][target.control] = label
        self._save_settings_soon()
        return f"Label {label} saved for {node.app_name}."

    def _access_recovery_request(self) -> str:
        node = self._focus_node()
        if self._focus_state()[0]:
            return "Protected input. Kasa will leave its contents hidden."
        threading.Thread(target=self._access_recovery, args=(node,), name="kasa-access-recovery",
                         daemon=True).start()
        return ""

    def _access_recovery(self, node) -> None:
        from ..core.access_recovery import ProfileTarget, describe_access
        target = ProfileTarget.from_node(node) if node else None
        choices = ["Explain what Kasa can read", "Read visible text with local OCR", "Explore nearby controls"]
        if target:
            choices.extend(["Teach Kasa a name for this control", "Manage this screen’s labels and profiles"])
        answer = self._ask_user(describe_access(node), "Kasa accessibility recovery", choices=choices)
        if answer == choices[0]:
            self._say_after_box(describe_access(node))
        elif answer == choices[1]:
            self._ocr_review_request()
        elif answer == choices[2]:
            self._explore_request()
        elif target and answer == choices[3]:
            self._name_control(node)
        elif target and answer == choices[4]:
            self._manage_screen_labels(target)

    def _manage_screen_labels(self, target) -> None:
        from ..core.access_recovery import export_profile, import_profile
        profiles = self.sr.settings.accessibility_profiles
        profile = profiles.get(target.screen, {"labels": {}, "disabled": False})
        entries = list(profile["labels"].items())
        toggle = "Enable this screen's labels" if profile.get("disabled") else "Disable this screen's labels"
        copy = "Copy this screen's label profile"
        paste = "Import a label profile from the clipboard"
        choices = [paste]
        removals = {}
        if entries:
            choices.extend([toggle, copy])
            removals = {f"Remove label {index}: {label}": key for index, (key, label) in enumerate(entries, 1)}
            choices.extend(removals)
        answer = self._ask_user("Labels for this screen. Copied profiles include the window title.",
                                "Kasa screen labels", choices=choices)
        if answer == copy:
            payload = export_profile(target, profile["labels"])
            self._clip_skip = payload
            self._say_after_box("Label profile copied." if set_clipboard_text(payload) else "Could not copy.")
            return
        if answer == paste:
            try:
                labels = import_profile(get_clipboard_text(), target)
            except ValueError as exc:
                self._say_after_box(str(exc))
                return
            choice = self._ask_user(f"This profile contains {len(labels)} labels. Add them without replacing yours?",
                                    "Import Kasa labels", choices=["Cancel", "Import labels"])
            if choice != "Import labels":
                return
            for key, label in labels.items():
                profile["labels"].setdefault(key, label)
            profiles[target.screen] = profile
        elif answer == toggle:
            profile["disabled"] = not profile.get("disabled", False)
        elif answer in removals:
            profile["labels"].pop(removals[answer], None)
        else:
            return
        self._save_settings_soon()
        self._say_after_box("Screen profile updated.")

    def _name_control_request(self) -> str:
        node = self._focus_node()
        if node is None:
            return "Nothing in focus to name."
        if self._focus_state()[0]:
            return "Protected fields cannot be named."
        threading.Thread(target=self._name_control, args=(node,), name="kasa-name", daemon=True).start()
        return ""

    def _name_control(self, node) -> None:
        from ..core.access_recovery import ProfileTarget
        target = ProfileTarget.from_node(node)
        if target is None:
            self._say_after_box("This control has no stable identity. Kasa cannot safely save a label for it.")
            return
        profiles = self.sr.settings.accessibility_profiles
        old = profiles.get(target.screen, {}).get("labels", {}).get(target.control, "")
        hint = f" Current label: {old}. To remove it, type remove." if old else ""
        name = self._ask_user(f"Name for this {node.role.value} on this screen.{hint}", "Kasa: teach a control")
        name = " ".join(name.split())[:80]
        if not name:
            return
        if name.casefold() == "remove":
            if not old:
                self._say_after_box("There is no saved label for this control.")
                return
            prompt, action = f"Remove the label {old}?", "Remove label"
        else:
            prompt, action = f"Kasa will read this control as {name}, {node.role.value}.", "Save label"
        if self._ask_user(prompt, "Preview control label", choices=[action, "Cancel"]) != action:
            return
        profile = profiles.setdefault(target.screen, {"labels": {}, "disabled": False})
        labels = profile["labels"]
        if name.casefold() == "remove":
            labels.pop(target.control, None)
            self._say_after_box("Label removed.")
        else:
            labels[target.control] = name
            self._say_after_box(f"Saved {name} for this screen.")
        self._save_settings_soon()

    def _terminal_review_scope(self):
        from .winevents import foreground_window
        if self._focus_state()[0] or getattr(self, "secure", False):
            return None
        hwnd = foreground_window()
        if not hwnd or not self._keyboard_focus_is_current():
            return None
        if getattr(self, "_ocr_watch_hwnd", None) == hwnd:
            return ("ocr", hwnd, self._ocr_watch_generation)
        node = self._focus_node()
        if node is not None and node.role == Role.TERMINAL and not node.is_protected and node.runtime_id:
            return ("native", hwnd, node.runtime_id)
        return None

    def _terminal_review_scoped(self, step) -> str:
        scope = self._terminal_review_scope()
        if scope is None or scope != self.sr.terminal.scope:
            return "No captured terminal output for this control. Open the terminal or start screen recognition."
        result = self.sr._terminal_review(step, scope=scope)
        return result if self._terminal_review_scope() == scope else "Terminal changed. Review canceled."

    def _terminal_search_request(self) -> str:
        scope = self._terminal_review_scope()
        if scope is None or scope != self.sr.terminal.scope:
            return "No captured terminal output for this control."
        threading.Thread(target=self._terminal_search, args=(scope,), name="kasa-terminal-search", daemon=True).start()
        return ""

    def _terminal_search(self, scope) -> None:
        from ..enterprise.terminal_ide import BlockKind
        actions = ["Find text in terminal output", "Review errors", "Review prompts"]
        answer = self._ask_user("Choose what to review in the current terminal.", "Kasa terminal review", choices=actions)
        if answer == actions[0]:
            query = self._ask_user("Text to find in terminal output.", "Kasa terminal search")
            if not query:
                return
            matches = self.sr.terminal.search(query, scope=scope)
        elif answer in actions[1:]:
            kind = BlockKind.ERROR if answer == actions[1] else BlockKind.PROMPT
            matches = self.sr.terminal.review_blocks(kind, scope=scope)
        else:
            return
        if self._terminal_review_scope() != scope or self.sr.terminal.scope != scope:
            self._say_after_box("Terminal changed. Review canceled.")
            return
        if not matches:
            self._say_after_box("No matching terminal output.")
            return
        self._show_lines("Terminal review", [f"Line {number}. {line}" for number, line in reversed(matches)])

    def _save_settings_soon(self) -> None:
        """Write the settings now (in the background), so a crash or power cut never loses what you saved."""
        if getattr(self, "secure", False):
            return  # on a secure screen Kasa never writes anything
        def save():
            try:
                from ..core.settings import save_settings
                save_settings(self.sr.capture_settings())
            except Exception:
                self.log("saving settings failed:\n" + traceback.format_exc())
        threading.Thread(target=save, name="kasa-save", daemon=True).start()

    @staticmethod
    def _notifications_in_front() -> bool:
        """True when you opened the notification area yourself (Windows+N): then you move around it as normal."""
        try:
            from .uia_adapter import foreground_process_id, process_name
            return process_name(foreground_process_id()).lower() in ("shellexperiencehost", "shellhost")
        except Exception:
            return False

    def _browsing_notifications(self) -> bool:
        """You are moving around the notification area yourself: it is in front AND you pressed a key just now.
        A toast that shows by itself while you type also puts the shell in front for a moment (owner's log, 28
        December: a WhatsApp toast was read as focus, 924 letters, cutting off what you were typing, and Kasa lost
        its place in the text box). Without a key from you it is a pop-up: read when you pause, place kept."""
        if not self._notifications_in_front():
            return False
        from ..core.calm import is_notification_popup
        tracker = getattr(getattr(self, "hook", None), "tracker", None)
        opened = getattr(tracker, "last_notification_key", 0.0)
        if opened and time.monotonic() - opened < 3.0:
            return True
        previous = getattr(self, "_loop_state", {}).get("last_node")
        return bool(previous is not None and previous.app_name.casefold().removesuffix(".exe")
                    in ("shellexperiencehost", "shellhost")
                    and not is_notification_popup(previous.class_name, previous.role.value,
                                                  previous.app_name, previous.window_title))

    PAGE_SETTLE_SECONDS = 6.0

    def _settling_page(self) -> bool:
        """A page opened in the last few seconds and you have pressed nothing since. Like NVDA, Kasa says the
        page's title and where you are, then waits: pages announce their own loading, cookie banners and
        chat widgets as they finish, which talked over the page you had just arrived at."""
        loaded = getattr(self, "_page_loaded_at", 0.0)
        return (time.monotonic() - loaded < self.PAGE_SETTLE_SECONDS
                and getattr(self, "_last_key_time", 0.0) < loaded)

    def _read_notification(self, node) -> None:
        from ..core.calm import is_notification_container_label, notification_speech
        text = notification_speech(node.name or node.window_title or "")
        if not text or is_notification_container_label(text):
            return
        speak = self.notice_history.add(text, node.app_name)
        if speak and self._settling_page() and (node.app_name or "").lower() not in ("shellexperiencehost",
                                                                                     "shellhost", "explorer"):
            speak = False  # the page's own "loading" and "loaded" notices, kept in history, not spoken
        if self.sr.settings.debug_log:
            self.log(f"notification read without moving focus: chars={len(text)} app={node.app_name}")
        if getattr(self.sr.settings, "notifications_history_only", False):
            speak = False  # kept in notification history (Kasa+Shift+N), never read out
        if self.sr.settings.read_notifications and speak:
            # Heard after what Kasa is saying now, never cutting off your reading, in a higher voice. While you are
            # typing it waits, and is said whole when you pause (unless you chose to hear notifications at once).
            self.sr.speech.speak(text, priority=SpeechPriority.DIRECT_REQUEST, defer_if_busy=True,
                                 pitch_delta=self.sr.settings.notification_pitch,
                                 hold_while_typing=bool(getattr(self.sr.settings, "notifications_wait_for_typing",
                                                                True)),
                                 notice_source="notification")

    BUFFER_CACHE_SECONDS = 1800
    BUFFER_CACHE_SIZE = 8

    def _remember_place(self) -> None:
        buf = self.buffer
        if buf is None or buf.current is None or not self._buffer_page or self.mode not in ("browse", "focus"):
            return
        self.places.remember(self._buffer_page, buf.index, buf.current.name, self._buffer_focus_key)
        # Keep this page's copy, as NVDA keeps each document's virtual buffer: coming back from another window
        # reuses it at once, at the same place (15 December: back in Claude Desktop from WhatsApp, Kasa read the
        # page again for 750 ms and started near the top).
        key = getattr(buf, "doc_key", None)
        if key:
            cache = self.__dict__.setdefault("_buffer_cache", {})
            cache[key] = (buf, self.mode, time.monotonic(), self._buffer_page, self._buffer_focus_key)
            while len(cache) > self.BUFFER_CACHE_SIZE:
                cache.pop(min(cache, key=lambda k: cache[k][2]))

    def _cached_buffer(self, doc_key: str):
        cache = getattr(self, "_buffer_cache", {})
        hit = cache.pop(doc_key, None)
        if hit is None or time.monotonic() - hit[2] > self.BUFFER_CACHE_SECONDS or hit[0].current is None:
            return None
        return hit

    def _ai_cloud_toggle(self) -> str:
        node = self._focus_node()
        app = node.app_name if node else ""
        if not app:
            return "No application."
        apps = self.sr.settings.ai_cloud_apps
        if app in apps:
            apps.remove(app)
            return f"Cloud AI off for {app}. Only local AI will be used."
        apps.append(app)
        provider = self.sr.settings.ai_cloud_provider
        from ..ai.providers import load_key
        note = "" if load_key(provider) else " No API key yet: press Kasa plus Shift plus K."
        return (f"Cloud AI on for {app}. Screenshots of {app} will be sent to {provider.title()} when you use AI "
                f"commands. Password fields are never sent. Only do this if your employer allows it.{note}")

    def _ai_set_key(self) -> None:
        from ..ai.providers import save_key
        picked = self._ask_user("Which AI service? Choose with the Up and Down arrows, then press Enter.", "Kasa AI",
                                choices=["Gemini, free key from Google AI Studio", "Claude"], restore=False)
        provider = "gemini" if picked.lower().startswith("gemini") else "claude" if picked.lower().startswith("claude") \
            else ""
        if not provider:
            self._say_after_box("Cancelled. No key was saved.")
            return
        key = self._ask_user(f"Paste your {provider.title()} API key with Control V, then press Enter. "
                             "It is hidden: Kasa says star for each character.", "Kasa AI key", secret=True,
                             restore=False).strip()
        if not key:
            self._say_after_box("Cancelled. No key was saved.")
            return
        save_key(provider, key)
        self.sr.settings.ai_cloud_provider = provider
        self._ai_router = None
        tail = " ".join(key[-4:])
        self.say(f"Key received: {len(key)} characters, ending in {tail}.", SpeechPriority.DIRECT_REQUEST)
        answer = self._ask_user(f"Describe pictures, stickers and GIFs in every app with {provider.title()}? Only the "
                                "picture is sent, never your whole screen or a password field.", "Kasa AI pictures",
                                choices=["Yes, describe pictures in every app",
                                         "No, only in apps I allow with Kasa plus Shift plus C"])
        self.sr.settings.ai_cloud_for_pictures = answer.lower().startswith("yes")
        self._save_settings_soon()
        where = "in every app" if self.sr.settings.ai_cloud_for_pictures else "only in apps you allow with Kasa plus Shift plus C"
        self._say_after_box(f"{provider.title()} key saved in Windows Credential Manager. "
                            f"Pictures will be described {where}.")

    def _say_after_box(self, words: str) -> None:
        """Said once you are back in your window, so the window's own announcement does not cut it off."""
        time.sleep(0.6)
        self.say(words, SpeechPriority.URGENT_ALERT)

    def _remember_app_mode(self) -> str:
        node = self.sr.place_tracker.get_cursor(CursorKind.FOCUS)
        app = node.app_name if node else ""
        if not app:
            return "No application."
        mode = self.mode if self.mode in ("browse", "focus") else "app"
        self.sr.settings.per_app_mode[app] = mode
        words = {"browse": "browse mode", "focus": "focus mode", "app": "without browse mode"}
        return f"{app} will always start in {words[mode]}."

    def _office_feedback_kind(self, node):
        from ..enterprise.office_action_feedback import APPS
        if node is None:
            return "", ""
        app = (node.app_name or "").casefold().removesuffix(".exe")
        if (app not in APPS or node.is_protected or node.role == Role.PASSWORD_EDIT
                or getattr(self, "secure", False) or self.sr.speech.asleep
                or self._focus_state()[0] or not self._keyboard_focus_is_current()
                or self.mode not in ("app", "focus")):
            return "", ""
        from ..apps.studio_review import credential_label
        if credential_label(node.name or ""):
            return "", ""
        if node.dialog_title or node.role == Role.DIALOG:
            return app, "control"
        if node.role in (Role.DOCUMENT, Role.CELL, Role.TABLE) or (
                node.role == Role.TEXT and app in ("powerpnt", "onenote", "onenotem", "mspub", "visio")):
            return app, "document"
        if app == "msaccess" and node.role in (Role.EDIT, Role.COMBOBOX):
            return app, "document"
        if node.role == Role.EDIT:
            label = (node.name or "").casefold()
            if app in ("outlook", "olk") and ("message body" in label or label == "body"):
                return app, "document"
            if app not in ("outlook", "olk") and (not label or "document" in label or "slide" in label):
                return app, "document"
        return app, "control"

    def _office_native_observer(self, gesture):
        word = self._word_native_observer(gesture)
        if word:
            return word
        from ..enterprise.office_action_feedback import SHORTCUTS
        node = self._focus_node()
        app, kind = self._office_feedback_kind(node)
        if not app:
            return None
        if kind == "document":
            operation = SHORTCUTS[app].get(gesture)
            if operation:
                return f"office_feedback:{app}:{operation}"
        elif node.dialog_title and node.role == Role.BUTTON and gesture in ("enter", "space"):
            if (node.name or "").strip().casefold().replace("&", "") in ("ok", "apply"):
                return f"office_feedback:{app}:dialog_apply"
        elif gesture in ("enter", "space") or (gesture.startswith("alt+") and not node.dialog_title):
            return f"office_feedback:{app}:ribbon"
        return None

    def _office_feedback_before(self, app, hwnd, revision, epoch):
        cache = getattr(self, "_office_feedback_cache", None)
        if (cache and cache[:3] == (app, hwnd, revision) and cache[4] == epoch
                and time.monotonic() - cache[5] <= 2.5):
            return cache[3]
        return None

    def _office_feedback_tick(self, node, hwnd):
        app, kind = self._office_feedback_kind(node)
        old = getattr(self, "_office_feedback_focus", ("", "", 0))
        self._office_feedback_focus = (app, kind, hwnd)
        now = time.monotonic()
        revision = getattr(self, "_word_revision", 0)
        epoch = getattr(self, "_keyboard_profile_epoch", 0)
        cache = getattr(self, "_office_feedback_cache", None)
        if not app:
            self._office_feedback_cache = self._office_feedback_origin = None
            self._office_feedback_applied = False
            return
        if old[0] != app:
            self._office_feedback_cache = self._office_feedback_origin = None
            self._office_feedback_applied = False
            cache = None
        if kind == "control":
            if old[0] == app and old[1] == "document":
                self._office_feedback_origin = (cache if cache and cache[:2] == (app, old[2])
                                                and cache[4] == epoch and now - cache[5] <= 2.5 else None)
            return
        if old[0] == app and old[1] == "control":
            origin = getattr(self, "_office_feedback_origin", None)
            applied = getattr(self, "_office_feedback_applied", False)
            self._office_feedback_origin = None
            self._office_feedback_applied = False
            if (origin and origin[:2] == (app, hwnd) and origin[4] == epoch
                    and now - origin[5] <= 120):
                self._office_feedback_request(app, "dialog_apply" if applied else "ribbon", hwnd,
                                              revision, epoch, origin[3], 0)
                return
        if now - getattr(self, "_last_key_time", 0.0) < .18:
            return
        if cache and cache[:3] == (app, hwnd, revision) and cache[4] == epoch and now-cache[5] < 1.8:
            return
        if now - getattr(self, "_office_feedback_refresh", 0.0) < .65:
            return
        self._office_feedback_refresh = now
        self._office_feedback_request(app, "baseline", hwnd, revision, epoch, None, 0)

    def _office_feedback_invoke(self, pid):
        app, kind = self._office_feedback_kind(self._focus_node())
        if not app or not pid or pid != self._foreground_pid():
            return
        if time.monotonic() - getattr(self, "_office_feedback_last_action", 0.0) < .55:
            return
        from .winevents import foreground_window
        hwnd = foreground_window()
        revision = getattr(self, "_word_revision", 0)
        epoch = getattr(self, "_keyboard_profile_epoch", 0)
        before = self._office_feedback_before(app, hwnd, revision, epoch)
        origin = getattr(self, "_office_feedback_origin", None)
        if before is None and origin and origin[:2] == (app, hwnd) and origin[4] == epoch and time.monotonic()-origin[5] <= 120:
            before = origin[3]
        if before is not None:
            self._commands.put((None, ("office_feedback", app, "ribbon", hwnd, revision, epoch, before, 0,
                                       getattr(self, "_key_event_sequence", 0), time.monotonic())))
            self._wake.set()

    def _office_feedback_request(self, app, operation, hwnd, revision, epoch, before, clip_before,
                                 key_sequence=None, received=None):
        from .winevents import foreground_window
        from ..enterprise.office_action_feedback import native_snapshot, uia_snapshot, confirmation
        from ..enterprise.word_feedback import LatestWork
        deadline = (received if received is not None else time.monotonic()) + 2.8
        pid = self._foreground_pid()
        def valid():
            try:
                current, kind = self._office_feedback_kind(self._focus_node())
                return (time.monotonic() < deadline and not self._stop.is_set()
                        and hwnd and hwnd == foreground_window() and pid == self._foreground_pid()
                        and current == app and (kind == "document" or operation in ("ribbon", "dialog_apply"))
                        and revision == getattr(self, "_word_revision", 0)
                        and epoch == getattr(self, "_keyboard_profile_epoch", 0)
                        and (key_sequence is None or key_sequence == getattr(self, "_key_event_sequence", 0)))
            except Exception:
                return False
        if not valid():
            return

        def run():
            initialized = False
            try:
                if operation != "baseline":
                    time.sleep(.18)
                if not valid():
                    return
                import pythoncom
                pythoncom.CoInitializeEx(pythoncom.COINIT_MULTITHREADED)
                initialized = True
                after = native_snapshot(app, hwnd, valid)
                if not valid():
                    return
                if (after is None or (operation in ("bold", "italic", "underline", "alignment", "font size")
                                      and operation not in after.facts)) and operation != "dialog_apply":
                    fallback = uia_snapshot(app, hwnd, pid, valid)
                    if fallback is not None:
                        after = fallback
                if not valid():
                    return
                words = confirmation(operation, after, before, clip_before,
                                     clipboard_sequence() if clip_before else 0)
                if after is not None and after.source != "uia_control":
                    self._office_feedback_cache = (app, hwnd, revision, after, epoch, time.monotonic())
                if words and after is not None and after.source == "native" and operation in ("ribbon", "dialog_apply") and self._office_feedback_kind(self._focus_node())[1] == "control":
                    self._office_feedback_origin = self._office_feedback_cache
                    self._office_feedback_applied = False
                if not words or not valid():
                    return
                prior = getattr(self, "_office_feedback_spoken", ("", -1))
                note = getattr(self, "_last_note", ("", 0.0))
                if prior == (words, revision) or (note[0].strip(".").casefold() == words.strip(".").casefold()
                                                   and time.monotonic()-note[1] < .8):
                    return
                self._office_feedback_spoken = (words, revision)
                if valid():
                    self.say(words, SpeechPriority.KEYBOARD_NAV, app=app)
            except Exception:
                pass
            finally:
                if initialized:
                    pythoncom.CoUninitialize()

        self.__dict__.setdefault("_office_feedback_worker", LatestWork()).offer(
            run, priority=0 if operation == "baseline" else 1)


    def _word_kind(self, node):
        """Cached focus only: don't confuse Font dialog or ribbon edits with document text."""
        if (node is None or node.app_name.casefold().removesuffix(".exe") != "winword"
                or node.is_protected or node.role == Role.PASSWORD_EDIT
                or getattr(self, "secure", False) or self.sr.speech.asleep
                or self._focus_state()[0] or not self._keyboard_focus_is_current()
                or self.mode not in ("app", "focus")):
            return ""
        if node.dialog_title or node.role == Role.DIALOG:
            return "control"
        if node.role in (Role.DOCUMENT, Role.CELL, Role.TEXT) or (
                node.role == Role.EDIT and ("_ww" in (node.class_name or "").casefold()
                                            or not (node.name or node.automation_id))):
            return "document"
        return "control"

    def _word_native_observer(self, gesture):
        # Hook-side: cached focus only; no COM or UIA here.
        from ..enterprise.word_feedback import SHORTCUTS
        node = self._focus_node()
        kind = self._word_kind(node)
        if not kind:
            return None
        if kind == "document":
            operation = SHORTCUTS.get(gesture)
            if gesture in ("backspace", "shift+backspace"):
                cache = getattr(self, "_word_cache", None)
                # Simple Backspace is already announced by typing echo. A selected block is not.
                if (cache and cache[1] == getattr(self, "_word_revision", 0)
                        and cache[3].selected and time.monotonic() - cache[2] < 2.5):
                    operation = "delete"
            if operation:
                return "word_feedback:" + operation
        else:
            if gesture in ("enter", "space") and node.dialog_title and node.role == Role.BUTTON:
                label = (node.name or "").strip().casefold().replace("&", "")
                if label in ("ok", "apply"):
                    return "word_feedback:dialog_apply"
            if gesture in ("enter", "space") or (gesture.startswith("alt+") and not node.dialog_title):
                return "word_feedback:ribbon"
        # Unhandled native shortcuts can change Word too. Invalidate the pre-key baseline,
        # without announcing ordinary typing or swallowing any native key.
        return "word_feedback:activity" if ("+" in gesture or kind == "control") else None

    def _word_before(self, hwnd, revision, profile_epoch):
        cache = getattr(self, "_word_cache", None)
        if (cache and cache[0] == hwnd and cache[1] == revision and cache[4] == profile_epoch
                and time.monotonic() - cache[2] <= 2.5):
            return cache[3]
        return None

    def _word_worker(self):
        from ..enterprise.word_feedback import LatestWork
        # Only the focus or dispatcher thread requests this; setdefault shares one worker.
        return self.__dict__.setdefault("_word_feedback_worker", LatestWork())

    def _word_focus_tick(self, node, hwnd):
        """Warm a bounded baseline off the UIA thread; observe dialog/ribbon return."""
        if node is None:
            if (getattr(self, "secure", False) or getattr(getattr(self.sr, "security", None), "private_mode", False)
                    or getattr(getattr(self.sr, "speech", None), "asleep", False)):
                self._word_cache = self._word_control_origin = None
            return  # transient provider gap during modal transition
        kind = self._word_kind(node)
        old = getattr(self, "_word_focus_context", ("", 0))
        self._word_focus_context = (kind, hwnd)
        revision = getattr(self, "_word_revision", 0)
        epoch = getattr(self, "_keyboard_profile_epoch", 0)
        now = time.monotonic()
        if not kind:
            self._word_cache = self._word_control_origin = None
            self._word_dialog_apply = False
            return
        if kind == "control":
            if old[0] == "document":
                cached = getattr(self, "_word_cache", None)
                self._word_control_origin = (cached if cached and cached[0] == old[1]
                                             and cached[4] == epoch and now - cached[2] <= 3 else None)
            return
        if old[0] == "control":
            origin = getattr(self, "_word_control_origin", None)
            self._word_control_origin = None
            applied = getattr(self, "_word_dialog_apply", False)
            self._word_dialog_apply = False
            if (origin and origin[0] == hwnd and origin[4] == epoch
                    and time.monotonic() - origin[2] <= 120):
                # The same document returned from the ribbon/dialog, including mouse activation.
                self._word_feedback_request("dialog_apply" if applied else "ribbon",
                                            hwnd, revision, epoch, origin[3], 0)
                return
        if old[1] != hwnd:
            self._word_cache = None
        if now - getattr(self, "_last_key_time", 0.0) < 0.18:
            return
        cache = getattr(self, "_word_cache", None)
        if cache and cache[0] == hwnd and cache[1] == revision and cache[4] == epoch and cache[3].complete and now - cache[2] < 1.8:
            return
        if now - getattr(self, "_word_refresh_at", 0.0) < 0.65:
            return
        self._word_refresh_at = now
        self._word_feedback_request("baseline", hwnd, revision, epoch, None, 0)

    def _word_invoke_event(self, pid):
        """An actual UIA Invoke event (mouse or native keyboard ribbon action)."""
        self._office_feedback_invoke(pid)
        if not pid or not self._word_kind(self._focus_node()) or pid != self._foreground_pid():
            return
        if time.monotonic() - getattr(self, "_word_last_action_at", 0.0) < 0.55:
            return  # observed keyboard action already owns this announcement
        from .winevents import foreground_window
        hwnd = foreground_window()
        revision = getattr(self, "_word_revision", 0)
        epoch = getattr(self, "_keyboard_profile_epoch", 0)
        before = self._word_before(hwnd, revision, epoch)
        if before is None:
            origin = getattr(self, "_word_control_origin", None)
            if (origin and origin[0] == hwnd and origin[4] == epoch
                    and time.monotonic() - origin[2] <= 120):
                before = origin[3]
        if before is not None:
            self._commands.put((None, ("word_feedback", "ribbon", hwnd, revision, epoch, before, 0,
                                       getattr(self, "_key_event_sequence", 0), time.monotonic())))
            self._wake.set()

    def _word_feedback_request(self, operation, hwnd, revision, epoch, before, clip_before,
                               key_sequence=None, received=None):
        from .winevents import foreground_window
        from ..enterprise.word_feedback import (read_word_snapshot, confirmation, FACT_GROUPS,
                                               FONT_FACTS, PARAGRAPH_FACTS, STYLE_FACTS)
        # Native commands are observed after delivery. Single flight + latest pending job
        # handles rapid repeated keys without a backlog, or blocking typing/speech/UIA.
        deadline = (received if received is not None else time.monotonic()) + (3.0 if operation in ("ribbon", "dialog_apply") else 2.4)

        def valid():
            try:
                kind = self._word_kind(self._focus_node())
                return (time.monotonic() < deadline and not self._stop.is_set()
                        and hwnd and hwnd == foreground_window()
                        and (kind == "document" or (kind == "control" and operation in ("ribbon", "dialog_apply")))
                        and revision == getattr(self, "_word_revision", 0)
                        and (key_sequence is None or key_sequence == getattr(self, "_key_event_sequence", 0))
                        and epoch == getattr(self, "_keyboard_profile_epoch", 0))
            except Exception:
                return False

        if not valid():
            return

        def run():
            initialized = False
            try:
                if operation != "baseline":
                    time.sleep(0.16)
                if not valid():
                    return
                cached = getattr(self, "_word_cache", None)
                if (operation == "baseline" and cached and cached[0] == hwnd
                        and cached[1] == revision and cached[4] == epoch
                        and cached[3].complete and time.monotonic() - cached[2] < 0.5):
                    return
                import pythoncom
                pythoncom.CoInitialize()
                initialized = True
                # Direct format commands need only their requested facts. Full baselines
                # are refreshed off-thread after the action, not before speaking it.
                only = (FONT_FACTS if operation == "character_format" else
                        PARAGRAPH_FACTS if operation == "paragraph_format" else
                        STYLE_FACTS if operation == "style" else
                        {operation} if operation in FACT_GROUPS else
                        () if operation in ("copy", "save") else None)
                after = read_word_snapshot(hwnd, valid=valid, before=before, only=only)
                if not valid():
                    return
                if after is None:
                    if operation not in ("baseline", "ribbon", "dialog_apply"):
                        self.say(operation.replace("_", " ").capitalize() + " result not confirmed.",
                                 SpeechPriority.KEYBOARD_NAV, app="winword")
                    return
                if before is not None and operation not in ("baseline", "save"):
                    if before.document != after.document:
                        return
                    if (operation in FACT_GROUPS or operation in ("character_format", "paragraph_format")) and (
                            before.selection is not None and after.selection is not None
                            and before.selection != after.selection):
                        return  # selection moved before the response; avoid reporting another location's format
                words = confirmation(operation, after, before=before, clipboard_before=clip_before,
                                     clipboard_after=clipboard_sequence() if clip_before else 0)
                if not valid():
                    return
                self._word_cache = (hwnd, revision, time.monotonic(), after, epoch)
                # Keep a dialog/ribbon origin current after a verified activation to avoid
                # announcing the same setting again when returning to document text.
                if operation in ("ribbon", "dialog_apply") and words and self._word_kind(self._focus_node()) == "control":
                    self._word_control_origin = self._word_cache
                    self._word_dialog_apply = False
                if operation == "baseline" or not words:
                    return
                previous_words = getattr(self, "_word_last_spoken", ("", 0, -1))
                note = getattr(self, "_last_note", ("", 0.0))
                normalize = lambda value: value.strip().rstrip(".").casefold()
                if (previous_words[2] == revision and previous_words[0] == words
                        or (normalize(note[0]) == normalize(words) and time.monotonic() - note[1] < 0.8)):
                    return
                if valid():
                    self._word_last_spoken = (words, time.monotonic(), revision)
                    self.say(words, SpeechPriority.KEYBOARD_NAV, app="winword")
                if not after.complete and valid() and self._word_kind(self._focus_node()) == "document":
                    # The spoken result did not wait for a full snapshot. Warm one now,
                    # unless a newer native action has already claimed the pending slot.
                    self._word_feedback_request("baseline", hwnd, revision, epoch, None, 0)
            except Exception:
                pass
            finally:
                if initialized:
                    pythoncom.CoUninitialize()

        self._word_worker().offer(run, priority=0 if operation == "baseline" else 1)

    def _office_context_request(self) -> str:
        node = self._focus_node()
        if (node is None or self._focus_state()[0] or not self._keyboard_focus_is_current()
                or getattr(self, "secure", False) or self.sr.speech.asleep):
            return "Office context is unavailable here."
        app = node.app_name.casefold().removesuffix(".exe")
        if app not in ("excel", "msaccess", "winword"):
            return "Open an Excel cell, Access field, or Word document first."
        if app == "winword" and node.role not in (Role.DOCUMENT, Role.EDIT, Role.TEXT, Role.CELL):
            return "Move to the Word document text first."
        from .winevents import foreground_window
        lock = self.__dict__.setdefault("_office_context_lock", threading.Lock())
        if not lock.acquire(blocking=False):
            return "Office context is still busy. Wait for the current request."
        hwnd = foreground_window()
        sequence = getattr(self, "_key_event_sequence", 0)
        epoch = getattr(self, "_keyboard_profile_epoch", 0)
        from ..apps.studio_review import ReviewDeadline
        deadline = time.monotonic() + 4.0
        attempt = ReviewDeadline(deadline, lambda ok, reason: self._watch_health().record(
            "office_context_" + app, ok, reason), clock=time.monotonic)

        def current():
            try:
                return (not self._stop.is_set() and self._focus_node() is node
                        and not self._focus_state()[0] and self._keyboard_focus_is_current()
                        and hwnd == foreground_window() and not getattr(self, "secure", False)
                        and not self.sr.speech.asleep and sequence == getattr(self, "_key_event_sequence", 0)
                        and epoch == getattr(self, "_keyboard_profile_epoch", 0))
            except Exception:
                return False

        def valid():
            return current() and not attempt.expired and time.monotonic() < deadline

        def report_timeout():
            if attempt.check() and current():
                self.say("Office did not respond in time. Kasa will not start another request until this one returns.")

        def run():
            initialized = False
            outcome, reason = None, ""
            try:
                if not valid():
                    return
                import pythoncom
                from ..enterprise.office_com import office_context
                pythoncom.CoInitialize()
                initialized = True
                if not valid():
                    return
                words = office_context(app, expected_hwnd=hwnd, include_display=app == "msaccess", valid=valid)
                if valid():
                    outcome = True
                    self.say(words, SpeechPriority.DIRECT_REQUEST)
            except Exception as exc:
                outcome, reason = False, type(exc).__name__
                if valid():
                    self.say("Office context is unavailable. Use Tab or screen recognition.")
            finally:
                try:
                    if initialized:
                        pythoncom.CoUninitialize()
                finally:
                    try:
                        report_timeout()
                        attempt.finish(outcome, reason)
                    finally:
                        self._office_context_timeout = None
                        lock.release()

        try:
            self._office_context_timeout = report_timeout
            threading.Thread(target=run, name="kasa-office-context", daemon=True).start()
        except Exception:
            self._office_context_timeout = None
            lock.release()
            return "Office context could not start."
        return ""

    def _office_header_registry(self):
        from ..enterprise.office_headers import OfficeHeaders
        if not hasattr(self, "_office_headers"):
            self._office_headers = OfficeHeaders()
        return self._office_headers

    def _office_cell_app(self, node) -> str:
        if node is None or node.is_protected or self._focus_state()[0] or not self._keyboard_focus_is_current():
            return ""
        app = node.app_name.casefold().removesuffix(".exe")
        if app == "excel" and node.role == Role.CELL:
            return app
        if app == "winword" and node.role in (Role.DOCUMENT, Role.EDIT, Role.CELL, Role.TEXT):
            return app
        return ""

    def _office_table_request(self, operation: str, direct=False) -> str:
        if self.mode not in ("app", "focus"):
            return "Not in a table."
        node = self._focus_node()
        app = self._office_cell_app(node)
        if not app:
            return "Not in a table."
        from .winevents import foreground_window
        hwnd = foreground_window()
        seq = getattr(self, "_key_event_sequence", 0)
        epoch = getattr(self, "_office_table_epoch", 0)
        self._uia_requests.put((hwnd, ("office_table", app, operation, node.window_title, seq, epoch, direct), None))
        self._wake.set()
        return ""

    def _office_table_now(self, app, operation, title, seq, epoch, direct, hwnd):
        from .winevents import foreground_window
        from ..enterprise.office_tables import office_table_command
        def valid():
            node = self._focus_node()
            return (hwnd == foreground_window() and node is not None and node.window_title == title
                    and self._office_cell_app(node) == app
                    and (epoch == getattr(self, "_office_table_epoch", 0) if direct
                         else seq == getattr(self, "_key_event_sequence", 0)))
        if not valid():
            return
        words = office_table_command(app, hwnd, operation, guard=valid, headers=self._office_header_registry())
        if words and valid() and seq == getattr(self, "_key_event_sequence", 0):
            self.say(words, SpeechPriority.KEYBOARD_NAV)

    def _office_header_request(self, axis: str) -> str:
        node = self._focus_node()
        app = self._office_cell_app(node)
        if not app:
            return "Move to an Excel cell or Word table cell first."
        clear = self._twice("office_header:" + app + ":" + axis)
        self._request("office_header", app, axis, clear, node.runtime_id, getattr(self, "_key_event_sequence", 0))
        return ""

    def _office_header_now(self, app, axis, clear, runtime_id, seq, hwnd) -> None:
        from .winevents import foreground_window
        from ..enterprise.office_com import office_cell_context
        def valid():
            node = self._focus_node()
            return (hwnd == foreground_window() and seq == getattr(self, "_key_event_sequence", 0)
                    and node is not None and node.runtime_id == runtime_id and self._office_cell_app(node) == app)
        if not valid():
            return
        ctx = office_cell_context(app, hwnd)
        if not valid():
            return
        if ctx is None:
            self.say("The active Office table cell is unavailable.", SpeechPriority.DIRECT_REQUEST)
            return
        self._office_header_registry().configure(ctx, axis, clear)
        self._word_last_header_cell = None
        self.say(f"{axis.capitalize()} headers cleared." if clear else
                 f"{axis.capitalize()} headers set at row {ctx.row}, column {ctx.column}.",
                 SpeechPriority.DIRECT_REQUEST)

    def _word_header_context(self, hwnd) -> str:
        from ..enterprise.office_com import office_cell_context
        store = self._office_header_registry()
        if not store.has_app("winword") or self._focus_state()[0]:
            return ""
        from .winevents import foreground_window
        if hwnd != foreground_window():
            return ""
        ctx = office_cell_context("winword", hwnd)
        if hwnd != foreground_window() or self._focus_state()[0]:
            return ""
        if ctx is None:
            self._word_last_header_cell = None
            return ""
        key = (ctx.key, ctx.row, ctx.column)
        if key == getattr(self, "_word_last_header_cell", None):
            return ""
        self._word_last_header_cell = key
        return ", ".join(store.labels(ctx))

    def _excel_formula(self) -> str:
        node = self._focus_node()
        if self._office_cell_app(node) != "excel":
            return "Move to an Excel cell first."
        self._request("office_formula", node.runtime_id, getattr(self, "_key_event_sequence", 0))
        return ""

    def _office_formula_now(self, runtime_id, seq, hwnd) -> None:
        from .winevents import foreground_window
        from ..enterprise.office_com import excel_formula
        def valid():
            node = self._focus_node()
            return (hwnd == foreground_window() and seq == getattr(self, "_key_event_sequence", 0)
                    and node is not None and node.runtime_id == runtime_id and self._office_cell_app(node) == "excel")
        if valid():
            words = excel_formula(expected_hwnd=hwnd)
            if valid():
                self.say(words, SpeechPriority.DIRECT_REQUEST)

    def _handle_browse(self, cmd: str, sequence=None) -> None:
        """Move on every key, but do not speak superseded navigation answers."""
        key = cmd.split("+")[-1]
        coalesce = (sequence is not None and self.mode in ("browse", "ocr")
                    and (key in ("up", "down", "left", "right", "home", "end", "top", "bottom", "pageup", "pagedown")
                         or cmd.startswith(("cell_", "table_move_")))
                    and self.sr.settings.interrupt_on_navigation)
        def say(words, priority=SpeechPriority.KEYBOARD_NAV):
            if not coalesce or sequence == getattr(self, "_key_event_sequence", 0):
                self.say(words, priority)
        if self.mode == "math":
            if not self._math_review_valid():
                self._math_exit(False)
                return
            words, closes = self._math_review.key(cmd)
            if closes:
                self._math_exit()
            if words and (closes or self._math_review_valid()):
                say(words, SpeechPriority.KEYBOARD_NAV)
            return
        if self.mode == "elements":
            self._elements_key(cmd)
            return
        if self.mode == "pick":
            pick = self._pick
            scope = getattr(pick, "review_scope", None)
            if callable(scope) and not scope():
                self._close_transient_mode("review context changed")
                say("Control review closed because the window or protection state changed.")
                return
            key = cmd.split("+")[-1]
            if getattr(pick, "explicit_adjustment_confirmation", False) and "+" in cmd and key in ("q", "w", "x", "y"):
                key = cmd  # Modified quick keys must never confirm a write.
            said, closes = pick.key(key)
            if closes:
                self.mode = getattr(self, "_pick_back_mode", "app")
                if callable(scope) and self._pick is pick:
                    self._pick = None
            if said and (not callable(scope) or scope()):
                say(said, SpeechPriority.KEYBOARD_NAV)
            return
        if self.mode == "explore":
            self._request("explore", cmd)
            return
        if cmd in ("find_next", "find_previous"):
            say(self._find_again(cmd == "find_previous"), SpeechPriority.KEYBOARD_NAV)
            return
        if cmd.startswith("table_") and self.mode == "browse" and self._active_profile() == "classic":
            say(self._classic_table_command(cmd), SpeechPriority.KEYBOARD_NAV)
            return
        if cmd == "cell_current":
            say(self._profile_table_cell("current"), SpeechPriority.KEYBOARD_NAV)
            return
        if cmd in ("cell_home", "cell_end", "cell_pageup", "cell_pagedown") and self.buffer is not None:
            item, text = self.buffer.cell_edge({"cell_home": "first column", "cell_end": "last column",
                                                "cell_pageup": "first row", "cell_pagedown": "last row"}[cmd])
            if item is not None:
                self._request("scroll", item)
            say(text, SpeechPriority.KEYBOARD_NAV)
            return
        if cmd.startswith("cell_") and self.buffer is not None:
            d = {"cell_up": (-1, 0), "cell_down": (1, 0), "cell_left": (0, -1), "cell_right": (0, 1)}[cmd]
            item, text = self.buffer.move_cell(*d)
            if item is not None:
                self._request("scroll", item)
            say(text, SpeechPriority.KEYBOARD_NAV)
            return
        if cmd == "escape" and self.mode == "ocr":
            self._leave_ocr()
            say("OCR finished.", SpeechPriority.KEYBOARD_NAV)
            return
        if cmd in ("enter", "space") and self.mode == "ocr":
            if self.buffer is not None and self.buffer is getattr(self, "_ocr_remote_buffer", None):
                say("Remote screen recognition is read only. Escape returns to the remote session.",
                    SpeechPriority.KEYBOARD_NAV)
                return
            item = self.buffer.current if self.buffer else None
            if item is not None and item.handle:
                from ..vision_comm.windows_ocr import click_at, foreground_window_rect
                captured_buffer, target = getattr(self, "_ocr_capture", (None, None))
                if captured_buffer is not self.buffer or foreground_window_rect() != target or self._focus_state()[0]:
                    say("The window changed. Run screen recognition again before activating anything.",
                             SpeechPriority.KEYBOARD_NAV)
                    return
                self._leave_ocr()
                click_at(*item.handle)
                say(f"Clicked {item.name}", SpeechPriority.KEYBOARD_NAV)
            return
        if cmd == "escape":
            self.mode = "browse"
            self._typing_field = False  # you chose to leave the text box
            self._page_changed = time.monotonic()  # you typed or sent something: the page has changed
            self._request("rebuild_sync")
            self._announce_input_mode(False, explicit=True)
            return
        b = self.buffer
        if b is None or not b.items:
            self._request("refresh")
            say("Page is still loading.", SpeechPriority.KEYBOARD_NAV)
            return
        if self.mode == "browse" and self._active_profile() == "classic":
            if cmd == "j":
                words = self._classic_jump_line_request()
                if words:
                    say(words, SpeechPriority.KEYBOARD_NAV)
                return
            if cmd in ("marker_set", "marker_manage", "marker_return", "k", "shift+k", "7", "8", "9", "0",
                       "shift+7", "shift+8", "shift+9", "shift+0"):
                say(self._classic_marker_command(cmd), SpeechPriority.KEYBOARD_NAV)
                return
        caret = self._browse_caret(b)
        if cmd == "select_all":
            caret.select_all()
            b.index, self._char_pos = caret.pos
            from ..core.typing_echo import describe_selection
            say(describe_selection(None, caret.selected_text(), False) or "Nothing selected.",
                     SpeechPriority.KEYBOARD_NAV)
            return
        if cmd == "copy":
            words = caret.selected_text()
            if not words:
                say("Nothing selected.", SpeechPriority.KEYBOARD_NAV)
            elif set_clipboard_text(words):
                lines = words.rstrip("\n").count("\n") + 1
                say(f"Copied, {lines} lines." if lines > 1 else "Copied.", SpeechPriority.KEYBOARD_NAV)
            else:
                say("Could not copy. The selection is still available.", SpeechPriority.KEYBOARD_NAV)
            return
        changed = getattr(self, "_page_changed", 0.0)
        if self.mode == "browse" and not caret.selecting and changed > b.built_at and time.monotonic() - b.built_at > 2.5 and not getattr(self, "_rebuilding", False):
            # The page changed by itself (a new chat message, a reply streaming in, the text box emptied after
            # sending). Read it again, keep your place, then move, as NVDA updates its copy of a live page.
            # Move at once on the copy you have and refresh it in the background, keeping your place, as NVDA
            # does. Rebuilding first delayed every arrow key by about half a second on live pages (Claude while
            # a reply streams in: 291 items in 500 ms, on each key).
            self._rebuilding = True
            self._request("refresh_bg")
        mods = set(cmd.split("+")[:-1])
        shift = "shift" in mods
        key = cmd.split("+")[-1]
        if self.mode == "ocr" and key == "u" and mods in (set(), {"shift"}):
            from ..vision_comm.handwriting import find_uncertain_line
            index = find_uncertain_line(b.items, b.index, backwards=shift)
            if index is None:
                say("No more uncertain or unreadable lines.", SpeechPriority.KEYBOARD_NAV)
            else:
                b.index = index
                say(b.current.speech(), SpeechPriority.KEYBOARD_NAV)
            return
        item, text = None, ""
        if mods & {"ctrl", "shift"} and key in ("left", "right", "up", "down", "home", "end"):
            self._caret_move(b, caret, key, "ctrl" in mods, shift, announce=say)
            return
        caret.anchor = None
        if key in ("down", "up", "pagedown", "pageup"):
            before = b.index
            item, text = b.move({"down": 1, "up": -1, "pagedown": 10, "pageup": -10}[key])
            lo, hi = sorted((before, b.index))
            passed = [b.items[j].kind for j in range(lo + 1, hi) if b.items[j].kind in ("edit", "combo box", "spin button", "slider")]
            if b.items and key in ("down", "up") and (passed or (item is not None and item.kind in ("edit", "combo box", "spin button", "slider"))):
                self.log(f"browse move {key}: to {item.kind if item else '-'} line {b.items[b.index].line}, "
                         f"passed fields={passed}")
            if item is None and key in ("down", "pagedown") and self.mode == "browse":
                # The end of Kasa's copy is not always the end of the page: a chat or feed adds messages as you
                # go, and a page read while loading was cut short (owner, 25 December: "Bottom" in the middle of
                # a chat). Read the page again first, once, and carry on if more appeared.
                mark = (b.title, len(b.items), b.index)
                if getattr(self, "_bottom_check", None) != mark and not getattr(self, "_rebuilding", False):
                    self._bottom_check = mark
                    self._rebuilding = True
                    self._request("rebuild_move", cmd)
                    return
                self._request("refresh_more")  # feeds load more posts as the page scrolls
        elif key == "top":
            item, text = b.top()
        elif key == "bottom":
            item, text = b.bottom()
        elif key in ("left", "right"):
            self._caret_move(b, caret, key, False, False, announce=say)
            return
        elif key in ("home", "end"):
            self._caret_move(b, caret, key, False, False, announce=say)
            return
        elif key in ("enter", "space"):
            self._request("activate", b.line_action_item())  # on a line with one link: that link
            return
        elif key == "f8":
            # JAWS's Select element: the whole element you are on, ready to paste (Kasa copies it).
            current = b.current
            self._copy_text((current.name or current.value or "") if current is not None else "")
            return
        elif len(key) == 1:
            item, text = b.quick_nav(key, backwards=shift)
        if item is not None:
            self._char_pos = -1
            caret.place(b.index, 0)
            if item.kind == "graphic" and self.mode == "browse" and item.handle is not None:
                node = self._focus_node()
                self._describe_image_later(item.key, item.name, None, node.app_name if node else "",
                                           False, element=item.handle, delay=0.35)
            hint = hint_for(item)
            text = f"{text}. {hint}" if hint else text
            if self.mode == "browse":
                self._request("scroll", item)
                if b.index >= len(b.items) - 3:
                    self._request("refresh_more")
        if text:
            say(text, SpeechPriority.KEYBOARD_NAV)

    def _process_uia_requests(self, reader) -> None:
        """Runs on the focus thread, which owns UI Automation."""
        from .winevents import foreground_window

        scroll_item = None
        batch_hwnd = foreground_window()
        deadline = time.monotonic() + 0.06
        for index in range(8):
            # A single provider call can take seconds. Do not compound that delay
            # by running seven more before looking at the user's new focus.
            if index and (time.monotonic() >= deadline or foreground_window() != batch_hwnd):
                break
            try:
                hwnd, req, source_buffer = self._uia_requests.get_nowait()
            except queue.Empty:
                break
            op = req[0]
            page_ops = ("scroll", "activate", "hover_browse", "refresh", "refresh_more", "refresh_bg", "rebuild_move", "rebuild_sync", "sync")
            if hwnd != foreground_window() or (op in page_ops and (
                    source_buffer is not getattr(self, "buffer", None) or self._browser_transition_active())):
                if op in ("refresh_bg", "rebuild_move", "rebuild_sync"):
                    self._rebuilding = False
                if op == "activate" and hwnd == foreground_window():  # another app in front: drop it
                    # Enter on a field or link while Kasa was reading the page again: it used to be dropped in
                    # silence, so Enter "did nothing" (owner, 25 December: four Enters on a box, no focus mode).
                    # Press the same item in the fresh copy of the page, or say so.
                    why = "page re-read" if source_buffer is not getattr(self, "buffer", None) else "page loading"
                    if hasattr(self, "log"):
                        self.log(f"browse activate deferred: {why}")
                    self._activate_again(req[1], hwnd)
                continue
            try:
                if op == "scroll":
                    scroll_item = hwnd, req[1], source_buffer
                elif op == "tab_list":
                    self._tab_list(reader)
                elif op == "formatting":
                    said = reader.formatting_at_caret()
                    if hwnd == foreground_window():
                        self.say(said or "No text with formatting here.", SpeechPriority.DIRECT_REQUEST)
                elif op == "select_tab":
                    self._select_tab(req[1])
                elif op == "activate":
                    self._activate(reader, req[1])
                elif op == "wa_back":
                    if self._wa_back_to_messages(reader, req[1]):
                        self.log("whatsapp: arrow did not move focus; Kasa moved to the next message")
                elif op == "hover_browse":
                    self._hover_browse_now(reader, source_buffer, req[1], hwnd, req[2])
                elif op == "voice_activate":
                    self._assistant_activate_now(reader, *req[1:])
                elif op == "refresh_bg":
                    self._start_background_rebuild(reader)
                elif op == "refresh_more":
                    if not getattr(self, "_bg_rebuild_running", False):
                        self._rebuilding = True
                        self._start_background_rebuild(reader, announce_new=True)
                elif op == "refresh":
                    self._rebuild(reader, keep_position=True)
                elif op in ("rebuild_move", "rebuild_sync"):
                    try:
                        if self.buffer is not None and self.mode in ("browse", "focus"):
                            self._rebuild(reader, keep_position=True)
                    finally:
                        self._rebuilding = False
                    if op == "rebuild_move":
                        self._handle_browse(req[1])
                    else:
                        _, el = reader.web_document_for_focus()
                        if el is not None and self.buffer is not None:
                            self.buffer.sync_to_key(reader.runtime_key(el))
                elif op == "sync":
                    _, el = reader.web_document_for_focus()
                    if el is not None and self.buffer is not None:
                        self.buffer.sync_to_key(reader.runtime_key(el))
                elif op == "explore_start":
                    self._explore_start(reader)
                elif op == "touch_cursor":
                    self._classic_touch_cursor_now(reader, hwnd)
                elif op == "explore_say":
                    if getattr(self, "_explore_el", None) is not None:
                        self.say(reader.describe(self._explore_el), SpeechPriority.DIRECT_REQUEST)
                elif op == "explore":
                    self._explore_key(reader, req[1])
                elif op == "restrict_review":
                    self._classic_restrict_review_now(reader, hwnd)
                elif op == "navigator":
                    self._navigator_key(reader, req[1])
                elif op == "navigator_flat":
                    self._navigator_flat(reader, req[1])
                elif op == "navigator_mouse":
                    self._navigator_mouse(reader)
                elif op == "navigator_focus":
                    self._navigator_focus(reader)
                elif op == "navigator_report":
                    self._navigator_start(reader)
                    el = getattr(self, "_explore_el", None)
                    self.say(reader.describe(el) if el is not None else "Nothing to explore.", SpeechPriority.DIRECT_REQUEST)
                elif op == "navigator_to_focus":
                    self._navigator_to_focus(reader)
                elif op == "mouse_to_navigator":
                    self._mouse_to_navigator(reader)
                elif op == "classic_pc_to_review":
                    self._classic_pc_to_review(reader)
                elif op == "classic_review_to_pc":
                    self._classic_review_to_pc(reader)
                elif op == "classic_sentence":
                    if not self._focus_state()[0]:
                        text = reader.review_sentence(req[1])
                        self.say(text or "No sentence available.", SpeechPriority.KEYBOARD_NAV)
                elif op == "navigator_review_range":
                    if not self._focus_state()[0]:
                        self._navigator_start(reader)
                        target = getattr(self, "_explore_el", None)
                        message, copied = reader.navigator_review_range(req[1], element=target)
                        if copied is not None:
                            self._copy_text(copied)
                        elif message:
                            self.say(message, SpeechPriority.DIRECT_REQUEST)
                elif op == "review":
                    self._review_now(reader, *req[1:])
                elif op == "profile_control":
                    self._profile_control_now(reader, *req[1:], source_buffer, hwnd)
                elif op == "reaper_dialog":
                    self._reaper_dialog_now(reader, *req[1:], hwnd)
                elif op == "reader_info":
                    self._reader_info_now(reader, req[1])
                elif op == "read_window":
                    self._read_window(reader)
                elif op == "refresh_focus":
                    node = reader.focused_node()
                    if hwnd == foreground_window():
                        self.say(node.to_summary() if node is not None else "No focused control.", SpeechPriority.DIRECT_REQUEST)
                elif op == "state_check":
                    self._state_check(reader, req[1])
                elif op == "browse_check_state":
                    _, buffer, item, request, *rest = req
                    if (self.buffer is buffer and buffer is not None and self.mode == "browse"
                            and self._check_request == request and buffer.line_action_item() is item):
                        self._browse_check_state(reader, item, rest[0] if rest else 0)
                elif op == "mouse_key":
                    self._mouse_key(reader, req[1])
                elif op == "mouse_point":
                    self._mouse_point(reader, req[1], req[2])
                elif op == "copy_object":
                    self._copy_text(reader.element_text(req[1]) if req[1] is not None else "")
                elif op == "edit_selection":
                    self._read_edit_selection_now(reader, req[1])
                elif op == "read_unit":
                    self._read_unit_now(reader, req[1], req[2])
                elif op == "office_table":
                    self._office_table_now(*req[1:], hwnd)
                elif op == "office_header":
                    self._office_header_now(*req[1:], hwnd)
                elif op == "office_formula":
                    self._office_formula_now(*req[1:], hwnd)
                elif op == "say_all_review_object":
                    if not self._focus_state()[0] and getattr(self, "_say_all_run", 0) == req[1]:
                        self._navigator_start(reader)
                        el = getattr(self, "_explore_el", None)
                        text = reader.text_from_review(el) if el is not None else None
                        if text is None and el is not None:
                            text = reader.describe(el)
                        threading.Thread(target=self._say_all_pieces, args=(req[1], text),
                                         name="kasa-say-all-review", daemon=True).start()
                elif op in ("wa_popup", "wa_list_focus"):
                    # 20 December: these searches walk all of WhatsApp and took over 5 s in a busy chat. Done here
                    # they held up the focus thread, so arrows and Tab read nothing after playing a voice note or
                    # closing a group. They run on their own thread now; focus keeps being read meanwhile.
                    self._wa_look_later(req)
                elif op == "native_select":
                    ok = reader.select_native(req[1], req[2])
                    if not ok:
                        self.say("The page did not take the selection; Kasa's own copy still works.",
                                 SpeechPriority.BACKGROUND)
                        self._native_selection = False
                elif op == "list_column":
                    from ..core.list_columns import column_words
                    try:
                        el = reader.focused_element()
                    except Exception:
                        el = None
                    self.say(column_words(reader.list_view_columns(el), req[1]), SpeechPriority.DIRECT_REQUEST)
                elif op == "continue_document":
                    self._continue_document(reader, req[1], req[2])
                elif op == "say_all_document":
                    text = reader.text_from_caret()
                    threading.Thread(target=self._say_all_pieces, args=(req[1], text), name="kasa-say-all",
                                     daemon=True).start()
                elif op == "force_browse":
                    node = self._focus_node()
                    if node is not None:
                        self.buffer = None
                        self._update_document(reader, node)
                elif op == "toggle_mode":
                    if len(req) > 1 and req[1] != getattr(self, "_keyboard_profile_epoch", 0):
                        continue
                    if self.mode == "browse" and getattr(self, "_forced_browse_app", None):
                        self._forced_browse_app = None
                        self.mode, self.buffer = "app", None
                        self._announce_input_mode(True, explicit=True)
                    elif self.mode == "browse":
                        cur = self.buffer.current if self.buffer else None
                        profile = self._active_profile()
                        if profile != "classic" and cur is not None and cur.kind in FOCUS_MODE_KINDS:
                            if "disabled" in cur.states or reader.activate(cur, focus_only=True) != "focused":
                                self.say("Could not enter this field. Still in browse mode.", SpeechPriority.KEYBOARD_NAV)
                                continue
                        self.mode = "focus"
                        self._typing_field = True
                        if profile in ("classic", "navigator") and self.buffer is not None:
                            self.buffer.manual_focus_profile = profile
                        self._announce_input_mode(True, explicit=True)
                    elif (self.mode == "focus" and self._active_profile() == "classic"
                          and self.buffer is not None and not self._manual_focus_mode()):
                        self.buffer.manual_focus_profile = "classic"
                        self._announce_input_mode(True, explicit=True)
                    elif self.mode == "focus":
                        self.mode = "browse"
                        self._typing_field = False
                        if self.buffer is not None:
                            self.buffer.manual_focus_profile = None
                        _, el = reader.web_document_for_focus()
                        if el is not None and self.buffer is not None:
                            self.buffer.sync_to_key(reader.runtime_key(el))
                        self._announce_input_mode(False, explicit=True)
            except Exception:
                self.log(f"browse request {op} failed:\n" + traceback.format_exc())
        if (scroll_item is not None and time.monotonic() < deadline and scroll_item[0] == foreground_window()
                and scroll_item[2] is getattr(self, "buffer", None) and not self._browser_transition_active()):
            reader.scroll_into_view(scroll_item[1])

    def _activate_again(self, item, hwnd) -> None:
        """Enter arrived while the page copy changed: find that item in the new copy and press it."""
        from .winevents import foreground_window
        tries = getattr(self, "_activate_tries", 0)
        b = getattr(self, "buffer", None)
        fresh = None
        if item is not None and b is not None and b.items:
            key = getattr(item, "key", None)
            fresh = next((it for it in b.items if key and it.key == key), None)
            if fresh is None:
                fresh = next((it for it in b.items if it.kind == item.kind and it.name == item.name), None)
        if fresh is not None and tries < 3:
            self._activate_tries = tries + 1
            timer = threading.Timer(0.25 * (tries + 1), lambda: self._request("activate", fresh))
            timer.daemon = True
            timer.start()
            return
        self._activate_tries = 0
        if hwnd == foreground_window() or tries:
            self.say("The page is still changing. Press Enter again.", SpeechPriority.KEYBOARD_NAV)

    def _activate(self, reader, item) -> None:
        self._activate_tries = 0
        if item is None or self.buffer is None:
            return
        if "disabled" in item.states:
            self.say("Unavailable.", SpeechPriority.KEYBOARD_NAV)
            return
        if item.kind in FOCUS_MODE_KINDS:
            if reader.activate(item, focus_only=True) != "focused":
                self.say("Could not enter this field. Still in browse mode.", SpeechPriority.KEYBOARD_NAV)
                return
            self.mode = "focus"
            self._typing_field = True  # stays until Escape, whatever pops up or reloads meanwhile
            self._announce_input_mode(True, explicit=True)
            return
        checkable = item.kind in ("checkbox", "radio button")
        before = None if checkable else self._button_state(item.handle)
        result = reader.activate(item)
        if result == "failed":
            # Reading the page again and clicking can take seconds on a big page (owner's log, 20 December: 6 s).
            # Done on the side, so keys and focus keep being read meanwhile.
            def harder():
                try:
                    done = self._activate_harder(self.sr_reader(), item)
                except Exception:
                    self.log("activate harder:\n" + traceback.format_exc())
                    done = "failed"
                self._after_activate(self.sr_reader(), item, done, before, checkable)
            threading.Thread(target=harder, name="kasa-activate", daemon=True).start()
            return
        self._after_activate(reader, item, result, before, checkable)

    def _after_activate(self, reader, item, result, before, checkable) -> None:
        self._page_changed = time.monotonic()  # pressing things changes pages: read them fresh next key
        if item.kind not in ("checkbox", "radio button") and before is not None:
            threading.Thread(target=self._say_button_change, args=(item.handle, before, item),
                             name="kasa-pressed", daemon=True).start()
        if result in ("toggle", "select", "invoke", "clicked") and checkable:
            # Read the provider again on the UIA thread. A three-state control does not simply invert,
            # and Select on a radio need not change it at all.
            # Give the provider time to publish its state without blocking keyboard navigation.
            buffer = self.buffer
            fresh = buffer.line_action_item() if buffer is not None else None
            if fresh is not None and fresh.kind == item.kind and fresh.name == item.name:
                item = fresh
            request = getattr(self, "_check_request", 0) + 1
            self._check_request = request
            timer = threading.Timer(0.15, self._request, args=("browse_check_state", buffer, item, request))
            timer.daemon = True
            timer.start()
        elif result == "focused" and checkable:
            self.mode = "focus"
            self._typing_field = True
            self._announce_input_mode(True, explicit=True)
            self.say("Press Space to change the selection.", SpeechPriority.KEYBOARD_NAV)
        elif result == "failed":
            self.say("Could not activate.", SpeechPriority.KEYBOARD_NAV)
        if result != "failed" and item.kind in ("button", "link", "list item", "other"):
            threading.Thread(target=self._report_what_appeared, args=(reader, self.buffer),
                             name="kasa-after-press", daemon=True).start()

    _CHECK_WORDS = {"checked", "not checked", "mixed selection", "half checked", "partially checked",
                    "check state unavailable", "selected"}

    def _browse_check_state(self, reader, item, attempt: int = 0) -> None:
        """Say a check box's new state after Space. Pages often update it a moment later: read again until it
        differs from before (up to about half a second), and never say a state that could not be read."""
        try:
            node = reader.element_to_node(item.handle)
            label = node.check_state_word()
        except Exception:
            label = None
        before = next((s for s in item.states if s in self._CHECK_WORDS), None)
        unknown = label in (None, "check state unavailable")
        if (unknown or label == before) and attempt < 2:
            request = getattr(self, "_check_request", 0)
            buffer = self.buffer
            timer = threading.Timer(0.2, self._request, args=("browse_check_state", buffer, item, request, attempt + 1))
            timer.daemon = True
            timer.start()
            return
        if unknown:
            return  # the page does not say: silence, not "check state unavailable" (NVDA says nothing either)
        item.states = [s for s in item.states if s not in self._CHECK_WORDS] + [label]
        self.say(label, SpeechPriority.KEYBOARD_NAV)

    def _activate_harder(self, reader, item) -> str:
        """The page refused the usual press (no Invoke, Toggle or Select, and no focus): text made clickable by
        script, or an item the page had replaced since Kasa read it ("Could not activate", 15 December). Like
        NVDA: read the page again and press the fresh copy, else click the middle of the item with the mouse."""
        name, kind = item.name, item.kind
        self.log(f"activate: usual press refused for a {kind}, trying harder")
        if self._rect_on_screen(item.handle) is None:
            try:  # the page replaced it: find the same thing in a fresh copy of the page
                self._rebuild(reader, keep_position=True)
            except Exception:
                pass
            fresh = self.buffer.current if self.buffer is not None else None
            if fresh is not None and fresh is not item and (fresh.kind, fresh.name) == (kind, name):
                result = reader.activate(fresh)
                if result != "failed":
                    return result
                item = fresh
        try:
            reader.scroll_into_view(item)
            time.sleep(0.15)
        except Exception:
            pass
        if self._rect_on_screen(item.handle) is not None:
            self._click_element(item.handle)
            return "clicked"
        return "failed"

    @staticmethod
    def _rect_on_screen(el):
        try:
            from . import mouse
            r = el.CurrentBoundingRectangle
            if r.right - r.left <= 0 or r.bottom - r.top <= 0:
                return None
            point = mouse.centre((r.left, r.top, r.right, r.bottom))
            return point if point is not None and mouse.on_screen(point) else None
        except Exception:
            return None

    AFTER_PRESS_CHECKS = (0.7, 1.6, 3.0)  # seconds after a press: pages answer at once, or after a server call
    AFTER_PRESS_MAX_ITEMS = 2500  # beyond this, reading the page again costs more than it tells

    def _report_what_appeared(self, reader, before) -> None:
        """After you press a button, say what the page showed in answer: "API key created", the key itself, an
        error, a pop-up. Many sites show these without telling screen readers (no alert, no live region), so
        on 15 December a generated API key sat silently above the button and was found only with Up Arrow.
        Kasa compares the page before and after, reads what is new, and puts you on it, so Down reads on."""
        if before is None or len(before.items) > self.AFTER_PRESS_MAX_ITEMS:
            return
        try:
            import comtypes
            comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
        except Exception:
            pass
        from ..reading.page_news import near_press, new_items, news_speech
        from .winevents import foreground_window
        hwnd = foreground_window()
        started = time.monotonic()
        pressed_at = before.index
        for at in self.AFTER_PRESS_CHECKS:
            time.sleep(max(0.0, started + at - time.monotonic()))
            if (self.buffer is not before or foreground_window() != hwnd
                    or getattr(self, "_last_key_time", 0.0) > started):
                return  # you moved on, or the page changed into another page: that is announced already
            try:
                doc, _ = reader.web_document_for_focus()
                if doc is None:
                    return
                after = reader.build_browse_buffer(doc)
            except Exception:
                return
            if before.doc_key and after.doc_key and before.doc_key != after.doc_key:
                return
            fresh = new_items(before.items, after.items)
            if not fresh:
                continue
            if not near_press(fresh, pressed_at):
                # Something changed far from what you pressed (the end of the page): not an answer to the press.
                # Stay on the link or button, as NVDA does. Pressing Download on the Kasa site moved you to the
                # bottom of the page (owner, 20 December).
                if self.sr.settings.debug_log:
                    self.log(f"after press: {len(fresh)} new items far from the press, staying put")
                return
            if (self.buffer is not before or foreground_window() != hwnd
                    or getattr(self, "_last_key_time", 0.0) > started):
                return
            after.doc_key = after.doc_key or before.doc_key
            after.single_letter_navigation = before.single_letter_navigation
            after.manual_focus_profile = getattr(before, "manual_focus_profile", None)
            after.index = fresh[0]
            self.buffer = after
            text = news_speech([after.items[i] for i in fresh])
            if self.sr.settings.debug_log:
                self.log(f"after press: {len(fresh)} new items, said {len(text)} chars")
            self.sr.speech.speak(text, priority=SpeechPriority.KEYBOARD_NAV, defer_if_busy=True)
            return

    def _start_background_rebuild(self, reader, announce_new: bool = False) -> None:
        """Read a changed page again on its own thread, so focus, keys and speech never wait for it (a 3,500-item
        Claude conversation took 4.5 to 7.3 s on the reading thread on 15 December, and Kasa answered nothing
        meanwhile). The next refresh waits about twice as long as the last one took, so a slow page is not read
        again and again while it streams; a fast page is refreshed at once."""
        if getattr(self, "_bg_rebuild_running", False):
            self._rebuilding = False
            return
        cost = getattr(self, "_last_rebuild_s", 0.0)
        wait = max(0.0, getattr(self, "_last_rebuild_end", 0.0) + min(2 * cost, 20.0) - time.monotonic())
        self._bg_rebuild_running = True
        from .winevents import foreground_window
        source, hwnd = self.buffer, foreground_window()

        def run():
            try:
                try:
                    import comtypes
                    comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
                except Exception:
                    pass
                if wait:
                    time.sleep(wait)
                started = time.monotonic()
                try:
                    if (self.buffer is source and source is not None and hwnd == foreground_window()
                            and self.mode in ("browse", "focus") and not self._browser_transition_active()):
                        if announce_new:
                            self._rebuild(reader, keep_position=True, announce_new=True)
                        else:
                            self._rebuild(reader, keep_position=True)
                except Exception:
                    self.log("background page refresh failed:\n" + traceback.format_exc())
                finally:
                    self._last_rebuild_s = time.monotonic() - started
                    self._last_rebuild_end = time.monotonic()
            finally:
                self._bg_rebuild_running = False
                self._rebuilding = False
        threading.Thread(target=run, name="kasa-page-refresh", daemon=True).start()

    def _rebuild(self, reader, keep_position: bool, announce_new: bool = False) -> None:
        from .winevents import foreground_window
        old, hwnd = self.buffer, foreground_window()
        if self._browser_transition_active():
            return
        caret = getattr(self, "_caret", None)
        if caret is not None and getattr(self, "_caret_buffer", None) is old and caret.selecting:
            return
        doc, _ = reader.web_document_for_focus()
        if doc is None:
            return
        old_len = len(old.items) if old is not None else 0
        started = time.monotonic()
        new = reader.build_browse_buffer(doc)
        if self.buffer is not old or foreground_window() != hwnd or self._browser_transition_active():
            return  # you moved to another page or window meanwhile
        # Where you are now, not where you were when the rebuild began: keys move the old copy meanwhile.
        keep = old.current.key if (old is not None and old.current is not None and keep_position) else None
        old_key = getattr(old, "doc_key", None)
        if old_key and new.doc_key and old_key != new.doc_key:
            return  # a different document is now focused in the same window
        new.doc_key = new.doc_key or old_key
        if old is not None:
            new.single_letter_navigation = old.single_letter_navigation
            new.manual_focus_profile = getattr(old, "manual_focus_profile", None)
        self.log(f"browse buffer rebuilt: {len(new.items)} items in {int((time.monotonic() - started) * 1000)} ms")
        if keep and not new.sync_to_key(keep) and old is not None and new.items:
            # The item you were on changed (live page, new posts): stay at the same place, never the top.
            new.index = min(old.index, len(new.items) - 1)
        self.buffer = new
        if announce_new and len(new.items) > old_len:
            self.say(f"{len(new.items) - old_len} more items", SpeechPriority.BACKGROUND)

    def _build_buffer_async(self, reader, doc, doc_key, focus_key, title, app, editable, *, token=None, hwnd=None) -> None:
        from .winevents import foreground_window
        def current():
            owns_build = (getattr(self, "_building_key", None) == doc_key
                          and (token is None or token is getattr(self, "_building_token", None)))
            if owns_build and hwnd is not None and hwnd != foreground_window():
                self._building_key = None  # let returning to this page start a fresh build
                return False
            return owns_build
        if not current():
            return
        started = time.monotonic()
        self._page_loaded_at = started
        self.log(f"browse buffer: reading a page, title of {len(title)} letters")  # never what is on screen
        try:
            reader.line_length = int(getattr(self.sr.settings, "browse_line_length", 100) or 0)
            reader.skip_sponsored = bool(getattr(self.sr.settings, "skip_sponsored_posts", True))
            buffer = reader.build_browse_buffer(doc)
        except Exception as exc:
            self.log(f"browse buffer failed after {int((time.monotonic() - started) * 1000)} ms: {exc}")
            if current():
                self._building_key = None
                self.say("This page is too large for browse mode. Using focus mode.", SpeechPriority.BACKGROUND)
            return
        ms = int((time.monotonic() - started) * 1000)
        long_items = sum(1 for i in buffer.items if len(i.name or "") > 300)
        kinds = {}
        for i in buffer.items:
            kinds[i.kind] = kinds.get(i.kind, 0) + 1
        if getattr(reader, "ads_skipped", 0):
            self.log(f"browse buffer: {reader.ads_skipped} sponsored posts left out")
        fields = [i for i, it in enumerate(buffer.items) if it.kind in ("edit", "combo box", "spin button", "slider")][:6]
        for i in fields:
            # The kinds of the lines around each form field (no words from the page), to find fields that
            # cannot be reached or are read wrongly.
            around = [f"{buffer.items[j].kind}{'*' if j == i else ''}/{buffer.items[j].line}"
                      for j in range(max(0, i - 2), min(len(buffer.items), i + 3))]
            self.log(f"browse buffer: field {i}: " + ", ".join(around))
        self.log(f"browse buffer: {len(buffer.items)} items in {ms} ms, long={long_items} "
                 + " ".join(f"{k}={v}" for k, v in sorted(kinds.items())))
        if not current():
            return  # the user moved to another page meanwhile
        buffer.doc_key = doc_key
        synced = buffer.sync_to_key(focus_key)
        if not synced:
            near = reader.nearest_buffer_index(buffer)
            if near is not None:
                buffer.index = near
        page = self.places.page_key(app, title)
        back = None
        if self.sr.settings.remember_place:
            # Back to where you were reading (after a notification, another window, or a later visit), unless
            # you moved focus to something else on the page since.
            back = self.places.recall(page, [i.name for i in buffer.items], focus_key if synced else "")
            if back is not None:
                buffer.index = back
        remembered = self.sr.settings.per_app_mode.get(app)
        mode = "focus" if editable else "browse"
        if remembered in ("browse", "focus"):
            mode = remembered
        if getattr(self, "_last_key_time", 0.0) > started:
            # You were already working while Kasa read the page (a long Claude conversation takes seconds,
            # after a restart above all). Join you where you are, silently, rather than talk over you.
            _, el = reader.web_document_for_focus()
            if el is not None:
                buffer.sync_to_key(reader.runtime_key(el))
            if not current():
                return
            self._building_key = None
            self._buffer_page, self._buffer_focus_key = page, focus_key
            self._typing_field = mode == "focus" and editable
            self.buffer, self.mode = buffer, mode
            self.log("browse buffer: ready while you were busy, not announced")
            self._retry_while_empty(buffer)
            return
        if not current():
            return
        self._building_key = None
        self._buffer_page, self._buffer_focus_key = page, focus_key
        self._typing_field = mode == "focus" and editable
        self.buffer, self.mode = buffer, mode
        self._retry_while_empty(buffer)
        sounded = self._announce_input_mode(mode == "focus")
        first = buffer.current.speech() if buffer.current else "empty page"
        # Like NVDA and JAWS: the page title once (the focus announcement has usually just said it), no "Browse
        # mode" (it is the normal way to read a page; only focus mode is worth a word), and your place restored
        # silently. Before: "Title. Browse mode. Back where you were." on top of the title (owner, 20 December).
        said = getattr(self, "_doc_title_said", ("", 0.0))
        title_said = bool(title) and said[0] == title and time.monotonic() - said[1] < 3.0
        title_text = "" if title_said else f"{title or 'Page'}. "
        mode_text = "Focus mode. " if mode == "focus" and not sounded else ""
        self.say(f"{title_text}{mode_text}{first}", SpeechPriority.KEYBOARD_NAV)

    def _retry_while_empty(self, buffer) -> None:
        """A page read before it finished loading has nothing in it (Chrome, 17 December: "0 items", then arrow
        keys went to the page and nothing was read until you left the window and came back). Read it again a
        few times while it loads, as NVDA does when a document finishes loading."""
        if buffer is None or len(buffer.items) > 1:
            return
        doc_key, started = getattr(buffer, "doc_key", None), time.monotonic()
        self.log(f"browse buffer: page not loaded yet ({len(buffer.items)} items), reading it again shortly")

        def same_page(b) -> bool:
            return (b is not None and getattr(b, "doc_key", None) == doc_key
                    and self.mode in ("browse", "focus"))

        def run():
            for wait in (0.4, 0.6, 1.0, 1.5, 2.0, 3.0, 4.0, 6.0):
                time.sleep(wait)
                b = getattr(self, "buffer", None)
                if not same_page(b):
                    return
                if len(b.items) > 1:
                    self.log(f"browse buffer: page loaded, {len(b.items)} items "
                             f"after {int((time.monotonic() - started) * 1000)} ms")
                    if getattr(self, "_last_key_time", 0.0) < started and b.current is not None:
                        self.say(f"Page loaded. {b.current.speech()}", SpeechPriority.KEYBOARD_NAV)
                    return
                self._request("refresh")
            self.log("browse buffer: page still empty after 18 s")
        threading.Thread(target=run, name="kasa-page-load", daemon=True).start()

    def _set_live_document(self, key: str) -> None:
        previous = getattr(self, "_live_document", "")
        if key == previous:
            return
        self._live_document = key
        if previous:
            self.sr.speech.drop_from(f"Browser live region: {previous}")

    def _consume_field_tab(self) -> bool:
        """Only an intentional Tab or Shift+Tab into a control counts as editing."""
        pressed = getattr(self, "_last_field_tab", None)
        self._last_field_tab = None
        return pressed is not None and time.monotonic() - pressed < 0.8

    def _update_document(self, reader, node) -> None:
        """On every focus change: enter, follow or leave browse mode."""
        if self.mode == "math" and not self._math_review_valid():
            self._math_exit(True)
        pending = getattr(self, "_browser_refresh_pending", None)
        if pending:
            from .winevents import foreground_window
            if pending[0] == foreground_window() and time.monotonic() < pending[1]:
                return  # native reload/history key has not settled yet
            self._browser_refresh_pending = None
        if ((node.app_name or "").casefold().removesuffix(".exe") == "explorer"
                or (node.framework_id or "") not in ("Chrome", "Gecko", "MicrosoftEdge", "WebView", "MSHTML")):
            # Native programs (Explorer, Office, dialogs) have no web page: skip the walk up the tree, which cost
            # up to 800 ms per focus change in File Explorer.
            if self.mode in ("browse", "focus"):
                self._remember_place()
                self.mode, self.buffer = "app", None
            self._suppressed_doc = None
            self._building_key = None
            self._set_live_document("")
            return
        from ..apps.whatsapp import is_whatsapp
        from ..core.browser_tabs import is_browser
        # A menu is never a web page to browse. WhatsApp Desktop draws its message menu (Reply, Delete...) in a
        # separate WebView2 layer that reports its own app name, so without this Kasa flipped to browse mode on
        # the menu and walked it as a document, which broke arrowing to Delete (owner, 23 December). A focused
        # menu or menu item always stays in app mode, so the app's own keys drive it.
        in_menu = node.role in (Role.MENU, Role.MENU_ITEM)
        default_app_mode = in_menu or is_whatsapp(node.app_name) or (
            is_browser(node.app_name) and "whatsapp" in node.window_title.casefold()
        )
        app = node.app_name
        # WhatsApp's native keyboard does not need a full document walk for every message.
        if (default_app_mode and (in_menu or (self.sr.settings.per_app_mode.get(app) != "browse"
                and getattr(self, "_forced_browse_app", None) != app))):
            self._remember_place()
            self.mode, self.buffer = "app", None
            self._suppressed_doc = True
            self._building_key = self._building_token = None
            self._set_live_document("")
            return
        doc, el = reader.web_document_for_focus()
        self._set_live_document(reader.runtime_key(doc) if doc is not None else "")
        self._suppressed_doc = None
        off = any(a.lower() in app.lower() for a in self.sr.settings.browse_mode_off_apps if a)
        remembered = self.sr.settings.per_app_mode.get(app)
        chatgpt = is_browser(app) and "chatgpt" in node.window_title.casefold()
        application_role = getattr(reader, "last_application_role", False) and not chatgpt
        if doc is not None and remembered != "browse" and (default_app_mode or application_role or off or remembered == "app"):
            self._suppressed_doc = doc  # web app with its own keys: focus mode; Kasa+Space can still browse
            if getattr(self, "_forced_browse_app", None) != app:
                doc = None
        if doc is None:
            self._building_key = None
            if self.mode != "app":
                self._remember_place()
                self.mode, self.buffer = "app", None
            return
        title = ""
        try:
            title = doc.CurrentName or ""
        except Exception:
            pass
        doc_key = reader.runtime_key(doc) + "|" + title
        if self.buffer is None or self.buffer.doc_key != doc_key:
            from .winevents import foreground_window
            if (getattr(self, "_building_key", None) == doc_key
                    and getattr(self, "_building_hwnd", None) == foreground_window()):
                return  # this page in this window is already being read in the background
            cached = self._cached_buffer(doc_key)
            if cached is not None:
                self._remember_place()  # the page you are leaving, if any
                buffer, mode, _, page, focus_key = cached
                self.buffer, self.mode = buffer, mode
                self._buffer_page, self._buffer_focus_key = page, focus_key
                if node.runtime_id and node.runtime_id != focus_key and buffer.sync_to_key(node.runtime_id):
                    # Focus moved on this page while you were away (Claude put it in its message box): follow it,
                    # as NVDA does, so the next arrow starts where focus is, not where you last read (owner,
                    # 25 December: back from WhatsApp, the place jumped).
                    self._buffer_focus_key = node.runtime_id
                self._typing_field = mode == "focus"
                self._building_key = None
                # Refreshed when you next read (in the background, keeping your place), not now: a large page
                # took up to 7 s to read again on every return to Claude Desktop, which slowed the app itself.
                self._page_changed = time.monotonic()
                self._override_text = f"{title or 'Page'}. {buffer.current.speech()}"
                if self.sr.settings.debug_log:
                    self.log(f"browse buffer: back to a remembered page, {len(buffer.items)} items, "
                             f"item {buffer.index + 1}, {mode} mode")
                return
            # Read the page in the background: a big page must never stop Kasa from speaking.
            # Keep reading mode while the buffer loads so autofocus cannot open typing mode.
            self._remember_place()
            self.mode = "browse"
            self._typing_field = False
            self.buffer = None
            self._building_key = doc_key
            self._building_token = object()
            self._building_hwnd = foreground_window()
            editable = (node.role in (Role.EDIT, Role.COMBOBOX, Role.PASSWORD_EDIT, Role.SLIDER)
                        and self.sr.settings.focus_mode_on_focus and self._consume_field_tab())
            threading.Thread(target=self._build_buffer_async, args=(reader, doc, doc_key, node.runtime_id, title,
                                                                    app, editable),
                             kwargs={"token": self._building_token, "hwnd": self._building_hwnd},
                             name="kasa-browse-build", daemon=True).start()
            return
        self._buffer_focus_key = node.runtime_id
        # Number boxes (<input type="number">, the Amount on billbenprimehub.com's Add Funds) are spin buttons,
        # which Kasa calls sliders: typing digits there must go to the box, not to quick navigation.
        editing = node.role in (Role.EDIT, Role.PASSWORD_EDIT, Role.SLIDER) or (
            node.role == Role.COMBOBOX and node.value is not None)
        if self.mode == "browse" and editing and self.sr.settings.focus_mode_on_focus \
                and self._consume_field_tab():
            # Focus landed in a text box by itself (the page put it there, or Tab): start typing at once, as NVDA
            # does. Reading keys never do this: moving the browse cursor onto a box still needs Enter.
            self.mode = "focus"
            self._typing_field = True
            self.buffer.sync_to_key(node.runtime_id)
            if not self._announce_input_mode(True):
                self._override_text = f"Focus mode. {node.to_summary()}"
            return
        if self.mode == "browse":
            # Focus moved (e.g. Tab) to something not in the copy yet: re-read the page, at most every 2 s.
            if not self.buffer.sync_to_key(node.runtime_id):
                near = reader.nearest_buffer_index(self.buffer)
                if near is not None:
                    self.buffer.index = near
                elif time.monotonic() - self.buffer.built_at > 2 and not getattr(self, "_rebuilding", False):
                    self._rebuilding = True
                    self._request("refresh_bg")
        elif self.mode == "focus" and not self._manual_focus_mode() and node.role not in (Role.EDIT, Role.COMBOBOX, Role.PASSWORD_EDIT, Role.SLIDER) \
                and self.sr.settings.auto_browse_when_leaving_field \
                and not (getattr(self, "_typing_field", False) and getattr(self, "_last_nav_vk", 0) != 0x09):
            # Tab leaves the editing interaction. App-driven arrow movements can
            # still reach suggestion lists and chat controls in focus mode.
            self.mode = "browse"
            self._typing_field = False
            self.buffer.sync_to_key(node.runtime_id)
            if not self._announce_input_mode(False):
                self._override_text = f"Browse mode. {node.to_summary()}"

    @staticmethod
    def _button_state(el):
        """(name, pressed) of a button, to notice a Like, a reaction or a follow taking effect."""
        if el is None:
            return None
        try:
            pressed = expanded = None
            try:
                from .uia_adapter import _state_property, UIA_TOGGLE_STATE
                pressed = _state_property(el, False, UIA_TOGGLE_STATE, (int,))
            except Exception:
                pass
            try:
                from .uia_adapter import _state_property, UIA_EXPAND_COLLAPSE_STATE
                expanded = _state_property(el, False, UIA_EXPAND_COLLAPSE_STATE, (int,))
            except Exception:
                pass
            return (el.CurrentName or "", pressed, expanded)
        except Exception:
            return None

    @staticmethod
    def _try_expand_pattern(el, state) -> None:
        try:
            from comtypes.gen.UIAutomationClient import IUIAutomationExpandCollapsePattern  # type: ignore
            pattern = el.GetCurrentPattern(10005)
            if pattern:
                p = pattern.QueryInterface(IUIAutomationExpandCollapsePattern)
                p.Collapse() if state in (1, 2) else p.Expand()
        except Exception:
            pass

    @staticmethod
    def _click_element(el) -> None:
        try:
            from . import mouse
            r = el.CurrentBoundingRectangle
            point = mouse.centre((r.left, r.top, r.right, r.bottom))
            if point is not None and mouse.on_screen(point):
                here = mouse.position()
                mouse.click(*point)
                mouse.move(*here)  # the pointer goes back where it was
        except Exception:
            pass

    def _mark_expanded(self, el, expanded: bool) -> None:
        """The copy says the new state at once; the refresh that follows brings in what was revealed."""
        buffer = self.buffer
        if buffer is None:
            return
        for item in buffer.items:
            if item.handle is el:
                item.states = [s for s in item.states if s not in ("expanded", "collapsed")] + \
                              ["expanded" if expanded else "collapsed"]
        self._page_changed = time.monotonic()

    def _focus_key(self):
        """A key for the element that has keyboard focus now, or None when it cannot be read."""
        reader = getattr(self, "_uia_reader", None)
        if reader is None:
            return None
        try:
            focused = reader._uia.GetFocusedElement()
            return reader.runtime_key(focused) if focused else None
        except Exception:
            return None

    def _say_button_change(self, el, before, item=None) -> None:
        """After you press a button on a page (Like, a reaction, Follow): say what changed, as NVDA does. A button
        that shows collapsed or expanded but ignored the press (Claude Desktop's 'Ran command' details, 15 December)
        is expanded through its expand pattern, then clicked with the mouse, as NVDA falls back to a click."""
        try:
            import comtypes
            comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
        except Exception:
            pass
        expandable = item is not None and any(s in item.states for s in ("collapsed", "expanded"))
        tries = [None, None]
        if expandable:
            tries += ["expand", "click"]
        from .winevents import foreground_window
        window, focus = foreground_window(), self._focus_key()
        for step in tries:
            if step is not None and (foreground_window() != window
                                     or (focus is not None and self._focus_key() not in (None, focus))):
                return  # the press opened a menu, dialog or page: pressing again would close or repeat it
            if step == "expand":
                self._try_expand_pattern(el, before[2] if before else None)
            elif step == "click":
                self._click_element(el)
            if step is not None:
                self.log(f"browse activate fallback: {step}")
            time.sleep(0.35 if step is None else 0.5)
            after = self._button_state(el)
            if after is None or after == before:
                continue
            name, pressed, expanded = after
            if expanded in (0, 1) and expanded != before[2]:
                # Claude's "Ran command" details, menus, accordions: "expanded" or "collapsed", as NVDA says.
                self.say("expanded" if expanded == 1 else "collapsed", SpeechPriority.KEYBOARD_NAV)
                self._mark_expanded(el, expanded == 1)
            elif pressed is not None and pressed != before[1]:
                self.say(f"{name}, {'pressed' if pressed == 1 else 'not pressed'}", SpeechPriority.KEYBOARD_NAV)
            elif name and name != before[0]:
                self.say(name, SpeechPriority.KEYBOARD_NAV)  # "Like" became "Unlike", "Remove Love"
            return
        if expandable:
            self.log("browse activate: the collapsed or expanded button did not change")
            self.say("The button did not respond.", SpeechPriority.KEYBOARD_NAV)

    def _speak_result(self, result: Optional[str]) -> None:
        if not result or result.startswith(("PASS_THROUGH:", "UNBOUND:")):
            return
        if result.startswith("COMMAND:"):
            name = result.split(":", 1)[1].replace("_", " ")
            result = f"{name} is not available in this build yet."
        self.say(result, SpeechPriority.DIRECT_REQUEST)

    # ------------------------------------------------------------------- focus
    def _focus_watcher(self, gen=None) -> None:
        gen = getattr(self, "_focus_gen", 0) if gen is None else gen
        if gen != getattr(self, "_focus_gen", 0):
            return
        self._focus_thread_id = threading.get_ident()
        self._focus_busy_since = time.monotonic()
        self._publish_focus_health(gen, "starting")
        try:
            from .uia_adapter import UIAReader
            reader = UIAReader()
            if gen != getattr(self, "_focus_gen", 0):
                return
            self._uia_reader = reader
        except Exception as exc:
            self._publish_focus_health(gen, "failed", "uia_init_failed")
            self.log("UIA init failed:\n" + traceback.format_exc())
            if gen == getattr(self, "_focus_gen", 0):
                self.say(f"UI Automation is unavailable: {type(exc).__name__}. Keyboard commands still work.", SpeechPriority.URGENT_ALERT)
            return
        if gen and not self._stop.is_set():
            ready = getattr(self, "_startup_done", None)
            if ready is not None and not ready.is_set():
                ready.wait(10)
            if self._stop.is_set() or gen != getattr(self, "_focus_gen", 0):
                return
            # On recovery, read the new foreground before waiting to subscribe
            # to events. Polling works even if subscription is unavailable.
            self._loop_state = {"last_id": None, "last_value": None, "last_node": None, "next_terminal": 0.0}
            self._first_announce = False
            self._last_window = ""
            try:
                self._focus_iteration(reader, self.sr.event_pipeline, gen=gen)
                self._publish_focus_health(gen, "ok")
            except Exception:
                self._publish_focus_health(gen, "failed", "focus_iteration_failed")
                self.log("initial recovery focus check failed:\n" + traceback.format_exc())
            if gen != getattr(self, "_focus_gen", 0):
                return
        # Windows sometimes refuses right after sign in or an update ("Unspecified error", owner's log 20 December);
        # without these events focus is only noticed by looking, which is slower. Try again a few times.
        # Do not repeat long registration retries on a replacement worker.
        # Guard callbacks from retired readers until their COM calls return.
        def active_callback(callback):
            def guarded(*args):
                if gen == getattr(self, "_focus_gen", 0) and not self._stop.is_set():
                    callback(*args)
            return guarded
        pauses = (0, 0.3) if gen else (0, 0.3, 1, 2, 4, 8)
        for attempt, pause in enumerate(pauses):
            if (pause and self._stop.wait(pause)) or gen != getattr(self, "_focus_gen", 0):
                reader.unregister_events()
                return
            try:
                events = reader.register_events(active_callback(self._wake.set),
                                                active_callback(self._on_uia_notification),
                                                active_callback(self._on_live_region),
                                                active_callback(self._on_item_selected),
                                                active_callback(self._on_progress),
                                                active_callback(self._word_invoke_event))
                self.log(f"UIA events registered: {', '.join(events) or 'none'}"
                         + (f" (attempt {attempt + 1})" if attempt else ""))
                break
            except Exception:
                if attempt == 0:
                    self.log("UIA event registration refused at first, trying again in 0.3 s")
                elif attempt == len(pauses) - 1:
                    self.log("UIA event registration failed; focus is followed by looking.\n"
                             + traceback.format_exc())
        if gen != getattr(self, "_focus_gen", 0):
            reader.unregister_events()
            return
        winevents = None
        try:
            from .winevents import FocusWinEvents
            winevents = FocusWinEvents(active_callback(self._wake.set), log=self.log)
            if winevents.start():
                reader.winevents = winevents
                self.log("focus WinEvents registered")
        except Exception:
            self.log("focus WinEvent setup failed:\n" + traceback.format_exc())
        if gen != getattr(self, "_focus_gen", 0):
            reader.unregister_events()
            if winevents is not None:
                winevents.stop()
            return
        try:
            from .winevents import SelectionWinEvents
            old_sel = getattr(self, "_sel_winevents", None)
            if old_sel is not None:
                try:
                    old_sel.stop()  # a restarted focus thread: one set of selection events, not two
                except Exception:
                    pass
            self._sel_winevents = SelectionWinEvents(active_callback(self._on_selection_winevent), log=self.log)
            if self._sel_winevents.start():
                self.log("selection WinEvents registered")
        except Exception:
            self.log("selection WinEvent setup failed:\n" + traceback.format_exc())
        if gen != getattr(self, "_focus_gen", 0):
            reader.unregister_events()
            if winevents is not None:
                winevents.stop()
            return
        if not gen:
            self._loop_state = {"last_id": None, "last_value": None, "last_node": None, "next_terminal": 0.0}
        pipe = self.sr.event_pipeline
        # Say where you landed only after "Kasa ready", so the two never cut each other off.
        ready = getattr(self, "_startup_done", None)
        if ready is not None:
            ready.wait(10)  # only until "Kasa ready" is queued; keys work from the first moment
        if gen != getattr(self, "_focus_gen", 0):
            reader.unregister_events()
            if winevents is not None:
                winevents.stop()
            return
        if not gen:
            self._first_announce = True  # queued after "Kasa ready", never cutting it off
            reader._take_focus_event()  # startup focus events may be stale
            reader._event_el = None
            self._last_window = ""  # first announcement names the place
        errors = 0
        while not self._stop.is_set() and gen == getattr(self, "_focus_gen", 0):
            self._focus_busy_since = time.monotonic()  # the watchdog restarts a focus thread stuck here
            try:
                if getattr(self, "_sel_pending", None) is not None:
                    self._check_selection(reader)
            except Exception:
                self.log("suggestion reading error:\n" + traceback.format_exc())
            try:
                if gen != getattr(self, "_focus_gen", 0):
                    break
                self._focus_iteration(reader, pipe, gen=gen)
                self._publish_focus_health(gen, "ok")
                errors = 0
            except Exception:
                self._publish_focus_health(gen, "failed", "focus_iteration_failed")
                errors += 1
                if errors <= 5 or errors % 100 == 0:
                    self.log(f"focus loop error #{errors}:\n" + traceback.format_exc())
                time.sleep(0.2)
            if gen != getattr(self, "_focus_gen", 0):
                break  # a fresh focus thread took over while this one was stuck: leave quietly
            self._focus_busy_since = None
            self._wake.wait(self._idle_wait())
        reader.unregister_events()
        if winevents is not None:
            winevents.stop()

    # A window whose UI Automation provider hangs (WhatsApp Desktop when its web view is busy) made every focus
    # check wait out the timeouts, about 3.4 s, and the idle poll asked again 0.4 s later: the focus thread was
    # blocked most of the time and speech seemed frozen. After a check that slow, idle polling of that window
    # backs off (1, 2, 4, then 8 s). A key press or a window change always gets an immediate check, and a quick
    # answer ends the back-off.
    # 15 December: WhatsApp stopped answering for minutes; Kasa still asked every 11 s and after every key,
    # 3.1 s each time, so everything else waited. Now idle checks back off to 30 s, and keys check at most every
    # 2.5 s, as NVDA leaves a stuck program alone and keeps the rest of Windows talking.
    HUNG_QUERY_MS = 1500
    HUNG_MAX_BACKOFF = 30.0
    HUNG_KEY_RECHECK = 2.5

    def _focus_query_allowed(self, st: dict, hwnd) -> bool:
        hung = st.get("hung")
        if not hung or hung["hwnd"] != hwnd:
            return True
        now = time.monotonic()
        if getattr(self, "_last_key_time", 0.0) > hung["queried"] and now - hung["queried"] >= self.HUNG_KEY_RECHECK:
            return True  # you pressed a key since the last try: look again, but not on every key
        return now >= hung["until"]

    def _note_focus_query(self, st: dict, hwnd, read_ms: int) -> None:
        now = time.monotonic()
        hung = st.get("hung")
        if read_ms >= self.HUNG_QUERY_MS:
            same = bool(hung and hung["hwnd"] == hwnd)
            backoff = min(self.HUNG_MAX_BACKOFF, hung["backoff"] * 2) if same else 1.0
            st["hung"] = {"hwnd": hwnd, "backoff": backoff, "until": now + backoff, "queried": now}
            if not same:
                self.log(f"focus: window not answering UI Automation ({read_ms} ms); checking it less often")
                if self._window_hung(hwnd):
                    self.sr.speech.speak("This window is not responding.", priority=SpeechPriority.BACKGROUND)
        elif hung and hung["hwnd"] == hwnd:
            if read_ms < 300:
                st.pop("hung", None)
                self.log("focus: window answering again")
            else:
                hung["queried"] = now
                hung["until"] = now + hung["backoff"]

    @staticmethod
    def _window_hung(hwnd) -> bool:
        """Windows' own verdict (no messages handled for 5 s). Cheap, and never blocks."""
        try:
            import ctypes
            return bool(hwnd) and bool(ctypes.windll.user32.IsHungAppWindow(hwnd))
        except Exception:
            return False

    def _idle_wait(self) -> float:
        """How long the focus thread sleeps when nothing woke it.

        Kasa is event driven like NVDA and JAWS: focus events, WinEvents and key presses wake it at once. Asking
        the foreground program "where is focus?" 20 times a second slowed busy programs (Explorer during
        Windows+D), so without events it only checks a few times a second, faster just after a key press.
        """
        if self._caret_requests or not self._uia_requests.empty():
            return 0
        if getattr(self, "_live_events", None):
            from .winevents import foreground_window
            if self._focus_query_allowed(getattr(self, "_loop_state", {}), foreground_window()):
                return 0
            # Pending live events cannot be resolved without calling the same hung
            # provider. In backoff, avoid spinning continuously on those events.
            return 0.25
        pending = getattr(self, "_pending_autofill", None)
        if pending is not None:
            from .winevents import foreground_window
            if self._focus_query_allowed(getattr(self, "_loop_state", {}), foreground_window()):
                return max(0.0, min(0.07, pending[3] - time.monotonic()))
        if getattr(self, "_pending_paste", None):
            return 0.08
        retry_at = getattr(getattr(self, "_uia_reader", None), "activation_retry_at", 0.0)
        if retry_at:
            return max(0.035, min(0.07, retry_at - time.monotonic()))
        if time.monotonic() - getattr(self, "_last_key_time", 0.0) < 0.8:
            return 0.07
        last = getattr(self, "_loop_state", {}).get("last_node")
        if last is not None and last.role == Role.TERMINAL:
            return 0.25
        return 0.4

    # ------------------------------------------------------------- VirtualDJ
    def _vdj_client(self):
        from ..apps.virtualdj import VdjClient, bridge_info
        bridge = bridge_info(os.environ.get("LOCALAPPDATA", ""))
        if bridge is not None:  # Kasa Bridge inside VirtualDJ: every edition, its own password
            return VdjClient(port=bridge[0], password=bridge[1])
        try:
            from ..ai.providers import load_key
            password = load_key("virtualdj") or ""
        except Exception:
            password = ""
        return VdjClient(port=self.sr.settings.vdj_port, password=password)

    # ------------------------------------------------------------------ Application-specific keyboard routing
    def _app_key(self, gesture: str):
        """Application-specific keys only. The hook uses cached focus, never contacts the bridge."""
        from ..apps.virtualdj import guarded_load_key, is_virtualdj
        if (gesture in ("ctrl+left", "ctrl+right", "kasa+alt+shift+1", "kasa+alt+shift+2",
                        "enter", "shift+space", "shift+enter", "space", "ctrl+space")
                and getattr(self, "_vdj_active", False) and self.mode in ("app", "focus")
                and not getattr(self, "secure", False) and not self.sr.speech.asleep
                and self._keyboard_focus_is_current()):
            node = self._focus_node()
            protected, editable = self._focus_state()
            if node is not None and is_virtualdj(node.app_name) and not protected:
                if (self.mode == "app" and not editable and
                        getattr(self.sr.settings, "vdj_two_deck_mode", False)
                        and getattr(node, "role", None) in (Role.APPLICATION, Role.WINDOW, Role.UNKNOWN,
                            Role.REGION, Role.FRAME, Role.LIST, Role.LIST_ITEM, Role.TABLE, Role.ROW, Role.CELL)):
                    workflow = {"enter": "prepare", "shift+space": "bpm", "shift+enter": "cue",
                                "space": "preview", "ctrl+space": "release"}.get(gesture)
                    if workflow:
                        return "vdj:workflow:" + workflow
                destination = guarded_load_key(
                    gesture, native_enabled=(self.mode == "app" and
                        getattr(self.sr.settings, "vdj_guard_native_load_keys", True)), editable=editable)
                if destination is not None:
                    return f"vdj:load:{destination}"
        return self._reaper_key(gesture)

    # ------------------------------------------------------------------ REAPER studio accessibility
    def _reaper_key(self, gesture: str):
        from ..apps.reaper import Router, is_reaper, dialog_key, dialog_command, UNIVERSAL_LAYER
        from .winevents import foreground_window
        router = getattr(self, "_reaper_router", None)
        if router is None:
            router = self._reaper_router = Router()
        # Other profiles retain native gestures; only the explicit universal layer
        # (or its next key) queries cached focus. Never contact the bridge in the hook.
        classic = self._active_profile() == "classic"
        if not classic and router.window is None and gesture != UNIVERSAL_LAYER:
            return None
        node = self._focus_node()
        active = bool(node and is_reaper(node.app_name) and self._keyboard_focus_is_current())
        enabled = (active and self.mode in ("app", "focus", "browse")
                   and not self.sr.speech.asleep and not self._focus_state()[0]
                   and not getattr(self, "secure", False))
        hwnd = foreground_window() if active else 0
        preview = getattr(self, "_reaper_preview_ready", None)
        if preview and (not enabled or preview[0] != hwnd):
            self._reaper_preview_ready = None
        if classic and gesture in ("ctrl+win+tab", "win+tab"):
            router.window = None
            dialog = getattr(self, "_last_dialog_key", None)
            key = dialog_key(node)
            if enabled and key and dialog and dialog[0] == hwnd:
                if gesture == "ctrl+win+tab":
                    return "reaper:dialog_save"
                if key in self.sr.settings.reaper_dialog_bookmarks:
                    return "reaper:dialog_goto"
            return None
        dialog = getattr(self, "_last_dialog_key", None)
        if classic and enabled and dialog and dialog[0] == hwnd and router.window is None:
            action = dialog_command(gesture, node)
            if action:
                return "reaper:" + action
        return router.route(gesture, hwnd, active=active, enabled=enabled,
                            editable=bool(node and (node.role in _TEXT_ROLES or is_spin_field(node))), classic=classic)

    def _reaper_dispatch(self, command, context):
        from .winevents import foreground_window
        from ..apps import reaper
        if not context:
            return
        hwnd, sequence = context
        profile = self._active_profile()
        epoch = getattr(self, "_keyboard_profile_epoch", 0)
        def valid():
            return (hwnd == foreground_window() and self._keyboard_focus_is_current()
                    and self._active_profile() == profile
                    and epoch == getattr(self, "_keyboard_profile_epoch", 0)
                    and not self._focus_state()[0] and not self.sr.speech.asleep
                    and not getattr(self, "secure", False)
                    and sequence == getattr(self, "_key_event_sequence", 0)
                    and reaper.is_reaper(getattr(self._focus_node(), "app_name", "")))
        if not valid():
            return
        # A commit is accepted only after Kasa actually received a current preview.
        # Starting another command consumes that local permission; opening the
        # one-key REAPER layer itself does not.
        preview = getattr(self, "_reaper_preview_ready", None)
        if command != "layer":
            self._reaper_preview_ready = None
        if command == "param_apply" and not (preview and preview[0] == hwnd
                                                and time.monotonic() - preview[1] <= 30):
            self.say("No current parameter preview. Preview the value again before applying.",
                     SpeechPriority.DIRECT_REQUEST)
            return
        if command.startswith("dialog_") or command in ("monitor_save", "monitor_read"):
            if profile != "classic":
                self.say("REAPER dialog bookmarks and dialog monitoring are available in Kasa Classic.", SpeechPriority.DIRECT_REQUEST)
                return
            self._request("reaper_dialog", command, sequence)
            return
        if command == "pass":
            self.sr.input_manager.pass_through_next = True
            self.say("Pass next key through.", SpeechPriority.DIRECT_REQUEST)
            return
        messages = {"layer": "REAPER commands. Press H for help, or Escape to close.",
                    "close": "REAPER layer closed.", "unknown": "REAPER layer closed. Unassigned key.",
                    "help": reaper.HELP}
        if command in messages:
            self.say(messages[command], SpeechPriority.DIRECT_REQUEST)
            return
        if command == "setup":
            try:
                path = reaper.install_script()
                message = ("Kasa REAPER bridge copied to the REAPER Scripts folder. In REAPER open the Actions list "
                           "with question mark. Choose New action, Load ReaScript, then select Kasa REAPER Bridge.lua. "
                           "Run the action once per REAPER session. File location: " + str(path))
            except (OSError, KeyError):
                message = "Could not install the REAPER bridge. Check the REAPER installation and try again."
            if valid():
                self.say(message, SpeechPriority.DIRECT_REQUEST)
            return
        bridge = getattr(self, "_reaper_bridge", None)
        if bridge is None:
            bridge = self._reaper_bridge = reaper.Bridge()
        if command == "monitor":
            self._reaper_toggle_monitor(bridge, hwnd)
            return
        if command == "transport_monitor":
            self._reaper_transport_monitor(bridge, hwnd)
            return
        def worker():
            result = bridge.request(command, valid=valid)
            if result and valid():
                health = reaper.bridge_health(result)
                if health is not None:
                    self._watch_health().record("reaper_bridge", *health)
                if result == "Unsupported REAPER command." and command in ("markers", "tempo", "routing"):
                    result = "This REAPER bridge may be outdated. Stop the old companion, copy the new script with the REAPER layer then O, and run the updated companion."
                if command == "param_apply" and result == reaper.NOT_CONNECTED:
                    result = "Effect edit result not confirmed. Review the current value and Undo before trying again."
                if "\n" in result:
                    self._show_lines("REAPER " + ("effects" if command == "fx" else "results"),
                                     result.splitlines(), newest_first=False)
                else:
                    self.say(result, SpeechPriority.DIRECT_REQUEST)
                if (command in ("param_preview_up", "param_preview_down", "param_fine_up", "param_fine_down")
                        and result.startswith("Preview:") and valid()
                        and not self.sr.speech.silenced(SpeechPriority.DIRECT_REQUEST)):
                    self._reaper_preview_ready = (hwnd, time.monotonic())
        threading.Thread(target=worker, daemon=True, name="kasa-reaper").start()

    def _reaper_toggle_monitor(self, bridge, hwnd):
        """Opt-in monitoring: foreground only, rate limited, and lower priority than reading."""
        from ..apps.reaper import CompressorFeedback, is_reaper, NOT_CONNECTED
        from .winevents import foreground_window
        previous = getattr(self, "_reaper_monitor_stop", None)
        if previous is not None and not previous.is_set():
            previous.set()
            self.say("REAPER compressor monitoring off.", SpeechPriority.DIRECT_REQUEST)
            return
        stop = self._reaper_monitor_stop = threading.Event()
        feedback = CompressorFeedback()
        profile = self._active_profile()
        epoch = getattr(self, "_keyboard_profile_epoch", 0)
        meter_source = "kasa-reaper-meter-" + str(id(stop))
        def active():
            return (not stop.is_set() and not self._stop.is_set()
                    and hwnd == foreground_window() and self._keyboard_focus_is_current()
                    and self._active_profile() == profile
                    and epoch == getattr(self, "_keyboard_profile_epoch", 0)
                    and not self._focus_state()[0] and not getattr(self, "secure", False)
                    and not self.sr.speech.asleep
                    and is_reaper(getattr(self._focus_node(), "app_name", "")))
        def worker():
            self.say("REAPER compressor monitoring on. Press modifier plus Alt plus Shift plus Z then M to stop.",
                     SpeechPriority.DIRECT_REQUEST)
            misses = 0
            try:
                while active():
                    sequence = getattr(self, "_key_event_sequence", 0)
                    def valid_sample():
                        return active() and sequence == getattr(self, "_key_event_sequence", 0)
                    report = bridge.request("compressor", valid=valid_sample, background=True)
                    if not active():
                        break
                    if valid_sample():
                        if report == NOT_CONNECTED:
                            misses += 1
                            if misses >= 3:
                                self.say(report + " Monitoring stopped.", SpeechPriority.DIRECT_REQUEST)
                                break
                        elif report.startswith(("Gain reduction is not exposed", "Select a track")):
                            self.say(report + " Monitoring stopped.", SpeechPriority.DIRECT_REQUEST)
                            break
                        elif report and report != "REAPER is busy. Try again.":
                            misses = 0
                        words = feedback.update(report, time.monotonic())
                        if words:
                            self.sr.speech.speak_if_idle(words, app_name=meter_source)
                    stop.wait(0.8)
            finally:
                stop.set()
                self.sr.speech.drop_from(meter_source)
        threading.Thread(target=worker, daemon=True, name="kasa-reaper-monitor").start()

    def _reaper_transport_monitor(self, bridge, hwnd):
        """Announce observed state changes, not guessed key actions or continuous time."""
        from ..apps.reaper import TransportFeedback, is_reaper, NOT_CONNECTED
        from .winevents import foreground_window
        previous = getattr(self, "_reaper_transport_stop", None)
        if previous is not None and not previous.is_set():
            previous.set()
            self.say("REAPER transport announcements off.", SpeechPriority.DIRECT_REQUEST)
            return
        stop = self._reaper_transport_stop = threading.Event()
        feedback = TransportFeedback()
        profile = self._active_profile()
        epoch = getattr(self, "_keyboard_profile_epoch", 0)
        source = "kasa-reaper-transport-" + str(id(stop))
        def active():
            return (not stop.is_set() and not self._stop.is_set()
                    and hwnd == foreground_window() and self._keyboard_focus_is_current()
                    and self._active_profile() == profile
                    and epoch == getattr(self, "_keyboard_profile_epoch", 0)
                    and not self._focus_state()[0] and not getattr(self, "secure", False)
                    and not self.sr.speech.asleep
                    and is_reaper(getattr(self._focus_node(), "app_name", "")))
        def worker():
            self.say("REAPER transport announcements on. Press modifier plus Alt plus Shift plus Z then R to stop.",
                     SpeechPriority.DIRECT_REQUEST)
            misses = 0
            try:
                while active():
                    sequence = getattr(self, "_key_event_sequence", 0)
                    def valid_sample():
                        return active() and sequence == getattr(self, "_key_event_sequence", 0)
                    report = bridge.request("transport", valid=valid_sample, background=True)
                    if valid_sample():
                        if report.startswith("Transport:"):
                            misses = 0
                            words = feedback.pending(report)
                            if words and self.sr.speech.speak_if_idle(words, app_name=source):
                                feedback.mark_spoken(report)
                        elif report and report != "REAPER is busy. Try again.":
                            misses += 1
                            if misses >= 3:
                                detail = NOT_CONNECTED if report == NOT_CONNECTED else "Transport data unavailable. Reload the updated bridge."
                                self.say(detail + " Transport announcements stopped.", SpeechPriority.DIRECT_REQUEST)
                                break
                    stop.wait(0.35)
            finally:
                stop.set()
                self.sr.speech.drop_from(source)
        threading.Thread(target=worker, daemon=True, name="kasa-reaper-transport").start()

    def _reaper_dialog_now(self, reader, operation, sequence, hwnd):
        from ..apps import reaper
        from .winevents import foreground_window
        def valid():
            return (hwnd == foreground_window() and self._active_profile() == "classic"
                    and sequence == getattr(self, "_key_event_sequence", 0)
                    and not self._focus_state()[0])
        if not valid():
            return
        focus = reader.focused_element(poll=True)
        if focus is None:
            return
        node = reader.element_to_node(focus)
        key = reaper.dialog_key(node)
        if not key or not reaper.is_reaper(node.app_name) or node.is_protected:
            return
        # Restrict to the nearest real native dialog; never search the desktop or another project window.
        walker = reader._uia.ControlViewWalker
        root = focus
        for _ in range(20):
            if not root:
                break
            try:
                is_dialog = root.CurrentClassName == "#32770" or root.GetCurrentPropertyValue(30174) is True
            except Exception:
                is_dialog = False
            if is_dialog:
                break
            root = walker.GetParentElement(root)
        else:
            root = None
        if not root or not valid():
            self.say("No identifiable REAPER dialog.", SpeechPriority.DIRECT_REQUEST)
            return
        if operation == "dialog_help":
            kind = reaper.dialog_kind(key)
            if kind in ("actions", "effects"):
                words = ("Control Shift F moves to the filter. Control Shift L moves to the results. "
                         "Control Shift C closes Actions or focuses the close control in Add FX. ")
            else:
                words = ""
            if kind in ("actions", "tracks", "render", "undo", "media"):
                words += "Control plus screen reader modifier plus numbers 1 through 0 reads exposed columns. "
            self.say(words + reaper.HELP, SpeechPriority.DIRECT_REQUEST)
            return
        if operation in ("dialog_filter", "dialog_results", "dialog_close"):
            if reaper.dialog_kind(key) not in ("actions", "effects"):
                return
            from types import SimpleNamespace
            roles = {"dialog_filter": (50004,), "dialog_results": (50008, 50036),
                     "dialog_close": (50000,)}[operation]
            conditions = [reader._uia.CreatePropertyCondition(30003, role) for role in roles]
            condition = conditions[0]
            for other in conditions[1:]:
                condition = reader._uia.CreateOrCondition(condition, other)
            found = root.FindAll(4, condition)
            count = found.Length if found else 0
            if count > 120:
                self.say("Too many controls to identify safely.", SpeechPriority.DIRECT_REQUEST)
                return
            scored = []
            for index in range(count):
                el = found.GetElement(index)
                candidate = reader.element_to_node(el)
                score = reaper.dialog_target_score(operation, candidate)
                if score and el.CurrentIsKeyboardFocusable:
                    scored.append((score, el, candidate))
            top = max((x[0] for x in scored), default=0)
            best = [x for x in scored if x[0] == top]
            if not valid():
                return
            if len(best) != 1:
                self.say("The requested dialog control is not uniquely exposed.", SpeechPriority.DIRECT_REQUEST)
                return
            _, el, candidate = best[0]
            if (operation == "dialog_close" and reaper.dialog_kind(key) == "actions"
                    and candidate.name.casefold().replace("&", "").strip() == "close"):
                # Explicit Close in Actions only. In Add FX, invoking Close could insert an effect.
                outcome = reader.activate(SimpleNamespace(handle=el))
                if outcome != "invoke":
                    self.say("Close was not invoked. Use Escape or the Close button.", SpeechPriority.DIRECT_REQUEST)
                return
            if reader.set_focus_to(el):
                self.say(reaper.monitored_words(candidate) or "Focus moved.", SpeechPriority.DIRECT_REQUEST)
            else:
                self.say("The dialog control could not receive focus.", SpeechPriority.DIRECT_REQUEST)
            return
        if operation.startswith("dialog_column:"):
            if reaper.dialog_kind(key) not in ("actions", "tracks", "render", "undo", "media"):
                return
            from ..core.models import Role
            column = int(operation.split(":")[1])
            row_el, row = focus, node
            if node.role == Role.CELL:
                parent = walker.GetParentElement(focus)
                if parent:
                    parent_node = reader.element_to_node(parent)
                    if parent_node.role in (Role.ROW, Role.LIST_ITEM):
                        row_el, row = parent, parent_node
            cells = []
            if row.role in (Role.ROW, Role.LIST_ITEM):
                child = walker.GetFirstChildElement(row_el)
                while child and len(cells) < 40:
                    cells.append(reader.element_to_node(child))
                    child = walker.GetNextSiblingElement(child)
                if child:
                    cells = []  # refuse truncated column lists
            words = reaper.column_words(row, cells, column)
            if valid():
                self.say(words or f"Column {column} is not exposed by this REAPER row.", SpeechPriority.DIRECT_REQUEST)
            return
        if operation == "monitor_save":
            identity = reaper.control_identity(node)
            if identity is None:
                self.say("This control has no stable accessible identity. Monitor not saved.", SpeechPriority.DIRECT_REQUEST)
                return
            self._reaper_monitor_object = (hwnd, reader.runtime_key(root), key, identity)
            self.say("Monitor control saved: " + node.name, SpeechPriority.DIRECT_REQUEST)
            return
        if operation == "monitor_read":
            saved_monitor = getattr(self, "_reaper_monitor_object", None)
            if not saved_monitor or saved_monitor[:3] != (hwnd, reader.runtime_key(root), key):
                self.say("No monitor control in this open dialog.", SpeechPriority.DIRECT_REQUEST)
                return
            saved = saved_monitor[3]
        else:
            saved = None
        bookmarks = self.sr.settings.reaper_dialog_bookmarks
        if operation == "dialog_save":
            identity = reaper.control_identity(node)
            if identity is None:
                self.say("This control has no stable accessible identity. Bookmark not saved.")
                return
            bookmarks[key] = identity
            self._save_settings_soon()
            self.say("Dialog bookmark saved: " + node.name, SpeechPriority.DIRECT_REQUEST)
            return
        saved = saved if operation == "monitor_read" else bookmarks.get(key)
        if not saved:
            return
        condition = reader._uia.CreatePropertyCondition(30011, saved["id"])
        found = root.FindAll(4, condition)
        matches = []
        count = found.Length if found else 0
        if count > 40:
            self.say("Too many matching controls. No focus moved.", SpeechPriority.DIRECT_REQUEST)
            return
        for i in range(count):
            el = found.GetElement(i)
            candidate = reader.element_to_node(el)
            if reaper.matches_control(candidate, saved):
                matches.append(el)
        if not valid():
            return
        if operation == "monitor_read":
            if len(matches) == 1:
                words = reaper.monitored_words(reader.element_to_node(matches[0]))
                if valid():
                    self.say(words or "Monitor control unavailable.", SpeechPriority.DIRECT_REQUEST)
            else:
                self.say("Monitor control missing or ambiguous.", SpeechPriority.DIRECT_REQUEST)
            return
        if len(matches) == 1 and reader.set_focus_to(matches[0]):
            self.say("Dialog bookmark: " + saved["name"], SpeechPriority.DIRECT_REQUEST)
        else:
            self.say("The saved dialog control is missing or ambiguous. No focus moved.", SpeechPriority.DIRECT_REQUEST)

    # ------------------------------------------------------------------ Premiere Pro (the Kasa plugin, Kasa Link)
    def _start_app_link(self) -> None:
        from ..apps.app_link import Server

        def on_event(app, msg):
            if msg.get("event") == "connected":
                self.log(f"kasa link: {app} connected, version {msg.get('version', '')}")
                if getattr(self, "_premiere_active", False):
                    self.say("Premiere is connected to Kasa.", SpeechPriority.BACKGROUND)
            elif msg.get("event") == "disconnected":
                self.log(f"kasa link: {app} disconnected")
        self._app_link = Server(on_event=on_event)
        if self._stop.is_set():
            return
        if not self._app_link.start():
            self.log("kasa link: no free port (47830 to 47833)")
        if self._stop.is_set():
            self._app_link.stop()

    def _premiere_key_of(self, gesture: str):
        from ..apps.app_link import KEYS
        from ..core.input_manager import canonical_gesture
        table = getattr(self, "_premiere_keys", None)
        if table is None:
            table = self._premiere_keys = {canonical_gesture(k): v for k, v in KEYS.items()}
        return table.get(canonical_gesture(gesture))

    def _premiere_run(self, kind: str) -> None:
        from ..apps import app_link
        from ..core.histories import PickList
        if kind == "help":
            self.say(app_link.HELP, SpeechPriority.DIRECT_REQUEST)
            return
        if kind == "install":
            self.say(self._premiere_install(), SpeechPriority.DIRECT_REQUEST)
            return
        server = getattr(self, "_app_link", None)
        link = server.link("premiere") if server is not None else None
        if link is None:
            self.say(app_link.NOT_CONNECTED, SpeechPriority.DIRECT_REQUEST)
            return

        def answer(question, **args):
            reply = link.ask(question, **args)
            if reply is None:
                return None
            if "error" in reply:
                self.log(f"premiere: {question} failed")  # never the project's content
                return None
            return reply.get("result")
        st = answer("status") or {}
        said = ""
        if kind == "time":
            said = app_link.status_words(st)
        elif kind == "location":
            at = answer("at_playhead") or {}
            said = app_link.location_words(st, at.get("clips", []))
        elif kind == "selection":
            sel = answer("selection") or {}
            said = app_link.selection_words(st, sel.get("clips", []))
        elif kind == "tracks":
            tracks = (answer("tracks") or {}).get("tracks", [])
            if not tracks:
                said = "No tracks." if st.get("sequence") else "No sequence is open in Premiere."
            else:
                said = self._open_pick(PickList("Tracks", tracks, app_link.track_words, lambda t: "",
                                                help_text="Up and Down to hear each track, Escape closes."))
        elif kind == "markers":
            markers = (answer("markers") or {}).get("markers", [])
            if not markers:
                said = "No markers in this sequence." if st.get("sequence") else "No sequence is open in Premiere."
            else:
                fps = app_link.fps_of(st.get("timebase"))

                def go(m):
                    ok = (answer("seek", seconds=m.get("start", 0)) or {}).get("ok")
                    return f"Playhead at {m.get('name') or 'the marker'}." if ok else "Premiere did not move."
                said = self._open_pick(PickList("Markers", markers, lambda m: app_link.marker_words(m, fps), go,
                                                help_text="Enter moves the playhead to the marker, Escape closes."))
        if said:
            self.say(said, SpeechPriority.DIRECT_REQUEST)

    def _premiere_install(self) -> str:
        """Install the Kasa plugin for Premiere with Adobe's own installer (Creative Cloud), as Adobe documents for
        plugins shared outside its marketplace."""
        import subprocess
        ccx = os.path.join(os.path.dirname(sys.executable), "Premiere", "KasaBridge.ccx")
        if not os.path.isfile(ccx):
            return "The Kasa plugin for Premiere is missing from Kasa's folder. Reinstall Kasa, then try again."
        upia = os.path.join(os.environ.get("CommonProgramFiles", r"C:\Program Files\Common Files"), "Adobe",
                            "Adobe Desktop Common", "RemoteComponents", "UPI", "UnifiedPluginInstallerAgent",
                            "UnifiedPluginInstallerAgent.exe")
        if os.path.isfile(upia):
            try:
                done = subprocess.run([upia, "/install", ccx], capture_output=True, text=True, timeout=120,
                                      creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                out = (done.stdout or "") + (done.stderr or "")
                self.log(f"premiere: plugin install exit {done.returncode}")
                if done.returncode == 0 or "successful" in out.lower():
                    return ("The Kasa plugin is installed. Restart Premiere, then open the Window menu, UXP Plugins, "
                            "Kasa Bridge, once. Kasa says when Premiere connects.")
            except (OSError, subprocess.SubprocessError):
                self.log("premiere: plugin installer did not run")
        try:
            os.startfile(ccx)  # Creative Cloud installs it, as when you double-click the file
        except OSError:
            return "Creative Cloud is needed to install Premiere plugins, and it was not found."
        return ("Creative Cloud is installing the Kasa plugin and may ask you to confirm. Then restart Premiere and "
                "open the Window menu, UXP Plugins, Kasa Bridge, once.")

    # ------------------------------------------------------------------ vMix (its TCP API on this computer)
    def _vmix_key_of(self, gesture: str):
        from ..apps.vmix import KEYS
        from ..core.input_manager import canonical_gesture
        table = getattr(self, "_vmix_keys", None)
        if table is None:
            table = self._vmix_keys = {canonical_gesture(k): v for k, v in KEYS.items()}
        return table.get(canonical_gesture(gesture))

    def _vmix_client(self):
        from ..apps.vmix import Client
        if getattr(self, "_vmix", None) is None:
            self._vmix = Client()
        return self._vmix

    def _vmix_command(self, entry) -> None:
        threading.Thread(target=self._vmix_run, args=(entry[0],), name="kasa-vmix", daemon=True).start()

    def _vmix_run(self, kind: str) -> None:
        from ..apps import vmix
        if kind == "help":
            self.say(vmix.HELP, SpeechPriority.DIRECT_REQUEST)
            return
        client = self._vmix_client()
        st = client.state()
        if st is None:
            self.say(vmix.NOT_CONNECTED, SpeechPriority.DIRECT_REQUEST)
            return
        self._vmix_state = st
        said = ""
        if kind == "live":
            said = vmix.live_summary(st)
        elif kind == "outputs":
            said = vmix.output_summary(st)
        elif kind == "inputs":
            said = self._vmix_inputs(st)
        elif kind in ("cut", "fade"):
            ok = client.function("Cut") if kind == "cut" else client.function("Fade", Duration=1000)
            said = "" if ok else "vMix did not take that."  # the event says what went live
        elif kind == "record":
            said = "" if client.function("StartStopRecording") else "vMix did not take that."
        elif kind == "black":
            said = "" if client.function("FadeToBlack") else "vMix did not take that."
        elif kind == "stream":
            if st.streaming:
                answer = self._ask_user("Stop streaming? Viewers will see the stream end.", "vMix",
                                        choices=["Stop streaming", "Keep streaming"], restore=True)
                if answer == "Stop streaming":
                    said = "" if client.function("StopStreaming") else "vMix did not take that."
                else:
                    said = "Still streaming."
            else:
                answer = self._ask_user("Start streaming? What is live will go out to your viewers.", "vMix",
                                        choices=["Start streaming", "Do not stream"], restore=True)
                if answer == "Start streaming":
                    said = "" if client.function("StartStreaming") else "vMix did not take that."
                else:
                    said = "Not streaming."
        if said:
            self.say(said, SpeechPriority.DIRECT_REQUEST)

    def _vmix_inputs(self, st) -> str:
        from ..apps import vmix
        from ..core.histories import PickList
        client = self._vmix_client()

        def preview(inp):
            return f"Preview: {inp.title}." if client.function("PreviewInput", Input=inp.number) else "vMix did not take that."

        def letter(key, inp):
            if key == "c":
                return "" if client.function("CutDirect", Input=inp.number) else "vMix did not take that."
            if key == "f":
                return "" if client.function("Fade", Input=inp.number, Duration=1000) else "vMix did not take that."
            return None
        said = self._open_pick(PickList("vMix inputs", st.inputs, lambda inp: vmix.input_words(st, inp), preview,
                                        letter, help_text="Enter puts it in preview, C cuts it live, F fades it live, "
                                                          "Escape closes."))
        return said

    def _vmix_watch(self) -> None:
        """Say what goes live, what goes into preview, and recording or streaming starting or stopping, as vMix
        reports it (also when a controller or another person did it). Several events of one cut are said together."""
        from ..apps import vmix
        pending: list = []
        lock = threading.Lock()

        def flush():
            with lock:
                words, pending[:] = " ".join(pending), []
            if words:
                priority = SpeechPriority.DIRECT_REQUEST if getattr(self, "_vmix_active", False) \
                    else SpeechPriority.BACKGROUND
                self.say(words, priority)

        def on_line(line):
            if not line.startswith("ACTS OK Input") and not line.startswith(("ACTS OK Recording", "ACTS OK Streaming",
                                                                              "ACTS OK External", "ACTS OK Overlay",
                                                                              "ACTS OK FadeToBlack")):
                return
            st = getattr(self, "_vmix_state", None)
            if line.startswith("ACTS OK Input") and (st is None or not st.inputs):
                st = self._vmix_client().state() or st  # input names, so Kasa says the name, not a number
                self._vmix_state = st
            words = vmix.event_words(line, st)
            if not words:
                return
            with lock:
                first = not pending
                if words not in pending:
                    pending.append(words)
            if first:
                threading.Timer(0.15, flush).start()

        def refresh_names(line):
            # A new input added or renamed: read the names again before the next announcement.
            if line.startswith("ACTS OK Input "):
                st = getattr(self, "_vmix_state", None)
                parts = line.split()
                if st is not None and len(parts) > 3 and parts[3].isdigit() and int(parts[3]) > len(st.inputs):
                    self._vmix_state = None
            on_line(line)
        vmix.watch(refresh_names, self._stop)

    def _access_field_navigation_request(self, *, catalog=False) -> str:
        from .winevents import foreground_window
        from .uia_adapter import foreground_process_id, process_name
        title = "Access object navigation" if catalog else "Access field navigation"
        hwnd, pid = foreground_window(), foreground_process_id()
        if not hwnd or not pid or (process_name(pid) or "").casefold().removesuffix(".exe") != "msaccess":
            return "Open a Microsoft Access database first." if catalog else "Open a Microsoft Access form first."
        if (self._focus_state()[0] or self.sr.speech.asleep or getattr(self, "secure", False)
                or getattr(self.sr.speech, "_viewer_path", None)):
            return title + " is unavailable in a protected session or while the speech transcript viewer is on."
        if self.mode == "pick" and getattr(getattr(self, "_pick", None), "title", "") == title:
            self._close_transient_mode(title + " closed")
            return title + " closed."
        if self.mode not in ("app", "focus", "browse"):
            return "Close the current review first."
        return self._access_field_navigation_start(hwnd, pid, catalog=True) if catalog else self._access_field_navigation_start(hwnd, pid)

    def _access_field_navigation_start(self, hwnd, pid, selected=None, *, catalog=False) -> str:
        from .winevents import foreground_window
        from .uia_adapter import foreground_process_id
        from ..enterprise.access_navigation import review_access_fields, focus_access_field
        from ..enterprise.access_catalog import review_access_objects, select_access_object, LABELS
        from ..apps.studio_review import ReviewDeadline
        from ..core.histories import PickList

        # Share the local control-review watchdog; never stack COM workers on a stalled Access provider.
        lock = self.__dict__.setdefault("_studio_review_lock", threading.Lock())
        if not lock.acquire(blocking=False):
            return "Control review is still busy. Try again in a moment."
        title = "Access object navigation" if catalog else "Access field navigation"
        sequence = getattr(self, "_key_event_sequence", 0)
        epoch = getattr(self, "_keyboard_profile_epoch", 0)
        deadline = time.monotonic() + 4.0
        attempt = ReviewDeadline(deadline, lambda ok, reason: self._watch_health().record(
            ("access_object_navigation" if catalog else "access_field_navigation"), ok, reason), clock=time.monotonic)

        def scope():
            try:
                return (not self._stop.is_set() and foreground_window() == hwnd and foreground_process_id() == pid
                        and epoch == getattr(self, "_keyboard_profile_epoch", 0)
                        and not self._focus_state()[0] and not self.sr.speech.asleep
                        and not getattr(self.sr.speech, "_viewer_path", None)
                        and not getattr(self, "secure", False))
            except Exception:
                return False

        def current():
            return scope() and sequence == getattr(self, "_key_event_sequence", 0)

        def valid():
            return current() and not attempt.expired and time.monotonic() < deadline

        def report_timeout():
            if attempt.check() and current():
                self.say(title + " timed out. "
                         + ("Focus may have moved; check the current Access object or field. " if selected is not None else "")
                         + "Kasa will not retry until the original request returns.")

        def run():
            outcome, reason, initialized = None, "", False
            try:
                if not valid():
                    return
                import pythoncom
                pythoncom.CoInitialize()
                initialized = True
                if not valid():
                    return
                if catalog:
                    if selected is not None:
                        snapshot, item = selected
                        status = select_access_object(hwnd, snapshot, item, valid)
                        outcome = status != "unconfirmed"
                        reason = "unconfirmed_object_selection" if not outcome else ""
                        report_timeout()
                        attempt.finish(outcome, reason)
                        if valid():
                            self.say({
                                "selected": "Access confirms the requested object is selected in the Navigation Pane. Nothing opened. Use Access's own keys to open it if desired.",
                                "already": "That object is already selected. No request sent.",
                                "stale": "The database or object state changed, or an object is open. No selection request sent.",
                                "unconfirmed": "Access did not confirm selection. No retry. Check the Navigation Pane.",
                            }.get(status, "Access selection could not be verified."))
                        return
                    snapshot = review_access_objects(hwnd, valid)
                    if not valid():
                        return
                    outcome = True
                    attempt.finish(True)
                    if snapshot is None:
                        self.say("The foreground Access database catalog is unavailable. Use the ordinary Navigation Pane.")
                        return
                    entries = snapshot.objects
                    self.log(f"access object navigation objects={len(entries)} partial={int(snapshot.partial)}")
                    if not entries:
                        self.say("No eligible saved tables, queries, forms or reports were found." +
                                 (" Partial catalog." if snapshot.partial else ""))
                        return

                    self_runtime = self

                    class AccessObjectPick(PickList):
                        explicit_adjustment_confirmation = True
                        pending = None

                        def key(self, key):
                            if not scope():
                                self.pending = None
                                return "Access window changed. Review closed.", True
                            if key in ("t", "q", "f", "r"):
                                self.pending = None
                                kind = "tqfr".index(key)
                                matches = [i for i, obj in enumerate(self.entries) if obj.kind == kind]
                                if not matches:
                                    return f"No {LABELS[kind]} objects in this catalog.", False
                                self.pos = next((i for i in matches if i > self.pos), matches[0])
                                return self.current(), False
                            if key not in ("enter", "space", "x", "y"):
                                self.pending = None
                                return super().key(key)
                            if not snapshot.can_select:
                                self.pending = None
                                return ("Review only. Close open database objects and select a saved object in the Navigation Pane first. "
                                        "A partial catalog cannot select objects."), False
                            item = self.entries[self.pos]
                            if key == "y":
                                pending, self.pending = self.pending, None
                                if pending is None or pending[0] is not item or time.monotonic() >= pending[1]:
                                    return "No active object preview. Press Enter or X first.", False
                                return self_runtime._access_field_navigation_start(hwnd, pid, (snapshot, item), catalog=True), True
                            self.pending = None
                            if item.current:
                                return "That object was already selected in the snapshot.", False
                            self.pending = (item, time.monotonic() + 30)
                            return (f"Preview selecting {item.speech()} in the Navigation Pane. "
                                    "No opening or query execution. Press Y within 30 seconds to confirm, or navigate to cancel."), False

                    hint = ("Up and Down read objects. T tables, Q queries, F forms, R reports. Escape closes. "
                            + ("Enter or X previews selection, Y confirms." if snapshot.can_select else
                               "Review only: select an object with all tables, queries, forms and reports closed to enable selection."))
                    if snapshot.partial:
                        hint = "Partial catalog. " + hint
                    pick = AccessObjectPick(title, entries, lambda item: item.speech(),
                                            lambda item: "Press Enter to preview.", help_text=hint)
                    pick.review_scope = scope
                    current = [i for i, item in enumerate(entries) if item.current]
                    if len(current) == 1:
                        pick.pos = current[0]
                    if valid():
                        self.say(self._open_pick(pick), SpeechPriority.DIRECT_REQUEST)
                    return
                if selected is not None:
                    status = focus_access_field(hwnd, selected, valid)
                    outcome = status != "unconfirmed"
                    reason = "unconfirmed_field_focus" if not outcome else ""
                    report_timeout()
                    attempt.finish(outcome, reason)
                    if valid():
                        self.say({
                            "focused": "Access confirms focus on the requested field. Press Kasa plus Control plus Shift plus E to read its displayed contents.",
                            "already": "That field is already focused. No focus request sent.",
                            "stale": "The form, record or field changed, or the record is not clean. No focus request sent.",
                            "unconfirmed": "Access did not confirm focus on that field. No retry. Check the active field.",
                        }.get(status, "Access field focus could not be verified."))
                    return
                record, entries, limited = review_access_fields(hwnd, valid)
                if not valid():
                    return
                outcome = True
                attempt.finish(True)
                if record is None:
                    self.say("Native field navigation needs an existing clean Access record in Form view. "
                             "Finish or cancel pending edits and reopen. If the form does not expose a record bookmark, use Tab or ordinary control review.")
                    return
                # Never record a database path, bookmark, object name, label or value in diagnostics.
                self.log(f"access field navigation controls={len(entries)} partial={int(limited)}")
                if not entries:
                    self.say("No eligible visible native detail fields. Try the ordinary control review or Tab navigation.")
                    return

                class AccessFieldPick(PickList):
                    explicit_adjustment_confirmation = True
                    pending = None

                    def key(self, key):
                        if key not in ("enter", "space", "x", "y"):
                            self.pending = None
                            return super().key(key)
                        if not scope():
                            self.pending = None
                            return "Access window changed. No focus request.", True
                        if limited:
                            self.pending = None
                            return "Partial field review. Use native Tab navigation or open a smaller form.", False
                        item = self.entries[self.pos]
                        if key == "y":
                            pending, self.pending = self.pending, None
                            if pending is None or pending[0] is not item or time.monotonic() >= pending[1]:
                                return "No active field preview. Press Enter or X first.", False
                            return self_runtime._access_field_navigation_start(hwnd, pid, item), True
                        self.pending = None
                        if item.focused:
                            return "That field was focused in the snapshot. No focus request.", False
                        self.pending = (item, time.monotonic() + 30)
                        return (f"Preview moving focus to {item.label}, record {record.record}. "
                                "Access may run its own field events when focus changes. "
                                "Press Y within 30 seconds to confirm, or navigate to cancel. No focus request yet."), False

                self_runtime = self
                hint = ("Form " + record.name + f", record {record.record}. Up and Down read native fields in tab order. "
                        "Enter or X previews moving focus, Y confirms, Escape closes. No values read or edits sent.")
                if limited:
                    hint = "Partial review. " + hint
                pick = AccessFieldPick("Access field navigation", entries, lambda item: item.speech(),
                                       lambda item: "Press Enter to preview.", help_text=hint)
                pick.review_scope = scope
                focused = [i for i, item in enumerate(entries) if item.focused]
                if len(focused) == 1:
                    pick.pos = focused[0]
                if valid():
                    self.say(self._open_pick(pick), SpeechPriority.DIRECT_REQUEST)
            except Exception as exc:
                outcome, reason = False, type(exc).__name__
                if valid():
                    self.say("Native " + title + " is unavailable. Use Tab or ordinary control review.")
            finally:
                try:
                    report_timeout()
                    attempt.finish(outcome, reason)
                    if initialized:
                        pythoncom.CoUninitialize()
                finally:
                    self._studio_review_timeout = None
                    lock.release()

        try:
            self._studio_review_timeout = report_timeout
            if selected is None:
                self.say("Reading Access saved objects." if catalog else "Reading Access native fields.")
            threading.Thread(target=run, name="kasa-access-object-navigation" if catalog else "kasa-access-field-navigation", daemon=True).start()
        except Exception:
            self._studio_review_timeout = None
            lock.release()
            raise
        return ""

    def _studio_review_request(self, task_profile=None) -> str:
        """Open a local, on-demand review without tying up the focus or dispatcher threads."""
        from ..apps.studio import studio_program
        from ..apps.studio_review import READ_ONLY_PROFILES, SPECIAL_PROFILES, STUDIO_VISUAL_PROFILES
        from .uia_adapter import foreground_process_id, process_name
        from .winevents import foreground_window
        hwnd, pid = foreground_window(), foreground_process_id()
        if not hwnd or not pid or pid == os.getpid():
            return "Open the application you want to review first."
        if self._focus_state()[0] or self.sr.speech.asleep or getattr(self, "secure", False):
            return "Control review is unavailable in a protected session."
        if task_profile in READ_ONLY_PROFILES | {"access_datasheet"} and getattr(self.sr.speech, "_viewer_path", None):
            return "Turn off the speech transcript viewer before reviewing confidential workplace data."
        app = (process_name(pid) or "").casefold().removesuffix(".exe")
        if not app:
            return "The foreground application could not be identified."
        studio = studio_program(app)
        office_names = {"msaccess": "Microsoft Access", "excel": "Excel", "winword": "Word",
                        "powerpnt": "PowerPoint", "outlook": "Outlook", "onenote": "OneNote",
                        "mspub": "Publisher", "visio": "Visio", "winproj": "Project"}
        if task_profile == "access_datasheet":
            if app != "msaccess":
                return "Open a Microsoft Access datasheet and focus a cell first."
            program, title = "access_datasheet", "Access datasheet"
        elif task_profile == "capcut_visual":
            # Access report text is local and read-only. Existing studio routing is unchanged.
            if app == "msaccess":
                if getattr(self.sr.speech, "_viewer_path", None):
                    return "Turn off the speech transcript viewer before reviewing Access visible text."
                program, title = "access_visual", "Microsoft Access visible text"
            else:
                key = studio.key if studio else "reaper" if app in ("reaper", "reaper64") else ""
                program = key + "_visual"
                if program not in STUDIO_VISUAL_PROFILES:
                    return "Open CapCut Desktop, Microsoft Access or a supported studio application first."
                title = (studio.name if studio else "REAPER") + " visible text"
        elif task_profile in SPECIAL_PROFILES:
            program, title = task_profile, SPECIAL_PROFILES[task_profile]
        elif studio:
            program = studio.key
            title = "Cubase and Nuendo" if program == "cubase" else studio.name
        elif app == "reaper":
            program, title = "reaper", "REAPER"
        elif app in office_names:
            program, title = ("access" if app == "msaccess" else "office"), office_names[app]
        else:
            # All other foreground windows, including employer-specific applications.
            # No executable-name assumptions about the customer's software.
            program, title = "workplace", "Window"
        title += " review" if program == "access_datasheet" else " control review"
        if self.mode == "pick" and getattr(getattr(self, "_pick", None), "title", "") == title:
            self._close_transient_mode("control review closed")
            return title + " closed."
        if self.mode not in ("app", "focus", "browse"):
            return "Close the current review first."
        return self._studio_review_start(hwnd, pid, title, program=program)

    def _studio_review_start(self, hwnd, pid, title, selected=None, *, program="cubase", adjustment=None) -> str:
        from ..apps.studio_review import (READ_ONLY_PROFILES, STUDIO_VISUAL_PROFILES, STUDIO_STATUS_PROFILES,
                                          ADJUSTMENT_PROFILES, ReviewDeadline, native_number, toggle_state_text, ordered, review_profile)
        from ..core.histories import PickList
        from .studio_review import adjust_item, toggle_item, select_timeline_item, focus_item, scan
        from .uia_adapter import UIAReader, foreground_process_id
        from .winevents import foreground_window

        java_review = False
        if program in READ_ONLY_PROFILES | {"workplace"} and selected is None:
            try:
                from .java_bridge import foreground_window_class
                java_hwnd, java_class = foreground_window_class()
                java_review = java_hwnd == hwnd and java_class.startswith("SunAwt")
            except Exception:
                pass
        if java_review and getattr(self.sr.speech, "_viewer_path", None):
            return "Turn off the speech transcript viewer before Java workplace review."
        visual = program in STUDIO_VISUAL_PROFILES
        route_visual = visual and program != "access_visual"
        switch_adjustment = adjustment == "toggle"
        clip_selection = adjustment == "select_clip"
        if adjustment is not None:
            if selected is None or selected.program != program:
                return "This control is not available for native adjustment."
            if clip_selection:
                if program != "capcut" or not selected.can_select_timeline:
                    return "This control is not available for native timeline selection."
            elif program not in ADJUSTMENT_PROFILES:
                return "This control is not available for native adjustment."
            elif switch_adjustment:
                if not selected.can_toggle:
                    return "This control is not available for native mixer switch adjustment."
            elif type(adjustment) is not int or adjustment not in (-1, 1) or not selected.can_adjust:
                return "This control is not available for native slider adjustment."
        visual_name = title.removesuffix(" control review").removesuffix(" visible text")
        if visual:
            from ..apps.capcut_visual import visible_area, visual_entries, revalidated_point
            from ..vision_comm.windows_ocr import foreground_window_rect, virtual_screen_rect
            try:
                target = foreground_window_rect()
                desktop = virtual_screen_rect()
                area = visible_area(target, desktop)
            except Exception:
                return f"{visual_name} window is unavailable."
            if target[0] != hwnd or not area:
                return f"{visual_name} window is not visible."
            if selected is not None and (not route_visual or selected.area != area or not selected.bounds):
                return "That text cannot be located safely. Open visible text review again."

        # Keep at most one worker, even if a provider hangs. Never retain UIA elements in a PickList.
        lock = self.__dict__.setdefault("_studio_review_lock", threading.Lock())
        if not lock.acquire(blocking=False):
            return "Control review is still busy. Try again in a moment."
        sequence = getattr(self, "_key_event_sequence", 0)
        profile_epoch = getattr(self, "_keyboard_profile_epoch", 0)
        deadline = time.monotonic() + (35.0 if visual else 4.0)
        profile = review_profile(program)
        component = "studio_review_" + program
        attempt = ReviewDeadline(deadline, lambda success, reason: self._watch_health().record(component, success, reason),
                                 clock=time.monotonic)

        def scope():
            try:
                return (not self._stop.is_set() and foreground_window() == hwnd
                        and foreground_process_id() == pid
                        and profile_epoch == getattr(self, "_keyboard_profile_epoch", 0)
                        and not self._focus_state()[0] and not self.sr.speech.asleep
                        and not ((java_review or program in READ_ONLY_PROFILES | {"access_datasheet", "access_visual"})
                                 and getattr(self.sr.speech, "_viewer_path", None))
                        and not getattr(self, "secure", False)
                        and (not visual or (foreground_window_rect() == target and virtual_screen_rect() == desktop)))
            except Exception:
                return False

        def current():
            return scope() and sequence == getattr(self, "_key_event_sequence", 0)

        def valid():
            return current() and not attempt.expired and time.monotonic() < deadline

        def report_timeout():
            if attempt.check() and current():
                if adjustment is not None:
                    self.say(("Timeline selection" if clip_selection else "Mixer switch adjustment" if switch_adjustment else "Slider adjustment") + " timed out. The result is unknown. Kasa will not retry. "
                             "Reopen control review after the provider responds to check the actual value.")
                    return
                self.say((f"{visual_name} text recognition did not respond in time. " if visual else "The application did not respond in time. ") +
                         "Kasa will not retry until the original request returns. "
                         "You can continue using the program or press Kasa plus O to read visible text.")

        def choose(item):
            if visual:
                if not route_visual:
                    return "Visible text review closed. No action sent to Access."
                if not item.bounds or not scope() or getattr(self, "_mouse_held", set()):
                    return "That text cannot be located safely. Open visible text review again."
                return self._studio_review_start(hwnd, pid, title, selected=item, program=program)
            if java_review or program in READ_ONLY_PROFILES or not item.can_focus:
                return "This control is available for review only. Its focus cannot be moved."
            if not scope():
                return "The original window is no longer available for review."
            return self._studio_review_start(hwnd, pid, title, selected=item, program=program)

        def run():
            outcome, reason = None, ""
            try:
                if not valid():
                    return
                if program == "access_datasheet":
                    from ..apps.datasheet_review import DatasheetPick
                    from .access_datasheet import scan_datasheet
                    reader = UIAReader()
                    entries, limited = scan_datasheet(reader, hwnd, pid, valid)
                    if not valid():
                        return
                    outcome = True
                    attempt.finish(True)
                    self.log(f"access datasheet review cells={len(entries)} partial={int(limited)}")
                    if not entries:
                        self.say("No visible grid cells with verified positions were exposed. Focus an Access datasheet cell. "
                                 "Use Kasa plus Control plus Shift plus E for the active field, or Kasa plus Alt plus Shift plus E for local visible text.")
                        return
                    pick = DatasheetPick(entries, limited)
                    pick.review_scope = scope
                    if valid():
                        self.say(self._open_pick(pick), SpeechPriority.DIRECT_REQUEST)
                    return
                if java_review:
                    bridge = self._java_bridge()
                    if bridge is None:
                        self.say("Java Access Bridge unavailable. Enable it using jabswitch minus enable, then restart the Java application.")
                        attempt.finish(False, "bridge_unavailable")
                        return
                    snapshot = bridge.snapshot_raw(hwnd, valid=valid)
                    if not valid():
                        return
                    if snapshot is None:
                        self.say("Java Access Bridge is not ready or did not respond. If needed, enable it using jabswitch minus enable, restart the Java application and retry.")
                        attempt.finish(False, "bridge_not_ready")
                        return
                    from ..apps.java_review import java_items
                    records, limited = snapshot
                    entries = ordered(java_items(records, program))
                elif visual:
                    ocr = self._get_ocr()
                    if not valid():
                        return
                    lines = ocr.recognize(*area, timeout=8.0)
                    if not valid():
                        return
                    if selected is not None:
                        from . import mouse
                        point = revalidated_point(selected, lines, area)
                        # Re-recognize and verify the destination is not an overlapping
                        # window or a held mouse button. Only move; do not activate.
                        outcome = True
                        attempt.finish(True)
                        if not point or not valid() or getattr(self, "_mouse_held", set()) or not mouse.pointer_target_is_safe(hwnd, point):
                            if valid():
                                self.say("The text moved or is not safely targetable. No pointer move or click.", SpeechPriority.DIRECT_REQUEST)
                            return
                        if not valid():
                            return
                        moved = mouse.move(*point)
                        if valid():
                            self.say("Pointer moved to " + selected.name + ". No click sent. This is recognized text, not a verified control."
                                     if moved else "Pointer move failed. No click sent.", SpeechPriority.DIRECT_REQUEST)
                        return
                    entries, limited = visual_entries(lines, area, program=program)
                    entries = ordered(entries)
                else:
                    reader = UIAReader()
                    if selected is not None:
                        if adjustment is not None:
                            status, result = (select_timeline_item(reader, hwnd, pid, selected, valid) if clip_selection
                                              else toggle_item(reader, hwnd, pid, selected, valid) if switch_adjustment
                                              else adjust_item(reader, hwnd, pid, selected, adjustment, valid))
                            outcome = status != "unconfirmed"
                            reason = "unconfirmed_adjustment" if not outcome else ""
                            report_timeout()
                            attempt.finish(outcome, reason)
                            if valid() and clip_selection:
                                self.say({
                                    "changed": "Application confirms the timeline item is selected. No editing command sent.",
                                    "different": "The application reports the timeline item is not selected. No retry.",
                                    "stale": "Timeline item changed or is not safely selectable. No selection sent.",
                                    "unconfirmed": "Timeline selection could not be confirmed. No retry.",
                                }.get(status, "Timeline selection not confirmed.") + " Reopen control review to verify selection and focus.")
                            elif valid():
                                control = "Mixer switch" if switch_adjustment else "Slider"
                                words = {
                                    "changed": "Mixer switch state confirmed: " if switch_adjustment else "Slider value confirmed at ",
                                    "different": "The application reports a different state: " if switch_adjustment else "The application reports a different value: ",
                                }
                                if status in words:
                                    actual = toggle_state_text(result) if switch_adjustment else native_number(result)
                                    self.say(words[status] + actual + ". Reopen control review for a fresh snapshot.")
                                elif status == "stale":
                                    self.say(control + " changed or is not safely adjustable. No adjustment sent. Reopen control review.")
                                else:
                                    self.say(control + " adjustment could not be confirmed. No retry. Reopen control review to check the actual state or value.")
                            return
                        moved = focus_item(reader, hwnd, pid, selected, valid)
                        if valid():
                            # An unavailable or changed control is not a provider failure.
                            outcome = True
                            attempt.finish(True)
                            self.say("Focus moved." if moved else
                                     "That control is no longer safe to focus. Open control review again.")
                        return
                    try:
                        found, limited = scan(reader, hwnd, pid, valid, program=program)
                    except Exception:
                        if program != "access" or not valid():
                            raise
                        found, limited = [], True  # Legacy Access form may still expose its metadata.
                    if not valid():
                        return
                    entries = ordered(item for item, _ in found)
                if program == "access":
                    from ..apps.studio_review import WORK_SECTIONS
                    if not any(item.section == WORK_SECTIONS[0] for item in entries):
                        from ..enterprise.office_com import access_form_review
                        extra, form_limited = access_form_review(hwnd, valid)
                        if not valid():
                            return
                        # Form metadata is explicitly read-only; never select or change a record.
                        entries = ordered([*entries, *extra])[:160]
                        limited = limited or form_limited or len(found) + len(extra) > 160
                if not valid():
                    return
                outcome = True
                attempt.finish(True)
                # Log counts only, never names, values, track titles or project contents.
                self.log(f"studio review app={program} controls={len(entries)} partial={int(limited)}")
                if not entries:
                    self.say(("Partial review. " if limited else "") +
                             (f"No visible text was recognized in {visual_name}. Reopen the intended panel and scan again." if visual else
                              "No named or reviewable controls were exposed in this window. " + profile.empty_tip +
                              " Use Tab or Kasa plus O to read visible text."))
                    return
                focused = [index for index, entry in enumerate(entries) if getattr(entry, "focused", False)]
                selected_timeline = [index for index, entry in enumerate(entries)
                                     if program == "capcut" and entry.is_timeline_item and entry.selected is True]
                def jump(letter, item):
                    if program == "capcut" and letter == "s":
                        if not selected_timeline:
                            return "No exposed selected timeline items in this snapshot. Selection may not be accessible."
                        index = next((i for i in selected_timeline if i > pick.pos), selected_timeline[0])
                        pick.pos = index
                        return f"Exposed selected timeline item {selected_timeline.index(index) + 1} of {len(selected_timeline)}. " + pick.current()
                    if not visual and program in STUDIO_STATUS_PROFILES and letter == "f":
                        if len(focused) != 1:
                            return "No unique focused control in this snapshot."
                        pick.pos = focused[0]
                        return pick.current()
                    section = profile.keys.get(letter)
                    if section is None:
                        return None
                    for index, entry in enumerate(pick.entries):
                        if entry.section == section:
                            pick.pos = index
                            return pick.current()
                    return ("No recognized " if visual else "No exposed ") + section.lower() + "."
                action_hint = (" Enter or Space locates recognized text with the pointer after rechecking. No clicks. Escape closes. " if route_visual else
                               " Visible text only. Enter, Space or Escape closes; no clicks. " if visual else
                               " Read only. Enter or Escape closes; no focus or transaction changes."
                               if java_review or program in READ_ONLY_PROFILES else
                               " Enter or Space moves focus only, never activates. Escape closes.")
                hint = ("Up and Down review the snapshot. " + profile.hint + action_hint +
                        " Reopen to read current values.")
                if java_review:
                    hint = "Java Access Bridge snapshot. " + hint
                if program in STUDIO_STATUS_PROFILES:
                    hint += " F returns to the focused control in this snapshot."
                if program in ADJUSTMENT_PROFILES:
                    if limited:
                        hint += " To adjust controls, open a smaller panel and review again."
                    else:
                        if any(item.can_adjust for item in entries):
                            hint += " Q previews a lower slider value, W previews a higher value, Y confirms."
                        if any(item.can_toggle for item in entries):
                            hint += " X previews one mute, solo or bypass switch change, Y confirms."
                if program == "capcut":
                    hint += " S cycles exposed selected timeline items."
                    if not limited and any(item.can_select_timeline for item in entries):
                        hint += " X previews selecting an exposed timeline item, Y confirms."
                if program == "capcut" or program + "_visual" in STUDIO_VISUAL_PROFILES:
                    hint += " For inaccessible drawn text, press Kasa plus Alt plus Shift plus E."
                if limited:
                    hint = "Partial review. " + hint
                class StudioAdjustmentPick(PickList):
                    pending = None
                    explicit_adjustment_confirmation = True

                    def key(self, key):
                        # Any other navigation or action cancels the preview, even if
                        # the user eventually returns to exactly the same control.
                        if key not in (("x", "y") if program == "capcut" else ("q", "w", "x", "y")):
                            self.pending = None
                            return super().key(key)
                        if not scope():
                            self.pending = None
                            return "Review window changed. No adjustment.", True
                        if limited:
                            self.pending = None
                            return "Partial review. Open a smaller panel before changing controls.", False
                        item = self.entries[self.pos]
                        if key == "y":
                            pending, self.pending = self.pending, None
                            if pending is None or pending[0] is not item or time.monotonic() >= pending[2]:
                                return ("No active preview. Press X for a timeline item." if program == "capcut"
                                        else "No active preview. Press Q or W for a slider, X for a mixer switch."), False
                            return choose_adjustment(item, pending[1]), True
                        self.pending = None
                        location = ", ".join((*item.context, item.name))
                        if key == "x":
                            if program == "capcut":
                                if item.is_timeline_item and item.selected is True:
                                    return "This timeline item is reported selected already. No selection sent.", False
                                if not item.can_select_timeline:
                                    return "This control does not expose a selectable timeline item.", False
                                self.pending = (item, "select_clip", time.monotonic() + 30)
                                return (f"{location}. Preview selecting this timeline item. "
                                        "This replaces the current selection within its selection container. "
                                        "Press Y within 30 seconds to confirm, or navigate to cancel. No edit or selection yet."), False
                            if not item.can_toggle:
                                return "This control does not expose an adjustable mute, solo or bypass switch.", False
                            self.pending = (item, "toggle", time.monotonic() + 30)
                            return (f"{location}. Currently {toggle_state_text(item.toggle)}. "
                                    f"Preview one toggle, expected {toggle_state_text(1 - item.toggle)}. "
                                    "The application may report a different or mixed state. Press Y within 30 seconds "
                                    "to confirm, or navigate to cancel. No change yet."), False
                        if not item.can_adjust:
                            return "This control does not expose an adjustable native slider.", False
                        direction = -1 if key == "q" else 1
                        target_value = item.range_info.target(direction)
                        if target_value is None:
                            return "Already at the slider limit. No adjustment.", False
                        self.pending = (item, direction, time.monotonic() + 30)
                        return (f"{location}. Preview {'decrease' if direction < 0 else 'increase'} from "
                                f"{native_number(item.range_info.value)} to {native_number(target_value)} "
                                "in the application's numeric units. Press Y within 30 seconds to confirm, "
                                "or navigate to cancel. No change yet."), False

                def choose_adjustment(item, direction):
                    if not scope():
                        return "Review window changed. No adjustment."
                    return self._studio_review_start(hwnd, pid, title, selected=item,
                                                     program=program, adjustment=direction)

                pick_type = StudioAdjustmentPick if program in ADJUSTMENT_PROFILES or program == "capcut" else PickList
                if program in READ_ONLY_PROFILES:
                    from ..apps.business_review import BusinessReviewPick
                    pick_type = BusinessReviewPick
                pick = pick_type(title, entries, lambda item: item.speech(), choose,
                                 on_letter=jump, help_text=hint)
                pick.review_scope = scope
                if not visual and program in STUDIO_STATUS_PROFILES and len(focused) == 1:
                    pick.pos = focused[0]
                if valid():
                    self.say(self._open_pick(pick), SpeechPriority.DIRECT_REQUEST)
            except Exception as exc:
                outcome, reason = False, type(exc).__name__
                if valid():
                    self.say(f"{visual_name} visible text recognition failed. Check Windows OCR and try again." if visual else
                             "Kasa could not read these application controls. " +
                             ("Use Kasa plus Alt plus Shift plus E to read visible studio text." if program + "_visual" in STUDIO_VISUAL_PROFILES else
                              "Try another window or use Tab."))
            finally:
                try:
                    report_timeout()
                    attempt.finish(outcome, reason)
                finally:
                    self._studio_review_timeout = None
                    lock.release()

        try:
            self._studio_review_timeout = report_timeout
            if selected is None:
                self.say(f"Reading visible {visual_name} text." if visual else "Reading application controls.")
            threading.Thread(target=run, name="kasa-studio-review", daemon=True).start()
        except Exception:
            self._studio_review_timeout = None
            lock.release()
            raise
        return ""

    def _watch_studio_review(self):
        report_timeout = getattr(self, "_studio_review_timeout", None)
        if report_timeout is not None:
            report_timeout()
        office_timeout = getattr(self, "_office_context_timeout", None)
        if office_timeout is not None:
            office_timeout()

    @staticmethod
    def _is_kasa_j(gesture: str) -> bool:
        from ..core.input_manager import canonical_gesture
        return canonical_gesture(gesture) == canonical_gesture("Kasa+J")

    def _read_unlabelled_later(self, node) -> None:
        """A control the program drew without a name: read the words shown on it, after the item itself."""
        from ..core.unlabelled import worth_reading
        if not getattr(self.sr.settings, "read_unlabelled_controls", True):
            return
        b = node.bounds
        rect = (b.left, b.top, b.width, b.height) if b else None
        browser = self.mode in ("browse", "focus") or (node.framework_id or "") == "Chrome" and \
            (node.app_name or "").casefold() in ("chrome", "msedge", "firefox", "brave", "opera")
        if (node.app_name or "").casefold().startswith("capcut"):
            browser = False  # CapCut is a native editor even when Kasa uses focus mode.
        if not worth_reading(node.role.value, node.name, rect, node.is_protected, browser):
            return
        target = node.runtime_id
        threading.Thread(target=self._read_unlabelled, args=(target, rect, node.app_name, getattr(self, "_key_event_sequence", 0)),
                         name="kasa-unlabelled", daemon=True).start()

    def _read_unlabelled(self, target, rect, app, sequence=None) -> None:
        from ..core.unlabelled import words_on_it
        dynamic = (app or "").casefold().startswith("capcut")

        def still_focused(here):
            if here is None or here.runtime_id != target:
                return False
            if not dynamic:
                return True
            b = here.bounds
            return (not self._focus_state()[0] and not self.sr.speech.asleep
                    and (here.app_name or "").casefold() == (app or "").casefold()
                    and b is not None and (b.left, b.top, b.width, b.height) == rect
                    and (sequence is None or sequence == getattr(self, "_key_event_sequence", 0)))

        try:
            if self._stop.wait(0.3):
                return
            here = self._focus_node()
            if not still_focused(here):
                return  # you moved on
            cache = self.__dict__.setdefault("_unlabelled_cache", {})
            key = (app, tuple(int(v) for v in rect))
            text = None if dynamic else cache.get(key)
            if text is None:
                x, y, w, h = (int(v) for v in rect)
                text = words_on_it(ln.text for ln in self._get_ocr().recognize(x, y, w, h, timeout=4.0))
                if len(cache) > 300:
                    cache.clear()
                if not dynamic:
                    cache[key] = text
            here = self._focus_node()
            if text and still_focused(here):
                self.sr.speech.speak(text, priority=SpeechPriority.KEYBOARD_NAV, app_name=app or "",
                                     defer_if_busy=True)
        except Exception:
            self.log("unlabelled control:\n" + traceback.format_exc())

    def _vdj_key_of(self, gesture: str):
        from ..apps.virtualdj import KEYS
        from ..core.input_manager import canonical_gesture
        table = getattr(self, "_vdj_keys", None)
        if table is None:
            table = self._vdj_keys = {canonical_gesture(k): v for k, v in KEYS.items()}
        return table.get(canonical_gesture(gesture))

    def _vdj_unreachable(self, client) -> None:
        """Said once a minute at most, so a missing plugin does not talk over every arrow press."""
        if time.monotonic() - getattr(self, "_vdj_warned", -999.0) < 60:
            return
        self._vdj_warned = time.monotonic()
        from ..apps.virtualdj import bridge_info, bridge_log_tail, not_connected_message
        local = os.environ.get("LOCALAPPDATA", "")
        self.log(f"virtualdj: not reached ({client.last_error or 'no answer'} on port {client.port}); "
                 f"bridge running={bridge_info(local) is not None}; bridge says: "
                 f"{bridge_log_tail(local) or 'nothing: VirtualDJ has never opened the bridge file'}")
        self.say(not_connected_message(client.last_error, client.port, getattr(self, "_vdj_bridge_state", "")),
                 SpeechPriority.DIRECT_REQUEST)

    def _vdj_install_bridge(self) -> str:
        """Put Kasa Bridge into VirtualDJ's plugins folder (also when VirtualDJ was installed after Kasa)."""
        from ..apps.virtualdj import install_bridge, virtualdj_folders
        source = os.path.join(os.path.dirname(sys.executable), "VirtualDJ", "Kasa Bridge.dll")
        folders = virtualdj_folders(_documents_folder(), os.environ.get("OneDrive", ""),
                                    os.environ.get("LOCALAPPDATA", ""))
        result = install_bridge(source, folders, vdj_running=self._vdj_running())
        self.log(f"virtualdj: bridge {result}, VirtualDJ folders found={len(folders)}")
        self._vdj_bridge_state = result
        return result

    def _vdj_install_request(self) -> str:
        def work():
            from ..apps.virtualdj import install_message
            self.say(install_message(self._vdj_install_bridge()), SpeechPriority.DIRECT_REQUEST)
        threading.Thread(target=work, name="kasa-vdj-bridge", daemon=True).start()
        return "Installing Kasa Bridge."

    def _vdj_greet(self) -> None:
        self._vdj_install_bridge()
        client = self._vdj_client()
        if client.query("deck 1 loaded") is None:
            self._vdj_unreachable(client)
            return
        self.sr.speech.speak("VirtualDJ connected. Kasa plus Alt plus Shift plus V lists the VirtualDJ keys.",
                             priority=SpeechPriority.DIRECT_REQUEST, after=True)

    def _vdj_io(self):
        return self.__dict__.setdefault("_vdj_io_lock", threading.Lock())

    def _vdj_context(self):
        from .uia_adapter import foreground_process_id, process_name
        from .winevents import foreground_window
        from ..apps.virtualdj import is_virtualdj
        hwnd, pid = foreground_window(), foreground_process_id()
        return (hwnd, pid) if hwnd and pid and is_virtualdj(process_name(pid)) else None

    def _vdj_context_current(self, context):
        from .uia_adapter import foreground_process_id
        from .winevents import foreground_window
        return bool(context and context == (foreground_window(), foreground_process_id())
                    and not self._stop.is_set() and not self._focus_state()[0] and not self.sr.speech.asleep
                    and not getattr(self, "secure", False))

    def _vdj_health_check(self) -> None:
        """A sparse, read-only bridge probe, separate from the main watchdog and focus threads."""
        if not getattr(self, "_vdj_active", False):
            return
        now = time.monotonic()
        if now < getattr(self, "_vdj_probe_at", 0):
            return
        probe_lock = self.__dict__.setdefault("_vdj_probe_lock", threading.Lock())
        if not probe_lock.acquire(blocking=False):
            return
        self._vdj_probe_at = now + 10

        def work():
            lock = None
            acquired = False
            try:
                from ..apps.virtualdj import as_bool
                context = self._vdj_context()
                lock = self._vdj_io()
                if not context or not lock.acquire(blocking=False):
                    return
                acquired = True
                if not self._vdj_context_current(context):
                    return
                client = self._vdj_client()  # rediscover the port/token each time, including after a restart
                client.timeout = 0.4
                answer = as_bool(client.query("deck 1 loaded"))
                if not self._vdj_context_current(context):
                    return
                self._watch_health().record("virtualdj_bridge", answer is not None,
                                            "unavailable_or_unknown" if answer is None else "")
                # Back off when the bridge is absent, rather than flooding VirtualDJ or the log.
                if answer is None:
                    self._vdj_probe_at = time.monotonic() + 20
            except Exception as exc:
                self._watch_health().record("virtualdj_bridge", False, type(exc).__name__)
            finally:
                if acquired:
                    lock.release()
                probe_lock.release()
        try:
            threading.Thread(target=work, name="kasa-vdj-health", daemon=True).start()
        except Exception:
            probe_lock.release()
            raise

    def _vdj_help_request(self) -> str:
        from ..apps.virtualdj import HELP
        if not self._vdj_context_current(self._vdj_context()):
            return "Open VirtualDJ to hear its keys."
        enabled = getattr(self.sr.settings, "vdj_guard_native_load_keys", True)
        mode = getattr(self.sr.settings, "vdj_two_deck_mode", False)
        return HELP + (" Guarded Control Left and Right are on." if enabled else
                       " Guarded Control Left and Right are off. Use the Kasa load keys.") + (
                       " Two-deck mode is on." if mode else " Two-deck mode is off.")

    def _vdj_two_deck_toggle(self) -> str:
        if not self._vdj_context_current(self._vdj_context()):
            return "Open VirtualDJ to change two-deck mode."
        settings = self.sr.settings
        settings.vdj_two_deck_mode = not getattr(settings, "vdj_two_deck_mode", False)
        self._vdj_prepared = None
        self._vdj_prepare_epoch = getattr(self, "_vdj_prepare_epoch", 0) + 1
        self._save_settings_soon()
        return ("Two-deck mode on. Arrows select, Enter prepares a song, Shift Space matches BPM. "
                "For headphone preview, test your separate outputs and enable confirmed routing in Keyboard settings."
                if settings.vdj_two_deck_mode else "Two-deck mode off. VirtualDJ's normal keys are restored.")

    def _vdj_audio_setup(self) -> str:
        if not self._vdj_context_current(self._vdj_context()):
            return "Open VirtualDJ to set up private DJ audio."
        # Do not change system defaults or audio devices behind the DJ's back.
        try:
            os.startfile("ms-settings:apps-volume")
        except (OSError, AttributeError):
            return "Open Windows Sound settings, then Volume mixer, to select your headphones."
        return ("Windows Volume mixer opened. Set headphones as Windows output, including Kasa and its speech helper. "
                "In VirtualDJ Audio settings choose Speaker and Headphone, assign Master to the separate speakers "
                "and Headphones to the headphone device. Test both at low volume, including Kasa speech and recovery. "
                "Then enable confirmed headphone routing in Kasa Keyboard settings. Recheck after changing devices. "
                "Kasa cannot verify your physical audio connections.")

    def _vdj_load_request(self, deck: int, *, received=None, operation="load") -> str:
        from ..apps.virtualdj import load_selected, prepare_next, match_prepared_bpm, headphone_action
        context = self._vdj_context()
        if not self._vdj_context_current(context):
            return "" if received is not None else "Open VirtualDJ and select a song first."
        sequence = getattr(self, "_key_event_sequence", 0)
        if received is not None and received != (context[0], sequence):
            return ""  # a delayed key must not load a different song or window
        if operation != "load" and not getattr(self.sr.settings, "vdj_two_deck_mode", False):
            return ""
        prepared_state = getattr(self, "_vdj_prepared", None)
        prepared = prepared_state[1] if prepared_state and prepared_state[0] == context else None
        loading = operation in ("load", "prepare")
        if loading:
            self._vdj_prepared = None
            self._vdj_prepare_epoch = getattr(self, "_vdj_prepare_epoch", 0) + 1
        prepare_epoch = getattr(self, "_vdj_prepare_epoch", 0)
        epoch = getattr(self, "_keyboard_profile_epoch", 0)
        self._vdj_gen = getattr(self, "_vdj_gen", 0) + 1
        def verify_valid():
            return (self._vdj_context_current(context)
                    and epoch == getattr(self, "_keyboard_profile_epoch", 0)
                    and (operation == "load" or getattr(self.sr.settings, "vdj_two_deck_mode", False)))
        def valid():
            return (verify_valid() and sequence == getattr(self, "_key_event_sequence", 0)
                    and prepare_epoch == getattr(self, "_vdj_prepare_epoch", 0))

        def work():
            lock = self._vdj_io()
            if not lock.acquire(timeout=0.6):
                if valid():
                    self.say("VirtualDJ is busy. Try the load key again.")
                return
            try:
                if not valid():
                    return
                client = self._vdj_client()
                if operation == "prepare":
                    result = prepare_next(client, prepared.deck if prepared else None, valid, verify_valid=verify_valid)
                elif operation == "bpm":
                    result = match_prepared_bpm(client, prepared, valid, verify_valid=verify_valid)
                elif operation in ("cue", "preview", "release"):
                    result = headphone_action(client, prepared, operation,
                        getattr(self.sr.settings, "vdj_headphone_setup_confirmed", False), valid,
                        verify_valid=verify_valid)
                else:
                    result = load_selected(client, deck, valid, verify_valid=verify_valid)
                if (loading and result.prepared and verify_valid() and
                        prepare_epoch == getattr(self, "_vdj_prepare_epoch", 0)):
                    self._vdj_prepared = (context, result.prepared)
                component = "virtualdj_load" if loading else "virtualdj_" + operation
                self.log(f"virtualdj {operation} result={result.code}")
                if result.healthy is not None:
                    self._watch_health().record(component, result.healthy, result.code)
                if valid():
                    words = result.speech
                    if operation == "prepare" and result.prepared:
                        words += f" Deck {result.prepared.deck} is prepared. Shift Space matches BPM. Shift Enter cues headphones."
                    self.say(words, SpeechPriority.DIRECT_REQUEST)
                elif verify_valid() and result.code in ("partner_changed", "partner_unverified", "preview_on_air"):
                    # Live-deck warnings remain important even after navigation.
                    self.say(result.speech, SpeechPriority.BACKGROUND)
            except Exception as exc:
                self._watch_health().record("virtualdj_load" if loading else "virtualdj_" + operation,
                                            False, type(exc).__name__)
                if valid():
                    self.say("Kasa could not verify the VirtualDJ action. Check the deck before trying again.")
            finally:
                lock.release()
        status = {"prepare": "Checking for a stopped deck.", "bpm": "Checking BPM.",
                  "cue": "Checking headphone cue.", "preview": "Checking private preview.",
                  "release": "Checking the master mix."}.get(operation, f"Checking selected song and deck {deck}.")
        self.say(status, SpeechPriority.DIRECT_REQUEST)
        threading.Thread(target=work, name="kasa-vdj-" + operation, daemon=True).start()
        return ""

    def _vdj_after_key(self) -> None:
        """An arrow, Tab or page key in VirtualDJ: read the track or folder it landed on (newest press wins)."""
        self._vdj_gen = getattr(self, "_vdj_gen", 0) + 1
        gen = self._vdj_gen
        context = self._vdj_context()

        def work():
            time.sleep(0.09)  # let VirtualDJ move first
            if gen != self._vdj_gen or not self._vdj_context_current(context):
                return
            from ..apps.virtualdj import browsed_short
            lock = self._vdj_io()
            if not lock.acquire(timeout=0.35):
                return
            try:
                if gen != self._vdj_gen or not self._vdj_context_current(context):
                    return
                client = self._vdj_client()
                text = browsed_short(client.query)
                if not self._vdj_context_current(context) or gen != self._vdj_gen:
                    return
                if client.failed_requests:
                    self._watch_health().record("virtualdj_browser", False, "query_failed")
                    if client.last_error:
                        self._vdj_unreachable(client)
                        return
                elif text != "No track details available" and text != "Track details not available":
                    self._watch_health().record("virtualdj_browser", True)
                self.say(text, SpeechPriority.KEYBOARD_NAV)
            except Exception as exc:
                self._watch_health().record("virtualdj_browser", False, type(exc).__name__)
            finally:
                lock.release()
        threading.Thread(target=work, name="kasa-vdj-key", daemon=True).start()

    def _vdj_command(self, entry) -> None:
        kind, arg = entry
        if kind == "help":
            from ..apps.virtualdj import HELP
            self.say(HELP, SpeechPriority.DIRECT_REQUEST)
            return
        if kind == "mapper":
            threading.Thread(target=self._vdj_mapper, name="kasa-vdj-map", daemon=True).start()
            return
        if kind == "install":
            self.say(self._vdj_install_request(), SpeechPriority.DIRECT_REQUEST)
            return

        context = self._vdj_context()
        def work():
            from ..apps import virtualdj as v
            lock = self._vdj_io()
            if not lock.acquire(timeout=0.6):
                if self._vdj_context_current(context):
                    self.say("VirtualDJ is busy. Try again.")
                return
            try:
                if not self._vdj_context_current(context):
                    return
                client = self._vdj_client()
                fn = {"deck": lambda: v.deck_summary(client.query, arg), "time": lambda: v.deck_time(client.query, arg),
                      "tempo": lambda: v.deck_tempo(client.query, arg), "browsed": lambda: v.browsed_full(client.query),
                      "mixer": lambda: v.mixer_summary(client.query),
                      "recording": lambda: v.recording_summary(client.query)}[kind]
                text = fn()
                if not self._vdj_context_current(context):
                    return
                unavailable = bool(client.failed_requests or "did not answer" in text or "not available" in text
                                   or "unavailable" in text or "unknown" in text)
                self._watch_health().record("virtualdj_read", not unavailable,
                                            "partial_or_missing_response" if unavailable else "")
                if (client.last_error and "did not answer" in text) or client.last_failure == "password":
                    self._vdj_warned = -999.0
                    self._vdj_unreachable(client)
                    return
                self.say(text, SpeechPriority.DIRECT_REQUEST)
            except Exception as exc:
                self._watch_health().record("virtualdj_read", False, type(exc).__name__)
                if self._vdj_context_current(context):
                    self.say("Kasa could not read that VirtualDJ control.")
            finally:
                lock.release()
        threading.Thread(target=work, name="kasa-vdj", daemon=True).start()

    def _vdj_setup(self) -> None:
        """Kasa+K, VirtualDJ connection: the plugin's port, and its password if you set one."""
        st = self.sr.settings
        port = self._ask_user(f"VirtualDJ Network Control port. It is now {st.vdj_port}. Type the port shown in "
                              "the plugin's settings, then press Enter.", "VirtualDJ connection",
                              restore=False).strip()
        if port:
            if not port.isdigit() or not 0 < int(port) < 65536:
                self._say_after_box("That is not a port number. Nothing was changed.")
                return
            st.vdj_port = int(port)
        password = self._ask_user("Password set in the Network Control plugin, if you set one. Leave it empty "
                                  "and press Enter if you did not.", "VirtualDJ connection", secret=True,
                                  restore=False)
        if password:
            try:
                from ..ai.providers import save_key
                save_key("virtualdj", password)
            except Exception:
                self.log("virtualdj password save failed:\n" + traceback.format_exc())
        self._save_settings_soon()
        client = self._vdj_client()
        if client.query("deck 1 loaded") is None:
            from ..apps.virtualdj import not_connected_message
            self._say_after_box("Saved, but VirtualDJ is not answering yet. " +
                                not_connected_message(client.last_error, client.port))
        else:
            self._say_after_box("Saved. Kasa is connected to VirtualDJ.")

    @staticmethod
    def _vdj_running() -> bool:
        import subprocess
        try:
            result = subprocess.run(["tasklist", "/FI", "IMAGENAME eq virtualdj*"], capture_output=True, text=True,
                                    timeout=5, creationflags=0x08000000)
            return result.returncode != 0 or "virtualdj" in result.stdout.lower()
        except Exception:
            return True  # when uncertain, leave the in-use DLL and settings alone

    def _vdj_mapper(self) -> None:
        """Kasa+Alt+K: your VirtualDJ keyboard mappings, in a list Kasa reads."""
        import os
        from ..apps import vdj_mapper as m
        homes = [os.path.join(os.environ.get("LOCALAPPDATA", ""), "VirtualDJ"),
                 os.path.join(os.path.expanduser("~"), "Documents", "VirtualDJ"),
                 os.path.join(os.path.expanduser("~"), "OneDrive", "Documents", "VirtualDJ")]
        files = m.find_mapper_files(homes)
        if not files:
            self.say("Kasa found no VirtualDJ keyboard mapping file. Start VirtualDJ once and close it, so it "
                     "makes its Mappers folder, then try again.", SpeechPriority.DIRECT_REQUEST)
            return
        path = files[0]
        if len(files) > 1:
            pick = self._ask_user("Which keyboard mapping file?", "VirtualDJ keys",
                                  choices=[os.path.basename(f) for f in files], restore=False)
            if not pick:
                return
            path = next(f for f in files if os.path.basename(f) == pick)
        while True:
            text = m._read(path)
            maps = m.read_mappings(text)
            answer = self._ask_user(f"VirtualDJ keyboard mappings, {len(maps)} keys. Enter on an option, Escape "
                                    "closes.", "VirtualDJ keys", choices=m.lines(maps), restore=False)
            if not answer or answer == "Close":
                self.say("VirtualDJ keys closed.", SpeechPriority.DIRECT_REQUEST)
                return
            if ":" in answer and not answer.startswith(("Add", "Remove", "Undo")):
                self.say(answer, SpeechPriority.DIRECT_REQUEST)
                continue
            if self._vdj_running():
                self.say("Please close VirtualDJ first, so it does not write over your change when it closes. "
                         "Then press Kasa plus Alt plus K again.", SpeechPriority.DIRECT_REQUEST)
                return
            if answer.startswith("Undo"):
                self.say("Your last change was undone." if m.restore(path) else "There is no change to undo.",
                         SpeechPriority.DIRECT_REQUEST)
                continue
            if answer.startswith("Remove"):
                pick = self._ask_user("Which key do you want to remove?", "VirtualDJ keys",
                                      choices=[f"{k}: {a}" for k, a in maps], restore=False)
                if pick:
                    new, done = m.remove_mapping(text, pick.split(":")[0])
                    if done:
                        m.save(path, new)
                        self.say(f"Removed {pick.split(':')[0]}.", SpeechPriority.DIRECT_REQUEST)
                continue
            key = m.normalise_key(self._ask_user("Type the key, for example ctrl+space or F5, then press Enter.",
                                                 "VirtualDJ keys", restore=False))
            if not key:
                continue
            labels = [label for label, _ in m.COMMON_ACTIONS] + ["Type my own VDJScript"]
            current = m.conflict(maps, key)
            intro = f"{key} now does {current}. " if current else f"{key} is free. "
            pick = self._ask_user(intro + "What should it do?", "VirtualDJ keys", choices=labels, restore=False)
            if not pick:
                continue
            action = dict(m.COMMON_ACTIONS).get(pick)
            if action is None:
                action = self._ask_user("Type the VDJScript action, for example deck 1 play_pause.",
                                        "VirtualDJ keys", restore=False).strip()
            if action:
                m.save(path, m.set_mapping(text, key, action))
                self.say(f"Saved. {key} now does {action}. It works next time VirtualDJ starts. Undo is in this "
                         "list if you change your mind.", SpeechPriority.DIRECT_REQUEST)

    # ------------------------------------------------------- search suggestions
    def _on_item_selected(self, sender) -> None:
        """UIA thread: an item was selected (Start search suggestions). Queue only."""
        self._sel_pending = ("uia", sender, time.monotonic())
        self._wake.set()

    def _on_selection_winevent(self) -> None:
        """WinEvent thread: Chrome or Edge selected an address bar suggestion. Queue only."""
        ev = self._sel_winevents.take() if getattr(self, "_sel_winevents", None) is not None else None
        if ev is not None:
            self._sel_pending = ("win", ev, time.monotonic())
            self._wake.set()

    def _check_selection(self, reader) -> None:
        """Focus thread: say the suggestion selected in the list beside the box you are typing in."""
        kind, payload, when = self._sel_pending
        self._sel_pending = None
        if time.monotonic() - when > 1.0:
            return
        node = self._focus_node()
        if node is None or self.mode in ("browse", "ocr") or self._focus_state()[0]:
            return
        el = payload if kind == "uia" else reader._element_from_winevent(payload, any_window=True)
        if el is None:
            return
        try:
            name, ctype, pid = el.CurrentName or "", int(el.CurrentControlType or 0), int(el.CurrentProcessId)
        except Exception:
            return
        focus_el = getattr(reader, "last_focus_el", None)
        try:
            focus_pid = int(focus_el.CurrentProcessId) if focus_el is not None else 0
            same = focus_el is not None and reader.runtime_key(focus_el) == reader.runtime_key(el)
        except Exception:
            focus_pid, same = 0, False
        if getattr(self, "_suggestions", None) is None:
            from ..core.suggestions import SuggestionReader
            self._suggestions = SuggestionReader()
        from ..core.suggestions import is_start_search
        text = self._suggestions.to_say(item_name=name, item_type=ctype, item_pid=pid, item_is_focus=same,
                                        focus_role=node.role.value, focus_pid=focus_pid, focus_name=node.name,
                                        any_process=is_start_search(node.app_name))  # results come from WebView2
        if not text:
            return
        if self.sr.settings.debug_log:
            self.log(f"suggestion ({'uia' if kind == 'uia' else 'win'}): chars={len(text)}")
        # Just after a typed letter, the suggestion follows the letter; after an arrow it replaces what is said.
        typing = time.monotonic() - getattr(self, "_last_char_time", 0.0) < 0.6
        self.sr.speech.speak(text, priority=SpeechPriority.KEYBOARD_NAV, app_name=node.app_name, after=typing)

    def _focus_iteration(self, reader, pipe, gen=None) -> None:
        """One pass of the focus watcher (kept separate so an error can never stop Kasa reading)."""
        gen = getattr(self, "_focus_gen", 0) if gen is None else gen
        if gen != getattr(self, "_focus_gen", 0):
            return
        st = self._loop_state
        if True:  # (indentation kept from the original loop body)
            self._wake.clear()
            from .winevents import foreground_window
            hwnd = foreground_window()
            entering_window = bool(hwnd and hwnd != st.get("observed_hwnd"))
            if entering_window:
                review, area = getattr(self, "_ocr_review_target", (None, None))
                if self.mode == "ocr" and review is self.buffer and area and area[0] != hwnd:
                    self._leave_ocr()
                    self.mode, self.buffer = "app", None
                st["observed_hwnd"] = hwnd
                st["switch_started"] = time.monotonic()
                st["switch_query_ms"] = None
                st["switch_passes"] = 0  # how many focus passes until the new window's focus is said
                st["switch_first_read_ms"] = None
            request = None
            if entering_window:
                self._caret_requests.clear()
                self._pending_paste = None
                lock = self.__dict__.setdefault("_autofill_lock", threading.Lock())
                with lock:
                    pending = getattr(self, "_pending_autofill", None)
                    if pending is not None and pending[0] != hwnd:
                        self._pending_autofill = None
            elif self._caret_requests:
                time.sleep(0.03)  # allow the app to finish moving the caret
                try:
                    request = self._caret_requests.popleft()
                except IndexError:
                    pass
            if not entering_window:
                self._process_uia_requests(reader)
            if hwnd != foreground_window():
                self._wake.set()
                return
            if not entering_window and request is None and not self._focus_query_allowed(st, hwnd):
                events = getattr(self, "_live_events", None)
                if events is not None:
                    # Expire only old events; do not call the stalled provider for them.
                    for _ in range(len(events)):
                        try:
                            event = events.popleft()
                        except IndexError:
                            break
                        if time.monotonic() - event[4] <= 2:
                            events.appendleft(event)
                            break
                return  # this window is not answering UI Automation: do not stall Kasa asking again
            started = time.monotonic()
            if st.get("switch_started") is not None:
                st["switch_passes"] = st.get("switch_passes", 0) + 1
                if st.get("switch_first_read_ms") is None:
                    st["switch_first_read_ms"] = int((started - st["switch_started"]) * 1000)
            nav_at_start = getattr(self, "_last_nav_key", 0.0)
            reader.last_nav_key = nav_at_start
            event_count = getattr(reader, "focus_event_count", 0)
            def stale_focus():
                return (gen != getattr(self, "_focus_gen", 0)
                        or hwnd != foreground_window()
                        or getattr(self, "_last_nav_key", 0.0) != nav_at_start
                        or getattr(reader, "focus_event_count", 0) != event_count)
            # A handoff is safe during this read-only provider call, not while
            # processing keyboard actions or mutating a browse buffer.
            lock = self.__dict__.setdefault("_focus_health_lock", threading.Lock())
            context = (gen, hwnd, started)
            with lock:
                if gen != getattr(self, "_focus_gen", 0):
                    return
                self._focus_query_context = context
            try:
                node = self._java_focus()
                if node is not None:
                    reader.last_focus_el = None  # do not reuse an unrelated UIA element for Java
                else:
                    node = reader.focused_node()
            finally:
                with lock:
                    if getattr(self, "_focus_query_context", None) is context:
                        self._focus_query_context = None
            if gen != getattr(self, "_focus_gen", 0):
                return  # retired reader must never publish even if user switched back
            read_ms = int((time.monotonic() - started) * 1000)
            if hwnd == foreground_window():
                self._note_focus_query(st, hwnd, read_ms)
            if stale_focus():
                self._wake.set()
                return
            if st.get("switch_started") is not None:
                previous_ms = st.get("switch_query_ms") or 0
                st["switch_query_ms"] = max(previous_ms, read_ms)
            if read_ms >= 300:
                self.log(f"slow focus query: {read_ms}ms")
            err = getattr(reader, "last_error", None)
            if err and err != st.get("last_error") and self.sr.settings.debug_log:
                st["last_error"] = err
                self.log(f"focus note: {err}")
            from ..core.calm import is_notification_container_label, is_tray_container_label
            if node is not None and (is_notification_container_label(node.name) or (
                    not (node.name or "").strip() and any(is_notification_container_label(label)
                                                          for label in (node.class_name, node.automation_id)))):
                node = None  # presentation shell transient; keep the real application focus
            if node is not None and is_tray_container_label(node.name):
                node = None  # the tray's own toolbar container, not an icon: keep focus on the real icon
            if node is not None and self.buffer is not None:
                from ..core.browser_tabs import is_browser_frame_flicker
                # The browser's own empty window frame sometimes flickers into focus while a page keeps
                # re-rendering (a Facebook-style feed, owner's Chrome log 23 December). Without this, Kasa
                # dropped the page, rebuilt the buffer and read the same heading again each time. Keep the page
                # and your place; a real control always carries a name or a page class, so it is never skipped.
                if is_browser_frame_flicker(node.app_name, node.role.value, node.class_name, node.name):
                    node = None
            from ..core.suggestions import is_start_search
            if node is not None and node.role == Role.DOCUMENT and is_start_search(node.app_name):
                # Start search: the results page claims focus while you type in the box (NVDA #17951). Stay in
                # the box: no browse mode, so letters you type are typed, and suggestions are read.
                node = None
            if node is not None and node.runtime_id != st["last_id"] and (is_notification_popup(
                    node.class_name, node.role.value, node.app_name, node.window_title)
                    or self._from_notification_host(reader, node)) \
                    and not self._browsing_notifications():
                # A notification pop-up took focus for a moment. Read it, but keep your place: focus, browse mode
                # and the page you were reading stay exactly as they were (it never sends you to the top).
                if node.runtime_id != getattr(self, "_last_toast_id", None):
                    self._last_toast_id = node.runtime_id
                    self._read_notification(node)
                node = None
            box = getattr(self, "_box_title", "")
            if node is not None and box:
                from ..core.dialog_focus import outside_box
                if outside_box(box, node.window_title, node.app_name):
                    # A Kasa box is open: focus that slips to the desktop or the window behind is brought back.
                    # But only a few times: on 16 December an always-on-top Task Manager and the box swapped every
                    # second for minutes. When focus keeps leaving, you meant it (or the other window will not
                    # move): Kasa reads where you are and says once that the box is still open.
                    now = time.monotonic()
                    pulls = [t for t in getattr(self, "_box_pulls", []) if now - t < BOX_PULL_WINDOW]
                    gave_up = getattr(self, "_box_left_said", "") == box
                    if box_should_pull(pulls, now, getattr(self, "_box_pulled", 0.0), gave_up):
                        pulls.append(now)
                        self._box_pulls = pulls
                        self._box_pulled = now
                        self.log(f"focus left the box for {node.app_name}: bringing the box back ({len(pulls)})")
                        threading.Thread(target=self._bring_to_front, args=(box,), name="kasa-ask-front",
                                         daemon=True).start()
                        node = None
                    elif not gave_up and len(pulls) < BOX_PULL_LIMIT:
                        node = None  # within a second of the last pull: wait for it
                    elif not gave_up:
                        self._box_left_said = box  # stays given up until you go back to the box yourself
                        self.log(f"focus stays outside the box in {node.app_name}: reading it, box left open")
                        self.say("The Kasa box is still open. Press Alt plus Tab to go back to it.",
                                 SpeechPriority.DIRECT_REQUEST)
                elif getattr(self, "_box_left_said", ""):
                    self._box_left_said, self._box_pulls = "", []  # back in the box: start counting afresh
            until, target = getattr(self, "_restore_focus", (0.0, 0))
            if hwnd and target and hwnd != target and time.monotonic() < until:
                # A Kasa box just closed and Windows put another window in front for a moment (WhatsApp, on 20
                # December): Kasa is taking you back to your own window, so that one is not read.
                threading.Timer(0.12, self._wake.set).start()
                return
            previous_hwnd = getattr(self, "_focused_hwnd", 0)
            if node is not None and hwnd and previous_hwnd and hwnd != previous_hwnd:
                st["last_id"] = st["last_sig"] = st["last_identity"] = None
            if (node is not None and node.runtime_id != st["last_id"] and st.get("last_sig") is not None
                    and self._focus_signature(node) == st["last_sig"] and not self._same_focus_again(st, node)):
                # A key was just pressed and Windows still reports the item already read (Windows Forms
                # programs such as vMix give it a new id each time): the program has not moved focus yet.
                # Wait a moment for the real move rather than reading the old item again (15 December: the link
                # was said again before every OK button). Still the same after the wait: read it as before.
                if wait_for_focus_move(time.monotonic() - getattr(self, "_last_move_key", 0.0), st.get("same_wait")):
                    st["same_wait"] = True
                    threading.Timer(0.12, self._wake.set).start()
                    return
            waited = bool(st.get("same_wait"))
            if node is not None:
                st["same_wait"] = False
            if node is not None and node.runtime_id != st["last_id"] and (
                    self._same_focus_again(st, node) or (waited and self._list_edge_repeat(st, node))):
                # The same item reported again under a new id (WinForms and some list boxes do this on every
                # look): it was read once already, and with no key pressed it is not read again.
                st["last_id"], st["last_value"], st["last_node"] = node.runtime_id, node.value, node
                self.sr.place_tracker.set_cursor(CursorKind.FOCUS, node)
            if node is not None:
                pending = getattr(self, "_browser_refresh_pending", None)
                if pending and pending[0] == hwnd and time.monotonic() >= pending[1]:
                    self._browser_refresh_pending = None
                    self._update_document(reader, node)
                elif pending and pending[0] != hwnd:
                    self._browser_refresh_pending = None
                identity = self._focus_identity(node)
                if (node.runtime_id != st["last_id"] or
                        (st.get("last_identity") is not None and identity != st["last_identity"])):
                    previous_node, previous_value = st["last_node"], st["last_value"]
                    st["last_id"], st["last_value"], st["last_node"] = node.runtime_id, node.value, node
                    st["last_identity"] = identity
                    st["last_sig"], st["sig_time"] = self._focus_signature(node), time.monotonic()
                    from ..apps.whatsapp import is_whatsapp
                    self._wa_active = is_whatsapp(node.app_name)
                    from ..apps.virtualdj import is_virtualdj
                    self._vdj_active = is_virtualdj(node.app_name)
                    from ..apps.vmix import is_vmix
                    self._vmix_active = is_vmix(node.app_name)
                    from ..apps.app_link import is_premiere
                    self._premiere_active = is_premiere(node.app_name)
                    from ..apps.studio import studio_program
                    self._studio = studio_program(node.app_name)
                    greeted = self.__dict__.setdefault("_studio_greeted", set())
                    if self._studio is not None and self._studio.key not in greeted:
                        greeted.add(self._studio.key)  # once a session: you know where you are after that
                        self.sr.speech.speak(self._studio.greeting(), priority=SpeechPriority.BACKGROUND,
                                             defer_if_busy=True)
                    if self._vdj_active and not getattr(self, "_vdj_greeted", False):
                        self._vdj_greeted = True
                        threading.Thread(target=self._vdj_greet, name="kasa-vdj", daemon=True).start()
                    chat = getattr(self, "chat", None)
                    # Escape is Kasa's only in the chat's message box (not the chat-list search box).
                    from ..apps.whatsapp import is_composer
                    self._wa_composer = (self._wa_active and node.role == Role.EDIT
                                         and is_composer(node.name, node.automation_id))
                    # A WhatsApp context menu is open (its items are focused). While it is, Kasa must not treat
                    # Enter, Space, Home, End or the context key as message shortcuts: WhatsApp still reports the
                    # message behind the menu as focused, so those would reply to it or jump to the box instead
                    # of activating the menu item the user chose (owner, delete-message menu, 23 December).
                    self._wa_menu_open = self._wa_active and node.role in (Role.MENU_ITEM, Role.MENU)
                    self._wa_watch_menu_focus(reader, node)
                    self.echo.reset()
                    self._last_edit_selection = None
                    self._char_before_caret = self._text_before_caret = None
                    self._backspace_unsaid = False
                    def discard_if_stale():
                        if gen != getattr(self, "_focus_gen", 0):
                            return True
                        if not stale_focus():
                            return False
                        st["last_id"] = st["last_sig"] = st["last_identity"] = None
                        st["last_node"], st["last_value"] = previous_node, previous_value
                        self._context_text = self._override_text = ""
                        self._focus_containers = []
                        self._last_dialog_key = None
                        if hwnd != foreground_window():
                            self._building_key = self._building_token = None
                        self._wake.set()
                        return True
                    _steps = [("start", time.monotonic())]
                    try:
                        self._update_document(reader, node)
                    except Exception:
                        self.log("browse mode update failed:\n" + traceback.format_exc())
                    _steps.append(("doc", time.monotonic()))
                    if discard_if_stale():
                        return
                    try:
                        self._enrich(reader, node)
                    except Exception:
                        self.log("enrich failed:\n" + traceback.format_exc())
                    _steps.append(("enrich", time.monotonic()))
                    if discard_if_stale():
                        return
                    scope = getattr(self.sr.terminal, "scope", None)
                    next_scope = ("native", hwnd, node.runtime_id) if node.role == Role.TERMINAL else None
                    if isinstance(scope, tuple) and scope[0] == "native" and scope != next_scope:
                        self.sr.speech.drop_from("Terminal output")
                    if node.role == Role.TERMINAL:
                        self._terminal_lines = None
                        if (not node.is_protected and not self._focus_state()[0]
                                and getattr(self, "_ocr_watch_hwnd", None) != hwnd):
                            self.sr.terminal.bind_scope(("native", hwnd, node.runtime_id))
                            baseline = split_lines(reader.visible_text())
                            if discard_if_stale():
                                return
                            self._terminal_lines = baseline  # baseline, not spoken
                    if self.sr.settings.app_profiles or getattr(self.sr, "_speech_profile_base", None) is not None:
                        self._apply_app_profile(node.app_name)
                    self.sr.speech.asleep = (getattr(self, "_other_reader", None) is not None
                                             or (node.app_name or "").casefold() in getattr(self, "_sleep_apps", ()))
                    try:
                        self._follow_no_text_terminal(node)
                    except Exception:
                        self.log("terminal recognition failed:\n" + traceback.format_exc())
                    try:
                        if self._wa_active or self._is_desktop_focus(node):
                            self._context_text = ""
                            self._focus_containers = []
                        else:
                            self._note_focus_context(reader, node)
                    except Exception:  # extra context must never stop the item itself being read
                        self._context_text = ""
                        self.log("focus context failed:\n" + traceback.format_exc())
                    _steps.append(("context", time.monotonic()))
                    slow = [(n, int((t - _steps[i][1]) * 1000)) for i, (n, t) in enumerate(_steps[1:])]
                    if any(ms > 300 for _, ms in slow):
                        self.log("slow focus steps: " + ", ".join(f"{n}={ms}ms" for n, ms in slow))
                    if self.sr.settings.debug_log:
                        self.log(f"focus app={node.app_name} role={node.role.value} class={node.class_name} "
                                 f"fw={node.framework_id} nameLen={len(node.name or '')} mode={self.mode} "
                                 f"via={getattr(reader, 'deep_source', '') or 'uia'} "
                                 f"read={read_ms}ms total={int((time.monotonic() - started) * 1000)}ms")
                    # A slow dialog/context lookup may finish after another key or focus event.
                    if discard_if_stale():
                        return
                    self._focused_hwnd = hwnd
                    self._browser_transition = None
                    self._announce_input_mode(
                        self.mode == "focus" or (self.mode == "app" and node.role in (Role.EDIT, Role.PASSWORD_EDIT))
                    )
                    if not reader.is_silent_container(node.class_name, node.role.value, node.name) and not (
                            node.role == Role.UNKNOWN and not (node.name or "").strip()):
                        pipe.enqueue(AccessibilityEvent(EventType.FOCUS_CHANGED, node,
                                                        is_meaningful_repeat=entering_window))
                        pipe.drain_ready(self._handle_event)
                        if node.role == Role.IMAGE and node.bounds is not None:
                            b = node.bounds
                            self._describe_image_later(node.runtime_id, node.name, (b.left, b.top, b.width, b.height),
                                                       node.app_name, node.is_protected)
                        else:
                            self._pictures_in_focus(reader, node)
                        self._read_unlabelled_later(node)
                    self._record_social_layout(reader, node)
                    if self._wa_active:
                        if chat is not None:
                            chat.hint = getattr(reader, "last_focus_el", None)
                            chat.wake()
                        self._watch_read_more(reader, node)
                elif node.value != st["last_value"] and node.role in _VALUE_ROLES and not node.is_protected:
                    st["last_value"] = node.value
                    # Typing echo covers edits, and a number box you are typing in: its value changing with every
                    # digit was read on top of the echo. Up and Down in a number box still say the new value.
                    typing = is_spin_field(node) and time.monotonic() - getattr(self, "_last_char_time", 0.0) < 1.0
                    if node.role != Role.EDIT and not typing:
                        pipe.enqueue(AccessibilityEvent(EventType.VALUE_CHANGED, node))
                # Keep snapshots current even when a text edit retains the same runtime ID.
                if node.role in _TEXT_ROLES:
                    self._last_editor_read_at = started
                    previous = st.get("last_node")
                    if previous is not None and previous.runtime_id == node.runtime_id:
                        previous.value = node.value
                    else:
                        st["last_node"] = node
                    self.sr.place_tracker.set_cursor(CursorKind.FOCUS, st["last_node"])
                self._focus_observed_at = started
                self._focus_observed_event_count = event_count
                pipe.drain_ready(self._handle_event)
                self._check_paste_feedback(node, previous_hwnd, hwnd)
                if request is not None:
                    self._read_editing_key(reader, node, request)
            elif self.sr.settings.debug_log and not getattr(self, "_logged_no_focus", False) \
                    and getattr(self, "_last_toast_id", None) is None:
                self._logged_no_focus = True
                self.log("focus: Windows reports no focused element")
            # Terminals (Windows Terminal and the classic console): compare the visible text for new output and
            # read it, like NVDA. Windows Terminal's own announcements are then skipped to avoid hearing it twice.
            self._check_pending_autofill(reader, node, hwnd)
            self._word_focus_tick(node, hwnd)
            self._office_feedback_tick(node, hwnd)
            self._drain_live_regions(reader)
            now = time.monotonic()
            pending_paste = getattr(self, "_pending_paste", None)
            if node is None and pending_paste and now - pending_paste[2] >= 1.5:
                self._pending_paste = None
            last_node = st["last_node"]
            if (last_node is not None and last_node.role == Role.TERMINAL and now >= st["next_terminal"]
                    and hwnd == getattr(self, "_focused_hwnd", 0) == foreground_window()):
                st["next_terminal"] = now + 0.25
                self._check_terminal(reader)

    def _check_paste_feedback(self, node, previous_hwnd: int, hwnd: int) -> None:
        request = getattr(self, "_pending_paste", None)
        if request is None:
            return
        runtime_id, before, received = request
        if (previous_hwnd != hwnd or node.runtime_id != runtime_id or node.is_protected
                or node.role not in (Role.EDIT, Role.COMBOBOX) or self._focus_state()[0]):
            self._pending_paste = None
            return
        if before is not None and node.value is not None and node.value != before:
            self._pending_paste = None
            self.say("Pasted.", SpeechPriority.KEYBOARD_NAV)
        elif time.monotonic() - received >= 1.5:
            self._pending_paste = None
            if before is None or node.value is None:
                self.say("Paste sent. The editor does not expose its text.", SpeechPriority.KEYBOARD_NAV)
            else:
                self.say("Paste sent. No text change was confirmed.", SpeechPriority.KEYBOARD_NAV)

    # ------------------------------------------------------------ event sources
    @staticmethod
    def _foreground_pid() -> int:
        import ctypes
        from ctypes import wintypes
        u32 = ctypes.WinDLL("user32")
        u32.GetForegroundWindow.restype = wintypes.HWND
        pid = wintypes.DWORD()
        u32.GetWindowThreadProcessId(u32.GetForegroundWindow(), ctypes.byref(pid))
        return pid.value

    def _on_uia_notification(self, pid: int, kind: int, processing: int, text: str, activity: str = "") -> None:
        """Apps asking screen readers to announce something (Windows Terminal output, 'Saved', results)."""
        from ..core.calm import is_notification_container_label
        from ..core.focus_context import is_task_switcher_label
        if (not text.strip() or is_task_switcher_label(text) or is_notification_container_label(text)
                or (pid and pid != self._foreground_pid() and not self._from_foreground_program(pid))):
            return
        self._page_changed = time.monotonic()
        last_node = getattr(self, "_loop_state", {}).get("last_node")
        previous_word = getattr(self, "_word_last_spoken", ("", 0.0, -1))
        if (last_node is not None and last_node.app_name.casefold().removesuffix(".exe") == "winword"
                and previous_word[2] == getattr(self, "_word_revision", 0)
                and time.monotonic() - previous_word[1] < 0.8
                and previous_word[0].strip().rstrip(".").casefold() == text.strip().rstrip(".").casefold()):
            return
        if self.sr.settings.debug_log:
            self.log(f"app notice: kind={kind} chars={len(text)}")
        if last_node is not None and last_node.app_name.upper() == "WINWORD" \
                and time.monotonic() - getattr(self, "_last_nav_key", 0.0) < 1.5 \
                and not self.sr.settings.report_formatting:
            return  # Word describing the formatting where the cursor moved: the text is what you came for
        last_node = getattr(self, "_loop_state", {}).get("last_node")
        if last_node is not None and last_node.role == Role.TERMINAL:
            return  # terminal output is read from the screen text (one source, no repeats)
        last = getattr(self, "_last_note", ("", 0.0))
        if last[0] == text and time.monotonic() - last[1] < 1.0:
            return
        self._last_note = (text, time.monotonic())
        important = processing in (0, 1)  # ImportantAll / ImportantMostRecent
        wait = bool(getattr(self.sr.settings, "notifications_wait_for_typing", True))
        self.sr.speech.speak(text, priority=SpeechPriority.DIRECT_REQUEST, defer_if_busy=not important or wait,
                             hold_while_typing=wait, notice_source="app")
        # Notifications from editor helper processes lack a verified terminal-pane
        # identity. Announce them, but do not mix them into scoped terminal history.

    def _on_live_region(self, pid: int, text: str, alert: bool, sender) -> None:
        from ..core.calm import is_notification_container_label
        from ..core.focus_context import is_task_switcher_label
        if text.strip() and not is_task_switcher_label(text) and not is_notification_container_label(text):
            self._live_events.append((pid, text, alert, sender, time.monotonic()))
            self._wake.set()

    def _drain_live_regions(self, reader) -> None:
        events = getattr(self, "_live_events", None)
        if events is None:
            return
        for _ in range(8):
            try:
                pid, text, alert, sender, created = events.popleft()
            except IndexError:
                break
            if time.monotonic() - created > 2 or self._focus_state()[0]:
                continue
            if pid and pid != self._foreground_pid() and not self._from_foreground_program(pid):
                continue
            if getattr(self, "_wa_active", False) and getattr(self, "chat", None) is not None:
                self.chat.wake()
                continue
            if self._browser_transition_active():
                continue
            document = reader.live_document_key(sender)
            if document is not None and (not document or document != getattr(self, "_live_document", "")):
                continue
            self._page_changed = time.monotonic()
            if not alert and self._settling_page():
                continue  # a page that just opened: its title and first line were said; it waits for you
            identity = (document, reader.runtime_key(sender), text)
            last = getattr(self, "_last_live", (None, 0.0))
            if last[0] == identity and created - last[1] < 2:
                continue
            self._last_live = identity, created
            filter_mode = getattr(getattr(self.sr, "settings", None), "live_regions", "all")
            if filter_mode == "off" or (filter_mode == "alerts" and not alert):
                continue  # filtered with Kasa's live region key (JAWS: Windows+Ctrl+Dash)
            source = f"Browser live region: {document}" if document else ""
            priority = SpeechPriority.DIRECT_REQUEST if alert else SpeechPriority.KEYBOARD_NAV
            # Proximity to a key does not prove that a live region is a response to it.
            # Even ARIA alerts may be ordinary chat announcements.
            wait = bool(getattr(getattr(self.sr, "settings", None), "notifications_wait_for_typing", True))
            self.sr.speech.speak(text, priority=priority, app_name=source, defer_if_busy=not alert or wait,
                                 hold_while_typing=wait, notice_source="live")

    @staticmethod
    def _from_foreground_program(pid: int) -> bool:
        """A report from another process of the program in front (VS Code's and Cursor's terminals run in a
        renderer process), or from a browser's helper while a browser is in front."""
        try:
            from ..core.terminals import belongs_to_foreground
            from .uia_adapter import foreground_process_id, process_name
            return belongs_to_foreground(process_name(pid), process_name(foreground_process_id()))
        except Exception:
            return False

    def _follow_no_text_terminal(self, node) -> None:
        """Git Bash (mintty), PuTTY and the like expose no text: read them with screen recognition while you are
        in one, switched on and off by itself, and explain once."""
        from ..core.terminals import no_text_terminal, terminal_tip
        inside = bool(no_text_terminal(node.app_name)) and self.sr.settings.auto_read_no_text_terminals
        if inside and not getattr(self, "_ocr_watch_hwnd", None):
            told = self.__dict__.setdefault("_terminal_tips", set())
            self._ocr_watch_toggle()
            self._auto_ocr = bool(getattr(self, "_ocr_watch_hwnd", None))
            if not self._auto_ocr:
                return
            if node.app_name.lower() not in told:  # says why Kasa started reading by itself
                told.add(node.app_name.lower())
                self.sr.speech.speak(terminal_tip(node.app_name), priority=SpeechPriority.BACKGROUND,
                                     defer_if_busy=True)
        elif not inside and getattr(self, "_auto_ocr", False) and getattr(self, "_ocr_watch_hwnd", None):
            self._stop_ocr_watch()  # left the terminal: invalidate pending OCR results

    # ------------------------------------------------------------- reading tools (NVDA style)
    def _twice(self, name: str) -> bool:
        """True when the same reading key was pressed twice quickly (spell, phonetic)."""
        now = time.monotonic()
        last = getattr(self, "_last_reading_key", ("", 0.0))
        self._last_reading_key = (name, now)
        return last[0] == name and now - last[1] < 0.5

    def _read_unit_request(self, unit: str, presses: Optional[int] = None) -> str:
        twice = self._twice(unit) if presses is None else presses >= 2
        phonetic_all = presses is not None and presses >= 3
        if self.mode in ("browse", "ocr") and self.buffer is not None and self.buffer.current is not None:
            from ..reading.reading_tools import phonetic, spell, word_at
            words = self.buffer.current.speech()
            pos = getattr(self, "_char_pos", -1)
            if unit == "line":
                words = self.buffer.line_speech()
                if phonetic_all:
                    return ", ".join(phonetic(c) for c in words[:120] if not c.isspace())
                return spell(words) if twice else words
            if unit == "word":
                w = word_at(words, pos)
                return ", ".join(phonetic(c) for c in w[:120]) if phonetic_all else spell(w) if twice else w
            ch = words[pos] if 0 <= pos < len(words) else (words[:1] or "")
            return (f"{ord(ch)} decimal, {ord(ch):X} hexadecimal" if phonetic_all and ch else
                    phonetic(ch) if twice else speakable_char(ch))
        self._request("read_unit", unit, 3 if phonetic_all else twice)
        return ""

    def _read_unit_now(self, reader, unit: str, twice: bool) -> None:
        """App mode (runs on the focus thread): the line, word or letter at the caret, or the focused item."""
        from ..core.typing_echo import UNIT_CHARACTER, UNIT_LINE, UNIT_WORD
        from ..reading.reading_tools import phonetic, spell, word_at
        text = reader.read_caret({"line": UNIT_LINE, "word": UNIT_WORD, "char": UNIT_CHARACTER}[unit])
        if text is None:  # no caret here: use the focused item's words
            node = self._focus_node()
            words = node.to_summary() if node else ""
            text = words if unit in ("line", "paragraph", "page") else word_at(words, -1) if unit == "word" else words[:1]
        if unit == "line":
            self._describe_caret_pictures(reader)
        text = (text or "").rstrip("\r\n")
        if not text.strip() and unit != "char":
            self.say("blank", SpeechPriority.DIRECT_REQUEST)
            return
        if unit == "char":
            out = phonetic(text[:1]) if twice else speakable_char(text[:1])
        elif twice == 3:
            out = ", ".join(phonetic(c) for c in text[:120] if not c.isspace())
        else:
            out = spell(text.strip()) if twice else text
        self.say(out, SpeechPriority.DIRECT_REQUEST)

    def _classic_skim_request(self) -> str:
        if self._focus_state()[0]:
            return "Protected input."
        if self.mode != "browse" or self.buffer is None or not self.buffer.items:
            return "Skim reading is available in browse mode."
        run = getattr(self, "_say_all_run", 0)
        threading.Thread(target=self._classic_skim_browse, args=(run, self.buffer),
                         name="kasa-skim-reading", daemon=True).start()
        return ""

    def _classic_skim_browse(self, run, buffer) -> None:
        """Speak heading text and the opening line of each paragraph. Any key stops at the current passage."""
        from .winevents import foreground_window
        hwnd = foreground_window()
        def valid():
            return self.buffer is buffer and self.mode == "browse" and foreground_window() == hwnd
        for i in range(buffer.index, len(buffer.items)):
            if (not valid() or self._focus_state()[0]
                    or getattr(self, "_say_all_run", 0) != run or self._stop.is_set()):
                return
            if i >= len(buffer.items):
                return
            item = buffer.items[i]
            if item.kind not in ("text", "heading"):
                continue
            if "#" in item.key and "paragraph" not in item.starts:
                # Wrapped continuation of the same source element, not a new paragraph.
                continue
            words = item.speech()
            if not words.strip():
                continue
            buffer.index = i
            self._browse_caret(buffer).place(i, 0)
            self._request("scroll", item)
            rec = self.sr.speech.speak(words, priority=SpeechPriority.CONTINUOUS_READING)
            if not self._wait_spoken(run, words, rec, valid=valid):
                return

    def _say_all_request(self) -> str:
        run = getattr(self, "_say_all_run", 0)
        if self.mode in ("browse", "ocr") and self.buffer is not None and self.buffer.items:
            threading.Thread(target=self._say_all_browse, args=(run,), name="kasa-say-all", daemon=True).start()
            return ""
        node = self._focus_node()
        if node is not None and node.role in _TEXT_ROLES:
            self._request("say_all_document", run)
            return ""
        return (node.to_summary() + ". " if node else "") + "Say all reads web pages and documents."

    def _say_all_review_request(self) -> str:
        if self._focus_state()[0]:
            return "Protected input."
        run = getattr(self, "_say_all_run", 0)
        if self._screen_review_active():
            view = self._screen_review_current()
            if view is None:
                return "No current screen review text."
            threading.Thread(target=self._say_all_screen_review, args=(run, view),
                             name="kasa-say-all-screen", daemon=True).start()
        elif self._review_uses_buffer():
            threading.Thread(target=self._say_all_browse, args=(run,),
                             name="kasa-say-all-review", daemon=True).start()
        else:
            self._request("say_all_review_object", run)
        return ""

    def _say_all_screen_review(self, run, view) -> None:
        while getattr(self, "_say_all_run", 0) == run and self._screen_review_current() is view:
            i, pos = view.caret.pos
            text = view.buffer.items[i].name[pos:]
            if text:
                rec = self.sr.speech.speak(text, priority=SpeechPriority.CONTINUOUS_READING)
                if not self._wait_spoken(run, text, rec, valid=lambda: self._screen_review_current() is view):
                    return
            if i + 1 >= len(view.buffer.items):
                return
            view.caret.place(i + 1, 0)
            view.buffer.index = i + 1

    def _wait_spoken(self, run: int, text: str, rec=None, *, valid=None) -> bool:
        """Wait for the requested phrase rather than the whole speech queue.

        A key press, window change, interruption, or timeout stops reading at
        the current item. Only driver completion advances the reading cursor.
        """
        eng = self.sr.speech
        tracked = isinstance(rec, UtteranceRecord)
        # Allow slow voices, synthesis time, and a preceding alert. A timeout
        # never silently advances the reading cursor.
        timeout = max(30.0, 15.0 + len(rec.spoken_text) * 0.6) if tracked else 6 + len(text) / 8.0
        deadline = time.monotonic() + timeout
        def active():
            return (getattr(self, "_say_all_run", 0) == run and not self._stop.is_set()
                    and (valid is None or valid()))
        if not tracked:
            # Older call sites wait for a one-off announcement rather than a reading record.
            time.sleep(0.05)
        while active():
            started = time.monotonic()
            if started >= deadline:
                break
            if tracked:
                result = eng.wait_for_utterance(rec, 0.05)
                if result is not None:
                    return result and active()
            else:
                if eng.current_utterance is None:
                    return True
                time.sleep(0.04)
            if getattr(eng, "paused", False) is True:
                deadline += time.monotonic() - started
        if tracked:
            eng.cancel_utterance(rec)
        return False

    def _say_all_skip_key(self, gesture: Optional[str]) -> bool:
        """During say all on a page: Left and Right go back or forward a paragraph and keep reading (JAWS and Kasa
        Standard); in Kasa Classic, Up and Down also make the voice faster or slower. Kasa Navigator keeps NVDA's
        behaviour: any key stops say all."""
        live = getattr(self, "_say_all_browse_live", None)
        if gesture not in ("browse:left", "browse:right", "browse:up", "browse:down"):
            return False
        if live is None or live != getattr(self, "_say_all_run", 0):
            return False
        from ..core.say_all_keys import skip_action
        what = skip_action(self._profile_choice()[0], gesture)
        if what is None:
            return False
        self._say_all_run = live + 1
        self._urgent.put(("nav_stop", time.perf_counter()))
        threading.Thread(target=self._say_all_skip, args=(what, live + 1), name="kasa-say-all-skip",
                         daemon=True).start()
        return True

    def _say_all_skip(self, what: str, run: int) -> None:
        b = self.buffer
        if b is None or not b.items:
            return
        if what in ("back", "forward"):
            from ..core.say_all_keys import paragraph_step
            b.index = paragraph_step(b.items, b.index, -1 if what == "back" else 1)
            self._char_pos = -1
            self._request("scroll", b.current)
        else:
            self.sr.speech.adjust_rate(0.1 if what == "faster" else -0.1)
        time.sleep(0.05)
        if getattr(self, "_say_all_run", 0) == run:
            self._say_all_browse(run)

    def _reading_sessions(self):
        from ..core.reading_session import ReadingSessions
        sessions = self.__dict__.get("_reading_sessions_store")
        if sessions is None:
            sessions = self._reading_sessions_store = ReadingSessions()
        return sessions

    def _reading_stop_reason(self) -> str:
        if time.monotonic() - getattr(self, "_last_char_time", 0.0) < 1.5:
            return "typing"
        return "key"

    def _say_all_session_end(self, tracker) -> None:
        """Say all stopped: keep where (senior review, decision 1). Read to the end: nothing to continue."""
        self.sr.speech.reading_session_active = False
        if tracker is None:
            return
        session = tracker.stopped(self._reading_stop_reason())
        if session is not None:
            self._reading_sessions().save(session)
            self.log(f"reading: Say all stopped at piece {session.index + 1} ({session.mode}, {session.reason}); "
                     "Continue Reading resumes there")

    def _say_all_browse(self, run: int) -> None:
        """Read on item by item, moving the browse cursor with the voice; any key stops at the item being read."""
        from ..core.reading_session import Tracker
        self._say_all_browse_live = run
        b = self.buffer
        node = self._focus_node()
        tracker = Tracker((node.app_name if node else "") or "", str(getattr(b, "doc_key", "") or id(b)), "browse")
        self._reading_tracker = tracker
        self.sr.speech.reading_session_active = True
        try:
            self._say_all_browse_items(run)
        finally:
            self._say_all_session_end(tracker)
            if getattr(self, "_say_all_browse_live", None) == run:
                self._say_all_browse_live = None

    def _say_all_browse_items(self, run: int) -> None:
        from .winevents import foreground_window
        b, hwnd = self.buffer, foreground_window()
        def valid():
            return b is self.buffer and hwnd == foreground_window()
        while b is not None and valid() and getattr(self, "_say_all_run", 0) == run and not self._stop.is_set():
            item = b.current
            if item is None:
                return
            text = item.speech()
            tracker = getattr(self, "_reading_tracker", None)
            if text:
                if tracker is not None:
                    tracker.reading(b.index, text)
                rec = self.sr.speech.speak(text, priority=SpeechPriority.CONTINUOUS_READING)
                if not self._wait_spoken(run, text, rec, valid=valid):
                    return
                if tracker is not None:
                    tracker.heard(b.index)
            if not valid() or getattr(self, "_say_all_run", 0) != run:
                return
            if b.index >= len(b.items) - 1:
                if tracker is not None:
                    tracker.done()
                if self.mode == "browse":
                    self._request("refresh_more")  # a web feed may load more
                return
            b.index += 1
            self._char_pos = -1
            self._request("scroll", b.current)

    def _say_all_pieces(self, run: int, text: Optional[str], document: str = "", resumed: bool = False) -> None:
        from ..core.reading_session import Tracker
        from ..reading.reading_tools import sentences
        pieces = sentences(text or "")
        if not pieces:
            self.say("blank", SpeechPriority.DIRECT_REQUEST)
            return
        node = self._focus_node()
        tracker = Tracker((node.app_name if node else "") or "", document or self._document_identity(node), "document")
        self.sr.speech.reading_session_active = True
        try:
            for i, piece in enumerate(pieces):
                if getattr(self, "_say_all_run", 0) != run:
                    return
                tracker.reading(i, piece, pieces[i - 1] if i else "")
                rec = self.sr.speech.speak(piece, priority=SpeechPriority.CONTINUOUS_READING)
                if not self._wait_spoken(run, piece, rec):
                    return
                tracker.heard(i)
            tracker.done()
        finally:
            self._say_all_session_end(tracker)

    def _document_identity(self, node) -> str:
        from .winevents import foreground_window
        return f"{getattr(node, 'runtime_id', '')}@{foreground_window() if sys.platform == 'win32' else 0}"

    def _continue_reading(self) -> str:
        """Kasa+Ctrl+Alt+R: go on reading from where Say all was stopped, never moving your caret. Separate from Say
        all, which starts where you are (senior review, decision 1)."""
        from ..core.reading_session import UNAVAILABLE, resolve
        sessions = self._reading_sessions()
        node = self._focus_node()
        app = (node.app_name if node else "") or ""
        run = getattr(self, "_say_all_run", 0)
        if self.mode in ("browse", "ocr") and self.buffer is not None and self.buffer.items:
            b = self.buffer
            session = sessions.latest(app, str(getattr(b, "doc_key", "") or id(b)))
            if session is None:
                return "Nothing to continue here. Say all is Kasa plus Down Arrow."
            at = resolve(session, [item.speech() for item in b.items])
            if at is None:
                sessions.forget(session)
                return UNAVAILABLE
            b.index = at
            self._char_pos = -1
            self._request("scroll", b.current)
            threading.Thread(target=self._say_all_browse, args=(run,), name="kasa-continue-reading",
                             daemon=True).start()
            return ""
        if getattr(self, "_wa_message_session", None) is not None and "whatsapp" in app.casefold():
            return self._continue_message(node)
        if node is not None and node.role in _TEXT_ROLES:
            session = sessions.latest(app, self._document_identity(node))
            if session is None:
                return "Nothing to continue here. Say all is Kasa plus Down Arrow."
            self._request("continue_document", run, session)
            return ""
        return "Nothing to continue here."

    def _continue_document(self, reader, run: int, session) -> None:
        """On the UI Automation thread: the document as it is now, the saved place found in it, then read on."""
        from ..core.reading_session import UNAVAILABLE, resolve
        from ..reading.reading_tools import sentences
        text = reader.document_text()
        pieces = sentences(text or "")
        at = resolve(session, pieces, span=len(pieces)) if pieces else None
        if at is None:
            self._reading_sessions().forget(session)
            self.say(UNAVAILABLE, SpeechPriority.DIRECT_REQUEST)
            return
        threading.Thread(target=self._say_all_pieces, args=(run, " ".join(pieces[at:]), session.document, True),
                         name="kasa-continue-reading", daemon=True).start()

    def _elements_request(self) -> str:
        if self.mode not in ("browse", "focus") or self.buffer is None or not self.buffer.items:
            return "The elements list works on web pages. Open a page in browse mode first."
        from ..reading.reading_tools import ElementsList
        self._elements = ElementsList(self.buffer)
        self._elements_back_mode, self.mode = self.mode, "elements"
        return (self._elements.switch(self._elements.kind) +
                ". Up and Down to move, H K D F B G for the kind, Enter to go, Escape to close.")

    def _elements_key(self, cmd: str) -> None:
        el = self._elements
        key = cmd.split("+")[-1]
        if key == "escape":
            self.mode = self._elements_back_mode
            self.say("Closed. " + (self.buffer.current.speech() if self.buffer and self.buffer.current else ""),
                     SpeechPriority.KEYBOARD_NAV)
            return
        if key in ("enter", "space"):
            target = el.choose()
            self.mode = "browse"
            if target is None:
                self.say("Nothing to go to.", SpeechPriority.KEYBOARD_NAV)
                return
            self.buffer.index = target
            self._char_pos = -1
            self._request("scroll", self.buffer.current)
            self.say(self.buffer.current.speech(), SpeechPriority.KEYBOARD_NAV)
            return
        step = {"down": 1, "up": -1, "pagedown": 10, "pageup": -10, "top": -10 ** 6, "bottom": 10 ** 6}.get(key)
        if step is not None:
            self.say(el.move(step), SpeechPriority.KEYBOARD_NAV)
            return
        if len(key) == 1:
            said = el.switch_letter(key)
            self.say(said or "Letters: H headings, K links, D landmarks, F form fields, B buttons, G graphics.",
                     SpeechPriority.KEYBOARD_NAV)

    def _classic_jump_line_request(self) -> str:
        if self._focus_state()[0] or self.buffer is None or self.mode != "browse":
            return "Jump to line is available in browse mode."
        from .winevents import foreground_window
        buffer, hwnd = self.buffer, foreground_window()
        starts = buffer.line_starts()
        def run():
            answer = self._ask_user(f"Type a line number from 1 to {len(starts)}.", "Kasa: jump to line")
            if not answer:
                return
            if (self.buffer is not buffer or self.mode != "browse" or hwnd != foreground_window()
                    or self._focus_state()[0] or starts != buffer.line_starts()):
                self.say("The page changed. Open Jump to line again.", SpeechPriority.DIRECT_REQUEST)
                return
            self.say(self._classic_jump_line(buffer, answer), SpeechPriority.DIRECT_REQUEST)
        threading.Thread(target=run, name="kasa-jump-line", daemon=True).start()
        return ""

    def _classic_jump_line(self, buffer, answer: str) -> str:
        starts = buffer.line_starts()
        try:
            number = int(answer)
        except (ValueError, TypeError):
            number = 0
        if not 1 <= number <= len(starts):
            return f"Enter a line number from 1 to {len(starts)}."
        buffer.index = starts[number-1]
        self._browse_caret(buffer).place(buffer.index, 0)
        self._char_pos = 0
        self._request("scroll", buffer.current)
        return f"Line {number}. {buffer.line_speech()}"

    def _classic_temp_rate(self, step: int) -> str:
        # Ordinary autosaves should not turn this session-only adjustment into a saved preference.
        if not hasattr(self.sr, "_classic_temp_rate_base"):
            base = getattr(self.sr, "_speech_profile_base", None)
            self.sr._classic_temp_rate_base = base[0] if base is not None else self.sr.speech.rate_multiplier
        return self.sr.speech.adjust_rate(step)

    def _classic_save_rate(self, step: int) -> str:
        speech = self.sr.speech
        words = speech.adjust_rate(step)
        profile = getattr(self.sr.settings, "app_profiles", {}).get(getattr(self, "_profile_app", ""))
        if profile is not None and getattr(self.sr, "_speech_profile_base", None) is not None:
            profile["rate"] = speech.rate_multiplier
            description = "Saved for this application."
        else:
            self.sr.__dict__.pop("_classic_temp_rate_base", None)
            self.sr.settings.rate_multiplier = speech.rate_multiplier
            description = "Saved."
        self._save_settings_soon()
        return f"{words} {description}"

    def _profile_control_request(self, operation: str) -> str:
        if self._focus_state()[0] or not self._keyboard_focus_is_current():
            return "No unprotected control is available."
        if operation == "containing" and self.mode not in ("browse", "focus", "app"):
            return "No containing document available."
        node = self._focus_node()
        if node is None:
            return "No focused control."
        b = self.buffer
        item = b.current if operation != "containing" and self.mode == "browse" and b is not None else None
        if item is not None and item.protected:
            return "Protected input."
        self._request("profile_control", operation, node.runtime_id, getattr(self, "_key_event_sequence", 0), item)
        return ""

    def _profile_control_now(self, reader, operation, runtime_id, sequence, item, source_buffer, hwnd):
        from .winevents import foreground_window
        def valid():
            node = self._focus_node()
            if (node is None or node.runtime_id != runtime_id or self._focus_state()[0]
                    or sequence != getattr(self, "_key_event_sequence", 0) or hwnd != foreground_window()):
                return False
            return (item is None or (source_buffer is self.buffer and self.mode == "browse"
                    and self.buffer.current is item and not item.protected))
        if not valid():
            return
        if item is None:
            try:
                element = reader.focused_element(poll=True)
                if element is None or reader.runtime_key(element) != runtime_id or element.CurrentIsPassword:
                    return
            except Exception:
                return
        else:
            element = item.handle
        if operation == "colour":
            # A browse item without a caret has no trustworthy character colour. Do not use an unrelated focus.
            words = reader.colour_at_caret(element) if item is None or element is not None else ""
            if valid():
                self.say(words or "Text colour is unavailable here.", SpeechPriority.DIRECT_REQUEST)
        elif operation == "virtual":
            words = (reader.virtual_control_text(element) if item is None or element is not None else "")
            if not words and item is not None:
                words = item.speech()
            if valid():
                from ..reading.browse_buffer import wrap_line
                lines = [part for line in words.splitlines() if line.strip()
                         for part in wrap_line(line, 100)]
                if lines:
                    self._show_lines("Control review", lines, newest_first=False)
                else:
                    self.say("No control text available.", SpeechPriority.DIRECT_REQUEST)
        elif operation == "containing":
            parent = reader.containing_browse_document(element)
            if not valid():
                return
            if parent is None:
                self.say("No containing document available.", SpeechPriority.DIRECT_REQUEST)
                return
            # Focus once; normal focus events rebuild the correct buffer.
            ok = reader.set_focus_to(parent)
            if hwnd == foreground_window():
                self.say("Requested focus in containing document." if ok else "The containing document cannot take focus.",
                         SpeechPriority.DIRECT_REQUEST)

    def _classic_element_info(self, detailed: bool) -> str:
        if self._focus_state()[0]:
            return "Protected input."
        b = self.buffer
        if self.mode == "browse" and b is not None and b.current is not None:
            item = b.current
            if item.protected:
                return "Protected input."
            words = item.speech()
            if detailed:
                from bisect import bisect_right
                number = bisect_right(b.line_starts(), b.index)
                words += f". Role: {item.kind}. Line {number}."
                if item.cell:
                    words += f" Row {item.cell[1]+1}, column {item.cell[2]+1}."
                if item.starts:
                    words += " Marked as " + ", ".join(item.starts) + "."
            return words
        node = self._focus_node()
        if node is None or node.is_protected:
            return "No unprotected element in focus."
        words = node.to_summary(include_origin=detailed)
        if detailed:
            words += f". Role: {node.role.value}. Application: {node.app_name}."
            if node.shortcut:
                words += f" Shortcut: {node.shortcut}."
        return words

    def _find_request(self) -> str:
        if self.buffer is None or not self.buffer.items or self.mode not in ("browse", "focus", "ocr"):
            return "Find works on web pages in browse mode."

        def run():
            query = self._ask_user("Find on this page:", "Kasa: find")
            if not query:
                self.say("Cancelled.", SpeechPriority.DIRECT_REQUEST)
                return
            self._find_query = query
            self.say(self._find_again(False), SpeechPriority.DIRECT_REQUEST)
        threading.Thread(target=run, name="kasa-find", daemon=True).start()
        return ""

    def _find_again(self, backwards: bool) -> str:
        from ..reading.reading_tools import find_index
        query = getattr(self, "_find_query", "")
        if not query:
            return "Nothing to find yet. Kasa plus Control plus F to find text."
        b = self.buffer
        if b is None or not b.items:
            return "Find works on web pages in browse mode."
        i = find_index([it.speech() for it in b.items], query, b.index, backwards)
        if i is None:
            return f"{query} not found."
        wrapped = (i <= b.index) if not backwards else (i >= b.index)
        b.index = i
        self._char_pos = -1
        if self.mode == "focus":
            self.mode = "browse"
        self._request("scroll", b.current)
        return ("Wrapped. " if wrapped else "") + b.current.speech()

    # ------------------------------------------------------------- object navigation (batch 2)
    def _explore_request(self) -> str:
        if self.mode == "explore":
            self.mode = getattr(self, "_explore_back_mode", "app")
            self._classic_review_window = 0
            self._classic_touch = False
            return "Object navigation off."
        self._request("explore_start")
        return ""

    def _explore_start(self, reader) -> None:
        el = reader.focused_element()
        if el is None:
            self.say("Nothing to explore.", SpeechPriority.DIRECT_REQUEST)
            return
        self._explore_el = el
        self._classic_review_window = 0
        self._classic_touch = False
        self._explore_back_mode, self.mode = self.mode, "explore"
        self.say("Object navigation. " + reader.describe(el) +
                 ". Up for the parent, Down for the first child, Left and Right for neighbours, Enter to "
                 "activate, C to click, R to right click, D to double click, M to move the mouse there, "
                 "Escape to leave.", SpeechPriority.DIRECT_REQUEST)

    def _classic_touch_cursor_request(self) -> str:
        if self._active_profile() != "classic" or self._focus_state()[0] or not self._keyboard_focus_is_current():
            return "Touch-style review is unavailable here."
        self._request("touch_cursor")
        return ""

    def _classic_touch_cursor_now(self, reader, hwnd) -> None:
        from .winevents import foreground_window
        if not hwnd or hwnd != foreground_window() or self._focus_state()[0] or self._active_profile() != "classic":
            return
        if self.mode == "explore" and getattr(self, "_classic_touch", False):
            self._close_transient_mode("touch cursor off")
            self.say("Touch-style review off.")
            return
        if self.mode not in ("app", "browse", "focus", "explore"):
            self.say("Close the current review first.")
            return
        el = reader.focused_element()
        if not reader.element_in_window(el, hwnd):
            self.say("No verified review object in this window.")
            return
        words = reader.describe(el)
        if hwnd != foreground_window() or self._focus_state()[0]:
            return
        if self.mode != "explore":
            self._explore_back_mode = self.mode
        self.mode = "explore"
        self._explore_el = el
        self._classic_touch = True
        self._classic_review_window = hwnd
        self._navigator_fallback = None
        self.say("Touch-style review. " + words + ". Left and Right move through objects in reading order. "
                 "Up goes to the parent, Down to the first child. Page Up and Page Down choose the type of object, "
                 "Control Home and Control End go to the first and last. Enter activates, Escape leaves.")

    def _classic_restrict_review_request(self) -> str:
        if self.mode != "explore" or self._active_profile() != "classic":
            return "Turn on the Classic review cursor first."
        self._request("restrict_review")
        return ""

    def _classic_restrict_review_now(self, reader, hwnd) -> None:
        from .winevents import foreground_window
        if self.mode != "explore" or self._active_profile() != "classic" or hwnd != foreground_window():
            return
        if getattr(self, "_classic_touch", False):
            self.say("Touch-style review stays within the current window.")
            return
        if getattr(self, "_classic_review_window", 0):
            self._classic_review_window = 0
            self.say("Review cursor restriction off.")
            return
        if not hwnd or self._focus_state()[0]:
            self.say("Cannot restrict review here.")
            return
        el = getattr(self, "_explore_el", None)
        if not reader.element_in_window(el, hwnd):
            el = reader.focused_element()
        if not reader.element_in_window(el, hwnd) or hwnd != foreground_window() or self._focus_state()[0]:
            self.say("Cannot verify the current window.")
            return
        self._classic_review_window = hwnd
        self._explore_el = el
        self._navigator_fallback = None
        self.say("Review cursor restricted to the current window.")

    def _explore_key(self, reader, key: str) -> None:
        from .winevents import foreground_window
        el = getattr(self, "_explore_el", None)
        restricted = getattr(self, "_classic_review_window", 0) if self.mode == "explore" else 0

        def allowed(target):
            return (not restricted or (restricted == foreground_window() and not self._focus_state()[0]
                    and reader.element_in_window(target, restricted) and restricted == foreground_window()
                    and not self._focus_state()[0]))
        touch = self.mode == "explore" and getattr(self, "_classic_touch", False)
        if key == "escape":
            self.mode = getattr(self, "_explore_back_mode", "app")
            self._classic_review_window = 0
            self._classic_touch = False
            self._touch_type = 0
            self.say("Touch-style review off." if touch else "Object navigation off.", SpeechPriority.KEYBOARD_NAV)
            return
        if el is None or not allowed(el):
            self.say("Review object unavailable in the current window.", SpeechPriority.KEYBOARD_NAV)
            return
        if key in ("enter", "space"):
            from types import SimpleNamespace
            result = reader.activate(SimpleNamespace(handle=el, kind="button", states=[]))
            if result in ("failed", "none"):
                # Many drawn controls ignore Invoke but answer a real click: click its middle, like a sighted user.
                if not allowed(el):
                    return
                said = self._click_object(reader, el, "left", 1)
                if said.startswith("Clicked"):
                    self.say("Clicked.", SpeechPriority.KEYBOARD_NAV)
                    return
                if not allowed(el):
                    return
                result = reader.activate(SimpleNamespace(handle=el, kind="button", states=[]), focus_only=True)
            words = ("Activated." if result in ("toggle", "select", "invoke", "clicked") else
                     "Focused. Use the application keys to interact." if result == "focused" else
                     "This object cannot be activated.")
            self.say(words, SpeechPriority.KEYBOARD_NAV)
            return
        if key in ("c", "r", "d"):
            button, count = {"c": ("left", 1), "r": ("right", 1), "d": ("left", 2)}[key]
            self.say(self._click_object(reader, el, button, count), SpeechPriority.KEYBOARD_NAV)
            return
        if key == "m":
            self.say(self._click_object(reader, el, "left", 0), SpeechPriority.KEYBOARD_NAV)
            return
        if touch and key in ("pageup", "pagedown"):
            from ..core import touch_cursor
            self._touch_type = touch_cursor.cycle(getattr(self, "_touch_type", 0), key == "pagedown")
            self.say(touch_cursor.TYPES[self._touch_type][0] + ".", SpeechPriority.KEYBOARD_NAV)
            return
        if touch and key in ("top", "bottom"):
            # JAWS touch cursor Ctrl+Home and Ctrl+End: the first or last object of the window.
            root = reader.foreground_root() if hasattr(reader, "foreground_root") else None
            target = None
            if root is not None:
                target = reader.explore_flat(root, True) if key == "top" else None
                if key == "bottom":
                    cur, last = root, None
                    for _ in range(3000):
                        cur = reader.explore_flat(cur, True)
                        if cur is None or not reader.element_in_window(cur, restricted or foreground_window()):
                            break
                        last = cur
                    target = last
            if target is None or not allowed(target):
                self.say("No objects in this window.", SpeechPriority.KEYBOARD_NAV)
                return
            words = reader.describe(target)
            self._explore_el = target
            self._navigator_fallback = None
            self.say(words, SpeechPriority.KEYBOARD_NAV)
            return
        where = {"up": "parent", "down": "child", "right": "next", "left": "previous"}.get(key)
        if where is None:
            return
        kind = getattr(self, "_touch_type", 0) if touch else 0
        if touch and key in ("left", "right") and kind:
            from ..core import touch_cursor
            target, cur = None, el
            for _ in range(1500):  # move by the chosen type, never out of the window
                cur = reader.explore_flat(cur, key == "right")
                if cur is None or not allowed(cur):
                    break
                if touch_cursor.matches(kind, reader.control_type(cur)):
                    target = cur
                    break
            if target is None:
                name = touch_cursor.TYPES[kind][0].lower()
                self.say(f"No more {name}.", SpeechPriority.KEYBOARD_NAV)
                return
        else:
            target = reader.explore_flat(el, key == "right") if touch and key in ("left", "right") else reader.explore_move(el, where)
        if target is None:
            self.say({"parent": "No parent object.", "child": "No objects inside.", "next": "No next object.",
                      "previous": "No previous object."}[where], SpeechPriority.KEYBOARD_NAV)
            return
        if not allowed(target):
            self.say("Edge of the restricted review window.", SpeechPriority.KEYBOARD_NAV)
            return
        words = reader.describe(target)
        if not allowed(target):
            return
        self._explore_el = target
        self._navigator_fallback = None
        self.say(words, SpeechPriority.KEYBOARD_NAV)

    # ------------------------------------------------------------- keyboard mouse (Kasa+[ Kasa+] Kasa+\\)
    def _state_check(self, reader, before) -> None:
        # A delayed check must not announce the previous control after the user tabs away.
        try:
            el = reader.focused_element(poll=True)
            if el is None:
                return
            after = reader.element_to_node(el)
        except Exception:
            return
        if after.runtime_id != before.runtime_id or after.role != before.role:
            return  # focus moved (a dialog opened): the focus announcement says what matters
        words = state_change_words(before, after)
        if words:
            before.states = after.states  # so the next press compares with what is true now
            self.say(words, SpeechPriority.KEYBOARD_NAV)

    def _active_profile(self) -> str:
        return getattr(getattr(getattr(self, "sr", None), "input_manager", None), "profile", "standard")

    def _click_object(self, reader, el, button: str, count: int) -> str:
        """Click (count 1 or 2) or just move the pointer (count 0) to the middle of an object."""
        from . import mouse
        point = mouse.centre(reader.rect_of(el) if hasattr(reader, "rect_of") else None)
        if point is None or not mouse.on_screen(point):
            return "This object is not on screen, so it cannot be clicked. Scroll to it first."
        restricted = getattr(self, "_classic_review_window", 0) if self.mode == "explore" else 0
        if restricted and (not reader.element_in_window(el, restricted)
                           or not mouse.pointer_target_is_safe(restricted, point) or self._focus_state()[0]):
            return "The pointer target is outside the restricted review window or unavailable."
        if count == 0:
            return "Could not move the mouse." if mouse.move(*point) is False else "Mouse moved."
        if button in getattr(self, "_mouse_held", set()):
            if mouse.move(*point) is False:
                return "Could not move the mouse; the button is still held."
            return self._mouse_lock(button)
        if mouse.click(*point, button=button, count=count) is False:
            return "Could not move the mouse. No click sent."
        self.log(f"keyboard mouse: {button} x{count} on an object")
        return {("left", 1): "Clicked.", ("right", 1): "Right clicked.",
                ("left", 2): "Double clicked."}[(button, count)]

    def _hover_browse_request(self) -> str:
        buffer = getattr(self, "buffer", None)
        if (self.mode != "browse" or buffer is None or self._focus_state()[0]
                or not self._keyboard_focus_is_current() or self._browser_transition_active()):
            return "Mouse over is only available on the current web page."
        item = buffer.current
        if item is not None and "mouse over" not in item.starts:
            item = buffer.line_action_item()
        if not item or item.protected or not item.handle or "mouse over" not in item.starts:
            return "No mouse over element here. Use semicolon to find one."
        self._request("hover_browse", item, getattr(self, "_key_event_sequence", 0))
        return ""

    def _hover_browse_now(self, reader, buffer, item, hwnd, sequence) -> None:
        from . import mouse
        from .winevents import foreground_window

        def current():
            return (self.mode == "browse" and self.buffer is buffer
                    and (buffer.current is item or buffer.line_action_item() is item)
                    and hwnd == foreground_window()
                    and sequence == getattr(self, "_key_event_sequence", 0)
                    and not self._browser_transition_active() and not self._focus_state()[0]
                    and not getattr(self, "_mouse_held", set()))

        failure = "Could not verify the visible mouse over element. No pointer move."
        try:
            if not current() or item.protected or "mouse over" not in item.starts:
                return
            doc, focused = reader.web_document_for_focus()
            el = item.handle
            if (not doc or not focused or focused.CurrentIsPassword or el.CurrentIsPassword
                    or el.CurrentIsOffscreen or not item.key
                    or buffer.doc_key != reader.runtime_key(doc) + "|" + (doc.CurrentName or "")
                    or reader.runtime_key(el) != item.key):
                self.say(failure, SpeechPriority.KEYBOARD_NAV)
                return
            point = mouse.centre(reader.rect_of(el))
            if not point or not current() or not mouse.pointer_target_is_safe(hwnd, point):
                self.say(failure, SpeechPriority.KEYBOARD_NAV)
                return
            hit = reader.element_at_point(*point)
            for _ in range(6):
                if not hit or hit.CurrentIsPassword:
                    break
                if reader.runtime_key(hit) == item.key:
                    if current() and mouse.pointer_target_is_safe(hwnd, point) and mouse.move(*point):
                        self._page_changed = time.monotonic()
                        self.say("Mouse moved over " + (item.name or "element") + ".", SpeechPriority.KEYBOARD_NAV)
                        return
                    break
                hit = reader._uia.ControlViewWalker.GetParentElement(hit)
        except Exception:
            pass
        self.say(failure, SpeechPriority.KEYBOARD_NAV)

    def _mouse_request(self, what: str) -> str:
        if self.mode == "explore" and self._active_profile() != "navigator" and what in ("left", "right"):
            self._request("explore", "c" if what == "left" else "r")
            return ""
        self._request("mouse_key", what)
        return ""

    def _mouse_key(self, reader, what: str) -> None:
        from . import mouse
        if what in ("left", "right"):
            if what in getattr(self, "_mouse_held", set()):
                self.say(self._mouse_lock(what), SpeechPriority.KEYBOARD_NAV)
            else:
                ok = mouse.click(button=what)
                self.say(("Clicked." if what == "left" else "Right clicked.") if ok is not False else "Mouse click failed.",
                         SpeechPriority.KEYBOARD_NAV)
            return
        el = getattr(self, "_explore_el", None) if self.mode == "explore" else None
        el = el or reader.focused_element()
        if el is None:
            self.say("Nothing is focused.", SpeechPriority.KEYBOARD_NAV)
            return
        self.say(self._click_object(reader, el, "left", 0), SpeechPriority.KEYBOARD_NAV)

    # ---------------------------------------------------------------- mouse tracking
    def _mouse_toggle(self) -> str:
        on = not self._mouse_on()
        self.sr.settings.mouse_reading = on
        self.sr.settings.mouse_tracking = on
        self._save_settings_soon()
        if on:
            self._start_mouse_thread()
        return "Mouse reading on." if on else "Mouse reading off."

    def _cycle_mouse_echo_unit(self) -> str:
        units = ("character", "word", "line", "paragraph")
        current = getattr(self.sr.settings, "mouse_echo_unit", "line")
        next_unit = units[(units.index(current) + 1) % len(units)] if current in units else "line"
        self.sr.settings.mouse_echo_unit = next_unit
        self._mouse_last = ""
        self._save_settings_soon()
        return f"Mouse echo: {next_unit}."

    def _mouse_on(self) -> bool:
        st = self.sr.settings
        return bool(getattr(st, "mouse_reading", False) or st.mouse_tracking)

    def _start_mouse_thread(self) -> None:
        if getattr(self, "_mouse_thread_on", False):
            return
        self._mouse_thread_on = True
        threading.Thread(target=self._mouse_loop, name="kasa-mouse", daemon=True).start()

    def _mouse_loop(self) -> None:
        import ctypes
        from ctypes import wintypes
        from ..reading.reading_tools import MouseSettle
        # Like touch on a phone: what is under the pointer is read as soon as it pauses for a moment (60 ms), and
        # moving on cuts the old reading off. Where Kasa started the pointer is not read (you did not move it).
        settle = MouseSettle(settle_s=0.06, min_move=4)
        pt = wintypes.POINT()
        first = True
        try:
            while not self._stop.is_set() and self._mouse_on():
                if ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
                    rest = settle.update(pt.x, pt.y, time.monotonic())
                    if rest:
                        if first:
                            first = False
                        else:
                            self._request("mouse_point", *rest)
                time.sleep(0.025)
        finally:
            self._mouse_thread_on = False

    def _mouse_point(self, reader, x: int, y: int) -> None:
        if time.monotonic() < getattr(self, "_mouse_quiet_until", 0.0):
            return  # Kasa moved the pointer itself (a right-click for you): nothing to read
        el = reader.element_at_point(x, y)
        if el is None:
            return
        key = reader.runtime_key(el)
        try:
            protected = bool(el.CurrentIsPassword)
        except Exception:
            protected = True
        if getattr(getattr(getattr(self, "sr", None), "security", None), "private_mode", False):
            protected = True
        unit = getattr(self.sr.settings, "mouse_echo_unit", "line")
        if unit not in ("character", "word", "line", "paragraph"):
            unit = "line"
        line = "" if protected else (reader.line_at_point(el, x, y) if unit == "line"
                                    else reader.text_at_point(el, x, y, unit))
        mark = f"{key}|{unit}|{line}"
        if mark == getattr(self, "_mouse_last", ""):
            return  # same thing as before: said once
        self._mouse_last = mark
        text = "protected" if protected else (line or reader.describe(el))
        if self.sr.settings.debug_log:
            self.log(f"mouse: {'line' if line else 'item'} chars={len(text or '')}")
        if text and text != "unknown":
            self.sr.speech.speak(text, priority=SpeechPriority.KEYBOARD_NAV)  # moving on cuts the old one off

    # ---------------------------------------------------------------- copy (Kasa+F9, Kasa+F10)
    def _copy_mark(self) -> str:
        if self.mode in ("browse", "ocr") and self.buffer is not None and self.buffer.current is not None:
            self._copy_start = ("buffer", id(self.buffer), self.buffer.index, getattr(self, "_char_pos", -1))
            return "Start marked."
        return "Mark works on web pages. In object navigation, Kasa plus F10 copies the object."

    def _copy_to_here(self) -> str:
        if self.mode == "explore":
            self._request("copy_object", getattr(self, "_explore_el", None))
            return ""
        start = getattr(self, "_copy_start", None)
        b = self.buffer
        if self.mode in ("browse", "ocr") and b is not None and b.items:
            if not start or start[1] != id(b):
                return "No start marked on this page. Kasa plus F9 marks it."
            from ..reading.reading_tools import copy_range
            text = copy_range([it.speech() for it in b.items], (start[2], start[3]),
                              (b.index, getattr(self, "_char_pos", -1)))
            return self._copy_text(text)
        node = self._focus_node()
        return self._copy_text(node.to_summary() if node and not node.is_protected else "")

    def _copy_text(self, text: str) -> str:
        if not text:
            msg = "Nothing to copy."
        elif set_clipboard_text(text):
            words = len(text.split())
            msg = f"Copied, {words} word{'s' if words != 1 else ''}."
        else:
            msg = "Could not copy."
        self.say(msg, SpeechPriority.DIRECT_REQUEST)
        return ""

    # ------------------------------------------------------------- batch 3: histories, clock, profiles
    def _open_pick(self, pick) -> str:
        if self.mode == "pick" and getattr(self, "_pick", None) is not None and self._pick.title == pick.title:
            # The same key again closes the list (on 15 December the notification list stayed open across
            # windows and took every arrow key: "notification not available" wherever the user pressed).
            self.mode = getattr(self, "_pick_back_mode", "app")
            self._pick = None
            return f"{pick.title} closed."
        if not pick.entries:
            return f"{pick.title}: none yet."  # nothing to arrow through, so the keys stay with the program
        self._pick = pick
        if self.mode != "pick":
            self._pick_back_mode = self.mode
        self.mode = "pick"
        return pick.opening()

    def _close_transient_mode(self, why: str) -> None:
        """Lists and object navigation belong to the window they were opened in: leave them when you switch
        window, so arrow keys go back to the program."""
        if why == "window switch":
            self._drag_source = None
            self._office_table_epoch = getattr(self, "_office_table_epoch", 0) + 1
            self._browse_epoch = getattr(self, "_browse_epoch", 0) + 1
            self._classic_table_previous = None
            # Runtime IDs may be reused in a new application; never retain a review object across windows.
            self._explore_el = self._navigator_from = self._navigator_fallback = None
            self._navigator_review_mode = "auto"
        im = getattr(getattr(self, "sr", None), "input_manager", None)
        if im is not None:
            im.cancel_layer()  # a new window never inherits a half-entered layered command
        if self._screen_review_active():
            self._screen_review = self._screen_review_token = None
            self._navigator_review_mode = "auto"
        if self.mode == "math":
            self._math_exit(why != "window switch" and self._math_review_valid())
            return
        if self.mode not in ("pick", "elements", "explore"):
            return
        back = {"pick": "_pick_back_mode", "explore": "_explore_back_mode",
                "elements": "_elements_back_mode"}[self.mode]
        old, self.mode = self.mode, getattr(self, back, "app")
        if old == "explore":
            self._classic_review_window = 0
            self._classic_touch = False
        if self.mode in ("pick", "elements", "explore"):
            self.mode = "app"
        self._pick = None
        self.log(f"left {old} mode: {why}")

    def _notification_history(self) -> str:
        from ..core.histories import PickList
        hist = self.notice_history

        def letter(key, notice):
            if key == "m":
                said = hist.toggle_mute(notice.app)
                self._save_settings_soon()
                return said
            return None
        return self._open_pick(PickList(
            "Notifications", hist.newest_first(), lambda n: n.speech(), lambda n: n.text, letter,
            "Up and Down to read, M mutes or unmutes this app, Escape closes."))

    def _clipboard_history(self) -> str:
        from ..core.histories import PickList, clip_speech
        hist = self.clip_history
        if not self.sr.settings.clipboard_history:
            return "Clipboard history is off in settings."

        def enter(entry):
            self._clip_skip = entry[0]  # do not add it again when it lands on the clipboard
            return "Copied." if set_clipboard_text(entry[0]) else "Could not copy."

        def letter(key, entry):
            if key == "f":
                said = hist.toggle_favourite(entry[0])
                self._save_settings_soon()
                return said
            return None
        return self._open_pick(PickList(
            "Clipboard history", hist.entries(), lambda e: clip_speech(e[0], e[1]), enter, letter,
            "Up and Down to read, Enter copies it again, F for favourite, Escape closes."))

    def _watch_clipboard(self) -> None:
        """Called by the watchdog: keep text you copy (never what password managers mark as private)."""
        if not self.sr.settings.clipboard_history:
            return
        seq = clipboard_sequence()
        if self._focus_state()[0]:
            self._clip_seq = seq
            return  # never retain a protected-field copy or private-mode clipboard
        if seq == getattr(self, "_clip_seq", None):
            return
        text = get_clipboard_text(retry_busy=True)
        if text is None or clipboard_sequence() != seq:
            return  # another copy arrived while reading; retry the new one on the next pass
        self._clip_seq = seq
        if text and not self._focus_state()[0] and text != getattr(self, "_clip_skip", None):
            self.clip_history.add(text)
        self._clip_skip = None

    def _app_profile_toggle(self) -> str:
        node = self._focus_node()
        if node is None or not node.app_name:
            return "No application in focus."
        app = node.app_name.casefold()
        profiles = self.sr.settings.app_profiles
        if app in profiles:
            profiles.pop(app)
            result = f"Speech profile removed for {node.app_name}."
        else:
            speech = self.sr.speech
            mix = getattr(self, "_audio_mix", None)
            profiles[app] = {"rate": speech.rate_multiplier, "punctuation": speech.punctuation.value,
                             "volume": speech.volume, "voice": speech.system_voice_override,
                             "echo_characters": self.echo.echo_characters, "echo_words": self.echo.echo_words,
                             "audio_ducking_mode": mix.mixer.duck_mode if mix is not None else
                             getattr(self.sr.settings, "audio_ducking_mode", "off")}
            result = (f"Saved for {node.app_name}: speech rate, punctuation, volume, voice, typing echo and audio "
                      "ducking. Kasa uses them whenever this program is in front. Press again to remove them.")
        self._apply_app_profile(node.app_name, force=True)
        self._save_settings_soon()
        return result

    def _apply_app_profile(self, app: str, *, force: bool = False) -> None:
        """Use application speech preferences without overwriting the global settings."""
        from ..speech.ghana_lexicon import PunctuationLevel
        key = (app or "").casefold()
        if not force and key == getattr(self, "_profile_app", None):
            return
        self._profile_app = key
        speech = self.sr.speech
        profile = self.sr.settings.app_profiles.get(key)
        base = getattr(self.sr, "_speech_profile_base", None)
        if profile is None:
            if base is not None:
                speech.rate_multiplier, speech.punctuation = base
                self.sr._speech_profile_base = None
            self._apply_app_extras(None)
            return
        if base is None:
            base = speech.rate_multiplier, speech.punctuation
            self.sr._speech_profile_base = base
        speech.rate_multiplier = profile.get("rate", base[0])
        try:
            speech.punctuation = PunctuationLevel(profile.get("punctuation", base[1]))
        except ValueError:
            speech.punctuation = base[1]
        self._apply_app_extras(profile)

    def _apply_app_extras(self, profile: Optional[dict]) -> None:
        """Volume, voice, typing echo and audio ducking of a program's profile (NVDA's configuration profiles).
        With no profile, everything goes back to your own settings."""
        from ..core.app_profiles import extras_to_apply
        speech, st = self.sr.speech, self.sr.settings
        base = self.__dict__.setdefault("_app_extras_base", None)
        if profile is None and base is None:
            return
        if base is None:
            base = self._app_extras_base = {
                "volume": speech.volume, "voice": speech.system_voice_override,
                "echo_characters": self.echo.echo_characters, "echo_words": self.echo.echo_words,
                "audio_ducking_mode": getattr(st, "audio_ducking_mode", "off")}
        want = extras_to_apply(profile, base)
        if profile is None:
            self._app_extras_base = None
        try:
            if want["volume"] != speech.volume:
                speech.adjust_volume(int(want["volume"]) - speech.volume)
            if want["voice"] != speech.system_voice_override:
                speech.system_voice_override = want["voice"]
                speech._apply_voice_to_backend()
        except Exception:
            self.log("app profile voice:\n" + traceback.format_exc())
        self.echo.echo_characters, self.echo.echo_words = want["echo_characters"], want["echo_words"]
        mix = getattr(self, "_audio_mix", None)
        if mix is not None:
            mix.mixer.set_duck_mode(want["audio_ducking_mode"])

    def _record_social_layout(self, reader, node) -> None:
        """In Telegram, Messenger, Facebook, Instagram, X or TikTok: save the layout of the screen (no words, no
        names) once in a while, in the Kasa folder's "layouts", so their message reading can be built from real
        screens. A layout holds roles, sizes and positions only, never words or names; never in private mode."""
        if node.is_protected or self.sr.security.private_mode:
            return
        from ..apps.social import which_app
        from .uia_adapter import foreground_process_id, process_name
        app = which_app(process_name(foreground_process_id()), node.window_title)
        if not app:
            return
        done = self.__dict__.setdefault("_layouts_saved", {})
        if time.monotonic() - done.get(app, -1e9) < 300 or getattr(self, "_layout_busy", False):
            return
        done[app] = time.monotonic()
        self._layout_busy = True
        el = getattr(reader, "last_focus_el", None)

        def run():
            try:
                try:
                    import comtypes
                    comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
                except Exception:
                    pass
                doc, _ = reader.web_document_for_focus()
                root = doc if doc is not None else reader.foreground_root()  # a web page, or the whole program
                if root is None:
                    return
                lines = reader.layout_of(root)
                from datetime import datetime
                from ..core.settings import default_config_dir
                folder = default_config_dir() / "layouts"
                folder.mkdir(parents=True, exist_ok=True)
                path = folder / f"{app} {datetime.now():%Y-%m-%d %H-%M-%S}.txt"
                path.write_text("\n".join(lines), encoding="utf-8")
                self.log(f"layout of {app} saved: {len(lines)} parts")
            except Exception:
                self.log("layout save failed:\n" + traceback.format_exc())
            finally:
                self._layout_busy = False
        threading.Thread(target=run, name="kasa-layout", daemon=True).start()

    def _watch_read_more(self, reader, node) -> None:
        """WhatsApp's Read more. On a shortened message: read it, press Read more for you and read the rest.
        On the Read more button itself: remember its message, so Enter on it reads the whole message."""
        from ..apps.chat_rows import is_read_more_button, may_be_shortened
        self._read_more_button = None
        el = getattr(reader, "last_focus_el", None)
        if el is None:
            return
        if self._wa_refocused_here(node):
            return  # focus put back on the message being read: it was opened already, never open it again
        if node.role == Role.BUTTON and is_read_more_button(node.name):
            self._read_more_button = (reader, el)
        elif self.sr.settings.whatsapp_auto_read_more and may_be_shortened(node.class_name, node.role.value,
                                                                            node.name):
            # The Read more button is often not in the message's name (15 December: only one long message was
            # opened all day), so every long message is checked for one, once you stay on it for a moment.
            from .winevents import foreground_window
            context = (foreground_window(), getattr(self, "_last_key_time", 0.0))
            threading.Thread(target=self._expand_when_settled, args=(reader, el, node, context),
                             name="kasa-read-more", daemon=True).start()

    @staticmethod
    def _wa_edited(label: str) -> bool:
        return bool(re.search(r"\bedited\b", (label or "")[-40:], re.IGNORECASE))

    def _wa_full_cached(self, label: str) -> str:
        """The full text of a message Kasa opened before in this conversation (session memory only, never
        written or logged). Revision-aware (third senior review): used only when the message as it shows now
        still matches it in order and its edited mark has not changed; otherwise it is dropped and the message
        is opened again, so old text is never read as current."""
        from ..apps.wa_expansion import verify_expansion
        from ..apps.wa_reading import fingerprint as _fp
        cache = self.__dict__.get("_wa_full_texts") or {}
        key = (getattr(self, "_wa_chat_generation", 0), _fp(label))
        entry = cache.get(key)
        if not entry:
            return ""
        full, edited = entry if isinstance(entry, tuple) else (entry, False)
        if edited != self._wa_edited(label) or verify_expansion(label, full) != "same":
            from ..apps.wa_expansion import anchor_hits
            cache.pop(key, None)
            self.log(f"whatsapp: remembered text no longer matches the message (edited {edited}/"
                     f"{self._wa_edited(label)}, anchors {anchor_hits(label, full)} of 3): opened again")
            return ""
        return full

    def _wa_remember_full(self, label: str, full: str) -> None:
        from ..apps.wa_reading import fingerprint as _fp
        cache = self.__dict__.setdefault("_wa_full_texts", {})
        key = (getattr(self, "_wa_chat_generation", 0), _fp(label))
        if key[1]:
            cache.pop(key, None)
            cache[key] = (full, self._wa_edited(label))
            while len(cache) > 40:
                cache.pop(next(iter(cache)))

    WA_TXN_S = 8.0  # how long Kasa's own expansion may cause focus events for its message

    def _wa_begin_txn(self, label: str) -> None:
        """Kasa is opening (or putting focus back on) this message: the focus events that causes for this message
        are Kasa's own and are not announced (third senior review: an expansion transaction, not a time window)."""
        from .winevents import foreground_window as _fg
        self._wa_txn_seq = getattr(self, "_wa_txn_seq", 0) + 1
        self._wa_refocus_quiet = {
            "id": self._wa_txn_seq, "label": label or "", "keys": self._last_any_key(),
            "chat": getattr(self, "_wa_chat_generation", 0),
            "window": _fg() if sys.platform == "win32" else 0,
            "until": time.monotonic() + self.WA_TXN_S,
        }

    def _wa_still_reading(self, node) -> bool:
        """WhatsApp rebuilt the very message Kasa is reading while you listen (no key pressed since it began): the
        focus event it sends is not you moving, and reading it again started the whole message over (owner's live
        test, 27 December 14:02: a 7,000-letter story restarted from the beginning after 100 seconds)."""
        now = getattr(self, "_wa_reading_now", None)
        if not now:
            return False
        rec = now["rec"]
        from ..speech.speech_engine import UtteranceStatus
        if (rec.completed or rec.status == UtteranceStatus.INTERRUPTED or self._last_any_key() > now["keys"]
                or getattr(self, "_wa_chat_generation", 0) != now["chat"]):
            self._wa_reading_now = None
            return False
        from ..apps.wa_expansion import verify_expansion
        from ..apps.wa_reading import fingerprint as _fp
        name = getattr(node, "name", "") or ""
        label = now["label"]
        return bool(name and label) and (_fp(name) == _fp(label) or verify_expansion(label, name) == "same"
                                         or verify_expansion(name, label) == "same")

    def _wa_refocused_here(self, node) -> bool:
        """A focus event is Kasa's own expansion echo only if every one of these holds: the transaction is still
        open, you have pressed no key since it began (Alt+Tab, Windows+M, Escape, Tab, arrows all end it), the
        conversation and the window in front are the same, and the focused element is that very message (also
        when WhatsApp rebuilt it with a different label). Anything else is announced as usual. This replaces the
        20-second quiet window of 0.56.90 (third senior review)."""
        if WindowsRuntime._wa_still_reading(self, node):
            return True
        txn = getattr(self, "_wa_refocus_quiet", None)
        if not isinstance(txn, dict):
            return False
        if (time.monotonic() > txn["until"] or self._last_any_key() > txn["keys"]
                or getattr(self, "_wa_chat_generation", 0) != txn["chat"]):
            self._wa_refocus_quiet = None
            return False
        if sys.platform == "win32" and txn["window"]:
            from .winevents import foreground_window as _fg
            if _fg() != txn["window"]:
                self._wa_refocus_quiet = None
                return False
        from ..apps.wa_expansion import verify_expansion
        from ..apps.wa_reading import fingerprint as _fp
        name = getattr(node, "name", "") or ""
        if not name or not txn["label"]:
            return False
        return _fp(name) == _fp(txn["label"]) or verify_expansion(txn["label"], name) == "same" \
            or verify_expansion(name, txn["label"]) == "same"

    def _hold_long_message(self, node, text: str) -> None:
        """A long message is read once, whole: Kasa first checks Read more (up to about 1.8 seconds), then reads
        the start and the rest as one piece. Reading the start and adding the rest afterwards broke the speech
        and lost sentences at the join, and once the rest never came (owner, 25 December)."""
        hold = {"rid": node.runtime_id, "name": node.name or "", "text": text, "done": threading.Event(),
                "rest": "", "spoken": False, "lock": threading.Lock(),
                "keys": self._last_any_key(), "chat": getattr(self, "_wa_chat_generation", 0)}
        self._wa_hold = hold
        cached = self._wa_full_cached(node.name or "")
        if cached:
            # Opened before in this chat: read the whole message at once, without waiting for WhatsApp's Read more
            # (it took up to 2 seconds each time, owner, 26 December, 21:30). The press that follows reads nothing.
            from ..apps.chat_rows import hide_sender_number, rest_after_expand
            rest = hide_sender_number(rest_after_expand(node.name or "", cached))
            if rest:
                hold["rest"] = rest
                hold["done"].set()
                from ..apps.wa_reading import fingerprint as _fp
                self._wa_read_from_cache = (_fp(node.name or ""), time.monotonic(), cached)
                self.log("whatsapp: long message read from what Kasa already opened")

        def run() -> None:
            # WhatsApp takes up to about two seconds to open Read more (owner's log: 2.05 s). Waiting only 1.8 s
            # read the cut part, and the rest that came a moment later was thrown away.
            hold["done"].wait(3.5)
            with hold["lock"]:
                hold["spoken"] = True
            if (getattr(self, "_wa_hold", None) is not hold
                    or self._last_any_key() > hold["keys"]
                    or getattr(self, "_wa_chat_generation", 0) != hold["chat"]):
                return  # navigation or a different conversation superseded this read
            self._wa_hold = None
            last = getattr(self, "_loop_state", {}).get("last_node")
            if last is not None and last.runtime_id != hold["rid"] and not _same_message_wrapper(hold["name"], last.name):
                return  # you moved on before it was read
            words = (f"{_without_tail_time(hold['text'])} {hold['rest']}".strip() if hold["rest"]
                     else hold["text"])
            if self.sr.settings.debug_log:
                self.log(f"whatsapp: long message read whole, chars={len(words)}, opened={bool(hold['rest'])}")
            self._read_message_tracked(node, words, expanded=bool(hold["rest"]), label=hold["name"])
        threading.Thread(target=run, name="kasa-long-message", daemon=True).start()

    def _wa_identity(self, node, label: str = ""):
        """The composite identity of a WhatsApp message (second senior review, item 2)."""
        from ..apps.wa_reading import identity_of
        chat = getattr(self, "chat", None)
        before = after = ""
        rows = list(getattr(chat, "rows", []) or [])
        texts = [getattr(m, "text", "") or "" for m, _el in rows]
        from ..apps.wa_reading import fingerprint as _fp
        label = label or (getattr(node, "name", "") or "")
        mine = _fp(label)
        same = [i for i, t in enumerate(texts) if _fp(t) == mine]
        if len(same) == 1:  # neighbours only when the row is known for certain
            i = same[0]
            before = texts[i - 1] if i > 0 else ""
            after = texts[i + 1] if i + 1 < len(texts) else ""
        incoming = rows[same[0]][0].incoming if len(same) == 1 else None
        return identity_of(label, getattr(chat, "title", "") or "",
                           getattr(self, "_wa_chat_generation", 0), str(getattr(node, "runtime_id", "") or ""),
                           incoming, before, after)

    def _read_message_tracked(self, node, words: str, expanded: bool = False, start: int = 0,
                              label: str = "") -> None:
        """Read a long WhatsApp message and remember the last sentence you heard, so Continue Reading
        (Kasa+Ctrl+Alt+R) goes on from there (second senior review, item 1). Eloquence reports each sentence once
        the sound card has played it; with other voices the saved place is the start of the message."""
        from ..apps.wa_reading import MessageSession
        from ..reading.reading_tools import sentences
        pieces = [p for p in sentences(words) if p.strip()]
        identity = self._wa_identity(node, label or words)
        text = " ".join(pieces[start:]) if start else words
        rec = self.sr.speech.speak(text, priority=SpeechPriority.KEYBOARD_NAV, app_name=node.app_name,
                                   progress=len(pieces) - start >= 2)
        if rec is not None:
            self._wa_reading_now = {"label": label or words, "rec": rec, "keys": self._last_any_key(),
                                    "chat": getattr(self, "_wa_chat_generation", 0)}
        if rec is None or len(pieces) < 2:
            return
        session = MessageSession(identity, pieces, start, expanded)
        self._wa_message_session = session

        def watch() -> None:
            from ..speech.speech_engine import UtteranceStatus
            limit = time.monotonic() + 30 + len(text) * 0.12
            while time.monotonic() < limit:
                spoken_parts = len([p for p in sentences(rec.spoken_text or "") if p.strip()])
                if spoken_parts == len(pieces) - start:  # the same sentences: Eloquence's count is ours
                    session.heard = start + min(int(getattr(rec, "heard", 0) or 0), len(pieces) - start)
                if rec.status == UtteranceStatus.INTERRUPTED:
                    session.reason = "interrupted"
                    self.log(f"whatsapp: message reading stopped at sentence {session.heard + 1} of {len(pieces)}")
                    return
                if rec.completed and rec.status != UtteranceStatus.INTERRUPTED:
                    if getattr(self, "_wa_message_session", None) is session:
                        self._wa_message_session = None  # read to the end: nothing to continue
                    return
                if getattr(self, "_wa_message_session", None) is not session:
                    return
                time.sleep(0.1)
        threading.Thread(target=watch, name="kasa-message-progress", daemon=True).start()

    def _continue_message(self, node) -> str:
        """Continue Reading in WhatsApp: the saved message found again by its identity (never the first of several
        matches), the place mapped into its text as it is now (also after Read more), then read on. Focus and the
        caret stay where they are."""
        from ..apps.wa_reading import AMBIGUOUS, UNAVAILABLE, find_message, map_position
        from ..reading.reading_tools import sentences
        session = getattr(self, "_wa_message_session", None)
        if session is None:
            return "Nothing to continue here."
        # Pressed while the message is still being read: this very key stopped it, a moment before the reading
        # noticed (owner's live test, 27 December 14:57: "Nothing to continue here." in the middle of a story).
        session.reason = session.reason or "interrupted"
        chat = getattr(self, "chat", None)
        candidates, labels = [], []
        if node is not None and node.name:
            candidates.append(self._wa_identity(node))
            labels.append(node.name)
        for message, _el in list(getattr(chat, "rows", []) or []):
            text = getattr(message, "text", "") or ""
            if text and text not in labels:
                candidates.append(self._wa_identity(node, text))
                labels.append(text)
        at = find_message(session.identity, candidates)
        if at is None:
            matching = [c for c in candidates if c.fingerprint == session.identity.fingerprint]
            self._wa_message_session = None
            return AMBIGUOUS if len(matching) > 1 else UNAVAILABLE
        # Continue in the whole message, not in what WhatsApp shows of it: the text Kasa opened (still matching),
        # or the text Kasa was reading. The cut label went on only to its first Read more and then repeated the
        # same part at every press (live test, 14:57).
        best = self._wa_full_cached(labels[at]) or labels[at]
        if len(" ".join(session.sentences)) > len(best):
            best = " ".join(session.sentences)
        pieces = [p for p in sentences(best) if p.strip()]
        start = map_position(session, pieces)
        if start is None:
            self._wa_message_session = None
            return UNAVAILABLE
        self._read_message_tracked(node, " ".join(pieces), expanded=session.expanded, start=start, label=labels[at])
        return ""

    def _expand_when_settled(self, reader, el, node, context=None) -> None:
        from .winevents import foreground_window
        context = context or (foreground_window(), getattr(self, "_last_key_time", 0.0))
        key_at_start = self._last_any_key()
        chat_at_start = getattr(self, "_wa_chat_generation", 0)
        def current():
            last = getattr(self, "_loop_state", {}).get("last_node")
            return (self._last_any_key() == key_at_start
                    and getattr(self, "_wa_chat_generation", 0) == chat_at_start
                    and context == (foreground_window(), getattr(self, "_last_key_time", 0.0))
                    and (last is None or (last.runtime_id == node.runtime_id
                         and (last.name == node.name or last.name.startswith(node.name.split("…", 1)[0])))
                         or _same_message_wrapper(node.name, last.name)))  # WhatsApp's box around it
        time.sleep(0.2)  # long enough to skip messages you only pass; shorter so it opens sooner
        if current():
            self._expand_and_read(reader, el, node.name, True, False, guard=current)

    def _read_more_pressed(self) -> None:
        reader, button = self._read_more_button
        self._read_more_button = None
        from .winevents import foreground_window
        context = (foreground_window(), getattr(self, "_last_key_time", 0.0))
        def current():
            return context == (foreground_window(), getattr(self, "_last_key_time", 0.0))

        def run():
            if not current():
                return
            row = reader.message_row_of(button)
            if row is None:
                try:  # Read more outside a recognised row: its parent holds the message text
                    row = reader._uia.RawViewWalker.GetParentElement(button) or None
                except Exception:
                    row = None
            if row is None:
                self.say("Kasa could not find the message for this Read more.", SpeechPriority.DIRECT_REQUEST)
                return
            try:
                short = row.CurrentName or ""
            except Exception:
                short = ""
            time.sleep(0.15)  # let WhatsApp handle the Enter first
            if current():
                self._expand_and_read(reader, row, short, False, True, guard=current)
        threading.Thread(target=run, name="kasa-read-more", daemon=True).start()

    def _expand_and_read(self, reader, row, short_label: str, press: bool, focus_row: bool, guard=None) -> None:
        hold = getattr(self, "_wa_hold", None)
        if hold is not None and (focus_row or hold["name"] != (short_label or "")):
            hold = None  # it waits for another message
        # Never stack multiple automatic UIA expansions on the same reader. A blocked provider
        # must not produce a backlog of writes to focus when it eventually responds.
        lock = self.__dict__.setdefault("_wa_expansion_lock", threading.Lock())
        acquired = lock.acquire(blocking=False)
        try:
            if acquired and (guard is None or guard()):
                self._expand_and_read_now(reader, row, short_label, press, focus_row, guard, hold)
        finally:
            if acquired:
                lock.release()
            if hold is not None:
                hold["done"].set()  # read it now, opened or not

    def _last_any_key(self) -> float:
        """The last key you pressed, Windows shortcuts included (Windows+M, Windows+D, Windows+Tab): Kasa's own
        keyboard hook passes those straight to Windows, so they never reached _last_key_time."""
        tracker = getattr(getattr(self, "hook", None), "tracker", None)
        return max(getattr(self, "_last_key_time", 0.0), getattr(tracker, "last_win_key", 0.0) or 0.0)

    @staticmethod
    def _window_still_in_front(hwnd: int) -> bool:
        """Before Kasa moves focus by itself: the window must still be in front and not minimised. Kasa putting
        focus back into WhatsApp after Read more brought WhatsApp back up after Windows+M (owner, 26 December)."""
        if not hwnd or sys.platform != "win32":
            return True
        try:
            import ctypes
            from .winevents import foreground_window
            return foreground_window() == hwnd and not ctypes.windll.user32.IsIconic(hwnd)
        except Exception:
            return True

    def _read_more_stages(self, reader, row, full: str, guard, keys_at_start: float) -> None:
        """The second and later stages of Read more, each read right after what came before it."""
        from ..apps.chat_rows import hide_sender_number, rest_after_expand
        from .uia_adapter import UIAReader as _Reader
        if not isinstance(reader, _Reader):
            return
        opened = reader.__dict__.setdefault("_opened_messages", {})
        chat_at_start = getattr(self, "_wa_chat_generation", 0)
        for _ in range(4):
            if ((guard is not None and not guard()) or self._last_any_key() > keys_at_start
                    or getattr(self, "_wa_chat_generation", 0) != chat_at_start):
                return  # you moved on, or to another conversation
            try:
                opened.pop(reader.runtime_key(row), None)  # it grew: its next Read more may be pressed
                row.CurrentName
            except Exception:
                return  # WhatsApp rebuilt it: the next visit opens the rest
            more = reader.expand_read_more(row, press=True, guard=guard)
            if ((guard is not None and not guard()) or self._last_any_key() > keys_at_start
                    or getattr(self, "_wa_chat_generation", 0) != chat_at_start):
                return
            if not isinstance(more, str) or len(more) <= len(full) + 20:
                return
            extra = hide_sender_number(rest_after_expand(full, more))
            if self.sr.settings.debug_log:
                self.log(f"whatsapp: read more stage opened, chars={len(more)}")
            if extra:
                self.sr.speech.speak(extra, priority=SpeechPriority.KEYBOARD_NAV, defer_if_busy=True)
            full = more
            self._wa_remember_full(getattr(self, "_wa_stage_label", "") or full, full)

    def _expand_and_read_now(self, reader, row, short_label: str, press: bool, focus_row: bool, guard, hold) -> None:
        from ..apps.chat_rows import hide_sender_number, rest_after_expand, tidy_row_for_speech, without_read_more
        from ..apps.chat_rows import has_read_more
        from ..apps.wa_expansion import FAILED_WORDS, ExpansionController
        reader.last_read_more = ""
        keys_at_start = self._last_any_key()
        chat_at_start = getattr(self, "_wa_chat_generation", 0)
        from .winevents import foreground_window as _fg
        window_at_start = _fg() if sys.platform == "win32" else 0
        if guard is not None and not guard():
            return
        controller = self.__dict__.get("_wa_expansions")
        if controller is None:
            controller = self._wa_expansions = ExpansionController()
        try:
            key = reader.runtime_key(row) or ""
        except Exception:
            key = ""
        if not key:  # no runtime id: the composite identity, so two identical messages never share one request
            ident = self._wa_identity(None, short_label) if hasattr(self, "chat") else None
            key = f"{chat_at_start}|{getattr(ident, 'fingerprint', '')}|{getattr(ident, 'before', '')}|" \
                  f"{getattr(ident, 'after', '')}|{getattr(ident, 'timestamp', '')}"
        if press and not controller.begin(key, short_label):
            self.log(f"whatsapp: Read more not pressed again: this message is {controller.state(key)}")
            return  # never a second press for the same pending request (senior review, Batch 2)
        # The first stage of Read more only: the message is read as soon as it opens, and any further stage
        # (WhatsApp opens very long messages in stages) is read straight after it (below). Opening every stage
        # first took about 8 seconds, longer than Kasa waits, and the start was read alone (owner, 26 Dec).
        if press:
            controller.waiting(key)
        try:
            full = reader.expand_read_more(row, press=press, guard=guard)
        except Exception:
            if press:
                controller.cancel(key)
            self.log("whatsapp: expansion provider unavailable")
            return
        if guard is not None and not guard():
            if press:
                controller.cancel(key)  # you moved on: dropped, not failed, and focus is not touched
            return
        if not full and self.sr.settings.debug_log:
            self.log(f"whatsapp: read more not opened ({getattr(reader, 'last_read_more', '') or 'no change'}), "
                     f"label chars={len(short_label or '')}, label says read more={has_read_more(short_label)}")
        if not full:
            if press:
                controller.result(key, short_label, None, has_read_more(short_label))
            if press and has_read_more(short_label):
                # Truly collapsed, and it did not open: say so, never let it pass for the whole message.
                self.say(FAILED_WORDS + (" Press Enter on Read more to try again." if focus_row else ""),
                         SpeechPriority.DIRECT_REQUEST if focus_row else SpeechPriority.KEYBOARD_NAV)
            elif focus_row:
                self.say("The message did not open. Press Enter on Read more again.", SpeechPriority.DIRECT_REQUEST)
            return
        if press:
            outcome = controller.result(key, short_label, full, has_read_more(full))
            if self.sr.settings.debug_log:
                self.log(f"whatsapp: expansion {outcome}, chars {len(short_label or '')} to {len(full)}")
            if outcome == "gone":
                self.log("whatsapp: Read more brought other text (stale): not read, focus not moved")
                return
            if outcome == "expanded":
                self._wa_remember_full(short_label, full)
        if focus_row:  # you pressed Read more yourself: hear the whole message, and keep your place on it
            text = without_read_more(tidy_row_for_speech(full))
            self._repeat.allow(text, reader.runtime_key(row))  # the focus move below must not read it twice
            try:
                if self._window_still_in_front(window_at_start):
                    row.SetFocus()
            except Exception:
                pass
        else:  # Kasa pressed it as you arrived: the start was just read, so continue with the rest
            from ..apps.chat_rows import hide_sender_number
            text = hide_sender_number(rest_after_expand(short_label, full))  # numbers off means off here too
        if self.sr.settings.debug_log:
            self.log(f"whatsapp: read more opened, chars={len(full)} pressed_by={'kasa' if press else 'you'}")
        if press and not focus_row:
            # WhatsApp rebuilt the message: keep keyboard focus on it, quietly, so the arrows go on from here.
            self._wa_begin_txn(short_label)
        if hold is not None and not focus_row:
            with hold["lock"]:
                if not hold["spoken"]:
                    hold["rest"] = text  # read with the start, as one piece
                    hold["done"].set()  # start reading now; putting focus back can follow
                    text = ""
            # Otherwise the start is already being read: the rest follows it (below), never thrown away.
        if press and full:
            self._wa_stage_label = short_label  # later stages are remembered under the message as first seen
            self._read_more_stages(reader, row, full, guard, keys_at_start)
        if press and not focus_row:
            if (self._last_any_key() > keys_at_start or not self._window_still_in_front(window_at_start)
                    or getattr(self, "_wa_chat_generation", 0) != chat_at_start):
                # You pressed a key while Read more was opening: you have moved on. Putting focus back pulled you
                # back to the message you had just left (owner, 26 December, 06:40:50), and after Windows+M it
                # brought WhatsApp back up (owner, 26 December, 12:47). Another conversation: never reopen the old one.
                self._wa_refocus_quiet = None
                self.log("whatsapp: focus not put back after Read more: you pressed a key, left the window or "
                         "changed conversation")
            else:
                # Counted from now: the stages above can take seconds, and the rebuilt message must stay quiet.
                self._wa_begin_txn(short_label)
                try:
                    def refocus_valid():
                        return (self._last_any_key() == keys_at_start
                                and getattr(self, "_wa_chat_generation", 0) == chat_at_start
                                and self._window_still_in_front(window_at_start)
                                and (guard is None or guard()))
                    reader.refocus_message(row, short_label, guard=refocus_valid)
                except Exception:
                    pass
        if (self._last_any_key() > keys_at_start
                or getattr(self, "_wa_chat_generation", 0) != chat_at_start
                or (guard is not None and not guard())):
            return  # no late speech from a message already left
        from ..apps.wa_reading import fingerprint as _fp
        from_cache = getattr(self, "_wa_read_from_cache", None)
        if (text and not focus_row and from_cache and from_cache[0] == _fp(short_label)
                and time.monotonic() - from_cache[1] < 20):
            # Already read from what Kasa opened before: only what this press opened beyond it, never twice.
            text = hide_sender_number(rest_after_expand(from_cache[2], full)) if len(full) > len(from_cache[2]) + 20 \
                else ""
        if not text:
            return
        if text:
            self.sr.speech.speak(text, priority=SpeechPriority.KEYBOARD_NAV, defer_if_busy=not focus_row,
                                 app_name="WhatsApp chat announcements")

    def _check_terminal(self, reader) -> None:
        from .winevents import foreground_window
        hwnd = foreground_window()
        focus_generation = getattr(reader, "focus_event_count", 0)

        def valid():
            return (foreground_window() == hwnd and getattr(reader, "focus_event_count", 0) == focus_generation
                    and getattr(self, "_focused_hwnd", 0) in (0, hwnd) and not self._focus_state()[0])

        if not valid():
            self._terminal_lines = None
            return
        current = split_lines(reader.visible_text(getattr(reader, "last_focus_el", None)))
        if not valid():
            self._terminal_lines = None
            return
        previous = getattr(self, "_terminal_lines", [])
        if not current or current == previous:
            return
        if previous is None:
            self._terminal_lines = current
            return
        typed = reader.read_caret(UNIT_LINE)  # line containing the caret = the command being typed
        fresh = new_lines(previous, current, typed_line=typed, limit=None)
        if not valid():
            self._terminal_lines = None
            return
        self._terminal_lines = current
        if fresh:
            scope = self._terminal_review_scope()
            if scope is None or scope[0] != "native" or scope != self.sr.terminal.scope or not valid():
                return
            self.sr.terminal.append_output_lines(fresh, scope=scope)
            if valid() and self._terminal_review_scope() == scope:
                self.sr.speech.speak("\n".join(preview_lines(fresh, 15)), priority=SpeechPriority.DIRECT_REQUEST,
                                     defer_if_busy=True, app_name="Terminal output")

    def _note_focus_context(self, reader, node: AccessibleNode) -> None:
        """Like NVDA: say the groups focus has just moved into (a dialog, a named group, a list, a table),
        outermost first, before the item. Leaving a group says nothing. Web pages use browse mode for this."""
        from ..apps.whatsapp import is_whatsapp
        if not self.sr.settings.announce_focus_context or (node.framework_id or "") in (
                "Chrome", "Gecko", "MicrosoftEdge", "WebView", "MSHTML") or is_whatsapp(node.app_name) \
                or "DesktopChildSiteBridge" in (node.class_name or ""):
            # Web apps (WhatsApp is one) have no Windows groups worth naming, and walking their tree took seconds.
            self._focus_containers, self._context_text = [], ""
            return
        from ..enterprise.access_datasheet_read import parse_datasheet_row
        if node.app_name.lower().removesuffix(".exe") == "msaccess" and (
                (node.role == Role.ROW and parse_datasheet_row(node.name))
                or (node.role == Role.REGION and (node.class_name or "") == "OKttbx")):
            # A datasheet cell already reads as "column, value"; announcing the grid container it sits in on
            # every arrow press would just pad that clean reading, so leave the context empty here.
            self._context_text = ""
            return
        from ..core.focus_context import announce
        current = reader.focus_containers(getattr(reader, "last_focus_el", None))
        previous = getattr(self, "_focus_containers", [])
        if node.window_title != self._last_window:
            previous = []  # a new window: its groups are all new
        self._context_text = announce(previous, current, node.window_title, node.name or "")
        self._focus_containers = current

    @staticmethod
    def _is_desktop_focus(node: AccessibleNode) -> bool:
        return node.app_name.casefold() == "explorer" and node.window_title.casefold() == "desktop"

    def _enrich(self, reader, node: AccessibleNode) -> None:
        """Add what UI Automation misses: dialog text, Excel cell details, Access field names and records."""
        self._dialog_text = ""
        self._access_speak_base = None  # a datasheet cell's "column, value" (no record), for speak-time dedup
        from ..apps.whatsapp import is_whatsapp
        native = (not is_whatsapp(node.app_name) and not self._is_desktop_focus(node)
                  and (node.framework_id or "") not in ("Chrome", "Gecko", "WebView", "MicrosoftEdge"))
        if native and not node.is_protected:
            snapshot = getattr(reader, "dialog_snapshot", None)
            if snapshot is not None:
                self._last_dialog_key, self._dialog_text = snapshot(
                    getattr(self, "_last_dialog_key", None), focused=getattr(reader, "last_focus_el", None))
            elif node.window_title != self._last_window:
                self._dialog_text = reader.dialog_text()
        else:
            self._last_dialog_key = None
        from ..core.access_recovery import apply_label
        settings = self.sr.settings
        labeled = False
        if not self.sr.security.private_mode:
            labeled = apply_label(node, settings.accessibility_profiles, settings.custom_labels)
        from ..apps.sound_recorder import is_sound_recorder, recorder_label
        if not labeled and not node.is_protected and is_sound_recorder(node.app_name, node.window_title):
            node.name = recorder_label(node.name, node.automation_id)
        if not labeled and not node.is_protected and is_whatsapp(node.app_name) and node.role in (
                Role.BUTTON, Role.MENU_ITEM):
            from ..apps.wa_actions import call_control_label
            node.name = call_control_label(node.name, node.automation_id, node.description or "")
        if (not labeled and not node.name and settings.ai_auto_labels and not node.is_protected
                and not self.sr.security.private_mode
                and node.role in (Role.BUTTON, Role.LINK, Role.EDIT, Role.CHECKBOX, Role.IMAGE, Role.MENU_ITEM)):
            threading.Thread(target=self._suggest_label, args=(node,), name="kasa-label", daemon=True).start()
        app = node.app_name.lower().removesuffix(".exe")
        if app != "msaccess":
            self._access_ds_col = ""
        # Only real rows: on the WhatsApp host (a nameless region holding the whole web view) reading every
        # inner name walked the entire app and stalled the focus thread for over 13 seconds.
        if (not (node.name or "").strip() and app in ("whatsapp.root", "whatsapp", "whatsappdesktop")
                and node.role in (Role.LIST_ITEM, Role.ROW, Role.CELL, Role.TREE_ITEM, Role.BUTTON, Role.UNKNOWN)
                and node.class_name not in getattr(reader, "HOST_CLASSES", ())):
            # A row with no name of its own (WhatsApp call rows: "Missed voice call"): read the words inside.
            from ..apps.chat_rows import call_words
            el = getattr(reader, "last_focus_el", None)
            inner = reader.inner_names(el) if el is not None else []
            call = call_words("", inner)
            node.name = call[0] if call else ", ".join(inner)[:400]
        if node.is_protected or self.sr.security.private_mode:
            return  # never obtain Office content through COM in protected/private input
        if app != "winword":
            self._word_last_header_cell = None
        if app == "excel" and node.role == Role.CELL:
            info = self._office("excel")
            if info and info.replace_name:
                self._override_text = info.replace_name
        elif app == "winword" and node.role in (Role.DOCUMENT, Role.EDIT, Role.CELL, Role.TEXT):
            from .winevents import foreground_window
            words = self._word_header_context(foreground_window())
            if words:
                self._override_text = words + ". " + node.to_summary()
        elif app == "msaccess":
            raw_name = node.name
            info = self._office("access", node.name)
            from ..enterprise.access_datasheet_read import (
                parse_datasheet_row, datasheet_cell_reading, datasheet_row_reading)
            row_parsed = parse_datasheet_row(raw_name) if node.role == Role.ROW else None
            is_cell = bool(row_parsed) or (node.role == Role.REGION and (node.class_name or "") == "OKttbx")
            com_col = (info.cell_column if info else "") or ""
            com_val = info.cell_value if info else None
            record = info.suffix if (info and info.suffix) else ""
            try:  # diagnostic: COM column/value vs the raw event, to confirm reading and catch duplicates
                self.log("access focus: role=%s raw=%.55r com_col=%r com_val=%s rec=%r cell=%s"
                         % (getattr(node.role, "name", node.role), raw_name, com_col,
                            ("%.40r" % com_val) if com_val is not None else "None", record, is_cell))
            except Exception:
                pass
            if is_cell:
                # A datasheet cell reaches Kasa as two events - an MSAA ROW ("Row 3, Column Surname") and a UIA
                # value REGION - so it used to be read twice, each half-complete. Access's own COM object model
                # gives the column heading and the value together for whichever event fires, so build the whole
                # "Surname, Mensah" reading from it and drop the duplicate second event. Fall back to the raw
                # event halves only when COM is unavailable.
                column = com_col or (row_parsed[0] if row_parsed else getattr(self, "_access_ds_col", ""))
                if column:
                    self._access_ds_col = column
                if com_val is not None and column:
                    base = datasheet_cell_reading(column, com_val)
                elif row_parsed:
                    base = datasheet_row_reading(column, "")        # ROW event, COM gave no value
                elif column:
                    base = datasheet_cell_reading(column, raw_name)  # REGION event value from the event itself
                else:
                    base = ""
                if base:
                    # Access fires the ROW and REGION events for one cell a few ms apart; both resolve to this
                    # same base. Stash it so the speak path can drop the duplicate once it is actually spoken -
                    # deduping here would wrongly silence the surviving event when the first is discarded stale.
                    self._access_speak_base = base
                    self._override_text = f"{base}, {record}" if record else base
            elif info:
                if info.replace_name:
                    node.name = info.replace_name
                if info.suffix:
                    node.item_status = ((node.item_status + " ") if node.item_status else "") + info.suffix

    def _office(self, which: str, current_name: str = ""):
        from ..enterprise.office_com import AccessTracker, excel_info
        try:
            if which == "excel":
                from .winevents import foreground_window
                hwnd = foreground_window()
                info = excel_info(header_row=1 if self.sr.settings.excel_column_headers else None,
                                  headers=self._office_header_registry(), expected_hwnd=hwnd)
                return info if hwnd == foreground_window() and not self._focus_state()[0] else None
            if not hasattr(self, "_access"):
                self._access = AccessTracker()
            from .winevents import foreground_window
            hwnd = foreground_window()
            info = self._access.info(current_name, expected_hwnd=hwnd)
            return info if hwnd == foreground_window() and not self._focus_state()[0] else None
        except Exception:
            return None

    def _java_bridge(self):
        # One worker shared with explicit Java control review; retry a missing
        # installation eventually, but never spawn another worker on a timeout.
        lock = self.__dict__.setdefault("_jab_lock", threading.Lock())
        with lock:
            bridge = getattr(self, "_jab", None)
            if bridge is not None and not bridge.error:
                return bridge
            now = time.monotonic()
            if now < getattr(self, "_jab_retry_at", 0.0):
                return None
            self._jab_retry_at = now + 30.0
            try:
                from .java_bridge import JavaAccessBridge
                self._jab = JavaAccessBridge()
                return self._jab
            except Exception as exc:
                self.log("Java Access Bridge unavailable: " + type(exc).__name__)
                return None

    def _java_focus(self) -> Optional[AccessibleNode]:
        """Java focus through one bounded bridge request with UIA fallback."""
        from .java_bridge import foreground_window_class
        hwnd, cls = foreground_window_class()
        if not hwnd or not cls.startswith("SunAwt"):
            return None
        if getattr(self, "secure", False):
            return None
        bridge = self._java_bridge()
        if bridge is None:
            return None
        from .winevents import foreground_window
        def valid():
            return (hwnd == foreground_window() and not getattr(self, "secure", False)
                    and not self._stop.is_set())
        private = self.sr.security.private_mode or getattr(self, "_secret_box_open", False)
        raw = bridge.focused_raw(hwnd, valid=valid, allow_text=not private)
        if not raw or not valid() or (not private and (self.sr.security.private_mode
                                                      or getattr(self, "_secret_box_open", False))):
            return None
        from ..core.models import SemanticOrigin
        from .uia_adapter import foreground_window_title
        raw["window_title"] = foreground_window_title()
        raw["app_name"] = "Java"
        raw["runtime_id"] = f"{hwnd}:{raw['runtime_id']}"
        if not valid():
            return None
        return self.sr.platform.normalize_from_raw(raw, SemanticOrigin.VENDOR_INTEGRATION)

    def _handle_event(self, event: AccessibilityEvent) -> None:
        node: AccessibleNode = event.node
        sr = self.sr
        if event.event_type == EventType.FOCUS_CHANGED:
            sr.place_tracker.set_cursor(CursorKind.FOCUS, node)
            if (node.role == Role.EDIT or is_spin_field(node)) and not node.is_protected and hasattr(self, "_caret_requests"):
                # Note the text before the caret now, so the first Backspace can say what it deletes.
                self._caret_requests.append((node.runtime_id, None, 0, False, False))
            sr.navigator.auto_switch_for_node(node)
            sr.braille.render_node(node)
            sr.magnifier.track_node(node)
            text = node.to_summary(focus=True)
            addons = getattr(self, "_app_addons", None)
            if addons is not None and addons.addons and not node.is_protected:
                silent, label = addons.apply(node.app_name, node.automation_id or "", node.name or "")
                if silent:
                    return  # an add-on for this program asked for quiet here
                if label:
                    text = text.replace(node.name, label, 1) if node.name and node.name in text else f"{label}, {text}"
            from ..core.focus_context import is_task_switcher_label, task_switcher_item_name
            switching_name = task_switcher_item_name(node)
            if switching_name is not None:
                self._context_text = ""
                if switching_name and self._repeat.allow(switching_name, node.runtime_id):
                    sr.speech.drop_stale(SpeechPriority.KEYBOARD_NAV, keep_key_feedback=True)
                    self.say(switching_name, SpeechPriority.KEYBOARD_NAV, app=node.app_name)
                return
            from ..apps.chat_rows import is_marked_row, is_message_row, tidy_row_for_speech
            from ..apps.whatsapp import is_whatsapp
            wa = is_whatsapp(node.app_name)
            row = wa and is_message_row(node.class_name, node.role.value, node.name)
            if wa and node.name:
                tidy = tidy_row_for_speech(node.name)
                if row and sr.settings.whatsapp_auto_read_more:
                    from ..apps.chat_rows import has_read_more, without_read_more
                    if has_read_more(tidy):
                        tidy = without_read_more(tidy)  # Kasa opens it now and reads on: no "Read more" here
                if row and tidy:
                    text = tidy  # a message: just the message, no "press Enter" hint
                elif tidy and tidy != node.name.strip():
                    text = text.replace(node.name, tidy)
            if node.class_name in ("Progman", "WorkerW") and node.role in (Role.REGION, Role.WINDOW):
                # Windows+D: Explorer moves focus between the desktop itself ("Program Manager") and its first
                # icon several times. Each move cut off the last, so "Desktop" was lost and only an icon was
                # heard. The desktop itself is never read out: its icon is, after the word Desktop.
                self._desktop_echo = time.monotonic()
                return
            if (node.window_title == "Desktop" and node.role == Role.LIST_ITEM
                    and time.monotonic() - getattr(self, "_desktop_said", 0.0) < 2.0
                    and getattr(self, "_desktop_item", None) == node.name):
                return  # the same icon again after one of those moves: already said
            prev = getattr(self, "_prev_spoken_node", None)
            self._prev_spoken_node = node
            if (not row and node.role in (Role.REGION, Role.LANDMARK, Role.DOCUMENT, Role.LIST)
                    and len(node.name or "") > 300):
                # A container whose name is the text of everything inside it (WhatsApp's message list, page
                # sections). Reading it all is a wall of speech; say where you are. Kasa+Up reads it in full.
                came_from_row = wa and prev is not None and is_message_row(prev.class_name, prev.role.value, prev.name)
                vk = getattr(self, "_last_nav_vk", 0)
                if came_from_row and _same_message_wrapper(prev.name, node.name):
                    # WhatsApp moves focus from a message into the box around that same message half a second
                    # later. It is not the end of the chat: saying "Top of loaded messages" there was a false
                    # edge in the middle of a chat (owner, 25 December). Stay quiet: the message was just read.
                    return
                anchor = getattr(self, "_wa_up_anchor", None)
                if (came_from_row and vk == 0x26 and anchor is not None
                        and anchor[0] == self._last_any_key()
                        and anchor[1] == getattr(self, "_wa_chat_generation", 0)):
                    return  # the pre-key anchored verification owns this Up, not a competing edge search
                if came_from_row and vk in (0x26, 0x28) and self._wa_verify_edge(vk == 0x26, prev):
                    # Focus slipped off the message onto the chat itself. That is not proof of an edge (a failed
                    # query, a rebuilt or virtualised row looks the same): the helper checks silently and moves
                    # you on if a message is there (senior review, Batch 2 fix 2).
                    return
                if came_from_row and vk == 0x28:
                    text = "End of messages."
                elif came_from_row and vk == 0x26:
                    text = "Top of loaded messages."
                else:
                    first = re.split(r"(?<=[.!?\n])\s", node.name.strip(), maxsplit=1)[0][:160]
                    text = f"{first}… {node.role.value}"
            if self.mode == "browse" and node.role in (Role.EDIT, Role.COMBOBOX) and sr.settings.usage_hints:
                text += ". Press Enter to " + ("type." if node.role == Role.EDIT else "choose.")
            override, self._override_text = self._override_text, None
            if override:
                text = override
            context, self._context_text = getattr(self, "_context_text", ""), ""
            if context and not row:
                text = f"{context}, {text}"
            key_perf = getattr(self, "_last_key_perf", None)
            if (key_perf is not None and time.perf_counter() - key_perf < 2.0
                    and getattr(self, "_last_nav_key", 0.0) >= getattr(self, "_last_key_time", 0.0) - 0.001):
                sr.speech.note_nav_key(key_perf)  # navigation report: key to first audio (directive section 12)
            if sr.settings.debug_log:
                after = int((time.monotonic() - getattr(self, "_last_key_time", 0.0)) * 1000)
                self.log(f"announce focus chars={len(text)} speech={sr.speech.backend_name}"
                         + (f" after_key={after}ms" if after < 5000 else ""))
            if node.role == Role.BUTTON and getattr(sr.settings, "payment_check", True) and not node.is_protected:
                from ..apps.payment_guard import is_pay_button
                if is_pay_button(node.name):
                    threading.Thread(target=self._payment_check_later, args=(node.runtime_id,),
                                     name="kasa-payment-check", daemon=True).start()
            if node.window_title == "Desktop" and node.role == Role.LIST_ITEM:
                self._desktop_said = time.monotonic()
                self._desktop_item = node.name
            dialog, self._dialog_text = getattr(self, "_dialog_text", ""), ""
            if dialog and not is_task_switcher_label(node.window_title) and dialog not in text:
                text = f"{dialog} {text}"
            if node.window_title and node.window_title != self._last_window:
                self._last_window = node.window_title
                self._close_transient_mode("window switch")
                from .winevents import foreground_window
                feedback = getattr(self, "_tab_title_feedback", None)
                title_already_said = (feedback is not None and feedback[:2] == (foreground_window(), node.window_title)
                                      and time.monotonic() - feedback[2] < 2.0)
                if (sr.settings.announce_window_changes and node.window_title != node.name
                        and not is_task_switcher_label(node.window_title) and not title_already_said):
                    if (node.role == Role.DOCUMENT and node.name and node.window_title.startswith(node.name)
                            and text.startswith(node.name + ". ")):
                        text = text[len(node.name) + 2:]  # "Inbox - Google Chrome" already says "Inbox"
                    text = f"{node.window_title}. {text}"
            from ..core.office_roles import is_noise
            if is_noise(node, time.monotonic() - getattr(self, "_last_char_time", 0.0) < 1.5):
                return  # an empty Office pane, or Excel's typing box: nothing worth saying
            # A page that just loaded is reported twice with two different ids (a focus event, then the next
            # check): the title was read twice (owner's log, 19 December). For pages, the same title in the same
            # program is the same page.
            source = (("document", node.app_name, node.name) if node.role == Role.DOCUMENT else node.runtime_id)
            if node.role == Role.DOCUMENT and node.name:
                self._doc_title_said = (node.name, time.monotonic())  # the page reader need not say it again
            if not self._repeat.allow(text, source) and not event.is_meaningful_repeat:
                return  # the same words for the same item a moment ago (an echo of one focus change)
            if wa and row and self._wa_refocused_here(node):
                # Kasa put focus back on the message it is reading after Read more, and WhatsApp rebuilt that
                # message, sometimes with a different label (871 letters, then 801, owner watched live). Until
                # you press a key, no message focus is read: the whole message is being read now.
                return
            dropped = sr.speech.drop_stale(SpeechPriority.KEYBOARD_NAV, keep_key_feedback=True)
            if dropped and sr.settings.debug_log:
                self.log(f"stale speech dropped: {dropped}")
            state = getattr(self, "_loop_state", {})
            switch_started = state.pop("switch_started", None)
            if switch_started is not None:
                elapsed = int((time.monotonic() - switch_started) * 1000)
                query = state.pop("switch_query_ms", None) or 0
                app = "whatsapp-desktop" if wa else "other"
                passes = state.pop("switch_passes", 0)
                first = state.pop("switch_first_read_ms", None)
                # Where the time goes (third senior review, application switching): first focus read after the
                # switch, and how many passes it took (several = the first focus belonged to the switcher).
                self.log(f"window switch focus speech queued: app={app} elapsed={elapsed}ms max_query={query}ms "
                         f"first_read={first}ms passes={passes} role={node.role.value}")
            access_base = None
            if node.app_name.lower().removesuffix(".exe") == "msaccess":
                access_base = getattr(self, "_access_speak_base", None)
                self._access_speak_base = None
                if access_base:
                    now = time.monotonic()
                    last = getattr(self, "_access_said_base", None)
                    if last is not None and last[0] == access_base and now - last[1] < 3.0:
                        # Two consecutive reads of the same column+value are always Access's paired events for
                        # one cell - navigating to it again means passing through another cell first, which
                        # resets this. Access sometimes delivers the second signal over a second late, so allow
                        # a generous window; a genuine return to the cell after 3s is re-read.
                        return  # the same datasheet cell was just spoken: drop Access's duplicate event
                    self._access_said_base = (access_base, now)
            if sr.settings.debug_log and node.app_name.lower().removesuffix(".exe") == "msaccess":
                self.log("access speak: %.90r" % text)  # temporary: verify datasheet reading wording
            if wa and row:
                self._wa_last_row_el = getattr(self.sr_reader(), "last_focus_el", None)
                self._wa_last_row_key = node.runtime_id  # plain text: the helper process can use it
                try:
                    self.__dict__.setdefault("_wa_row_kinds", set()).add(self._wa_last_row_el.CurrentControlType)
                except Exception:
                    pass
            if getattr(self, "_first_announce", False):
                self._first_announce = False
                self.sr.speech.speak(text, priority=SpeechPriority.KEYBOARD_NAV, app_name=node.app_name,
                                     defer_if_busy=True)
            elif wa and row and sr.settings.whatsapp_auto_read_more and len(node.name or "") > LONG_MESSAGE:
                self._hold_long_message(node, text)
            else:
                self.say(text, SpeechPriority.KEYBOARD_NAV, app=node.app_name)
            if sr.settings.usage_hints:
                self._usage_hint_later(node)
        elif event.event_type == EventType.VALUE_CHANGED and node.value:
            sr.place_tracker.set_cursor(CursorKind.FOCUS, node, record_history=False)
            if node.role == Role.PROGRESS and (sr.settings.progress_beeps or sr.settings.progress_speak):
                from ..core.calm import parse_percent
                p = parse_percent(node.value)
                if p is not None:
                    self._report_progress(node.runtime_id, node.value, node.app_name)
                    return
            self.say(node.value, SpeechPriority.KEYBOARD_NAV, app=node.app_name)

    def _ready_on_time(self) -> None:
        """"Kasa ready" follows "Loading, please wait" within about two seconds, as promised. If the voice
        still says it is busy with the loading phrase after that (some sound devices report it late), Kasa
        moves on to "Kasa ready" and where you are instead of waiting in silence."""
        rec = getattr(self, "_loading_rec", None)

        def run():
            left = 2.8 - (time.monotonic() - getattr(self, "_loading_said", 0.0))
            if left > 0 and self._stop.wait(left):
                return
            sp = self.sr.speech
            if rec is not None and sp.current_utterance is rec and sp.deferred_queue:
                self.log("start-up: loading phrase still marked as speaking after 2.8 s, saying Kasa ready now")
                sp._on_backend_idle(expected_record=rec)
        threading.Thread(target=run, name="kasa-ready-on-time", daemon=True).start()

    def _usage_hint_later(self, node) -> None:
        """After the item is read and a short quiet moment, say how to use it, unless you have moved on."""
        from ..core.usage_hints import hint
        from ..core.usage_hints import HintMemory
        browse = self.mode == "browse"
        words = hint(node.role, node.app_name, node.name, node.states, browse_mode=browse)
        self._hint_gen = getattr(self, "_hint_gen", 0) + 1  # any new item cancels a hint still waiting
        if not words or (browse and node.role in (Role.EDIT, Role.COMBOBOX)):
            return  # browse mode text boxes already say "Press Enter to type" with the item
        memory = self.__dict__.setdefault("_hint_memory", HintMemory())
        if not memory.should_say(words, node.role.value, node.app_name):
            return  # the same hint was just said on an item of this kind: not on every row of a list
        from .winevents import foreground_window
        gen, rid = self._hint_gen, node.runtime_id
        identity = self._focus_identity(node)
        sequence = getattr(self, "_key_event_sequence", 0)
        hwnd = foreground_window()

        def still_current():
            return (gen == self._hint_gen and sequence == getattr(self, "_key_event_sequence", 0)
                    and hwnd == foreground_window() and self.sr.settings.usage_hints)

        def quiet() -> bool:
            # Nothing queued and no sound coming out: a phrase can be "done" while the voice is still playing it,
            # and the hint used to start before the item's name had finished (owner, 20 December).
            worker = self.sr.speech.worker
            return self.sr.speech.current_utterance is None and not getattr(worker, "speaking_now", False)

        def run():
            from ..core.usage_hints import HINT_PAUSE_S
            deadline = time.monotonic() + 10
            quiet_since = None
            while time.monotonic() < deadline:
                if self._stop.wait(0.1) or not still_current():
                    return  # you pressed a key or moved on: no hint, as in JAWS
                if not quiet():
                    quiet_since = None
                    continue
                quiet_since = quiet_since or time.monotonic()
                if time.monotonic() - quiet_since < HINT_PAUSE_S:
                    continue  # JAWS waits for a real pause before a tutor message
                last = self._loop_state.get("last_node")
                if (still_current() and last is not None and last.runtime_id == rid
                        and self._focus_identity(last) == identity):
                    memory.said(words, node.role.value, node.app_name)
                    self.sr.speech.speak_if_idle(words, app_name=node.app_name)
                return
        threading.Thread(target=run, name="kasa-hint", daemon=True).start()

    def _whatsapp_numbers_toggle(self) -> str:
        from ..apps import chat_rows
        st = self.sr.settings
        st.whatsapp_hide_numbers = not st.whatsapp_hide_numbers
        chat_rows.HIDE_SENDER_NUMBERS = st.whatsapp_hide_numbers
        self._save_settings_soon()
        return ("Phone numbers hidden: senders are read by name." if st.whatsapp_hide_numbers
                else "Phone numbers read with the sender's name.")

    # ------------------------------------------------------------- keyboard profiles
    def _profile_owns(self, gesture: str) -> bool:
        from ..core.input_manager import canonical_gesture
        im = self.sr.input_manager
        from ..core.keyboard_profiles import GLOBAL
        key = canonical_gesture(gesture)
        return bool(im.pending_layer or key in GLOBAL or key in getattr(im, "profile_keys", set()))

    def _profile_choice(self):
        """(profile, layout, modifier) in use."""
        st = self.sr.settings
        profile = getattr(st, "keyboard_profile", "standard")
        if profile not in ("classic", "navigator"):
            return "standard", "desktop", st.kasa_keys
        from ..core.keyboard_profiles import DEFAULT_MODIFIER
        layout = getattr(st, f"{profile}_layout", "desktop")
        if layout not in ("desktop", "laptop"):
            layout = "desktop"
        modifier = getattr(st, f"{profile}_modifier", "")
        if modifier not in self._KEY_IDS:
            modifier = DEFAULT_MODIFIER[(profile, layout)]
        return profile, layout, modifier

    def _reset_profile_navigation(self) -> None:
        self._keyboard_profile_epoch = getattr(self, "_keyboard_profile_epoch", 0) + 1
        self._key_event_sequence = getattr(self, "_key_event_sequence", 0) + 1
        self._browse_epoch = getattr(self, "_browse_epoch", 0) + 1
        self._office_table_epoch = getattr(self, "_office_table_epoch", 0) + 1
        self._line_presses = (0, 0.0)
        self._classic_table_previous = None
        self._close_transient_mode("keyboard profile change")

        buffer = self.buffer
        if buffer is not None:
            if buffer.manual_focus_profile is not None and self.mode == "focus":
                node = self._focus_node()
                editing = node is not None and node.role in (Role.EDIT, Role.PASSWORD_EDIT, Role.COMBOBOX)
                if not editing:
                    self.mode = "browse"
                    self._typing_field = self._input_mode_typing = False
            buffer.manual_focus_profile = None
            buffer.single_letter_navigation = True

        cache = getattr(self, "_buffer_cache", {})
        for key, (page, mode, cached_at, title, focus_key) in tuple(cache.items()):
            if page.manual_focus_profile is not None and mode == "focus":
                cache[key] = (page, "browse", cached_at, title, focus_key)
            page.manual_focus_profile = None
            page.single_letter_navigation = True

    def _apply_keyboard_profile(self) -> set:
        """Give the profile's keys to the input manager and its modifier to the keyboard hook, at once."""
        from ..core.keyboard_profiles import QUICK_NAV_CHANGES
        from ..reading import browse_buffer
        choice = self._profile_choice()
        profile, layout, modifier = choice
        previous = getattr(self, "_applied_keyboard_choice", None)
        if previous is not None and previous != choice:
            self._reset_profile_navigation()
        self._applied_keyboard_choice = choice
        self._release_mouse_buttons()
        self._navigator_review_mode = "auto"
        self._screen_review = self._screen_review_token = None
        self._explore_el = self._navigator_from = None
        self._profile_clock_at = None
        self._reaper_preview_ready = None
        if getattr(self, "_reaper_router", None) is not None:
            self._reaper_router.window = None
        self.sr.input_manager.apply_profile(profile, layout)
        from ..core import models as _profile_models
        _profile_models.set_profile_words(profile)  # "unavailable" for NVDA and JAWS users, as they expect
        browse_buffer.PROFILE_QUICK_NAV.clear()
        browse_buffer.PROFILE_QUICK_NAV.update(QUICK_NAV_CHANGES.get(profile, {}))
        keys = {KASA_KEY_CHOICES[k.strip()] for k in modifier.split(",") if k.strip() in KASA_KEY_CHOICES} \
            or {VK_CAPITAL, VK_INSERT}
        if getattr(self, "hook", None) is not None:
            tracker = self.hook.tracker
            if hasattr(tracker, "set_kasa_keys"):
                tracker.set_kasa_keys(keys)
            else:
                tracker.kasa_vks = keys
                tracker.kasa_down = None
                tracker.kasa_used = False
        return keys

    def _select_speech_language_request(self) -> str:
        if self._focus_state()[0] or getattr(self, "secure", False):
            return "Language selection is unavailable in protected input."
        if not self.sr.speech.language_voice_choices():
            return "The current synthesizer has no installed language choices. Choose Windows voices in speech settings."
        if getattr(self, "_language_picker_open", False):
            return "Speech language selection is already open."
        self._language_picker_open = True
        def choose():
            try:
                self._select_speech_language()
            finally:
                self._language_picker_open = False
        return self._ai_start(choose, "Choose a speech language.")

    def _select_speech_language(self) -> None:
        engine = self.sr.speech
        worker = engine.worker
        choices = engine.language_voice_choices()
        labels = [f"{language}: {voice}" for language, voice in choices]
        if not labels:
            return
        answer = self._ask_user("Choose an installed language and voice.", "Kasa speech language", choices=labels)
        if answer not in labels or self._focus_state()[0] or getattr(self, "secure", False):
            return
        language, voice = choices[labels.index(answer)]
        words = engine.select_language_voice(voice, worker)
        if words:
            self._save_settings_soon()
            self.say(words)

    def _profile_settings_request(self, category: str) -> str:
        self._settings_category = category
        threading.Thread(target=self._settings_menu, name="kasa-profile-settings", daemon=True).start()
        return ""

    def _keyboard_profile_request(self) -> str:
        threading.Thread(target=self._keyboard_profile_chooser, name="kasa-profile", daemon=True).start()
        return ""

    def _keyboard_profile_chooser(self) -> None:
        """Kasa+Ctrl+Shift+K: Kasa settings, on the Keyboard page, on the profile choice. Arrows choose, Tab moves
        to the layout and the screen reader key, Enter (OK) saves, as NVDA's settings work."""
        self._settings_category = "Keyboard"
        self._settings_menu_focus("profile")

    def _settings_menu_focus(self, focus: str) -> None:
        self._settings_menu(focus=focus)

    def _read_line_nvda(self) -> str:
        """Kasa Navigator's read line: once reads it, twice spells it, three times spells it with words."""
        now = time.monotonic()
        last, at = getattr(self, "_line_presses", (0, 0.0))
        presses = last + 1 if now - at < 0.5 else 1
        self._line_presses = (presses if presses < 3 else 0, now)
        return self._read_unit_request("line", presses)

    def _report_navigator_object(self) -> str:
        self._request("navigator_report")
        return ""

    # ------------------------------------------------------------- keyboard profile commands (stage 3)
    def _register_profile_commands(self, im) -> None:
        """Commands behind the JAWS and NVDA keys of Kasa Classic and Kasa Navigator."""
        im.register_handler("classic_virtual_features", lambda: self._elements_request() if self.mode in ("browse", "focus") else self._find_again(False))
        im.register_handler("classic_table_layer", lambda: "Table navigation layer.")
        im.register_handler("profile_time_date", self._profile_time_date)
        im.register_handler("profile_battery", self._profile_battery)
        im.register_handler("save_profile_settings", self._save_profile_settings)
        im.register_handler("table_move_up", lambda: self._profile_table_move(-1, 0))
        im.register_handler("table_move_down", lambda: self._profile_table_move(1, 0))
        im.register_handler("table_move_left", lambda: self._profile_table_move(0, -1))
        im.register_handler("table_move_right", lambda: self._profile_table_move(0, 1))
        im.register_handler("table_first_cell", lambda: self._profile_table_cell("first"))
        im.register_handler("table_last_cell", lambda: self._profile_table_cell("last"))
        im.register_handler("table_current", lambda: self._profile_table_cell("current"))
        im.register_handler("table_next", lambda: self._profile_table_jump(False))
        im.register_handler("table_previous", lambda: self._profile_table_jump(True))
        im.register_handler("navigator_to_focus", lambda: (self._request("navigator_to_focus"), "")[1])
        im.register_handler("classic_sentence_current", lambda: self._classic_sentence(0))
        im.register_handler("classic_sentence_previous", lambda: self._classic_sentence(-1))
        im.register_handler("classic_sentence_next", lambda: self._classic_sentence(1))
        im.register_handler("classic_paragraph_previous", lambda: self._review("paragraph", -1))
        im.register_handler("classic_paragraph_next", lambda: self._review("paragraph", 1))
        im.register_handler("navigator_mark", lambda: self._navigator_review_range("mark"))
        im.register_handler("navigator_select_copy", lambda: self._navigator_review_range("select_copy"))
        im.register_handler("navigator_mark_start", lambda: self._navigator_review_range("marked_start"))
        im.register_handler("navigator_selection_start", lambda: self._navigator_review_range("selection_start"))
        im.register_handler("navigator_selection_end", lambda: self._navigator_review_range("selection_end"))
        im.register_handler("review_current_line", lambda: self._review_current("line"))
        im.register_handler("review_current_word", lambda: self._review_current("word"))
        im.register_handler("review_current_char", lambda: self._review_current("char"))
        im.register_handler("review_prev_line", lambda: self._review("line", -1))
        im.register_handler("review_next_line", lambda: self._review("line", 1))
        im.register_handler("review_prev_word", lambda: self._review("word", -1))
        im.register_handler("review_next_word", lambda: self._review("word", 1))
        im.register_handler("review_prev_char", lambda: self._review("char", -1))
        im.register_handler("review_next_char", lambda: self._review("char", 1))
        im.register_handler("review_prev_page", lambda: self._review("page", -1))
        im.register_handler("review_next_page", lambda: self._review("page", 1))
        im.register_handler("magnifier_toggle", lambda: self._magnifier("toggle"))
        im.register_handler("magnifier_zoom_in", lambda: self._magnifier("zoom in"))
        im.register_handler("magnifier_zoom_out", lambda: self._magnifier("zoom out"))
        im.register_handler("magnifier_colours", lambda: self._magnifier("colours"))
        im.register_handler("magnifier_overview", lambda: self._magnifier("overview"))
        im.register_handler("magnifier_pan_left", lambda: self._magnifier("left"))
        im.register_handler("magnifier_pan_right", lambda: self._magnifier("right"))
        im.register_handler("magnifier_pan_up", lambda: self._magnifier("up"))
        im.register_handler("magnifier_pan_down", lambda: self._magnifier("down"))
        im.register_handler("magnifier_edge_left", lambda: self._magnifier("edge left"))
        im.register_handler("magnifier_edge_right", lambda: self._magnifier("edge right"))
        im.register_handler("magnifier_edge_top", lambda: self._magnifier("edge up"))
        im.register_handler("magnifier_edge_bottom", lambda: self._magnifier("edge down"))
        im.register_handler("review_top", lambda: self._review("line", 0, "top"))
        im.register_handler("review_bottom", lambda: self._review("line", 0, "bottom"))
        im.register_handler("review_line_start", lambda: self._review("char", 0, "start"))
        im.register_handler("review_line_end", lambda: self._review("char", 0, "end"))
        im.register_handler("say_paragraph", lambda: self._reader_info("paragraph"))
        im.register_handler("caret_location", lambda: self._reader_info("caret"))
        im.register_handler("review_location", self._review_location)
        im.register_handler("math_interact", self._math_interact)
        im.register_handler("toggle_native_selection", self._toggle_native_selection)
        im.register_handler("remote_menu", self._remote_menu)
        im.register_handler("remote_toggle_control", self._remote_toggle_control)
        im.register_handler("braille_reconnect", self._braille_reconnect)
        im.register_handler("describe_picture_file", lambda: self._ai_start(self._describe_picture_file, "Describing."))
        im.register_handler("describe_camera_picture", lambda: self._ai_start(self._describe_camera_picture, ""))
        im.register_handler("picture_to_word", lambda: self._ai_start(self._picture_to_word, "Recognizing."))
        im.register_handler("describe_clipboard_image",
                            lambda: self._ai_start(self._describe_clipboard_image, "Describing the copied picture."))
        im.register_handler("say_to_cursor", lambda: self._reader_info("to"))
        im.register_handler("say_from_cursor", lambda: self._reader_info("from"))
        im.register_handler("status_bar", lambda: self._reader_info("status"))
        im.register_handler("link_destination", self._link_destination)
        im.register_handler("shortcut_key", lambda: self._reader_info("shortcut"))
        im.register_handler("address_bar", lambda: self._reader_info("address"))
        im.register_handler("default_button", lambda: self._reader_info("default"))
        im.register_handler("app_version", self._app_version)
        im.register_handler("about_kasa", self._about_kasa)
        im.register_handler("kasa_version", self._kasa_version)
        im.register_handler("window_list", self._window_list)
        im.register_handler("open_help_search", self._command_list)
        im.register_handler("open_getting_started", self._open_getting_started)
        im.register_handler("whats_new_history", self._open_whats_new_history)
        im.register_handler("system_tray", self._system_tray)
        im.register_handler("windows_keys_help", self._windows_keys_help)
        im.register_handler("cycle_speech_mode", self._cycle_speech_mode)
        im.register_handler("sleep_mode", self._sleep_mode_toggle)
        im.register_handler("mouse_to_navigator", lambda: (self._request("mouse_to_navigator"), "")[1])
        im.register_handler("classic_pc_to_review", lambda: (self._request("classic_pc_to_review"), "")[1])
        im.register_handler("classic_review_to_pc", lambda: (self._request("classic_review_to_pc"), "")[1])
        im.register_handler("classic_cursor_type", self._classic_cursor_type)
        im.register_handler("review_mode_next", lambda: self._navigator_switch_review(1))
        im.register_handler("review_mode_previous", lambda: self._navigator_switch_review(-1))
        im.register_handler("classic_marker_select", self._classic_marker_select)
        im.register_handler("mouse_lock_left", lambda: self._mouse_lock("left"))
        im.register_handler("mouse_lock_right", lambda: self._mouse_lock("right"))
        im.register_handler("nav_flat_next", lambda: (self._request("navigator_flat", True), "")[1])
        im.register_handler("nav_flat_previous", lambda: (self._request("navigator_flat", False), "")[1])
        im.register_handler("nav_to_mouse", lambda: (self._request("navigator_mouse"), "")[1])
        im.register_handler("focus_to_navigator", lambda: (self._request("navigator_focus"), "")[1])
        im.register_handler("table_first_column", lambda: self._table_edge("first column"))
        im.register_handler("table_last_column", lambda: self._table_edge("last column"))
        im.register_handler("table_first_row", lambda: self._table_edge("first row"))
        im.register_handler("table_last_row", lambda: self._table_edge("last row"))
        im.register_handler("read_row", lambda: self._table_line(False, False))
        im.register_handler("read_column", lambda: self._table_line(True, False))
        im.register_handler("say_all_row", lambda: self._table_line(False, True))
        im.register_handler("say_all_column", lambda: self._table_line(True, True))
        im.register_handler("first_form_field", lambda: self._browse_jump("form field", False))
        im.register_handler("last_form_field", lambda: self._browse_jump("form field", True))
        im.register_handler("elements_frames", lambda: self._elements_of("frame"))
        im.register_handler("elements_radios", lambda: self._elements_of("radio button"))
        im.register_handler("elements_combos", lambda: self._elements_of("combo box"))
        im.register_handler("elements_edits", lambda: self._elements_of("edit"))
        im.register_handler("elements_checkboxes", lambda: self._elements_of("checkbox"))
        im.register_handler("reset_speech", self._reset_speech_request)
        im.register_handler("settings_ring_increase", lambda: self._change_ring_value(1))
        im.register_handler("settings_ring_decrease", lambda: self._change_ring_value(-1))
        im.register_handler("settings_ring_increase_big", lambda: self._ring_steps("settings_ring_increase"))
        im.register_handler("settings_ring_decrease_big", lambda: self._ring_steps("settings_ring_decrease"))

    def _classic_marker_store(self, b):
        if not b.doc_key:
            return None
        stores = self.__dict__.setdefault("_classic_markers", {})
        if b.doc_key not in stores and len(stores) >= 64:
            stores.pop(next(iter(stores)))
        return stores.setdefault(b.doc_key, {})

    def _classic_marker_command(self, cmd: str) -> str:
        from ..reading.placemarkers import PlaceMarker
        from ..core.histories import PickList
        b = self.buffer
        if self._focus_state()[0] or b is None or b.current is None or b.current.protected:
            return "PlaceMarkers unavailable in protected input."
        store = self._classic_marker_store(b)
        if store is None:
            return "No identifiable web document."
        caret = self._browse_caret(b)

        def capture(slot):
            if self.buffer is not b or self._focus_state()[0]:
                return "Document changed."
            marker = PlaceMarker.capture(b.current, caret.pos[1])
            if marker is None:
                return "Protected input."
            store[slot] = marker
            return "Temporary PlaceMarker set." if slot == 0 else f"Session PlaceMarker {slot} set."

        def go(slot, move=True):
            if self.buffer is not b or self._focus_state()[0]:
                return "Document changed."
            marker = store.get(slot)
            pos = marker.resolve(b) if marker else None
            if pos is None:
                return "PlaceMarker not set or no longer found."
            if move:
                b.index, self._char_pos = pos
                caret.place(*pos)
                self._request("scroll", b.current)
            return b.items[pos[0]].speech()

        if cmd == "marker_return":
            return go(0)
        if cmd == "marker_set":
            return capture(0)
        if cmd == "marker_manage":
            def label(slot):
                title = "Temporary" if slot == 0 else f"PlaceMarker {slot}"
                m = store.get(slot)
                return title + (": " + m.text[:100] if m else ": empty")
            def letter(key, slot):
                if key == "a":
                    return capture(slot)
                if key == "d":
                    store.pop(slot, None)
                    return "PlaceMarker cleared."
                return None
            return self._open_pick(PickList("Session PlaceMarkers", list(range(5)), label, go, letter,
                "A sets this slot at your position, D clears it, Enter moves there, Escape closes."))
        if cmd.endswith("k"):
            backwards = cmd.startswith("shift+")
            candidates = [(m.resolve(b), slot) for slot, m in store.items()]
            candidates = [(pos, slot) for pos, slot in candidates if pos is not None
                          and (pos < caret.pos if backwards else pos > caret.pos)]
            if candidates:
                return go((max if backwards else min)(candidates)[1])
            return "No previous PlaceMarker." if backwards else "No next PlaceMarker."
        slot = {"7": 1, "8": 2, "9": 3, "0": 4}[cmd[-1]]
        return go(slot, move=cmd.startswith("shift+"))

    def _classic_marker_select(self) -> str:
        b = self.buffer
        if self.mode != "browse" or b is None or not b.items or self._focus_state()[0]:
            return "No available browse document."
        store = self._classic_marker_store(b)
        marker = store.get(0) if store else None
        pos = marker.resolve(b) if marker else None
        if pos is None:
            return "Temporary PlaceMarker not found."
        caret = self._browse_caret(b)
        first, last = sorted((pos, caret.pos))
        if any(it.protected for it in b.items[first[0]:last[0]+1]):
            return "Selection contains protected input."
        caret.select_marked(pos, caret.pos)
        b.index, self._char_pos = caret.pos
        from ..core.typing_echo import describe_selection
        return describe_selection(None, caret.selected_text(), False) or "Nothing selected."

    def _classic_sentence(self, step: int) -> str:
        if self._focus_state()[0]:
            return "Protected input."
        b = self.buffer
        if self.mode not in ("browse", "ocr") or b is None or not b.items:
            self._request("classic_sentence", step)
            return ""
        from ..reading.reading_tools import sentence_spans, sentence_index
        caret = self._browse_caret(b)
        i, c = caret.pos
        text = b.items[i].speech()
        spans = sentence_spans(text)
        target = sentence_index(spans, c) + step
        while not 0 <= target < len(spans):
            if not step:
                return "blank"
            i += step
            if not 0 <= i < len(b.items):
                return "Top." if step < 0 else "Bottom."
            text = b.items[i].speech()
            spans = sentence_spans(text)
            target = 0 if step > 0 else len(spans) - 1
        start, end = spans[target]
        if step:
            caret.place(i, start)
            b.index, self._char_pos = caret.pos
            if self.mode == "browse":
                self._request("scroll", b.current)
        return text[start:end]

    def _navigator_review_range(self, operation: str) -> str:
        """NVDA-style mark, select then copy, and review jumps without losing the selection."""
        if self._focus_state()[0]:
            return "Protected input."
        if self._screen_review_active():
            view = self._screen_review_current()
            return self._screen_review_range(view, operation) if view else "Screen review unavailable. Switch review modes to scan again."
        b = self.buffer
        if not self._review_uses_buffer():
            self._request("navigator_review_range", operation)
            return ""
        caret = self._browse_caret(b)
        if operation == "mark":
            self._navigator_mark = (b, caret.pos)
            self._navigator_selected = None
            return "Start marked."
        if operation in ("selection_start", "selection_end"):
            pos = caret.move_to_selection_edge(operation == "selection_end")
            if pos is None:
                return "Nothing selected."
        else:
            mark = getattr(self, "_navigator_mark", None)
            if mark is None or mark[0] is not b:
                return "No start marked in this document."
            if operation == "marked_start":
                caret.place(*mark[1])
                self._navigator_selected = None
                pos = caret.pos
            else:
                selected = getattr(self, "_navigator_selected", None)
                if selected == (b, caret.pos, caret.anchor) and caret.selecting:
                    return self._copy_text(caret.selected_text())
                caret.select_marked(mark[1], caret.pos)
                self._navigator_selected = (b, caret.pos, caret.anchor)
                b.index, self._char_pos = caret.pos
                from ..core.typing_echo import describe_selection
                return (describe_selection(None, caret.selected_text(), False) or "Nothing selected.") + " Press again to copy."
        b.index, self._char_pos = pos
        if self.mode == "browse":
            self._request("scroll", b.current)
        word = b.current.speech()
        return speakable_char(word[pos[1]:pos[1]+1]) or "blank"

    _REVIEW_BROWSE = {("line", -1): "up", ("line", 1): "down", ("word", -1): "ctrl+left", ("word", 1): "ctrl+right",
                      ("char", -1): "left", ("char", 1): "right", ("page", -1): "pageup", ("page", 1): "pagedown"}

    def _review(self, unit: str, step: int, edge: str = "", announce=None) -> str:
        """The review cursor: in a page or recognised text it moves through Kasa's copy; in a text box it moves
        through the text without moving the caret; elsewhere it reads the item you are on."""
        if self._screen_review_active():
            view = self._screen_review_current()
            return view.move(unit, step, edge) if view else "Screen review unavailable. Switch review modes to scan again."
        b = self.buffer
        if self._review_uses_buffer():
            if unit == "paragraph":
                item, words = b.quick_nav("p", backwards=step < 0)
                if item is not None:
                    self._browse_caret(b).place(b.index, 0)
                    self._char_pos = 0
                    if self.mode == "browse":
                        self._request("scroll", item)
                (announce or self.say)(words or "No paragraph found.", SpeechPriority.KEYBOARD_NAV)
            elif edge in ("top", "bottom"):
                self._handle_browse(edge)
            elif edge in ("start", "end"):
                self._caret_move(b, self._browse_caret(b), "home" if edge == "start" else "end", False, False)
            else:
                self._handle_browse(self._REVIEW_BROWSE[(unit, step)])
            return ""
        self._request("review", unit, step, edge)
        return ""

    def _review_current(self, unit: str) -> str:
        now = time.monotonic()
        last, at, count = getattr(self, "_review_presses", ("", 0.0, 0))
        presses = count + 1 if last == unit and now - at < 0.5 else 1
        self._review_presses = (unit, now, presses if presses < 3 else 0)
        if self._screen_review_active():
            view = self._screen_review_current()
            return view.current(unit, presses) if view else "Screen review unavailable. Switch review modes to scan again."
        if self._review_uses_buffer():
            return self._read_unit_request(unit, presses)
        self._request("review", unit, 0, "", presses)
        return ""

    def _review_now(self, reader, unit: str, step: int, edge: str, presses: int = 1) -> None:
        from ..reading.reading_tools import word_at, spell, phonetic
        if getattr(getattr(getattr(self, "sr", None), "security", None), "private_mode", False):
            self.say("Protected input.", SpeechPriority.KEYBOARD_NAV)
            return
        if unit != "page" and self._wa_review(unit, step, edge, presses):
            return
        target = None
        if self._active_profile() == "navigator":
            self._navigator_start(reader)
            target = getattr(self, "_explore_el", None)
        code = {"line": 3, "word": 2, "char": 0, "page": 5, "paragraph": 4}[unit]
        text = reader.review_text(code, step, edge, element=target) if target is not None else reader.review_text(code, step, edge)
        if text is None and target is not None:
            from ..reading.browse_select import BrowseCaret
            words = reader.describe(target)
            signature = (reader.runtime_key(target), words)
            fallback = getattr(self, "_navigator_fallback", None)
            if not fallback or fallback[0] != signature:
                fallback = (signature, BrowseCaret(lambda: [words]))
                self._navigator_fallback = fallback
            caret = fallback[1]
            if edge in ("start", "end", "top", "bottom"):
                caret.edge(edge in ("end", "bottom"))
            elif step and unit in ("word", "char"):
                text, moved = caret.word(step) if unit == "word" else caret.char(step)
                if not moved:
                    self.say(text + ".", SpeechPriority.KEYBOARD_NAV)
                    return
            elif step:
                self.say("Top." if step < 0 else "Bottom.", SpeechPriority.KEYBOARD_NAV)
                return
            if text is None:
                pos = min(caret.pos[1], max(0, len(words) - 1))
                text = word_at(words, pos) if unit == "word" else words[pos:pos+1] if unit == "char" else words
        if text is None:
            node = self._focus_node()
            words = node.to_summary() if node else ""
            if not words:
                self.say("Nothing to review here.", SpeechPriority.KEYBOARD_NAV)
                return
            text = words if unit == "line" else word_at(words, -1) if unit == "word" else words[:1]
            if step:
                self.say(("Top. " if step < 0 else "Bottom. ") + text, SpeechPriority.KEYBOARD_NAV)
                return
        elif text == "":
            self.say("Top." if step < 0 else "Bottom.", SpeechPriority.KEYBOARD_NAV)
            return
        if unit == "char" or edge in ("start", "end"):
            ch = text[:1]
            text = (f"{ord(ch)} decimal, {ord(ch):X} hexadecimal" if ch and presses >= 3 else
                    phonetic(ch) if presses == 2 else speakable_char(ch) if ch else "blank")
        elif presses >= 3:
            text = ", ".join(phonetic(c) for c in text[:120] if not c.isspace())
        elif presses == 2:
            text = spell(text)
        self.say(text.strip() or "blank", SpeechPriority.KEYBOARD_NAV)

    def _wa_message_buffer(self, node):
        """The logical reading buffer of the WhatsApp message you are on (third senior review): the full text
        when Kasa opened it (and it still matches), else what WhatsApp shows. Kept per message, so your place
        inside it stays while you read; rebuilt with the place kept when Read more brings more."""
        from ..apps.chat_rows import has_read_more, tidy_row_for_speech, without_read_more
        from ..apps.wa_buffer import MessageBuffer
        from ..apps.wa_reading import fingerprint as _fp
        label = node.name or ""
        full = self._wa_full_cached(label)
        text = full or without_read_more(tidy_row_for_speech(label))
        text = text.replace("\ufffc", "").strip()
        if not text:
            return None
        complete = bool(full) or not has_read_more(label)
        buffers = self.__dict__.setdefault("_wa_buffers", {})
        key = (getattr(self, "_wa_chat_generation", 0), _fp(label))
        buf = buffers.get(key)
        if buf is None:
            buf = MessageBuffer(text, complete)
        elif buf.text != text:
            buf = buf.grown(text, complete)
        buffers.pop(key, None)
        buffers[key] = buf
        while len(buffers) > 40:
            buffers.pop(next(iter(buffers)))
        return buf

    def _wa_review(self, unit: str, step: int, edge: str, presses: int = 1) -> bool:
        """Review keys on a WhatsApp message read inside it from Kasa's copy, without asking WhatsApp each step
        and without moving focus. False when you are not on a message (the usual review is used)."""
        try:
            node = self._focus_node()
        except Exception:
            return False
        if node is None or "whatsapp" not in (getattr(node, "app_name", "") or "").casefold() \
                or not self._is_wa_message(node, True):
            return False
        buf = self._wa_message_buffer(node)
        if buf is None:
            return False
        from ..reading.reading_tools import phonetic, spell
        if edge in ("start", "end", "top", "bottom"):
            text, moved = buf.edge(edge in ("end", "bottom")), True
            unit = "char"
        elif step:
            text, moved = buf.move(unit, step)
        else:
            text, moved = buf.current(unit), True
        if not moved:
            self.say(text, SpeechPriority.KEYBOARD_NAV)
            return True
        if unit == "char":
            ch = text[:1]
            text = (f"{ord(ch)} decimal, {ord(ch):X} hexadecimal" if ch and presses >= 3 else
                    phonetic(ch) if presses == 2 else speakable_char(ch) if ch else "blank")
        elif presses >= 3:
            text = ", ".join(phonetic(c) for c in text[:120] if not c.isspace())
        elif presses == 2:
            text = spell(text)
        self.say(text.strip() or "blank", SpeechPriority.KEYBOARD_NAV)
        return True

    def _reader_info(self, what: str) -> str:
        b = self.buffer
        if self.mode in ("browse", "ocr") and b is not None and b.current is not None and what in ("paragraph", "to", "from"):
            caret = self._browse_caret(b)
            if what == "paragraph":
                start, end = b.paragraph_bounds(b.index)
                return " ".join(it.speech() for it in b.items[start:end+1])
            i, c = caret.pos
            start, end = b.line_bounds(i)
            text = [it.speech() for it in b.items]
            parts = [*text[start:i], text[i][:c]] if what == "to" else [text[i][c:], *text[i+1:end+1]]
            return " ".join(p for p in parts if p).strip() or "blank"
        self._request("reader_info", what)
        return ""

    def _reader_info_now(self, reader, what: str) -> None:
        if what in ("paragraph", "to", "from"):
            text = reader.text_around_caret(what)
            said = text.strip() if text and text.strip() else "blank" if text is not None else "No text here."
        elif what in ("caret", "review caret"):
            text = reader.caret_location(review=what == "review caret")
            said = text or "No text here."
        elif what == "status":
            text = reader.status_bar_text()
            said = text or "No status bar in this window."
        elif what == "shortcut":
            el = getattr(reader, "last_focus_el", None) or reader.focused_element()
            said = (reader.shortcut_key(el) if el is not None else "") or "No shortcut key."
        elif what == "address":
            text = reader.address_bar_text()
            said = text if text else "No address bar found in this window."
        elif what == "default":
            said = reader.default_button() or "No default button here."
        elif what == "link":
            el = getattr(reader, "last_focus_el", None) or reader.focused_element()
            item = self.buffer.current if self.mode == "browse" and self.buffer is not None else None
            target = item.handle if item is not None and item.handle is not None else el
            said = (reader.link_destination(target) if target is not None else None) or "Not a link."
        else:
            return
        self.say(said, SpeechPriority.DIRECT_REQUEST)

    def _link_destination(self) -> str:
        if self.mode == "browse" and self.buffer is not None and self.buffer.current is not None \
                and self.buffer.current.kind != "link":
            line_link = self.buffer.line_action_item()
            if line_link is None or line_link.kind != "link":
                return "Not a link."
        return self._reader_info("link")

    def _app_version(self) -> str:
        """Once: the program in front and its version. Twice quickly: Kasa's own version, since people reach for
        a version key to check Kasa itself (owner, 23 December)."""
        now = time.monotonic()
        last, at = getattr(self, "_version_presses", (0, 0.0))
        presses = last + 1 if now - at < 0.5 else 1
        self._version_presses = (presses, now)
        if presses >= 2:
            return self._kasa_version()
        from .system_tools import program_version_words
        from .winevents import foreground_window
        return program_version_words(foreground_window())

    def _kasa_version(self) -> str:
        from .. import __version__
        return f"Kasa Screen Reader, version {__version__}."

    def _about_kasa(self) -> str:
        from .. import __version__
        from ..core.provenance import about_text, verify_source
        text = about_text(__version__)
        if verify_source() == "modified":
            text += " Warning: this copy's files were changed after it was built, so it is not the genuine Kasa."
        return text

    def _window_list(self) -> str:
        from ..core.histories import PickList
        from .system_tools import switch_to, top_windows
        windows = top_windows()

        def choose(entry):
            return "" if switch_to(entry[0]) else "Windows did not let Kasa switch to that window."
        return self._open_pick(PickList("Windows", windows, lambda w: w[1], choose,
                                        help_text="Up and Down to choose, Enter to switch, Escape to close."))

    def _command_list(self) -> str:
        # The help list JAWS users expect: arrow through every Kasa command and hear what it does and which
        # keys run it, type a letter to jump to the next command that starts with it, Escape to close. Read
        # only, so nothing runs by accident from here.
        from ..core.histories import PickList

        def spoken_keys(gesture: str) -> str:
            # "Kasa+Ctrl+V" reads clearly as "Kasa, Control, V"; raw plus signs read as "plus".
            parts = [p for p in gesture.split("+") if p]
            names = {"Ctrl": "Control", "Alt": "Alt", "Shift": "Shift", "Win": "Windows"}
            return ", ".join(names.get(p, p) for p in parts)

        seen, entries = set(), []
        for binding in self.sr.input_manager.bindings.values():
            desc = (getattr(binding, "description", "") or "").strip()
            if not desc or binding.command in seen:
                continue
            seen.add(binding.command)
            entries.append((desc, binding.gesture))
        entries.sort(key=lambda e: e[0].lower())

        def say_entry(entry) -> str:
            desc, gesture = entry
            keys = spoken_keys(gesture)
            return f"{desc}. Keys: {keys}." if keys else f"{desc}. No key assigned."

        def jump(letter, _current):
            letter = letter.lower()
            pick = self._pick
            if pick is None:
                return None
            count = len(pick.entries)
            for step in range(1, count + 1):
                idx = (pick.pos + step) % count
                if pick.entries[idx][0].lower().startswith(letter):
                    pick.pos = idx
                    return pick.current()
            return f"No command starts with {letter}."

        return self._open_pick(PickList(
            "Kasa commands", entries, say_entry, lambda entry: "", on_letter=jump,
            help_text=("Up and Down arrow to read each command and its keys. "
                       "Type a letter to jump to a command. Escape to close.")))

    def _system_tray(self) -> str:
        if self.hook is None:
            return "Kasa's keyboard is not ready yet."
        self.hook.send_chord([0x5B, 0x42])  # Windows+B: the notification area
        return "Notification area. Arrow keys to choose an icon."

    def _windows_keys_help(self) -> str:
        from .system_tools import WINDOWS_KEYS_HELP
        return WINDOWS_KEYS_HELP

    def _screen_curtain_toggle(self) -> str:
        with self._recovery_sensitive():
            from .system_tools import ScreenCurtain
            if getattr(self, "_curtain", None) is None:
                self._curtain = ScreenCurtain()
            try:
                return self._curtain.toggle()
            except Exception:
                self.log("screen curtain failed:\n" + traceback.format_exc())
                return "Screen curtain could not start on this computer."

    # ------------------------------------------------------------------ audio ducking and sound split
    def _start_audio_mix(self) -> None:
        """Lower other programs while Kasa speaks, and put Kasa in one ear, through the Windows volume mixer."""
        try:
            from .wave_out import set_preferred_output_device
            set_preferred_output_device(getattr(self.sr.settings, "output_device", ""))
        except Exception:
            pass
        try:
            from .audio_sessions import AudioThread
            worker = lambda: getattr(self.sr.speech.worker, "speaking_now", False)
            self._audio_mix = AudioThread(worker, self.log, on_output_changed=self._recover_speech_output)
            self._apply_audio_mix()
            self._audio_mix.start()
        except Exception:
            self._audio_mix = None
            self.log("audio mix:\n" + traceback.format_exc())

    def _apply_audio_mix(self) -> None:
        mix = getattr(self, "_audio_mix", None)
        if mix is not None:
            mix.mixer.set_duck_mode(getattr(self.sr.settings, "audio_ducking_mode", "off"))
            mix.mixer.set_split_mode(getattr(self.sr.settings, "sound_split", "off"))

    DUCK_LABELS = ("Off", "While Kasa speaks", "Always while Kasa runs")
    SPLIT_LABELS = ("Off", "Kasa on the left, other programs on the right",
                    "Kasa on the right, other programs on the left")

    def _audio_mix_choices(self) -> dict:
        from ..core.audio_mix import DUCK_MODES, SPLIT_MODES
        st = self.sr.settings
        duck = getattr(st, "audio_ducking_mode", "off")
        split = getattr(st, "sound_split", "off")
        from .wave_out import list_output_devices
        try:
            device_names = [name for name, _ in list_output_devices()]
        except Exception:
            device_names = []
        output_names = [""] + device_names
        output_labels = ["System default (follow Windows)"] + device_names
        chosen = getattr(st, "output_device", "")
        output = output_labels[output_names.index(chosen)] if chosen in output_names else output_labels[0]
        return {"duck_labels": list(self.DUCK_LABELS), "duck_ids": list(DUCK_MODES),
                "duck": self.DUCK_LABELS[DUCK_MODES.index(duck) if duck in DUCK_MODES else 0],
                "split_labels": list(self.SPLIT_LABELS), "split_ids": list(SPLIT_MODES),
                "split": self.SPLIT_LABELS[SPLIT_MODES.index(split) if split in SPLIT_MODES else 0],
                "output_labels": output_labels, "output_names": output_names, "output": output}

    ELO_RATE_LABELS = ("22 kHz, clearest", "11 kHz, Eloquence's classic sound", "8 kHz, telephone sound")
    ELO_RATE_IDS = (22050, 11025, 8000)

    def _eloquence_choices(self, settings) -> dict:
        hz = int(getattr(settings, "eloquence_sample_rate", 22050) or 22050)
        at = self.ELO_RATE_IDS.index(hz) if hz in self.ELO_RATE_IDS else 0
        from ..speech.eloquence import DIALECTS
        languages = dict(DIALECTS)
        selected = getattr(settings, "eloquence_language", 65536)
        return {"elo_language_labels": list(languages.values()), "elo_language_ids": list(languages),
                "elo_language": languages.get(selected, languages[65536]),
                "elo_rate_labels": list(self.ELO_RATE_LABELS), "elo_rate_ids": list(self.ELO_RATE_IDS),
                "elo_rate": self.ELO_RATE_LABELS[at],
                **{f"elo_{k}": int(getattr(settings, f"eloquence_{k}", -1))
                   for k in ("head_size", "inflection", "roughness", "breathiness")}}

    def _stage_eloquence_draft(self, draft: dict) -> dict:
        """Save construction options; return old values for rollback on failure."""
        from ..speech.eloquence import DIALECTS
        st = self.sr.settings
        previous = {}

        def stage(key, value, default):
            old = getattr(st, key, default)
            if value != old:
                previous[key] = old
                setattr(st, key, value)

        for key in ("head_size", "inflection", "roughness", "breathiness"):
            if f"elo_{key}" in draft:
                try:
                    value = max(-1, min(100, int(draft[f"elo_{key}"])))
                except (TypeError, ValueError):
                    continue
                stage(f"eloquence_{key}", value, -1)
        try:
            hz = int(draft.get("elo_rate") or 0)
        except (TypeError, ValueError):
            hz = 0
        if hz in self.ELO_RATE_IDS:
            stage("eloquence_sample_rate", hz, 22050)
        language = draft.get("elo_language")
        if isinstance(language, int) and language in DIALECTS:
            stage("eloquence_language", language, 65536)
        return previous

    def _apply_speech_boost(self, percent: int) -> None:
        """Eloquence's loudness boost, saved and applied to the running voice at once."""
        from ..speech import eloquence as _elo
        percent = max(100, min(600, int(percent)))
        self.sr.settings.speech_boost = percent
        _elo.BOOST = percent
        worker = getattr(self.sr.speech, "worker", None)
        if callable(getattr(worker, "set_boost", None)):
            worker.set_boost(percent)

    def _apply_audio_mix_draft(self, draft: dict) -> str:
        from ..core.audio_mix import DUCK_MODES, DUCK_WORDS, SPLIT_MODES, SPLIT_WORDS
        st = self.sr.settings
        words = []
        duck = draft.get("duck_mode")
        if duck in DUCK_MODES and duck != getattr(st, "audio_ducking_mode", "off"):
            st.audio_ducking_mode = duck
            words.append(DUCK_WORDS[duck])
        split = draft.get("split_mode")
        if split in SPLIT_MODES and split != getattr(st, "sound_split", "off"):
            st.sound_split = split
            words.append(SPLIT_WORDS[split])
        if "output_device" in draft:
            device = draft.get("output_device") or ""
            if device != getattr(st, "output_device", ""):
                st.output_device = device
                self._apply_output_device()
                words.append("Speech moved to your chosen sound card." if device
                             else "Speech back on the system default sound card.")
        if words:
            self._apply_audio_mix()
        return " ".join(words)

    def _apply_output_device(self) -> None:
        """Point the natural voices and Africa-TTS at the chosen card, then rebuild speech so open outputs reopen
        there. Eloquence still plays to the Windows default for now (that routing comes in a later version)."""
        from .wave_out import set_preferred_output_device, resolve_output_index, preferred_output_device, WAVE_MAPPER
        set_preferred_output_device(getattr(self.sr.settings, "output_device", ""))
        try:
            name = preferred_output_device()
            idx = resolve_output_index(name)
            self.log(f"output device: chose '{name}' -> winmm index {idx if idx != WAVE_MAPPER else 'default'}")
        except Exception:
            pass
        try:
            self._restart_speech(reason="output device changed")
        except Exception:
            self.log("output device: speech restart failed")

    def _cycle_audio_ducking(self) -> str:
        from ..core.audio_mix import DUCK_MODES, DUCK_WORDS, next_mode
        st = self.sr.settings
        st.audio_ducking_mode = next_mode(DUCK_MODES, getattr(st, "audio_ducking_mode", "off"))
        self._apply_audio_mix()
        self._save_settings_soon()
        if getattr(self, "_audio_mix", None) is None:
            return "Audio ducking is not available on this computer."
        return DUCK_WORDS[st.audio_ducking_mode]

    def _cycle_sound_split(self) -> str:
        from ..core.audio_mix import SPLIT_MODES, SPLIT_WORDS, next_mode
        st = self.sr.settings
        st.sound_split = next_mode(SPLIT_MODES, getattr(st, "sound_split", "off"))
        self._apply_audio_mix()
        self._save_settings_soon()
        if getattr(self, "_audio_mix", None) is None:
            return "Sound split is not available on this computer."
        return SPLIT_WORDS[st.sound_split]

    # ------------------------------------------------------------------ web: live regions, lines, drag and drop
    def _cycle_live_regions(self) -> str:
        from ..core.web_tools import LIVE_MODES, LIVE_WORDS
        from ..core.audio_mix import next_mode
        st = self.sr.settings
        st.live_regions = next_mode(LIVE_MODES, getattr(st, "live_regions", "all"))
        self._save_settings_soon()
        return LIVE_WORDS[st.live_regions]

    def _cycle_smart_navigation(self) -> str:
        from ..reading import browse_buffer
        from ..core.audio_mix import next_mode
        st = self.sr.settings
        st.smart_navigation = next_mode(browse_buffer.SMART_NAV_MODES, getattr(st, "smart_navigation", "text"))
        browse_buffer.SMART_NAV["mode"] = st.smart_navigation
        self._save_settings_soon()
        b = self.buffer
        if b is not None and b.items:
            browse_buffer.group_lines(b.items, int(getattr(st, "browse_line_length", 100) or 0))
        return browse_buffer.SMART_NAV_WORDS[st.smart_navigation]

    def _drag_and_drop(self) -> str:
        """Mark then drag two visible items from the same current web snapshot."""
        from ..core.web_tools import item_point
        from .winevents import foreground_window
        from . import mouse
        hwnd, buffer = foreground_window(), self.buffer
        item = buffer.current if self.mode == "browse" and buffer is not None else None
        point = item_point(item.rect) if item is not None and item.key and not item.protected else None
        if (not hwnd or not point or self._focus_state()[0] or self._browser_transition_active()
                or not self._keyboard_focus_is_current() or getattr(self, "_mouse_held", set())
                or not mouse.pointer_target_is_safe(hwnd, point)):
            self._drag_source = None
            return "Drag canceled. Move to a visible, unprotected item in the current web page."
        picked = getattr(self, "_drag_source", None)
        if picked is None:
            self._drag_source = (hwnd, buffer, item, point, time.monotonic())
            return f"Marked {item.speech()}. Move to the destination and press again. Escape cancels."
        self._drag_source = None
        old_window, old_buffer, source, start, marked = picked
        if (old_window != hwnd or old_buffer is not buffer or time.monotonic() - marked > 60
                or not any(entry is source for entry in buffer.items)
                or source.protected or item_point(source.rect) != start
                or start == point or not mouse.pointer_target_is_safe(hwnd, start)):
            return "Drag canceled. Mark the source again in the current page."
        lock = getattr(self, "_drag_lock", None)
        if lock is None:
            lock = self._drag_lock = threading.Lock()
        if not lock.acquire(blocking=False):
            return "A drag is already in progress."
        epoch = getattr(self, "_key_event_sequence", 0)
        def current():
            return (not self._stop.is_set() and foreground_window() == hwnd
                    and self.mode == "browse" and self.buffer is buffer and buffer.current is item
                    and not self._focus_state()[0] and not self._browser_transition_active()
                    and getattr(self, "_key_event_sequence", 0) == epoch
                    and not getattr(self, "_mouse_held", set())
                    and any(entry is source for entry in buffer.items)
                    and not source.protected and not item.protected
                    and item_point(source.rect) == start and item_point(item.rect) == point)
        def run():
            try:
                # Resolve the live elements on a separate COM thread before pressing any mouse button.
                from .uia_adapter import UIAReader
                reader = UIAReader()
                doc, focused = reader.web_document_for_focus()
                if (not current() or not doc or not focused or focused.CurrentIsPassword
                        or buffer.doc_key != reader.runtime_key(doc) + "|" + (doc.CurrentName or "")
                        or not self._drag_target_matches(reader, start, source.key)
                        or not self._drag_target_matches(reader, point, item.key)):
                    self.say("Drag canceled. The page controls could not be verified.")
                    return
                self._drag_now(hwnd, start, point, current)
            except Exception:
                self.say("Drag canceled. The page controls could not be verified.")
            finally:
                lock.release()
        try:
            threading.Thread(target=run, name="kasa-drag", daemon=True).start()
        except Exception:
            lock.release()
            return "Could not start the drag."
        return "Dragging. Check the destination after the command completes."

    @staticmethod
    def _drag_target_matches(reader, point, key) -> bool:
        if not key:
            return False
        hit = reader.element_at_point(*point)
        for _ in range(6):
            if not hit or hit.CurrentIsPassword or hit.CurrentIsOffscreen:
                return False
            if reader.runtime_key(hit) == key:
                return True
            hit = reader._uia.ControlViewWalker.GetParentElement(hit)
        return False

    def _drag_now(self, hwnd, start, end, current) -> None:
        import ctypes
        from . import mouse
        from .winevents import foreground_window
        pressed = completed = False
        u32 = None
        try:
            if not current() or not mouse.pointer_target_is_safe(hwnd, start) or not mouse.pointer_target_is_safe(hwnd, end):
                return
            u32 = ctypes.WinDLL("user32")
            if not mouse.move(*start):
                return
            time.sleep(0.05)
            if not current() or not mouse.pointer_target_is_safe(hwnd, start):
                return
            u32.mouse_event(0x0002, 0, 0, 0, 0)
            pressed = True
            for step in range(1, 13):
                point = (start[0] + (end[0] - start[0]) * step // 12,
                         start[1] + (end[1] - start[1]) * step // 12)
                if not current() or not mouse.point_in_foreground_window(hwnd, point) or not mouse.move(*point):
                    return
                time.sleep(0.025)
            completed = current() and mouse.point_in_foreground_window(hwnd, end)
        except Exception:
            self.log("drag and drop failed")
        finally:
            if pressed and u32 is not None:
                try:
                    if not completed and foreground_window() == hwnd and self.hook is not None:
                        self.hook.send_key(0x1B)  # best effort to cancel a native drag before releasing
                finally:
                    u32.mouse_event(0x0004, 0, 0, 0, 0)
            self.say("Drag sent. Check the result in the application." if completed else
                     "Drag stopped. Check the application before continuing.", SpeechPriority.DIRECT_REQUEST)

    def _cycle_speech_mode(self) -> str:
        mode = self.sr.speech.cycle_speech_mode()
        words = {"talk": "Speech mode talk.", "on demand": "Speech mode on demand: Kasa speaks only when you ask.",
                 "off": "Speech mode off."}[mode]
        self.sr.speech.speak(words, priority=SpeechPriority.DIRECT_REQUEST, force=True)
        return ""

    def _elevation_watch(self) -> None:
        """Without uiAccess, Kasa cannot read a window that runs as administrator (many installers, the User
        Account Control prompt). Instead of going silent so it seems Kasa stopped, say so once per window, so
        the person knows to use NVDA or JAWS for that one (owner, 23 December: Reaper's installer)."""
        if getattr(self, "_has_ui_access", False):
            return
        said = set()
        last = 0
        while not self._stop.is_set():
            try:
                if self.sr.settings.announce_admin_windows:
                    from .winevents import foreground_window
                    hwnd = foreground_window()
                    if hwnd and hwnd != last:
                        last = hwnd
                        if hwnd not in said and self._window_runs_as_admin(hwnd):
                            said.add(hwnd)
                            if len(said) > 64:
                                said = {hwnd}
                            self.say("This window is running as administrator, so Kasa cannot read it. Some "
                                     "installers and the User Account Control prompt run this way. NVDA or JAWS "
                                     "can read it.", SpeechPriority.DIRECT_REQUEST)
            except Exception:
                self.log("elevation check failed:\n" + traceback.format_exc())
            self._stop.wait(1.2)

    @staticmethod
    def _window_runs_as_admin(hwnd: int) -> bool:  # pragma: no cover - Windows only
        """True only when Kasa is sure the window's process runs higher than Kasa (elevated). Any doubt -> False,
        so Kasa never calls an ordinary window an administrator one."""
        import ctypes
        from ctypes import wintypes
        u32, k32, adv = ctypes.windll.user32, ctypes.windll.kernel32, ctypes.windll.advapi32
        pid = wintypes.DWORD()
        u32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
        if not pid.value or pid.value == k32.GetCurrentProcessId():
            return False
        PROCESS_QUERY_LIMITED_INFORMATION, TOKEN_QUERY, TokenElevation = 0x1000, 0x0008, 20
        k32.OpenProcess.restype = wintypes.HANDLE
        h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
        if not h:
            return False  # cannot even open it for a limited query: do not guess
        token = wintypes.HANDLE()
        elevated = False
        try:
            if adv.OpenProcessToken(h, TOKEN_QUERY, ctypes.byref(token)):
                val, ret = wintypes.DWORD(), wintypes.DWORD()
                if adv.GetTokenInformation(token, TokenElevation, ctypes.byref(val), 4, ctypes.byref(ret)):
                    elevated = bool(val.value)
                k32.CloseHandle(token)
        finally:
            k32.CloseHandle(h)
        return elevated

    def _other_reader_watch(self) -> None:
        """NVDA, JAWS or Narrator running: Kasa sleeps (no speech, every key to that screen reader) and wakes
        when it closes, saying so each time."""
        from ..core.other_readers import ReaderWatch
        watch = ReaderWatch()
        tracker = getattr(getattr(self, "hook", None), "tracker", None)
        if tracker is not None:
            tracker.standby = lambda: getattr(self, "_other_reader", None) is not None
        while not self._stop.is_set():
            try:
                if getattr(self.sr.settings, "sleep_for_other_readers", True):
                    names = _process_names()
                else:
                    names = ()
                said = watch.update(names)
            except Exception:
                self.log("other screen reader check failed:\n" + traceback.format_exc())
                said = None
            if said:
                if watch.reader is not None:
                    self.log(f"other screen reader running: {watch.reader}; Kasa sleeps")
                    self.sr.speech.stop(clear_pending=True)
                    self.sr.speech.speak(said, priority=SpeechPriority.URGENT_ALERT, force=True)
                    self._release_mouse_buttons()
                    if self.mode in ("browse", "focus", "explore", "elements", "pick", "math"):
                        self._close_transient_mode("another screen reader")
                        self.mode = "app"
                    self._other_reader = watch.reader
                    self.sr.speech.asleep = True
                else:
                    self.log("other screen reader closed; Kasa wakes")
                    self._other_reader = None
                    if tracker is not None:
                        tracker.wake()
                    node = self._focus_node()
                    app = ((node.app_name if node else "") or "").casefold()
                    self.sr.speech.asleep = app in getattr(self, "_sleep_apps", ())
                    self.sr.speech.speak(said, priority=SpeechPriority.URGENT_ALERT, force=True)
            self._stop.wait(2.0)

    def _on_progress(self, pid: int, percent: float, bar_id: str) -> None:
        """A progress bar's value changed, even one that never takes focus (an installer, a download)."""
        if not (self.sr.settings.progress_beeps or self.sr.settings.progress_speak):
            return
        self._report_progress(bar_id, f"{percent:.0f}%", None)

    def _report_progress(self, bar_id: str, value: str, app) -> None:
        s = self.sr.settings
        with self._progress_lock:
            actions = self._progress.update(bar_id, value, beep=s.progress_beeps, speak=s.progress_speak)
        for kind, payload in actions:
            if kind == "beep":
                try:
                    from ..speech.earcons import play
                    play(f"progress{payload}")
                except Exception:
                    pass
            else:
                self.say(str(payload), SpeechPriority.DIRECT_REQUEST, app=app)

    def _sleep_mode_toggle(self) -> str:
        node = self._focus_node()
        app = (node.app_name if node else "").casefold()
        if not app:
            return "No program in front."
        sleepers = getattr(self, "_sleep_apps", set())
        self._sleep_apps = sleepers
        if app in sleepers:
            sleepers.discard(app)
            self.sr.speech.asleep = False
            words = f"Sleep mode off for {node.app_name}."
        else:
            sleepers.add(app)
            self._release_mouse_buttons()
            self.sr.speech.asleep = True
            if self.mode in ("browse", "focus", "explore", "elements", "pick", "math"):
                self._close_transient_mode("sleep mode")
                self.mode = "app"
            words = f"Sleep mode on for {node.app_name}. Kasa is quiet here until you press the same keys again."
        self.sr.speech.speak(words, priority=SpeechPriority.DIRECT_REQUEST, force=True)
        return ""

    _MAGNIFIER_KEYS = {"zoom in": [0x5B, 0xBB], "zoom out": [0x5B, 0xBD], "colours": [0x5B, 0x11, 0x43],
                       "overview": [0x11, 0x12, 0x20], "left": [0x11, 0x12, 0x25], "right": [0x11, 0x12, 0x27],
                       "up": [0x11, 0x12, 0x26], "down": [0x11, 0x12, 0x28]}

    def _magnifier(self, what: str) -> str:
        """Windows' own Magnifier, driven with its keys: Windows+Plus starts it and zooms in, Windows+Escape
        closes it, Control+Alt+arrows pan, Windows+Control+C switches colour filters."""
        if self.hook is None:
            return "Kasa's keyboard is not ready yet."
        running = _process_running("magnify.exe")
        if what == "toggle":
            self.hook.send_chord([0x5B, 0x1B] if running else [0x5B, 0xBB])
            return "Magnifier off." if running else "Magnifier on."
        if not running and what not in ("zoom in", "colours"):
            return "Magnifier is off. Press the magnifier keys to start it."
        if what.startswith("edge "):
            # Windows Magnifier has no edge key: pan in that direction until the edge (it stops there).
            keys = self._MAGNIFIER_KEYS[what[5:]]
            for _ in range(60):
                self.hook.send_chord(keys)
            return {"left": "Left edge.", "right": "Right edge.", "up": "Top edge.", "down": "Bottom edge."}[what[5:]]
        self.hook.send_chord(self._MAGNIFIER_KEYS[what])
        return {"zoom in": "Zoom in.", "zoom out": "Zoom out.", "colours": "Colour filter changed.",
                "overview": "Screen overview."}.get(what, "")

    def _sync_view(self) -> str:
        """Kasa+M: bring Windows Magnifier (it follows the pointer) and the braille display to the item Kasa is
        on: the browse cursor on a page, the focus elsewhere."""
        from ..core.web_tools import item_point
        from .winevents import foreground_window
        from . import mouse
        hwnd = foreground_window()
        if (not hwnd or not self._keyboard_focus_is_current() or self._focus_state()[0]
                or self._browser_transition_active() or getattr(self, "_mouse_held", set())):
            return "Cannot synchronize to the current control safely."
        buffer = self.buffer
        item = buffer.current if self.mode in ("browse", "focus") and buffer is not None else None
        node = None
        if item is not None:
            if item.protected:
                return "Protected input."
            point, words = item_point(item.rect), item.speech()
        else:
            node = self._focus_node()
            if node is None or node.is_protected or node.bounds is None:
                return "Nothing on screen to show."
            bounds = node.bounds
            point = bounds.center if bounds.width > 0 and bounds.height > 0 else None
            words = node.to_summary()
        def current():
            return (foreground_window() == hwnd and self._keyboard_focus_is_current()
                    and not self._focus_state()[0] and not self._browser_transition_active()
                    and not getattr(self, "_mouse_held", set())
                    and (self.buffer is buffer and buffer.current is item if item is not None
                         else self._focus_node() is node))
        if point is None or not current() or not mouse.pointer_target_is_safe(hwnd, point):
            return "The control is not visible in the current window."
        if not current() or not mouse.move(*point):
            return "Windows could not move the pointer."
        if current() and words:
            self._braille_follow(words)
        return ("Pointer moved to " + (words or "the item") + "."
                + (" Magnifier can follow the pointer." if _process_running("magnify.exe") else ""))

    def _release_mouse_buttons(self) -> None:
        for button in list(getattr(self, "_mouse_held", ())):
            try:
                self._mouse_lock(button)
            except Exception:
                pass

    def _mouse_lock(self, button: str) -> str:
        with self._recovery_sensitive():
            from .system_tools import mouse_button
            held = getattr(self, "_mouse_held", set())
            self._mouse_held = held
            if button in held:
                mouse_button(button, False)
                held.discard(button)
                return f"{button.capitalize()} mouse button released."
            mouse_button(button, True)
            held.add(button)
            return f"{button.capitalize()} mouse button held down. Press the same keys again to let go."

    def _save_profile_settings(self) -> str:
        self.sr.__dict__.pop("_classic_temp_rate_base", None)
        self._save_settings_soon()
        return "Kasa settings saved."

    def _profile_time_date(self) -> str:
        from datetime import datetime
        from ..core.status import describe_time
        now = datetime.now()
        double = getattr(self, "_profile_clock_double", None)
        if double if double is not None else self._twice("profile_time_date"):
            return now.strftime("%A, %d %B %Y")
        return describe_time(now).split(",")[0]

    def _profile_battery(self) -> str:
        from ..core.status import describe_battery, read_battery, describe_networks, read_networks
        battery = describe_battery(read_battery())
        if self._active_profile() != "classic" or not getattr(self.sr.settings, "classic_network_status", True):
            return battery
        # Windows networking can take seconds during reconnect. No waiting in the input
        # dispatcher, and repeated presses cannot create an unbounded number of queries.
        lock = getattr(self, "_network_report_lock", None)
        if lock is None:
            lock = self._network_report_lock = threading.Lock()
        if not lock.acquire(blocking=False):
            return battery + " Network status is being checked."
        # Queue the battery first; the network result must not cut off its percentage.
        self.say(battery, SpeechPriority.DIRECT_REQUEST)
        def worker():
            try:
                networks = describe_networks(read_networks())
                if (self._active_profile() == "classic" and not self._stop.is_set()
                        and getattr(self.sr.settings, "classic_network_status", True)):
                    self.sr.speech.speak(networks, priority=SpeechPriority.DIRECT_REQUEST, after=True)
            finally:
                lock.release()
        threading.Thread(target=worker, daemon=True, name="kasa-network-status").start()
        return ""

    def _classic_table_command(self, cmd: str) -> str:
        """Contextual JAWS-style commands on Kasa's read-only web buffer."""
        b = self.buffer
        if self.mode != "browse" or b is None or self._focus_state()[0]:
            return "Not in a table."
        here = b.table_context(header=True)
        if here is None:
            return "Not in a table."
        table, row, col = here
        cells = b._cells(table)
        if cmd.startswith("table_move_"):
            direction = cmd.rsplit("_", 1)[1]
            item, words = b.table_axis(direction in ("left", "right"), -1 if direction in ("left", "up") else 1)
            if item is not None:
                self._browse_caret(b).place(b.index, 0)
                self._request("scroll", item)
            return words
        if cmd in ("table_read_row", "table_read_column"):
            return ". ".join(b.row_or_column(cmd.endswith("column"))) or "Empty."
        if cmd == "table_select":
            span = b.table_span()
            if span is None:
                return "Not in a table."
            first, last = span
            caret = self._browse_caret(b)
            caret.select_marked((first, 0), (last, len(b.items[last].speech())))
            b.index, self._char_pos = caret.pos
            return "Table selected. Press Control+C to copy."
        from .winevents import foreground_window
        hwnd, epoch = foreground_window(), getattr(self, "_browse_epoch", 0)
        def move(target):
            b.index = cells[target]
            self._browse_caret(b).place(b.index, 0)
            self._request("scroll", b.current)
            return f"Row {target[0]+1}, column {target[1]+1}. {b._cell_text(b.index)}"
        if cmd == "table_return":
            saved = getattr(self, "_classic_table_previous", None)
            if saved is None or saved[:4] != (b, hwnd, epoch, table) or saved[4] not in cells:
                return "No previous jump in this table."
            self._classic_table_previous = None
            return move(saved[4])
        if cmd == "table_jump":
            from ..core.histories import PickList
            def choose(target):
                if (self.buffer is not b or foreground_window() != hwnd
                        or getattr(self, "_browse_epoch", 0) != epoch or self._focus_state()[0]):
                    return "The table changed. Open the cell list again."
                self._classic_table_previous = (b, hwnd, epoch, table, (row,col))
                return move(target)
            def label(target):
                return f"Row {target[0]+1}, column {target[1]+1}. {b._cell_text(cells[target])}"
            pick = PickList("Jump to table cell", sorted(cells), label, choose,
                            help_text="Use arrows to find a cell, Enter to move, Escape to cancel.")
            pick.pos = pick.entries.index((row,col))
            return self._open_pick(pick)
        return "Unknown table command."

    def _profile_table_move(self, row, col) -> str:
        b = self.buffer
        if self.mode not in ("browse", "focus") or b is None:
            return self._office_table_request({(-1, 0): "up", (1, 0): "down", (0, -1): "left", (0, 1): "right"}[(row, col)])
        item, text = b.move_cell(row, col)
        if item is not None:
            self._request("scroll", item)
        return text

    def _profile_table_cell(self, which: str) -> str:
        b = self.buffer
        if self.mode not in ("browse", "focus") or b is None or b.current is None or b.current.cell is None:
            return self._office_table_request(which)
        table, row, col = b.current.cell
        cells = b._cells(table)
        if which != "current":
            row, col = min(cells) if which == "first" else max(cells)
            b.index = cells[(row, col)]
            self._request("scroll", b.current)
        return f"row {row+1}, column {col+1}. {b._cell_text(b.index)}"

    def _profile_table_jump(self, backwards: bool) -> str:
        if self.mode not in ("browse", "focus") or self.buffer is None:
            return "Not in a document."
        item, text = self.buffer.quick_nav("t", backwards=backwards)
        if item is not None:
            self._request("scroll", item)
        return text

    def _table_edge(self, which: str) -> str:
        b = self.buffer
        if self.mode not in ("browse", "focus") or b is None or not b.items:
            return self._office_table_request(which)
        item, text = b.cell_edge(which)
        if item is not None:
            self._request("scroll", item)
        return text

    def _table_line(self, column: bool, from_here: bool) -> str:
        b = self.buffer
        if self.mode not in ("browse", "focus") or b is None or b.current is None or b.current.cell is None:
            return self._office_table_request(("from " if from_here else "read ") + ("column" if column else "row"))
        cells = b.row_or_column(column, from_here=from_here)
        return ". ".join(c for c in cells if c) or "Empty."

    def _browse_jump(self, kind: str, last: bool) -> str:
        b = self.buffer
        if self.mode not in ("browse", "focus") or b is None or not b.items:
            return "This works on web pages."
        item, text = b.jump_to(kind, last)
        if item is not None:
            if self.mode == "focus":
                self.mode = "browse"
                self._typing_field = False
                self._announce_input_mode(False, explicit=True)
            self._browse_caret(b).place(b.index, 0)
            self._char_pos = 0
            self._request("scroll", item)
        return text

    def _ring_steps(self, command: str) -> str:
        handler = self.sr.input_manager._handlers.get(command)
        said = ""
        for _ in range(5):
            said = handler() if handler else ""
        return said

    def _navigator_flat(self, reader, forward: bool) -> None:
        self._navigator_start(reader)
        el = getattr(self, "_explore_el", None)
        if el is None:
            self.say("Nothing to explore.", SpeechPriority.KEYBOARD_NAV)
            return
        target = reader.explore_flat(el, forward)
        if target is None:
            self.say("No next object." if forward else "No previous object.", SpeechPriority.KEYBOARD_NAV)
            return
        self._explore_el = target
        self._navigator_review_mode = "object"
        self._navigator_fallback = None
        self.say(reader.describe(target), SpeechPriority.KEYBOARD_NAV)

    def _navigator_start(self, reader) -> None:
        """Keep the navigator independent of focus, but discard stale objects after a real focus change."""
        try:
            focus = reader.focused_element()
            key = reader.runtime_key(focus) if focus is not None else None
        except Exception:
            focus, key = None, None
        current = getattr(self, "_explore_el", None)
        try:
            current_key = reader.runtime_key(current) if current is not None else None
        except Exception:
            current, current_key = None, None
        if self.mode != "explore" and (focus is None or current is None or key != getattr(self, "_navigator_from", None)):
            if focus is None:
                self._explore_el = None
                self._navigator_fallback = None
            elif current is None or current_key != key:
                self._explore_el = focus
                self._navigator_fallback = None
                self._navigator_review_mode = "auto"
        self._navigator_from = key

    def _navigator_to_focus(self, reader) -> None:
        self._explore_el = reader.focused_element()
        self._navigator_from = reader.runtime_key(self._explore_el) if self._explore_el is not None else None
        self._navigator_fallback = None
        self._navigator_review_mode = "auto"
        self._screen_review = self._screen_review_token = None
        reader.reset_review_position()
        self.say(reader.describe(self._explore_el) if self._explore_el is not None else "No focus.",
                 SpeechPriority.DIRECT_REQUEST)

    def _mouse_to_navigator(self, reader) -> None:
        from . import mouse
        if self._screen_review_active():
            view = self._screen_review_current()
            point = view.buffer.current.handle if view else None
            if point and mouse.on_screen(point):
                self.say("Could not move the mouse." if mouse.move(*point) is False else "Mouse moved to recognized line.", SpeechPriority.DIRECT_REQUEST)
            else:
                self.say("No current screen review mouse target.", SpeechPriority.DIRECT_REQUEST)
            return
        self._navigator_start(reader)
        if self._review_uses_buffer():
            item = self.buffer.current
            el = item.handle if item is not None and self.mode == "browse" else None
            if el is None:
                self.say("The document review position has no visible mouse target.", SpeechPriority.DIRECT_REQUEST)
                return
        else:
            el = getattr(self, "_explore_el", None)
            route = getattr(reader, "review_point", None)
            point = route(el) if route is not None and el is not None else None
            if point is not None and mouse.on_screen(point):
                self.say("Could not move the mouse." if mouse.move(*point) is False else "Mouse moved.",
                         SpeechPriority.DIRECT_REQUEST)
                return
        self.say(self._click_object(reader, el, "left", 0) if el is not None else "No navigator object.",
                 SpeechPriority.DIRECT_REQUEST)

    def _navigator_mouse(self, reader) -> None:
        from . import mouse
        el = reader.element_at_point(*mouse.position())
        if el is None:
            self.say("Nothing under the mouse.", SpeechPriority.DIRECT_REQUEST)
            return
        self._navigator_start(reader)
        self._explore_el = el
        self._navigator_review_mode = "object"
        self._navigator_fallback = None
        self.say(reader.describe(el), SpeechPriority.DIRECT_REQUEST)

    def _navigator_focus(self, reader) -> None:
        self._navigator_start(reader)
        el = getattr(self, "_explore_el", None)
        if el is None:
            self.say("No object to move to.", SpeechPriority.DIRECT_REQUEST)
            return
        key = reader.runtime_key(el)
        if self._twice("navigator_focus:" + str(key)):
            words = ("Caret moved to the review position." if reader.route_caret_to_review(el)
                     else "This object does not expose a movable review caret.")
        else:
            words = "Focus moved." if reader.set_focus_to(el) else "This object cannot take focus."
        self.say(words, SpeechPriority.DIRECT_REQUEST)

    def _classic_cursor_type(self) -> str:
        if self.mode == "explore" and getattr(self, "_classic_touch", False):
            return "Touch-style cursor."
        return "Review cursor." if self.mode == "explore" else "Virtual cursor." if self.mode == "browse" else "PC cursor."

    def _classic_pc_to_review(self, reader) -> None:
        self._navigator_start(reader)
        el = getattr(self, "_explore_el", None)
        if el is None:
            self.say("No review object.", SpeechPriority.DIRECT_REQUEST)
        elif reader.set_focus_to(el):
            self._navigator_from = reader.runtime_key(el)
            self.say("PC cursor routed to the review object.", SpeechPriority.DIRECT_REQUEST)
        else:
            self.say("The review object cannot take focus.", SpeechPriority.DIRECT_REQUEST)

    def _classic_review_to_pc(self, reader) -> None:
        el = reader.focused_element()
        if el is None:
            self.say("No focus.", SpeechPriority.DIRECT_REQUEST)
            return
        self._explore_el, self._navigator_from = el, reader.runtime_key(el)
        self._navigator_fallback = None
        reader.reset_review_position()
        self.say(self._click_object(reader, el, "left", 0), SpeechPriority.DIRECT_REQUEST)

    def _navigator_key(self, reader, key: str) -> None:
        """Navigate objects without turning on the modal object explorer or moving system focus."""
        self._navigator_start(reader)
        if getattr(self, "_explore_el", None) is None:
            self.say("Nothing to explore.", SpeechPriority.DIRECT_REQUEST)
            return
        if key in ("up", "down", "left", "right"):
            self._navigator_review_mode = "object"
        self._explore_key(reader, key)

    def _review_location(self) -> str:
        if self._screen_review_active():
            view = self._screen_review_current()
            if view is None:
                return "No current screen review position."
            line, char = view.caret.pos
            return f"Screen review, line {line + 1} of {len(view.buffer.items)}, character {char + 1}."
        return self._reader_info("review caret")

    def _screen_review_active(self) -> bool:
        return self._active_profile() == "navigator" and getattr(self, "_navigator_review_mode", "auto") == "screen"

    def _screen_review_current(self):
        from ..vision_comm.windows_ocr import foreground_window_rect
        view = getattr(self, "_screen_review", None)
        try:
            if (view is not None and view.token is getattr(self, "_screen_review_token", None)
                    and not self._focus_state()[0] and self._keyboard_focus_is_current()
                    and foreground_window_rect() == view.target):
                return view
        except Exception:
            pass
        self._screen_review = None
        return None

    def _capture_screen_review(self, token, target, received) -> None:
        from ..vision_comm.windows_ocr import foreground_window_rect
        from ..reading.screen_review import ScreenReview
        def valid():
            return (self._screen_review_active() and token is getattr(self, "_screen_review_token", None)
                    and not self._focus_state()[0] and self._keyboard_focus_is_current()
                    and foreground_window_rect() == target)
        try:
            if not valid():
                return
            _, x, y, w, h = target
            lines = self._get_ocr().recognize(x, y, w, h)
            if not valid():
                return
            if getattr(self, "_key_event_sequence", 0) != received:
                return  # do not interrupt newer input with delayed OCR output
            if not lines:
                self.say("No visible text found for screen review.", SpeechPriority.KEYBOARD_NAV)
                return
            self._screen_review = ScreenReview(target, lines, token=token)
            self.say(f"Screen review ready, {len(lines)} recognized lines. {lines[0].text[:200]}", SpeechPriority.KEYBOARD_NAV)
        except Exception:
            self.log("screen review failed:\n" + traceback.format_exc())
            if token is getattr(self, "_screen_review_token", None) and self._screen_review_active():
                self.say("Screen review recognition failed.", SpeechPriority.KEYBOARD_NAV)

    def _screen_review_range(self, view, operation) -> str:
        c = view.caret
        if operation == "mark":
            view.mark, view.selected = c.pos, None
            return "Start marked."
        if operation in ("selection_start", "selection_end"):
            if c.move_to_selection_edge(operation == "selection_end") is None:
                return "Nothing selected."
        elif view.mark is None:
            return "No start marked in screen review."
        elif operation == "marked_start":
            c.place(*view.mark)
            view.selected = None
        else:
            if view.selected == (c.pos, c.anchor) and c.selecting:
                return self._copy_text(c.selected_text())
            c.select_marked(view.mark, c.pos)
            view.selected = (c.pos, c.anchor)
            view.buffer.index = c.pos[0]
            from ..core.typing_echo import describe_selection
            return (describe_selection(None, c.selected_text(), False) or "Nothing selected.") + " Press again to copy."
        view.buffer.index = c.pos[0]
        return view.current("char")

    def _navigator_switch_review(self, step: int) -> str:
        """Switch between object, virtual document and local screen-text review."""
        available = ["object"]
        if self.mode in ("browse", "ocr") and self.buffer is not None and self.buffer.items:
            available.append("document")
        current = getattr(self, "_navigator_review_mode", "auto")
        if current not in available and current != "screen":
            current = available[-1]
        available.append("screen")
        target = available.index(current) + step
        if not 0 <= target < len(available):
            return ("No next review mode." if step > 0 else "No previous review mode.")
        chosen = available[target]
        if chosen == "screen":
            from ..vision_comm.windows_ocr import foreground_window_rect
            if self._focus_state()[0] or not self._keyboard_focus_is_current():
                return "Screen review unavailable in protected or changing input."
            try:
                screen = foreground_window_rect()
                if not screen[0] or screen[3] <= 0 or screen[4] <= 0:
                    return "Screen review unavailable."
            except Exception:
                return "Screen review unavailable."
            self._navigator_review_mode = "screen"
            self._screen_review = None
            token = self._screen_review_token = object()
            threading.Thread(target=self._capture_screen_review,
                             args=(token, screen, getattr(self, "_key_event_sequence", 0)),
                             name="kasa-screen-review", daemon=True).start()
            return "Screen review, recognizing visible text locally."
        self._screen_review = self._screen_review_token = None
        self._navigator_review_mode = chosen
        return chosen.capitalize() + " review."

    def _review_uses_buffer(self) -> bool:
        b = self.buffer
        return (self.mode in ("browse", "ocr") and b is not None and bool(b.items)
                and not (self._active_profile() == "navigator" and getattr(self, "_navigator_review_mode", "auto") in ("object", "screen")))

    def _read_window(self, reader) -> None:
        """Read the window from the top: a page reads all from its start, a dialog reads its text."""
        title = self._read_window_title()
        if self.mode == "browse" and self.buffer is not None and self.buffer.items:
            self.buffer.index = 0
            self.say(title, SpeechPriority.DIRECT_REQUEST)
            self._say_all_request()
            return
        text = reader.dialog_text(max_lines=60)
        self.say(". ".join(p for p in (title, text) if p) or "Nothing more to read in this window.",
                 SpeechPriority.DIRECT_REQUEST)

    def _read_clipboard(self) -> str:
        text = (get_clipboard_text() or "").strip()
        if not text:
            return "Clipboard is empty, or holds no text."
        if len(text) > 600:
            return f"{text[:600]}. And {len(text) - 600} more characters."
        return text

    def _view_clipboard(self) -> str:
        """JAWS Insert+Space C: the clipboard text in the review viewer, line by line."""
        text = (get_clipboard_text() or "").strip()
        if not text:
            return "Clipboard is empty, or holds no text."
        from ..reading.browse_buffer import wrap_line
        lines = [part for line in text.splitlines() if line.strip() for part in wrap_line(line, 100)]
        self._show_lines("Clipboard", lines[:2000], newest_first=False)
        return ""

    def _copy_last_spoken(self) -> str:
        last = getattr(self.sr.speech, "last_spoken", None)
        if last is None or not last.original_text:
            return "Nothing spoken yet."
        return "Copied what Kasa said." if set_clipboard_text(last.original_text) else "Could not copy."

    def _refresh_browse(self) -> str:
        if self.mode not in ("browse", "focus"):
            if self._active_profile() == "classic":
                self._request("refresh_focus")
                return "Refreshing the current window."
            return "Refresh works on web pages in browse mode."
        self._request("refresh")
        return "Refreshing the page view."

    def _elements_of(self, kind: str) -> str:
        said = self._elements_request()
        if self.mode != "elements":
            return said
        return self._elements.switch(kind) + ". Up and Down to move, Enter to go, Escape to close."

    def _pc_cursor(self) -> str:
        if self.mode in ("explore", "math"):
            self._close_transient_mode("pc cursor")
        if self.mode == "focus" and self.buffer is not None:
            self.mode = "browse"
            self._typing_field = False
            self.buffer.manual_focus_profile = None
            self._announce_input_mode(False, explicit=True)
            self._request("rebuild_sync")
            return ""
        handler = self.sr.input_manager._handlers.get("say_focus")
        return "Focus. " + (handler() or "") if handler else "Focus."

    def _review_cursor(self) -> str:
        if self.mode == "explore":
            if getattr(self, "_classic_touch", False):
                self._classic_touch = False
                self._classic_review_window = 0
                return "Review cursor on."
            return "Review cursor already on."
        return self._explore_request()

    def _usage_hints_toggle(self) -> str:
        st = self.sr.settings
        st.usage_hints = not st.usage_hints
        self._save_settings_soon()
        return "Usage hints on." if st.usage_hints else "Usage hints off."

    @staticmethod
    def _make_dpi_aware() -> None:
        """Use real screen pixels, so UI Automation, OCR and mouse clicks agree at 125 or 150 percent scaling."""
        import ctypes
        try:
            ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)  # per-monitor aware
        except Exception:
            try:
                ctypes.WinDLL("user32").SetProcessDPIAware()
            except Exception:
                pass

    @staticmethod
    def _set_screen_reader_flag(on: bool) -> bool:
        """Tell Windows a screen reader is running (browsers then expose their full accessibility tree).
        Returns the previous value so it can be restored on exit."""
        import ctypes
        from ctypes import wintypes
        u32 = ctypes.WinDLL("user32")
        prev = wintypes.BOOL()
        u32.SystemParametersInfoW(0x0046, 0, ctypes.byref(prev), 0)  # SPI_GETSCREENREADER
        u32.SystemParametersInfoW(0x0047, 1 if on else 0, None, 0x2)  # SPI_SETSCREENREADER, SPIF_SENDCHANGE
        return bool(prev.value)

    # ---------------------------------------------------------------- watchdog
    def _publish_focus_health(self, gen: int, state: str, reason: str = "") -> None:
        # A retired worker can return after its replacement has started. It must
        # not report a recovery for the replacement generation.
        lock = self.__dict__.setdefault("_focus_health_lock", threading.Lock())
        with lock:
            if gen == getattr(self, "_focus_gen", 0):
                previous = getattr(self, "_focus_health_state", None)
                if previous is None or previous[:3] != (gen, state, reason):
                    self._focus_health_state = (gen, state, reason, time.monotonic())

    def _check_focus_thread(self) -> None:
        from ..core.focus_watch import focus_stuck, RESTART_GAP_S
        if getattr(self, "_stop", None) is not None and self._stop.is_set():
            return
        now = time.monotonic()
        gen = getattr(self, "_focus_gen", 0)
        last_key = getattr(self, "_last_key_time", 0.0)
        last_restart = getattr(self, "_focus_restarted_at", float("-inf"))
        health = self._watch_health()
        budget = health.snapshot().get("focus_worker_budget")
        if budget is not None and budget.state == "failed" and sum(
                w.is_alive() for w in getattr(self, "_retired_focus_workers", ())) < self.MAX_RETIRED_FOCUS_WORKERS:
            health.record("focus_worker_budget", True)
        ready = now - last_restart >= RESTART_GAP_S
        # Report a stall even during the restart cooldown. A repair is not a recovery.
        if focus_stuck(getattr(self, "_focus_busy_since", None), last_key, now, float("-inf")):
            health.record("focus_tracking", False, "stalled")
            if ready:
                self._restart_focus("stuck while keys were pressed")
            return
        status = getattr(self, "_focus_health_state", None)
        current = status if status and status[0] == gen else None
        worker = getattr(self, "_focus_worker", None)
        if worker is not None and not worker.is_alive():
            reason = current[2] if current and current[1] == "failed" else "worker_exited"
            health.record("focus_tracking", False, reason)
            # Retry only when a user is waiting; do not repeatedly restart an
            # unavailable provider while the computer is idle.
            if ready and last_key > max(last_restart, current[3] if current else 0.0):
                self._restart_focus("focus worker exited while keys were pressed")
            return
        if current and current[1] == "failed":
            health.record("focus_tracking", False, current[2])
        elif current and current[1] == "ok":
            health.record("focus_tracking", True)
        # Starting a new worker is not proof it can complete a focus iteration.

    def _check_focus_switch(self) -> None:
        """Leave a slow read-only query behind when the user reaches a different window."""
        from .winevents import foreground_window
        context = getattr(self, "_focus_query_context", None)
        if context is None or self._stop.is_set():
            return
        gen, hwnd, started = context
        current = foreground_window()
        if (not hwnd or not current or current == hwnd
                or gen != getattr(self, "_focus_gen", 0)
                or time.monotonic() - started < 0.35):
            return
        self._restart_focus("foreground changed during slow focus read", expected_query=context)

    def _focus_switch_watch(self) -> None:
        # No UIA calls here. A fast check is independent of the other watchdog work.
        while not self._stop.wait(0.15):
            try:
                self._check_focus_switch()
            except Exception:
                self.log("focus switch watch error:\n" + traceback.format_exc())

    MAX_RETIRED_FOCUS_WORKERS = 2

    def _restart_focus(self, reason: str, *, expected_query=None) -> None:
        """Start a fresh focus thread, with a hard cap on abandoned native calls."""
        from ..core.focus_watch import thread_stack
        lock = self.__dict__.setdefault("_focus_restart_lock", threading.Lock())
        if not lock.acquire(blocking=False):
            return
        try:
            if self._stop.is_set():
                return
            busy = getattr(self, "_focus_busy_since", None)
            stuck_s = time.monotonic() - busy if busy is not None else 0.0
            old = getattr(self, "_focus_worker", None)
            # Both fast window handoffs and slow-watchdog recovery spend the
            # same finite budget. A permanently stuck provider cannot leak
            # another focus/COM thread every ten seconds for the entire day.
            retired_workers = [w for w in getattr(self, "_retired_focus_workers", ()) if w.is_alive()]
            self._retired_focus_workers = retired_workers
            if old is not None and old.is_alive() and len(retired_workers) >= self.MAX_RETIRED_FOCUS_WORKERS:
                self._watch_health().record("focus_worker_budget", False, "retired_workers_busy")
                return
            lock_health = self.__dict__.setdefault("_focus_health_lock", threading.Lock())
            with lock_health:
                if expected_query is not None:
                    from .winevents import foreground_window
                    # Recheck under the lock used to complete the query. Avoid
                    # adding unbounded workers to a permanently stuck provider.
                    retired = getattr(self, "_switch_retired_worker", None)
                    current = foreground_window()
                    if (self._stop.is_set()
                            or getattr(self, "_focus_query_context", None) is not expected_query
                            or expected_query[0] != getattr(self, "_focus_gen", 0)
                            or not current or current == expected_query[1]
                            or (retired is not None and retired.is_alive())):
                        return
                    self._switch_retired_worker = old
                old_id = getattr(self, "_focus_thread_id", None)
                self._focus_restarted_at = time.monotonic()
                self._focus_gen = getattr(self, "_focus_gen", 0) + 1
                gen = self._focus_gen
                self._focus_health_state = (gen, "starting", "", self._focus_restarted_at)
                self._focus_busy_since = None
                self._focus_query_context = None
            if old is not None and old.is_alive():
                retired_workers.append(old)
            self._watch_health().record("focus_worker_budget", True)
            self.log(f"focus tracking restarted ({reason}; step running {stuck_s:.1f}s). The old thread was at:\n"
                     + thread_stack(old_id))
            self._wake.set()
            self._focus_worker = threading.Thread(target=self._focus_watcher, args=(gen,),
                                                  name="kasa-focus", daemon=True)
            if expected_query is not None:
                self._watch_health().record("focus_tracking", False, "slow_provider_window_switch")
            self._focus_worker.start()
            self._watch_health().note_repair("focus_tracking")
        finally:
            lock.release()

    def _watch_health(self):
        from ..core.watchdog import WatchdogHealth
        return self.__dict__.setdefault("_watchdog_health", WatchdogHealth(self.log))

    def _watch_keyboard(self) -> None:
        hook = getattr(self, "hook", None)
        if hook is not None and hook.check_alive():
            self.log(f"keyboard hook was not hearing keys: reinstall requested (repair {hook.repairs}, "
                     f"check by {'keys' if getattr(hook, 'raw_ok', False) else 'any input'})")
            self._watch_health().note_repair("keyboard_hook")

    def _watch_speech(self) -> None:
        # A replacement synthesizer can take several seconds to initialise.
        # Keep the keyboard/focus watchdog independent and allow one check only.
        lock = self.__dict__.setdefault("_speech_watch_lock", threading.Lock())
        if not lock.acquire(blocking=False):
            started = getattr(self, "_speech_watch_started", None)
            if started is not None and time.monotonic() - started >= 15.0:
                self._watch_health().record("speech_engine", False, "health_check_timed_out")
            return
        self._speech_watch_started = time.monotonic()
        def check():
            health = self._watch_health()
            try:
                speech = self.sr.speech
                msg = speech.check_health()
                if msg:
                    self.log(msg)
                    health.note_repair("speech_engine")
                notice = getattr(speech, "fallback_notice", None)
                if notice:
                    speech.fallback_notice = None
                    self.say(notice, SpeechPriority.DIRECT_REQUEST)  # once per stand-in voice (Batch 3C)
                worker = speech.worker
                if getattr(speech, "_recovery_token", None) is not None:
                    if getattr(speech, "_explicit_change", False):
                        # A restart or voice change you asked for (Ctrl+Alt+K) briefly looks like a recovery.
                        # That is not a fault, so it is not logged or reported as one.
                        health.record("speech_engine", True)
                    else:
                        health.record("speech_engine", False, "recovering")
                elif worker is None or not worker.is_healthy():
                    health.record("speech_engine", False, "backend_unavailable")
                elif worker.backend_name == "console" and sys.platform == "win32":
                    health.record("speech_engine", False, "silent_fallback")
                else:
                    health.record("speech_engine", True)
            except Exception as exc:
                health.record("speech_engine", False, type(exc).__name__)
            finally:
                self._speech_watch_started = None
                lock.release()
        try:
            threading.Thread(target=check, name="kasa-speech-watch", daemon=True).start()
        except Exception:
            self._speech_watch_started = None
            lock.release()
            raise

    def _watch_dictionaries(self) -> None:
        reloaded = self.sr.check_dictionaries()
        if reloaded:
            self.say(reloaded, SpeechPriority.DIRECT_REQUEST)

    def _system_status_speak(self, news, source, enabled) -> None:
        if not news or self._stop.is_set() or not enabled or getattr(self, "_other_reader", None) is not None:
            return
        # A rapid reconnect replaces an outdated queued alert, without
        # interrupting unrelated navigation or other notifications.
        lane = "kasa-system-" + source
        self.sr.speech.drop_from(lane)
        self.sr.speech.speak(news, priority=SpeechPriority.DIRECT_REQUEST, app_name=lane)

    def _watch_battery(self) -> None:
        from ..core.status import read_battery
        news = self._battery.update(read_battery())
        self._system_status_speak(news, "power", self.sr.settings.battery_alerts)

    def _power_status_worker(self) -> None:
        # Prime immediately; power changes must not wait for a busy watchdog.
        while not self._stop.is_set():
            self._watch_health().guard("battery", self._watch_battery)
            if self._stop.wait(1.0):
                break

    def _network_status_worker(self) -> None:
        from ..core.status import NetworkWatcher, read_network_snapshot
        def check():
            if not getattr(self.sr.settings, "network_alerts", True):
                self._network_watcher = NetworkWatcher()
                return
            news = self._network_watcher.update(read_network_snapshot())
            self._system_status_speak(news, "network", getattr(self.sr.settings, "network_alerts", True))
        # Windows can take seconds to enumerate profiles. One bounded query
        # at a time, entirely outside the input, focus and watchdog threads.
        while not self._stop.is_set():
            self._watch_health().guard("network_status", check)
            if self._stop.wait(6.0):
                break

    def _watch_places(self) -> None:
        self._remember_place()
        self.places.save()

    def _watch_vdj_install(self) -> None:
        if getattr(self, "_vdj_bridge_state", "") != "close virtualdj":
            return
        lock = self.__dict__.setdefault("_vdj_maintenance_lock", threading.Lock())
        if not lock.acquire(blocking=False):
            return
        def work():
            try:
                if not self._vdj_running():
                    if self._vdj_install_bridge() == "installed":
                        self.say("Kasa Bridge is ready. Open VirtualDJ and Kasa will read it.",
                                 SpeechPriority.BACKGROUND)
            except Exception as exc:
                self._watch_health().record("virtualdj_install", False, type(exc).__name__)
            finally:
                lock.release()
        try:
            threading.Thread(target=work, name="kasa-vdj-maintenance", daemon=True).start()
        except Exception:
            lock.release()
            raise

    def _watchdog_tick(self) -> None:
        from ..core.watchdog import WatchdogJobs
        jobs = getattr(self, "_watchdog_jobs", None)
        if jobs is None:
            jobs = self._watchdog_jobs = WatchdogJobs(self._watch_health())
        for name, check in (("keyboard_hook", self._watch_keyboard), ("focus_watch_scheduler", self._check_focus_thread),
                            ("speech_watch_scheduler", self._watch_speech), ("dictionaries", self._watch_dictionaries),
                            ("clipboard", self._watch_clipboard)):
            jobs.schedule(name, check)
        ticks = getattr(self, "_watch_ticks", 0) + 1
        self._watch_ticks = ticks
        if ticks % 30 == 0:
            jobs.schedule("position_store", self._watch_places)
            jobs.schedule("bridge_maintenance", self._watch_vdj_install)
        jobs.schedule("bridge_probe_scheduler", self._vdj_health_check)
        jobs.schedule("studio_review_scheduler", self._watch_studio_review)

    def _watchdog(self) -> None:
        try:
            while not self._stop.wait(1.0):
                try:
                    self._watchdog_tick()
                except Exception:
                    self.log("watchdog error:\n" + traceback.format_exc())
        finally:
            jobs = getattr(self, "_watchdog_jobs", None)
            if jobs is not None:
                jobs.close()

    # --------------------------------------------------------------------- run
    def run(self) -> int:
        normal = False
        try:
            result = self._run_live()
            normal = True
            return result
        finally:
            self._shutdown_runtime(normal)

    def _shutdown_runtime(self, normal: bool) -> None:
        """Best-effort cleanup even if startup fails or an optional device raises."""
        self._stop.set()

        def attempt(label, action):
            try:
                action()
            except Exception:
                try:
                    self.log(f"shutdown {label}: {traceback.format_exc()}")
                except Exception:
                    pass

        def stop_component(name, method):
            component = getattr(self, name, None)
            if component is not None:
                attempt(name, lambda: getattr(component, method)())

        # Privacy and input state must be restored before any potentially slow optional device.
        stop_component("hook", "disarm_recovery")
        remote = getattr(self, "_remote", None)
        if remote is not None:
            remote.ended = True  # revoke before network close; restore local privacy/input first
        curtain = getattr(self, "_curtain", None)
        if curtain is not None and curtain.on:
            attempt("screen curtain", curtain.toggle)
        attempt("mouse buttons", self._release_mouse_buttons)
        stop_component("_remote", "stop")
        previous_flag = getattr(self, "_startup_previous_flag", None)
        if previous_flag is not None:
            attempt("screen reader flag", lambda: self._set_screen_reader_flag(previous_flag))
        stop_component("_sel_winevents", "stop")
        stop_component("chat", "stop")
        stop_component("_app_link", "stop")
        stop_component("_uia_helper_client", "close")
        stop_component("_braille_output", "close")
        stop_component("_remote_speech_output", "close")
        stop_component("_audio_awake", "stop")
        stop_component("_braille_display", "close")

        def close_spare():
            from .ps_spare import SPARE
            if SPARE is not None:
                SPARE.close()
        attempt("PowerShell spare", close_spare)
        stop_component("_audio_mix", "stop")
        attempt("reading place", self._remember_place)
        attempt("reading places file", self.places.save)
        if normal and self.sr.settings.startup_sound and not getattr(self, "_exit_chime_played", False):
            def exit_sound():
                from ..speech.earcons import play
                self.sr.speech.stop(clear_pending=True)
                self._exit_chime_played = play("exit", wait=True)
            attempt("exit sound", exit_sound)
        elif normal and self.sr.speech.worker:
            time.sleep(1.2)  # preserve audible goodbye when startup/exit sounds are disabled
        if self.sr.speech.worker:
            attempt("speech", self.sr.speech.worker.close)
        stop_component("_ocr", "close")

    def _assistant_start_worker(self) -> None:
        try:
            self._sync_assistant_voice()
        except Exception:
            self.log("assistant setup failed:\n" + traceback.format_exc())
        if not self._stop.is_set():
            self._assistant_wake_worker()

    def _optional_startup(self, installed_setup: bool) -> None:
        # The keyboard hook signals readiness. No integration may hold up the input pump.
        while not self._startup_done.wait(0.1):
            if self._stop.is_set():
                return
        tasks = [("welcome", lambda: self._welcome_after_setup(installed_setup)),
                 ("VirtualDJ bridge", lambda: threading.Thread(target=self._vdj_install_bridge,
                      name="kasa-vdj-bridge", daemon=True).start()),
                 ("vMix", lambda: threading.Thread(target=self._vmix_watch,
                      name="kasa-vmix-events", daemon=True).start()),
                 ("app link", self._start_app_link),
                 ("secure notify", lambda: threading.Thread(target=self._secure_screens_started,
                      name="kasa-secure-notify", daemon=True).start())]
        if not self.sr.security.safe_mode:
            tasks.append(("health", self._health_report_later))
        if self.sr.settings.check_updates and not getattr(self, "safe_mode", False):
            tasks.append(("updates", self._update_check_later))
        for label, action in tasks:
            if self._stop.is_set():
                return
            try:
                action()
            except Exception:
                self.log(f"startup {label}: {traceback.format_exc()}")
        if self._stop.is_set() and getattr(self, "_app_link", None) is not None:
            self._app_link.stop()

    def _run_live(self) -> int:
        from .keyboard_hook import Win32KeyboardHook

        self._make_dpi_aware()
        sr = self.sr
        from .awake import KeepAudioAwake, stay_responsive
        stay_responsive(log=self.log)  # never in Windows 11's efficiency mode: keys answered at once after idle
        self._audio_awake = KeepAudioAwake(self.log)
        secure = getattr(self, "secure", False)
        installed_setup = self._apply_setup_choices() if not secure else False
        if secure:
            self._lock_down()
        sr.speech.speak_emoji = sr.settings.speak_emoji
        from ..apps import chat_rows as _chat_rows
        _chat_rows.HIDE_SENDER_NUMBERS = getattr(sr.settings, "whatsapp_hide_numbers", True)
        if sr.settings.keep_audio_awake:
            self._audio_awake.start()  # before any speech, so even the first phrase finds the device awake
        if sr.settings.startup_sound and os.environ.get("KASA_CHIME_PLAYED") != "1":
            from ..speech.earcons import play
            play("start")  # instant: you know Kasa heard Ctrl+Alt+K before speech is even loaded
        self._startup_done = threading.Event()
        from ..core import models as _models
        _models.SUMMARY_SEPARATOR = ", " if sr.settings.speech_gaps else " "
        _models.REPORT_TABLE_COORDINATES = sr.settings.report_table_coordinates
        from ..reading import browse_buffer as _bb
        _bb.SMART_NAV["mode"] = getattr(sr.settings, "smart_navigation", "text")
        try:  # set the chosen sound card BEFORE speech starts, so the first voice (and the Eloquence helper) opens on it
            from .wave_out import set_preferred_output_device
            set_preferred_output_device(getattr(sr.settings, "output_device", ""))
        except Exception:
            pass
        from ..speech import abena_backend as _abena
        from ..speech import eloquence as _elo
        _elo.BOOST = max(100, min(600, int(getattr(sr.settings, "speech_boost", 250) or 100)))
        _abena.ON_FAILURE = self._abena_failed
        backend = sr.start_speech()
        try:
            self._twi_words_setup()  # the Twi voice's dictionary, before its first word
            self._twi_pronunciations()  # native speakers' approved fixes for the Africa-TTS voices
        except Exception:
            self.log("Twi words:\n" + traceback.format_exc())
        if not secure:
            from .ps_spare import spare
            threading.Thread(target=spare().warm, name="kasa-ps-spare", daemon=True).start()
        sr.speech.on_spoken = self._on_spoken  # braille and remote help follow what Kasa says
        sr.speech.on_typing_report = self.log  # counts and timings only, never what was typed
        sr.speech.on_navigation_report = self.log
        sr.speech.on_continuity_report = self.log  # counts and timings only (Batch 3A)
        self._apply_typing_pause()
        if not secure:
            self._start_audio_mix()
        if getattr(sr.settings, "braille", True):
            threading.Thread(target=self._start_braille, name="kasa-braille-start", daemon=True).start()
        self.log(f"speech backend: {backend}; voices: {sr.speech.worker.voice_names if sr.speech.worker else []}")
        if sr.settings.debug_log:
            from ..speech import backends as _backends
            _backends.TRACE = self.log
        self._loading_said = time.monotonic()
        self._loading_rec = sr.speech.speak("Loading Kasa Screen Reader, please wait.",
                                            priority=SpeechPriority.URGENT_ALERT)
        self._register_runtime_handlers()

        im = sr.input_manager
        keys = self._apply_keyboard_profile()
        # Warm the Word observer module before installing the low-level keyboard hook.
        from ..enterprise import word_feedback as _word_feedback  # noqa: F401
        from ..enterprise import office_action_feedback as _office_action_feedback  # noqa: F401
        tracker = ChordTracker(im.is_bound, lambda: im.keyboard_help_mode, lambda: im.pass_through_next, keys,
                               mode=self._hook_keyboard_mode, intercept=self._intercept_key,
                               app_intercept=self._app_key,
                               native_observer=self._office_native_observer,
                               layer_pending=lambda: bool(im.pending_layer), layer_capture=im.capture_layer_key,
                               feedback_mode=self._key_feedback_mode,
                               single_letter_navigation=self._single_letter_navigation_enabled,
                               numpad_free=lambda: not self.sr.speech.asleep and
                               (im.profile in ("classic", "navigator") and im.profile_layout == "desktop"
                                or not self._focus_state()[1]))
        self.hook = Win32KeyboardHook(tracker, self._on_key_event)
        self.hook.on_ready = self._startup_done.set
        if not secure:
            self.hook.recovery_safe = self._recovery_safe

        try:
            from .winevents import restore_focus_after_start
            restore_focus_after_start(self.log)
        except Exception:
            self.log("focus restore failed:\n" + traceback.format_exc())
        try:
            if secure:
                raise RuntimeError("secure screen")  # no WhatsApp there
            from ..apps.whatsapp import WhatsAppMonitor
            from .uia_adapter import foreground_process_id, process_name
            from .winevents import foreground_window
            self.chat = WhatsAppMonitor(
                speak=self._chat_speak, log=self.log, settings=lambda: self.sr.settings,
                foreground_app=lambda: process_name(foreground_process_id()),
                composer_focused=lambda: getattr(self, "_wa_composer", False), show_lines=self._show_lines,
                on_chat_change=self._chat_changed, foreground_window=foreground_window)
            self.chat.start()
        except Exception:
            self.chat = None
            self.log("WhatsApp support failed to start:\n" + traceback.format_exc())
        self._startup_previous_flag = self._set_screen_reader_flag(True)
        workers = [(self._dispatcher, "kasa-dispatch"), (self._urgent_worker, "kasa-urgent"),
                   (self._assistant_start_worker, "kasa-assistant-wake"), (self._tab_worker, "kasa-tabs"),
                   (self._focus_watcher, "kasa-focus"), (self._focus_switch_watch, "kasa-focus-switch"),
                   (self._watchdog, "kasa-watchdog"),
                   (self._power_status_worker, "kasa-power-status"),
                   (self._network_status_worker, "kasa-network-watch"),
                   (self._listen_for_restart, "kasa-restart-listener"), (self._unlock_watch, "kasa-unlock"),
                   (self._other_reader_watch, "kasa-other-reader"),
                   (self._elevation_watch, "kasa-elevation")]
        if secure:  # no listening for the assistant and no restart signal from another program on a secure screen
            workers = [w for w in workers if w[1] not in ("kasa-assistant-wake", "kasa-restart-listener",
                                                          "kasa-power-status", "kasa-network-watch")]
        threads = [threading.Thread(target=f, name=n, daemon=True) for f, n in workers]
        for t in threads:
            if t.name == "kasa-focus":
                self._focus_worker = t
            t.start()
        if self._mouse_on():
            self._start_mouse_thread()

        boundary = sr.platform.check_security_boundary()
        sr.speech.speak(self._welcome_line(), priority=SpeechPriority.URGENT_ALERT, defer_if_busy=True)
        if getattr(self, "startup_notice", ""):
            self.say(self.startup_notice, SpeechPriority.DIRECT_REQUEST)
        self._ready_on_time()
        if not secure:
            threading.Thread(target=self._optional_startup, args=(installed_setup,),
                             name="kasa-optional-startup", daemon=True).start()
        self._has_ui_access = bool(boundary.has_ui_access)
        if not boundary.has_ui_access:
            self.log(boundary.note)
        self.hook.run()  # ready signal after hook installation; blocks until Kasa+Q
        return 0


def wait_for_focus_move(seconds_since_key: float, already_waited: bool) -> bool:
    """After a key press Windows may still report the item already read; wait once, briefly, for the real move."""
    return 0 <= seconds_since_key < 0.15 and not already_waited


def _process_names() -> set:  # pragma: no cover - Windows only
    """The file names of every running program, lower case, from one snapshot."""
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.windll.kernel32

    class ENTRY(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD),
                    ("heap", ctypes.c_size_t), ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
                    ("parent", wintypes.DWORD), ("priority", ctypes.c_long), ("flags", wintypes.DWORD),
                    ("name", ctypes.c_wchar * 260)]
    k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(ENTRY)]
    k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(ENTRY)]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    snap = k32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    if not snap or snap == wintypes.HANDLE(-1).value:
        return set()
    names = set()
    try:
        entry = ENTRY()
        entry.size = ctypes.sizeof(ENTRY)
        ok = k32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            names.add(entry.name.lower())
            ok = k32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        k32.CloseHandle(snap)
    return names


def _process_running(exe: str) -> bool:  # pragma: no cover - Windows only
    """Is a program with this file name running (Windows' Magnifier, magnify.exe)?"""
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.windll.kernel32

    class ENTRY(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD),
                    ("heap", ctypes.c_size_t), ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
                    ("parent", wintypes.DWORD), ("priority", ctypes.c_long), ("flags", wintypes.DWORD),
                    ("name", ctypes.c_wchar * 260)]
    k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(ENTRY)]
    k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(ENTRY)]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    snap = k32.CreateToolhelp32Snapshot(2, 0)
    if snap in (None, 0, -1, ctypes.c_void_p(-1).value):
        return False
    try:
        entry = ENTRY()
        entry.size = ctypes.sizeof(ENTRY)
        ok = k32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            if entry.name.lower() == exe.lower():
                return True
            ok = k32.Process32NextW(snap, ctypes.byref(entry))
        return False
    finally:
        k32.CloseHandle(snap)


def _documents_folder() -> str:  # pragma: no cover - Windows only
    """The real Documents folder, also when Windows moved it (to OneDrive or another drive)."""
    import ctypes
    from ctypes import wintypes
    try:
        class GUID(ctypes.Structure):
            _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]
        folder_id = GUID(0xFDD39AD0, 0x238F, 0x46AF, (ctypes.c_ubyte * 8)(0xAD, 0xB4, 0x6C, 0x85, 0x48, 0x03, 0x69, 0xC7))
        path = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(folder_id), 0, None, ctypes.byref(path)) == 0:
            try:
                return path.value or ""
            finally:
                ctypes.windll.ole32.CoTaskMemFree(path)
    except Exception:
        pass
    return os.path.join(os.path.expanduser("~"), "Documents")


def set_clipboard_text(text: str) -> bool:  # pragma: no cover - Windows only
    """Put text on the Windows clipboard (Unicode)."""
    if sys.platform != "win32":
        return False
    import ctypes
    from ctypes import wintypes
    u32, k32 = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    k32.GlobalAlloc.restype = wintypes.HGLOBAL
    k32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    k32.GlobalLock.restype = ctypes.c_void_p
    k32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    k32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    k32.GlobalFree.argtypes = [wintypes.HGLOBAL]
    u32.OpenClipboard.argtypes = [wintypes.HWND]
    u32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    u32.SetClipboardData.restype = wintypes.HANDLE
    u32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                  ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND,
                                  wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p]
    u32.CreateWindowExW.restype = wintypes.HWND
    u32.DestroyWindow.argtypes = [wintypes.HWND]
    data = (text + "\0").encode("utf-16-le")
    owner = u32.CreateWindowExW(0, "STATIC", "", 0, 0, 0, 0, 0, wintypes.HWND(-3), None, None, None)
    if not owner:
        return False
    handle = None
    clipboard_open = False
    try:
        handle = k32.GlobalAlloc(0x0002, len(data))  # GMEM_MOVEABLE
        if not handle:
            return False
        pointer = k32.GlobalLock(handle)
        if not pointer:
            return False
        try:
            ctypes.memmove(pointer, data, len(data))
        finally:
            k32.GlobalUnlock(handle)
        for _ in range(5):
            if u32.OpenClipboard(owner):
                clipboard_open = True
                break
            time.sleep(0.05)
        if not clipboard_open or not u32.EmptyClipboard() or not u32.SetClipboardData(13, handle):
            return False
        handle = None  # Windows now owns the allocation.
        return True
    finally:
        if clipboard_open:
            u32.CloseClipboard()
        if handle:
            k32.GlobalFree(handle)
        u32.DestroyWindow(owner)


def clipboard_sequence() -> int:  # pragma: no cover - Windows only
    if sys.platform != "win32":
        return 0
    import ctypes
    return int(ctypes.windll.user32.GetClipboardSequenceNumber())


def get_clipboard_text(*, retry_busy: bool = False) -> Optional[str]:  # pragma: no cover - Windows only
    """The clipboard's text, or '' when it holds none or a password manager marked it private."""
    if sys.platform != "win32":
        return ""
    import ctypes
    from ctypes import wintypes
    u32, k32 = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    u32.GetClipboardData.restype = wintypes.HANDLE
    u32.RegisterClipboardFormatW.restype = wintypes.UINT
    k32.GlobalLock.restype = ctypes.c_void_p
    k32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    k32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]  # 64-bit handles: without types they overflowed every second
    u32.GetClipboardData.argtypes = [wintypes.UINT]
    u32.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
    u32.OpenClipboard.argtypes = [wintypes.HWND]
    private = [u32.RegisterClipboardFormatW(n) for n in (
        "ExcludeClipboardContentFromMonitorProcessing", "Clipboard Viewer Ignore")]
    can_keep = u32.RegisterClipboardFormatW("CanIncludeInClipboardHistory")
    for _ in range(5):
        if u32.OpenClipboard(None):
            break
        time.sleep(0.025)
    else:
        return None if retry_busy else ""
    k32.GlobalSize.argtypes = [wintypes.HGLOBAL]
    k32.GlobalSize.restype = ctypes.c_size_t
    try:
        if any(f and u32.IsClipboardFormatAvailable(f) for f in private):
            return ""  # password managers mark their copies like this: never keep them
        if can_keep and u32.IsClipboardFormatAvailable(can_keep):
            hk = u32.GetClipboardData(can_keep)  # a DWORD: 0 means "do not keep this copy"
            pk = k32.GlobalLock(hk) if hk else None
            if pk:
                try:
                    if k32.GlobalSize(hk) >= 4 and ctypes.c_uint32.from_address(pk).value == 0:
                        return ""
                finally:
                    k32.GlobalUnlock(hk)
        h = u32.GetClipboardData(13)  # CF_UNICODETEXT
        if not h:
            return ""
        p = k32.GlobalLock(h)
        if not p:
            return ""
        try:
            # Never search past the actual allocation if an application omitted the terminator.
            size = min(int(k32.GlobalSize(h)), 200_000)
            raw = ctypes.string_at(p, size - size % 2)
            return ctypes.wstring_at(ctypes.create_string_buffer(raw + b"\0\0"))  # no codec needed
        finally:
            k32.GlobalUnlock(h)
    finally:
        u32.CloseClipboard()


class _AgentHost:  # pragma: no cover - needs Windows
    """What Kasa AI's tools do on this computer (see ai/agent.py for the rules they are held to)."""

    _TYPES = {50000: "button", 50002: "check box", 50003: "combo box", 50004: "edit", 50005: "link",
              50007: "list item", 50011: "menu item", 50013: "radio button", 50015: "slider", 50016: "spin button",
              50019: "tab", 50020: "text", 50024: "tree item", 50031: "split button"}

    def __init__(self, rt, listen=None) -> None:
        self.rt = rt
        self.listen = listen  # by voice: questions are asked out loud
        self.since = time.monotonic()

    def cancelled(self) -> bool:
        if self.listen is not None and self.rt._assistant_wake_canceled():
            return True
        return getattr(self.rt, "_last_key_time", 0.0) > self.since or self.rt._stop.is_set()

    def _reset(self) -> None:
        time.sleep(0.4)  # keys Kasa AI sent reach Kasa's own key handling first
        self.since = time.monotonic()  # our own boxes and keys do not count as you stopping it

    def look(self):
        from ..ai.agent import Element, Screen
        from ..apps.whatsapp import is_whatsapp
        rt = self.rt
        reader = rt.sr_reader()
        node = rt._focus_node()
        app = node.app_name if node is not None else ""
        window = node.window_title if node is not None else ""
        focus = "password box" if node is not None and node.is_protected else (
            f"{node.role.value} \"{(node.name or '')[:120]}\"" if node is not None else "nothing")
        elements = []
        doc, _ = reader.web_document_for_focus()
        if doc is not None:
            buffer = reader.build_browse_buffer(doc)
            for item in buffer.items:
                if len(elements) >= 400:
                    break
                if item.kind == "text" and len(item.name or "") < 2:
                    continue
                elements.append(Element(len(elements) + 1, item.kind, item.name or "", item.value or "",
                                        item.protected, item.handle, list(item.states)))
        else:
            root = reader.foreground_root()
            if root is not None:
                uia = reader._uia
                cond = uia.CreateOrCondition(uia.CreatePropertyCondition(30009, True),
                                             uia.CreatePropertyCondition(30003, 50020))
                found = root.FindAll(4, cond)
                for i in range(min(found.Length if found else 0, 400)):
                    el = found.GetElement(i)
                    try:
                        if el.CurrentIsOffscreen:
                            continue
                        kind = self._TYPES.get(el.CurrentControlType)
                        name = el.CurrentName or ""
                        if kind is None or (kind == "text" and len(name) < 2):
                            continue
                        protected = bool(el.CurrentIsPassword)
                        value = ""
                        if not protected and kind in ("edit", "combo box", "spin button", "slider"):
                            try:
                                value = str(el.GetCurrentPropertyValue(30045) or "")
                            except Exception:
                                value = ""
                        elements.append(Element(len(elements) + 1, kind, name, value, protected, el))
                    except Exception:
                        continue
        return Screen(app, window, focus, elements, whatsapp=is_whatsapp(app))

    def picture(self):
        if not self.rt._remote_screen_safe():
            return None
        return self.rt._window_shot()[0]

    def _live_protected(self, e) -> bool:
        try:
            return bool(e.handle.CurrentIsPassword)
        except Exception:
            return e.protected

    def press(self, e) -> None:
        from types import SimpleNamespace
        if self._live_protected(e):
            raise RuntimeError("that is a password box")
        self.rt.say("Pressing " + (e.name or e.role)[:60] + ".", SpeechPriority.BACKGROUND)
        result = self.rt.sr_reader().activate(SimpleNamespace(handle=e.handle))
        if result in ("none", "failed"):
            raise RuntimeError("the item could not be pressed")
        time.sleep(0.8)  # let the page or window change

    def type_text(self, e, text: str) -> None:
        from types import SimpleNamespace
        if self._live_protected(e):
            raise RuntimeError("that is a password box")
        self.rt.say("Typing in " + (e.name or e.role)[:60] + ".", SpeechPriority.BACKGROUND)
        try:
            from comtypes.gen.UIAutomationClient import IUIAutomationValuePattern  # type: ignore
            pattern = e.handle.GetCurrentPattern(10002)
            if pattern:
                pattern.QueryInterface(IUIAutomationValuePattern).SetValue(text)
                time.sleep(0.3)
                return
        except Exception:
            pass
        self.rt.sr_reader().activate(SimpleNamespace(handle=e.handle), focus_only=True)
        time.sleep(0.2)
        if self.rt._focus_state()[0]:
            raise RuntimeError("focus is in a password box")
        hook = self.rt.hook
        if hook is None or not hook.send_text(text):
            raise RuntimeError("the text could not be typed")
        self._reset()

    def key(self, vks) -> None:
        import ctypes
        u32 = ctypes.windll.user32
        for vk in vks:
            u32.keybd_event(vk, 0, 0, 0)
        for vk in reversed(vks):
            u32.keybd_event(vk, 0, 2, 0)
        time.sleep(0.6)
        self._reset()

    def open(self, name: str) -> str:
        result = self.rt._assistant_open_named(name)
        time.sleep(1.5)
        self._reset()
        return result

    def read_chat(self) -> str:
        from ..apps.chat_rows import in_conversation_pane, is_message_row, tidy_row_for_speech
        rt = self.rt
        reader = rt.sr_reader()
        root = reader.foreground_root()
        if root is None:
            return ""
        try:
            r = root.CurrentBoundingRectangle
            left, width = r.left, r.right - r.left
            found = root.FindAll(4, reader._uia.CreatePropertyCondition(30009, True))
            lines = []
            for i in range(min(found.Length if found else 0, 600)):
                el = found.GetElement(i)
                try:
                    name = el.CurrentName or ""
                    role = "region" if el.CurrentControlType in (50026, 50033, 50025) else ""
                    b = el.CurrentBoundingRectangle
                    if not name or not in_conversation_pane(b.left, left, width) and width >= 900:
                        continue
                    if is_message_row(el.CurrentClassName or "", role or "region", name):
                        lines.append(tidy_row_for_speech(name))
                except Exception:
                    continue
            text = "\n".join(dict.fromkeys(l for l in lines if l))
            return text[-20000:]
        except Exception:
            return ""

    _DETAILS = "kasa_details"  # Windows Credential Manager, like the AI keys: never a file, never the log

    def details(self) -> dict:
        import json as _json
        from ..ai.providers import load_key
        try:
            data = _json.loads(load_key(self._DETAILS) or "{}")
            return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}
        except Exception:
            return {}

    def remember(self, field: str, value: str) -> None:
        import json as _json
        from ..ai.providers import save_key
        data = self.details()
        data[field] = value
        save_key(self._DETAILS, _json.dumps(data))

    def forget(self) -> None:
        from ..ai.providers import save_key
        save_key(self._DETAILS, "{}")

    def read_page(self) -> str:
        rt = self.rt
        reader = rt.sr_reader()
        doc, _ = reader.web_document_for_focus()
        if doc is not None:
            buffer = reader.build_browse_buffer(doc)
            return "\n".join((i.name or "") for i in buffer.items if not i.protected and (i.name or "").strip())
        try:
            from comtypes.gen.UIAutomationClient import IUIAutomationTextPattern  # type: ignore
            el = getattr(reader, "last_focus_el", None)
            if el is not None and not el.CurrentIsPassword:
                pat = el.GetCurrentPattern(reader.TEXT_PATTERN_ID)
                if pat:
                    return pat.QueryInterface(IUIAutomationTextPattern).DocumentRange.GetText(40000) or ""
        except Exception:
            pass
        return reader.visible_text(getattr(reader, "last_focus_el", None)) or ""

    def confirm(self, question: str) -> bool:
        if self.listen is not None:
            answer = self.listen(question + " Say yes or no.", confirm=True, confirmation="yes_no",
                                 canceled=self.rt._assistant_wake_canceled)
            self._reset()
            return self.rt._assistant_yes(answer)
        answer = self.rt._ask_user(question, "Kasa AI", choices=["No, do not", "Yes, allow it"], selected=0)
        self._reset()
        return bool(answer) and answer.startswith("Yes")
