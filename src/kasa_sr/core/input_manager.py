"""Keyboard layouts, remappable gestures, conflict detection, keyboard help, pass-through, and touch/mouse exploration."""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from typing import Callable, Dict, List, Optional, Tuple


MOD_ORDER = ("Kasa", "Ctrl", "Alt", "Shift")


def canonical_gesture(gesture: str) -> str:
    """Order modifiers consistently so 'Shift+Kasa+r' == 'Kasa+Shift+R'."""
    parts = [p.strip() for p in gesture.split("+") if p.strip()]
    if not parts:
        return ""
    aliases = {"control": "Ctrl", "ctrl": "Ctrl", "alt": "Alt", "shift": "Shift", "kasa": "Kasa"}
    if len(parts) == 1:
        return aliases.get(parts[0].lower(), parts[0]).lower()
    *mods, key = parts
    norm_mods = {aliases.get(m.lower(), m) for m in mods}
    ordered = [m for m in MOD_ORDER if m in norm_mods] + sorted(m for m in norm_mods if m not in MOD_ORDER)
    return "+".join(ordered + [key]).lower()



class KeyboardLayout(str, Enum):
    DESKTOP = "desktop"
    LAPTOP = "laptop"


@dataclass
class GestureBinding:
    gesture: str
    command: str
    description: str
    layout: Optional[KeyboardLayout] = None  # None = shared across layouts


class InputManager:
    """Manages keymaps, conflict detection, keyboard help, pass-through, and touch/mouse exploration."""

    def __init__(self, layout: KeyboardLayout = KeyboardLayout.DESKTOP) -> None:
        self.layout = layout
        self.keyboard_help_mode = False
        self.pass_through_next = False
        self.bindings: Dict[str, GestureBinding] = {}
        self._handlers: Dict[str, Callable[..., str]] = {}
        self.profile = "standard"
        self.profile_layout = "desktop"
        self.pending_layer: Optional[str] = None
        self.capture_layer: Optional[str] = None
        self.profile_keys = set()
        self._load_default_bindings()
        self._standard = dict(self.bindings)

    def _load_default_bindings(self) -> None:
        defaults = [
            GestureBinding("Kasa+Space", "toggle_browse_focus", "Switch between browse mode (reading) and focus mode (typing)"),
            GestureBinding("Kasa+Tab", "where_am_i", "Where am I: the program, window, item and its position"),
            GestureBinding("Kasa+W", "what_changed", "What changed: recent windows, dialogs and status messages"),
            GestureBinding("Kasa+Backspace", "return_to_last_place", "Go back to the last place you were"),
            GestureBinding("Kasa+1", "toggle_keyboard_help", "Keyboard help on or off: press any key to hear what it does"),
            GestureBinding("Kasa+F2", "pass_through_next", "Send the next key straight to the program"),
            GestureBinding("Control", "stop_speech", "Stop speaking at once"),
            GestureBinding("Shift", "pause_resume_speech", "Pause speech, tap again to carry on"),
            GestureBinding("Kasa+R", "repeat_last_spoken", "Repeat the last thing Kasa said"),
            GestureBinding("Kasa+Ctrl+R", "repeat_interrupted", "Repeat what was cut off before it finished"),
            GestureBinding("Kasa+Alt+R", "reset_speech", "Reset speech if it goes silent; you keep your place"),
            GestureBinding("Kasa+Ctrl+K", "restart_speech", "Restart speech with your own voice (also Ctrl+Alt+K)"),
            GestureBinding("Kasa+V", "cycle_studio_voice", "Next named voice (only voices installed on this computer)"),
            GestureBinding("Kasa+Ctrl+Shift+F12", "speech_viewer", "Toggle the speech transcript file for this session"),
            GestureBinding("Kasa+H", "open_speech_history", "Speech history: what Kasa said recently, to read and search"),
            GestureBinding("Kasa+Alt+P", "read_pdf", "Read the PDF in front, every page, with text recognition"),
            GestureBinding("Kasa+Shift+P", "read_paper", "Document Reader: camera, handwriting, Word, PDF and saved images"),
            GestureBinding("Kasa+O", "ocr_focused", "Read the words in the window or item you are on"),
            GestureBinding("Kasa+Shift+M", "toggle_private_mode", "Private mode on or off: nothing typed in protected boxes is spoken"),
            GestureBinding("Kasa+M", "sync_view_braille_speech", "Bring the magnifier and braille to where Kasa is reading"),
            GestureBinding("Kasa+Alt+O", "magnifier_toggle", "Magnifier on or off (Windows Magnifier)"),
            GestureBinding("Kasa+Alt+=", "magnifier_zoom_in", "Magnifier: zoom in"),
            GestureBinding("Kasa+Alt+-", "magnifier_zoom_out", "Magnifier: zoom out"),
            GestureBinding("Kasa+Alt+Shift+I", "magnifier_colours", "Magnifier: next colour filter"),
            GestureBinding("Kasa+Alt+Shift+O", "magnifier_overview", "Magnifier: overview of the whole screen"),
            GestureBinding("Kasa+Alt+Shift+Left", "magnifier_pan_left", "Magnifier: pan left"),
            GestureBinding("Kasa+Alt+Shift+Right", "magnifier_pan_right", "Magnifier: pan right"),
            GestureBinding("Kasa+Alt+Shift+Up", "magnifier_pan_up", "Magnifier: pan up"),
            GestureBinding("Kasa+Alt+Shift+Down", "magnifier_pan_down", "Magnifier: pan down"),
            GestureBinding("Kasa+Alt+C", "toggle_screen_curtain", "Screen curtain: black out the screen for privacy; Kasa still reads it"),
            GestureBinding("Kasa+Ctrl+Shift+D", "cycle_audio_ducking", "Audio ducking: lower other sounds while Kasa speaks, always, or off"),
            *[GestureBinding(f"Kasa+Ctrl+{d}", f"list_column_{n}", f"List view: read column {n} of the item you are on")
              for n, d in enumerate("1234567890", 1)],
            GestureBinding("Kasa+Ctrl+Shift+L", "cycle_live_regions", "Live regions: read all page announcements, only urgent ones, or none"),
            GestureBinding("Kasa+Alt+Shift+X", "cycle_smart_navigation", "Smart navigation: how much of a row on a page is read as one line"),
            GestureBinding("Kasa+Ctrl+Shift+G", "drag_and_drop", "Web pointer drag: mark a visible item, then choose a verified destination; Escape cancels"),
            GestureBinding("Kasa+Alt+Shift+F", "describe_picture_file", "Describe the picture file selected in File Explorer"),
            GestureBinding("Kasa+Alt+Shift+C", "describe_camera_picture", "Take a picture with the camera and describe it"),
            GestureBinding("Kasa+Alt+Shift+R", "picture_to_word", "Recognize the text of the selected picture file and open it in Word"),
            GestureBinding("Kasa+Ctrl+Alt+B", "braille_reconnect", "Connect a braille display you have just turned on or plugged in"),
            GestureBinding("Kasa+Alt+PageDown", "remote_menu", "Remote help: get help from someone, help someone, or end the session"),
            GestureBinding("Kasa+Alt+PageUp", "remote_toggle_control", "Remote help: control the other computer (Kasa key and F11 comes back)"),
            GestureBinding("Kasa+Shift+F10", "toggle_native_selection", "Native selection mode: select on the web page itself, so Ctrl+C copies with formatting"),
            GestureBinding("Kasa+Ctrl+Alt+M", "math_interact", "Equation on a page: open it to read word by word"),
            GestureBinding("Kasa+Alt+Shift+S", "cycle_sound_split", "Sound split: Kasa in one ear and other programs in the other, or off"),
            GestureBinding("Kasa+Shift+W", "review_chat_messages", "WhatsApp: inbox of messages received in this chat"),
            GestureBinding("Kasa+Alt+W", "chat_latest", "WhatsApp: read the newest received message"),
            GestureBinding("Kasa+Alt+Shift+W", "chat_focus_messages", "WhatsApp: move focus to the newest message"),
            GestureBinding("Kasa+Ctrl+W", "chat_toggle", "WhatsApp: automatic chat announcements on or off"),
            GestureBinding("Kasa+Ctrl+Shift+W", "chat_background", "WhatsApp: read chats while another app is in front"),
            GestureBinding("Kasa+Alt+H", "chat_history", "WhatsApp: recent chat announcements from every chat"),
            GestureBinding("Kasa+F1", "open_getting_started", "Kasa Academy: courses with practice Kasa checks, typing drills and questions, from where you left off"),
            GestureBinding("Kasa+Shift+F1", "open_help_search", "Read the list of Kasa commands and their keys (arrow through it, type a letter to jump)"),
            GestureBinding("Kasa+T", "read_window_title", "Read the title of the window in front"),
            GestureBinding("Kasa+Shift+T", "time_and_battery", "Say the time, date and battery level"),
            GestureBinding("Kasa+Up", "say_focus", "Re-read the focused control"),
            GestureBinding("Kasa+Down", "say_all", "Say all: read on from here until a key is pressed"),
            GestureBinding("Kasa+Ctrl+Alt+R", "continue_reading",
                           "Continue reading from where Say all was stopped (your caret is not moved)"),
            GestureBinding("Kasa+Ctrl+Alt+H", "recover_helper",
                           "Start Kasa's WhatsApp and accessibility helper again now"),
            GestureBinding("Kasa+L", "read_line", "Read the current line (twice: spell it)"),
            GestureBinding("Kasa+,", "read_word", "Read the current word (twice: spell it)"),
            GestureBinding("Kasa+.", "read_char", "Read the current letter (twice: phonetic, as in alpha)"),
            GestureBinding("Kasa+F7", "elements_list", "Elements list: headings, links, landmarks, form fields"),
            GestureBinding("Kasa+Ctrl+F", "find_text", "Find text on the page"),
            GestureBinding("Kasa+F3", "find_next", "Find the next match"),
            GestureBinding("Kasa+Shift+F3", "find_previous", "Find the previous match"),
            GestureBinding("Kasa+N", "explore_objects", "Explore the screen without moving focus (on or off)"),
            GestureBinding("Kasa+[", "mouse_left_click", "Click the left mouse button where the pointer is"),
            GestureBinding("Kasa+]", "mouse_right_click", "Click the right mouse button where the pointer is"),
            GestureBinding("Kasa+\\", "mouse_to_focus", "Move the mouse pointer to the focused item or object"),
            GestureBinding("Kasa+Ctrl+M", "mouse_tracking", "Mouse reading: what is under the pointer is read as it moves (on/off)"),
            GestureBinding("Kasa+F9", "copy_mark", "Mark the start of text to copy"),
            GestureBinding("Kasa+F10", "copy_to_here", "Copy from the mark to here"),
            GestureBinding("Kasa+Shift+N", "notification_history", "Notification history (M mutes an app)"),
            GestureBinding("Kasa+Alt+V", "clipboard_history", "Clipboard history (Enter copies again, F favourite)"),
            GestureBinding("Kasa+F", "report_formatting", "Report the formatting where the cursor is"),
            GestureBinding("Kasa+F11", "tab_list", "List of the tabs in this browser window (Enter goes to one)"),
            GestureBinding("Kasa+Ctrl+T", "say_time", "Say the time on demand"),
            GestureBinding("Kasa+Ctrl+P", "app_profile", "Save or remove this program’s own settings: rate, punctuation, volume, voice, typing echo, ducking"),
            GestureBinding("Kasa+Shift+Up", "speech_history_older", "Step back through speech history"),
            GestureBinding("Kasa+Shift+Down", "speech_history_newer", "Step forward through speech history"),
            GestureBinding("Kasa+PageUp", "speech_rate_up", "Speak faster"),
            GestureBinding("Kasa+PageDown", "speech_rate_down", "Speak slower"),
            GestureBinding("Kasa+P", "cycle_punctuation", "Cycle punctuation level: none, some, most, all"),
            GestureBinding("Kasa+4", "verify_amount", "Verify the amount in the focused field: words and digits"),
            GestureBinding("Kasa+Shift+4", "payment_check",
                           "Check this payment: the amount in words, the number in groups and its usual network"),
            GestureBinding("Kasa+A", "assistant_summon", "Kasa Assistant: talk to it now"),
            GestureBinding("Kasa+Shift+F8", "assistant_wake_phrase", "Turn Kasa Assistant wake phrase on or off"),
            GestureBinding("Kasa+Ctrl+F8", "offline_assistant", "Dictate a WhatsApp draft with Kasa Assistant"),
            GestureBinding("Kasa+Ctrl+F7", "access_recovery", "Recovery: inspect, teach Kasa or recognize a screen that is not working"),
            GestureBinding("Kasa+Alt+F7", "terminal_search", "Search terminal output or review errors and prompts"),
            GestureBinding("Kasa+F12", "log_barrier", "Log an accessibility barrier at this exact place"),
            GestureBinding("Kasa+Shift+F12", "log_barrier_sighted_help", "Log a barrier where sighted help was needed"),
            GestureBinding("Kasa+Ctrl+F12", "send_problem_report", "Send a problem report to the Kasa team (asks first)"),
            GestureBinding("Kasa+Shift+U", "toggle_whatsapp_numbers", "WhatsApp: say or hide the phone numbers of senders not in your contacts"),
            GestureBinding("Kasa+Shift+H", "toggle_usage_hints", "Usage hints on or off (Press Enter to open, and so on)"),
            GestureBinding("Kasa+Ctrl+I", "kasa_modifier_settings", "Choose Caps Lock, Insert, or both as the Kasa key"),
            GestureBinding("Kasa+K", "kasa_menu", "Kasa menu: settings, tools, help, restart speech and exit"),
            GestureBinding("Kasa+Alt+Shift+K", "open_settings", "Kasa settings, straight away (also in the Kasa menu)"),
            GestureBinding("Kasa+Alt+D", "describe_scene", "Describe the scene in the video you are watching (VLC, YouTube, any player)"),
            GestureBinding("Kasa+Alt+A", "wa_answer_call", "WhatsApp: answer the incoming call"),
            GestureBinding("Kasa+Alt+E", "wa_end_call", "WhatsApp: end the call, or decline an incoming one"),
            GestureBinding("Kasa+Alt+Space", "wa_play_voice", "WhatsApp: play or pause the voice message you are on"),
            GestureBinding("Kasa+Alt+M", "wa_record_voice", "WhatsApp: start recording a voice message"),
            GestureBinding("Kasa+Alt+Enter", "wa_send_voice", "WhatsApp: send the voice message you recorded"),
            GestureBinding("Kasa+Alt+K", "vdj_mapper", "VirtualDJ: your keyboard mappings, add, change or remove a key"),
            GestureBinding("Kasa+Alt+I", "vdj_install_bridge",
                           "VirtualDJ: install Kasa Bridge, the helper that lets Kasa read VirtualDJ"),
            GestureBinding("Kasa+Alt+J", "open_community", "Join the Kasa testers community on WhatsApp to share issues"),
            GestureBinding("Kasa+Alt+Shift+J", "studio_review", "Review exposed controls in the current application (including Office and studio software)"),
            GestureBinding("Kasa+Alt+Shift+G", "access_field_navigation", "Microsoft Access: native field navigation on a clean existing record"),
            GestureBinding("Kasa+Alt+Shift+N", "access_object_navigation", "Microsoft Access: database object catalog and Navigation Pane selection"),
            GestureBinding("Kasa+Alt+Shift+U", "access_datasheet_review", "Microsoft Access: read visible datasheet cells with a separate review cursor"),
            GestureBinding("Kasa+Alt+Shift+E", "capcut_visual_review", "Studio, CapCut and Access: review visible text with local OCR"),
            GestureBinding("Kasa+Alt+Shift+B", "banking_review", "Banking review: exposed accounts, amounts, transactions and status (read only)"),
            GestureBinding("Kasa+Alt+Shift+T", "telecom_review", "Telecom review: exposed subscriber, plan, billing and case controls (read only)"),
            GestureBinding("Kasa+Alt+Shift+L", "live_music_review", "Live music review: exposed stems, loops, tempo, click, mixer and setlist controls"),
            GestureBinding("Kasa+Alt+Shift+H", "watchdog_status", "Report local watchdog health and recoveries"),
            GestureBinding("Kasa+Alt+Shift+1", "vdj_load_1", "VirtualDJ: load and verify selected music on stopped deck 1"),
            GestureBinding("Kasa+Alt+Shift+2", "vdj_load_2", "VirtualDJ: load and verify selected music on stopped deck 2"),
            GestureBinding("Kasa+Alt+Shift+P", "vdj_audio_setup", "VirtualDJ: open Windows audio routing and headphone setup guidance"),
            GestureBinding("Kasa+Alt+Shift+D", "vdj_two_deck_toggle", "VirtualDJ: toggle two-deck Enter and Shift Space mode"),
            GestureBinding("Kasa+Alt+Shift+V", "vdj_help", "VirtualDJ: spoken keys and guarded loading help in every profile"),
            GestureBinding("Kasa+Alt+F12", "toggle_share_diagnostics", "Share a small health summary when Kasa starts (on/off)"),
            GestureBinding("Kasa+Q", "quit", "Turn Kasa off (press twice to confirm)"),
            GestureBinding("Kasa+U", "check_update", "Check for a Kasa update and install it"),
            GestureBinding("Kasa+Alt+U", "whats_new_history", "What's new: every Kasa version from the first to now, with what changed"),
            GestureBinding("Kasa+Alt+S", "toggle_start_at_sign_in", "Start Kasa by itself when you sign in to Windows (on/off)"),
            GestureBinding("Kasa+2", "toggle_echo_characters", "Typing echo: speak each character on or off"),
            GestureBinding("Kasa+3", "toggle_echo_words", "Typing echo: speak each word on or off"),
            GestureBinding("Kasa+Shift+V", "cycle_system_voice", "Choose any voice of the current synthesizer"),
            GestureBinding("Kasa+Ctrl+V", "app_version",
                           "Version of the program in front (press twice quickly for Kasa's own version)"),
            GestureBinding("Kasa+Ctrl+Alt+L", "select_speech_language", "Choose an installed speech language and voice"),
            GestureBinding("Kasa+Shift+D", "open_dictionary", "Pronunciation dictionary: teach Kasa how a word sounds, or open the list"),
            GestureBinding("Kasa+Shift+O", "ocr_watch", "Keep reading new text in this window with OCR (on/off)"),
            GestureBinding("Kasa+Shift+Space", "remember_app_mode", "Always start this app in the current mode"),
            GestureBinding("Kasa+Ctrl+Shift+E", "office_context", "Office: read Excel cell, Access field, or Word selection proofing and revision context"),
            GestureBinding("Kasa+Ctrl+Shift+A", "read_edit_selection", "Read the text selected in the program you are in"),
            GestureBinding("Kasa+Shift+F", "excel_formula", "Excel: read the formula of the current cell"),
            GestureBinding("Kasa+Ctrl+Shift+R", "sound_recorder", "Windows Sound Recorder or microphone check"),
            GestureBinding("Kasa+Shift+R", "ai_recognize", "AI: find every button, field and text in this window"),
            GestureBinding("Kasa+Shift+I", "ai_describe", "AI: describe the focused item, image or window"),
            GestureBinding("Kasa+Shift+A", "ai_ask", "AI: ask a question about the screen"),
            GestureBinding("Kasa+Shift+X", "transcribe_audio", "Transcribe: on a WhatsApp voice message, plays it and writes out what is said; anywhere else, what plays next (a video, a recording) until it goes quiet. Any key stops it"),
            GestureBinding("Kasa+Ctrl+Shift+X", "transcribe_all_voice", "Transcribe every voice message on screen in the open WhatsApp chat, one after another, with who sent each and when"),
            GestureBinding("Kasa+Ctrl+Shift+T", "translate_twi", "Translate into Twi: the selected text, or the document from where you are, read aloud in the Twi voice and kept to arrow through. Uses your AI; any key stops the reading"),
            GestureBinding("Kasa+Shift+G", "ai_agent", "AI: do a task for me (fill a form, find something, summarise a chat, open an app); asks before anything that sends, pays or deletes"),
            GestureBinding("Kasa+Shift+L", "ai_accept_label", "Keep the suggested label for this control"),
            GestureBinding("Kasa+Ctrl+L", "name_control", "Type your own name for the control in focus"),
            GestureBinding("Kasa+Shift+C", "ai_cloud_toggle", "Allow or stop cloud AI for this app"),
            GestureBinding("Kasa+Shift+K", "ai_set_key", "Enter a Claude or Gemini API key"),
            GestureBinding("Kasa+Alt+Up", "terminal_review_previous", "Terminal: previous output line"),
            GestureBinding("Kasa+Alt+Down", "terminal_review_next", "Terminal: next output line"),
            GestureBinding("Kasa+Alt+End", "terminal_review_last", "Terminal: last output line"),
            GestureBinding("Kasa+Ctrl+Right", "settings_ring_next", "Voice settings: next setting"),
            GestureBinding("Kasa+Ctrl+Left", "settings_ring_previous", "Voice settings: previous setting"),
            GestureBinding("Kasa+Ctrl+Up", "settings_ring_increase", "Voice settings: increase or next value"),
            GestureBinding("Kasa+Ctrl+Down", "settings_ring_decrease", "Voice settings: decrease or previous value"),
            GestureBinding("Kasa+Ctrl+Shift+K", "keyboard_profile_chooser",
                           "Keyboard profile: Kasa Standard, Kasa Classic (JAWS keys) or Kasa Navigator (NVDA keys)"),
        ]
        for b in defaults:
            self.bindings[canonical_gesture(b.gesture)] = b

    def is_bound(self, gesture: str) -> bool:
        return canonical_gesture(gesture) in self.bindings

    def is_pass_through_command(self, gesture: str) -> bool:
        """Identify the active profile's pass-through command without dispatching it."""
        binding = self.bindings.get(canonical_gesture(gesture))
        return binding is not None and binding.command == "pass_through_next"

    def take_pass_through(self) -> bool:
        """Transfer a dispatcher-armed pass (for example from REAPER) to the hook."""
        armed = self.pass_through_next
        self.pass_through_next = False
        return armed

    def apply_profile(self, profile: str, layout: str = "desktop") -> None:
        """Use a keyboard profile: Kasa Standard's keys, with the profile's own keys added or put in their place.
        A key the profile gives to another action leaves Kasa Standard's action for that key; the action itself
        stays reachable through command search (Kasa+F1) and keyboard help. The global keys never change."""
        from .keyboard_profiles import GLOBAL, PROFILES, bindings_for
        if profile not in PROFILES:
            profile = "standard"
        self.bindings = dict(self._standard)
        self.pending_layer = self.capture_layer = None
        self.pass_through_next = False
        self.keyboard_help_mode = False
        self.profile_keys = set()
        for gesture, command, description in bindings_for(profile, layout):
            key = canonical_gesture(gesture)
            if key in GLOBAL and not (profile == "navigator" and key == "kasa+ctrl+k"):
                continue  # keep rescue shortcuts; Navigator uses Ctrl+modifier+K for its Keyboard page
            self.bindings[key] = GestureBinding(gesture, command, description)
            self.profile_keys.add(key)
        self.profile, self.profile_layout = profile, layout

    def cancel_layer(self) -> None:
        self.pending_layer = self.capture_layer = None

    def capture_layer_key(self, gesture: str) -> bool:
        """Mirror only layer transitions in the hook; actions remain on the dispatcher."""
        from .keyboard_profiles import GLOBAL, LAYERS
        key = canonical_gesture(gesture)
        if key in GLOBAL:
            self.capture_layer = None
            return False
        layer = self.capture_layer
        if layer:
            key = key.removeprefix("kasa+")
            target = LAYERS.get(layer, {}).get(key, "")
            if key in ("shift+/", "?"):
                return True
            self.capture_layer = (target[6:] if target.startswith("layer:") else
                                  layer if layer == "classic.table" and target else None)
            return True
        binding = self.bindings.get(key)
        if binding and binding.command.startswith("layer:"):
            self.capture_layer = binding.command[6:]
            return True
        return False

    def _layer_key(self, gesture: str) -> str:
        """The second (or third) key of a layered command, such as J after Kasa+Space in Kasa Classic."""
        from .keyboard_profiles import LAYERS
        layer, self.pending_layer = self.pending_layer, None
        key = canonical_gesture(gesture)
        if key.startswith("kasa+"):
            key = key[5:]
        if key == "escape":
            return "Layer closed."
        if key in ("shift+/", "?"):
            self.pending_layer = layer
            return "Layer keys: " + ", ".join(LAYERS.get(layer or "", {}))
        target = LAYERS.get(layer or "", {}).get(key)
        if layer == "classic.table" and target:
            self.pending_layer = layer
        if target is None:
            return "Layer closed. That key has no command there."
        if target.startswith("layer:"):
            self.pending_layer = target[6:]
            return "Table navigation. Use arrows, Home, End, or Escape to close." if target == "layer:classic.table" else ""
        if self.keyboard_help_mode:
            return f"{gesture}: {target.replace('_', ' ')}"
        handler = self._handlers.get(target)
        return handler() if handler else f"COMMAND:{target}"

    def register_handler(self, command: str, handler: Callable[..., str]) -> None:
        self._handlers[command] = handler

    def remap_gesture(self, old_gesture: str, new_gesture: str, force: bool = False) -> Tuple[bool, str]:
        old_key = canonical_gesture(old_gesture)
        new_key = canonical_gesture(new_gesture)
        if old_key not in self.bindings:
            return False, f"Gesture '{old_gesture}' is not bound."
        if new_key in self.bindings and not force:
            existing = self.bindings[new_key]
            return False, f"Conflict: '{new_gesture}' is already bound to '{existing.command}' ({existing.description})."
        binding = self.bindings.pop(old_key)
        # A binding is shared with the original Standard map until it is remapped.
        # Replace instead of mutating it, and keep profile ownership in sync.
        self.bindings[new_key] = replace(binding, gesture=new_gesture)
        owned = old_key in self.profile_keys
        self.profile_keys.discard(old_key)
        self.profile_keys.discard(new_key)
        if owned:
            self.profile_keys.add(new_key)
        return True, f"Remapped '{binding.command}' to '{new_gesture}'."

    def detect_conflicts(self) -> List[str]:
        seen_cmds: Dict[str, List[str]] = {}
        for g, b in self.bindings.items():
            seen_cmds.setdefault(b.command, []).append(b.gesture)
        return [
            f"Command '{cmd}' has multiple bindings: {', '.join(gestures)}"
            for cmd, gestures in seen_cmds.items()
            if len(gestures) > 1
        ]

    def search_help(self, query: str) -> List[GestureBinding]:
        q = query.strip().lower()
        if not q:
            return list(self.bindings.values())
        return [
            b for b in self.bindings.values()
            if q in b.gesture.lower() or q in b.command.lower() or q in b.description.lower()
        ]

    def process_gesture(self, gesture: str) -> str:
        if self.pass_through_next:
            self.pass_through_next = False
            return f"PASS_THROUGH:{gesture}"
        from .keyboard_profiles import GLOBAL
        key = canonical_gesture(gesture)
        if key in GLOBAL:
            self.cancel_layer()
            if key == "kasa+ctrl+shift+k":
                self.keyboard_help_mode = False  # always allow the user to recover their preferred profile
        if self.pending_layer:
            return self._layer_key(gesture)

        binding = self.bindings.get(key)
        if self.keyboard_help_mode:
            if binding and binding.command == "toggle_keyboard_help":
                self.keyboard_help_mode = False
                return "Keyboard help off."
            if binding and binding.command.startswith("layer:"):
                self.pending_layer = binding.command[6:]
                return f"{binding.gesture}: layered commands. Press the next key to hear what it does."
            if binding:
                return f"{binding.gesture}: {binding.description} (command: {binding.command})"
            return f"{gesture}: unassigned."

        if not binding:
            return f"UNBOUND:{gesture}"

        if binding.command == "profile_unavailable":
            return binding.description
        if binding.command == "toggle_keyboard_help":
            self.keyboard_help_mode = not self.keyboard_help_mode
            return "Keyboard help on." if self.keyboard_help_mode else "Keyboard help off."
        if binding.command == "pass_through_next":
            self.pass_through_next = True
            return "Pass-through armed for next keystroke."
        if binding.command.startswith("layer:"):
            self.pending_layer = binding.command[6:]
            return ""

        handler = self._handlers.get(binding.command)
        if handler:
            return handler()
        return f"COMMAND:{binding.command}"

    def handle_touch_or_mouse_explore(
        self,
        x: int,
        y: int,
        hit_test: Callable[[int, int], Optional[str]],
        interrupt_speech: Callable[[], None],
        speak: Callable[[str], None],
    ) -> Optional[str]:
        """Touch/mouse exploration must interrupt current speech and respond promptly to the hovered item."""
        item_label = hit_test(x, y)
        if item_label:
            interrupt_speech()
            speak(item_label)
        return item_label
