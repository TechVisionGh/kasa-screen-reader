"""Global keyboard handling: Kasa modifier key, gesture chords, and the Win32 low-level hook.

``ChordTracker`` holds all decision logic and is platform independent (unit-tested on Linux).
``Win32KeyboardHook`` only translates WH_KEYBOARD_LL callbacks into tracker calls. The hook
callback never speaks or touches UI Automation: it decides swallow/pass in microseconds and
hands work to a dispatcher thread, so Windows never removes the hook for being slow.
"""

from __future__ import annotations

import sys
import threading
import time
from typing import Callable, Dict, Optional, Set, Tuple, Union

VK_BACK, VK_TAB, VK_RETURN, VK_SHIFT, VK_CONTROL, VK_MENU = 0x08, 0x09, 0x0D, 0x10, 0x11, 0x12
VK_CAPITAL, VK_ESCAPE, VK_SPACE, VK_INSERT, VK_DELETE = 0x14, 0x1B, 0x20, 0x2D, 0x2E
VK_LWIN, VK_RWIN = 0x5B, 0x5C
VK_LSHIFT, VK_RSHIFT, VK_LCONTROL, VK_RCONTROL, VK_LMENU, VK_RMENU = 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5

_MOD_OF: Dict[int, str] = {
    VK_SHIFT: "Shift", VK_LSHIFT: "Shift", VK_RSHIFT: "Shift",
    VK_CONTROL: "Ctrl", VK_LCONTROL: "Ctrl", VK_RCONTROL: "Ctrl",
    VK_MENU: "Alt", VK_LMENU: "Alt", VK_RMENU: "Alt",
}
from ..core.input_manager import MOD_ORDER as _MOD_ORDER, canonical_gesture  # noqa: E402

_KEY_NAMES: Dict[int, str] = {
    VK_BACK: "Backspace", VK_TAB: "Tab", VK_RETURN: "Enter", VK_ESCAPE: "Escape", VK_SPACE: "Space",
    0x21: "PageUp", 0x22: "PageDown", 0x23: "End", 0x24: "Home",
    0x25: "Left", 0x26: "Up", 0x27: "Right", 0x28: "Down",
    VK_INSERT: "Insert", VK_DELETE: "Delete", VK_CAPITAL: "CapsLock",
    0xBA: ";", 0xBB: "=", 0xBC: ",", 0xBD: "-", 0xBE: ".", 0xBF: "/", 0xC0: "`",
    0xDB: "[", 0xDC: "\\", 0xDD: "]", 0xDE: "'",
}
for _i in range(26):
    _KEY_NAMES[0x41 + _i] = chr(0x41 + _i)
for _i in range(10):
    _KEY_NAMES[0x30 + _i] = str(_i)
    _KEY_NAMES[0x60 + _i] = f"Numpad{_i}"
for _i in range(24):
    _KEY_NAMES[0x70 + _i] = f"F{_i + 1}"
_KEY_NAMES.update({0x6A: "NumpadStar", 0x6B: "NumpadPlus", 0x6D: "NumpadMinus", 0x6E: "NumpadDecimal",
                   0x6F: "NumpadSlash"})
#: With Num Lock off, the number pad sends the same keys as the arrows, Home, End, Insert and Delete, but without
#: Windows' "extended" mark. Profiles that use the number pad (NVDA's and JAWS' desktop layouts) see them by name.
NUMPAD_NAV = {0x24: "Numpad7", 0x26: "Numpad8", 0x21: "Numpad9", 0x25: "Numpad4", 0x0C: "Numpad5", 0x27: "Numpad6",
              0x23: "Numpad1", 0x28: "Numpad2", 0x22: "Numpad3", 0x2D: "Numpad0", 0x2E: "NumpadDecimal"}
_KEY_NAMES.update({0x0C: "Numpad5"})


def _physical_key(vk: int, extended: bool) -> int:
    """Distinguish main-keyboard keys from their number-pad counterparts.

    Windows reuses the same VK for Num Lock-off navigation and for both Enter
    keys. Track the origin of down/up events independently so a consumed
    number-pad key never steals or releases a native main-keyboard key.
    """
    pad = (vk == VK_RETURN and extended) or (vk in NUMPAD_NAV and not extended)
    return vk | 0x100 if pad else vk


def is_numpad_gesture(gesture: str) -> bool:
    """A number pad key, with or without Shift or Ctrl (with the Kasa key it is a Kasa chord instead)."""
    return gesture.split("+")[-1].startswith("numpad") and not gesture.startswith("kasa+")

VK_NUMLOCK, VK_SCROLL = 0x90, 0x91
LOCK_KEY_NAMES = {VK_CAPITAL: "Caps Lock", VK_NUMLOCK: "Num Lock", VK_SCROLL: "Scroll Lock"}

KASA_KEY_CHOICES = {"capslock": VK_CAPITAL, "insert": VK_INSERT}
# Caret-moving keys: after these the runtime reads the character / word / line at the caret.
# Kasa marks the keys it presses itself, so its hook can tell them from keys other programs send.
KASA_KEY_MARK = 0x4B415341  # "KASA"

NAV_VKS = {VK_BACK, VK_RETURN, VK_TAB, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, VK_DELETE}


def key_name(vk: int) -> str:
    return _KEY_NAMES.get(vk, f"VK{vk:02X}")


class ChordTracker:
    """Decides, for each physical key event, whether to swallow it and which gesture/action it forms."""

    DOUBLE_TAP_S = 0.4
    CAPS_DOUBLE_TAP_S = 0.75

    def __init__(
        self,
        is_bound: Callable[[str], bool],
        help_mode: Callable[[], bool] = lambda: False,
        pass_through_armed: Callable[[], bool] = lambda: False,
        kasa_vks: Optional[Set[int]] = None,
        mode: Callable[[], str] = lambda: "app",
        intercept: Callable[[int, Set[str]], Optional[str]] = lambda vk, mods: None,
        layer_pending: Callable[[], bool] = lambda: False,
        numpad_free: Callable[[], bool] = lambda: True,
        layer_capture: Optional[Callable[[str], bool]] = None,
        feedback_mode: Callable[[], str] = lambda: "off",
        single_letter_navigation: Callable[[], bool] = lambda: True,
        app_intercept: Callable[[str], Optional[str]] = lambda _: None,
        native_observer: Callable[[str], Optional[str]] = lambda _: None,
        pass_through_command: Callable[[str], bool] = lambda _: False,
        take_pass_through: Optional[Callable[[], bool]] = None,
    ) -> None:
        self.single_letter_navigation = single_letter_navigation
        self.app_intercept = app_intercept
        self.native_observer = native_observer
        self._app_swallowed_down: Set[int] = set()
        self.feedback_mode = feedback_mode
        self.command_feedback: Optional[str] = None
        self._escape_down = False
        self.layer_capture = layer_capture
        self.layer_pending = layer_pending  # a layered command waits for its next key (Kasa Classic: Insert+Space)
        self.numpad_free = numpad_free      # False while typing in a text box: the numpad types there
        self.intercept = intercept  # app-specific keys (WhatsApp: Escape in the message box, Ctrl+W)
        self.mode = mode  # "browse" | "focus" (inside a web page) | "app"
        self.is_bound = is_bound
        self.help_mode = help_mode
        self.pass_through_armed = pass_through_armed
        self.pass_through_command = pass_through_command
        self.take_pass_through = take_pass_through
        # The hook owns the immediate one-shot latch. The dispatcher may be busy,
        # and must never decide retroactively whether a physical key was passed.
        self._pass_next = False
        self._passed_down: Set[int] = set()
        self._passed_kasa: Set[int] = set()
        self.kasa_vks: Set[int] = set({VK_CAPITAL, VK_INSERT} if kasa_vks is None else kasa_vks)
        self._kasa_pressed: Set[int] = set()
        self._retired_kasa: Set[int] = set()
        self._retired_commands: Set[int] = set()
        self._native_modifier_down: Set[int] = set()
        self.mods: Set[str] = set()
        self._mod_keys: Dict[str, Set[int]] = {m: set() for m in ("Ctrl", "Alt", "Shift")}
        self.kasa_down: Optional[int] = None
        self.kasa_used = False
        self._last_tap: Tuple[Optional[int], float] = (None, 0.0)
        self._kasa_second_tap = False
        self._swallowed_down: Set[int] = set()
        self._shift_clean = False
        self.win_down = False
        self._win_keys: Set[int] = set()
        # Set when Kasa kept a key pressed with Alt: Word and other programs open their menus when Alt is let go
        # with no other key between. The hook then sends a harmless key, as NVDA does ("menu masking").
        self.mask_menu = False
        # True while another screen reader runs: every key goes straight to it and Kasa forms no gestures.
        self.standby: Callable[[], bool] = lambda: False

    @property
    def pass_through_pending(self) -> bool:
        return self._pass_next

    def wake(self) -> None:
        """Leaving standby: forget modifiers seen before it, so no Shift or Kasa key is stuck."""
        self.mods.clear()
        for keys in self._mod_keys.values():
            keys.clear()
        self._win_keys.clear()
        self.win_down = False
        self._retired_kasa.update(self._kasa_pressed)
        self._retired_commands.update(self._swallowed_down)
        self._kasa_pressed.clear()
        self.kasa_down, self.kasa_used, self._kasa_second_tap = None, False, False
        self._last_tap = (None, 0.0)
        self._shift_clean = False
        self._pass_next = False
        if self.take_pass_through is not None:
            self.take_pass_through()

    def set_kasa_keys(self, keys: Set[int]) -> None:
        """Retire held modifiers until physical release; never leak unmatched native key ups."""
        self._retired_kasa.update(self._kasa_pressed)
        self._retired_commands.update(self._swallowed_down)
        self._kasa_pressed.clear()
        self.kasa_vks = set(keys)
        self.kasa_down = None
        self.kasa_used = False
        self._kasa_second_tap = False
        self._last_tap = (None, 0.0)
        self._pass_next = False

    def _injected_action(self, vk: int, down: bool, from_kasa: bool, mods: frozenset) -> Optional[str]:
        """Keys sent by another program: the on-screen keyboard, Voice Access, AnyDesk or TeamViewer. They are
        never Kasa commands and always reach the app, but an arrow, Home, End, Tab or Enter still moves the caret or
        focus, so Kasa reads where it went, as NVDA does. Kasa's own keys and browse mode are left alone."""
        if from_kasa or not down or vk not in NAV_VKS or "Alt" in mods:
            return None
        try:
            if self.mode() in ("browse", "ocr", "elements", "explore", "pick", "math"):
                return None
        except Exception:
            return None
        return f"key:{vk}" + "".join(f":{mod.lower()}" for mod in ("Ctrl", "Shift") if mod in mods)

    def on_key(self, vk: int, down: bool, injected: bool = False, now: Optional[float] = None,
               extended: bool = True, from_kasa: bool = False,
               injected_mods: frozenset = frozenset()) -> Tuple[bool, Optional[str], Optional[str]]:
        """Route the key normally; expose optional feedback separately from the action."""
        self.command_feedback = None
        physical = _physical_key(vk, extended)
        if not injected:
            # Once a physical press was passed to Windows, its repeats and up
            # event remain native, even after a mode or profile change.
            if physical in self._passed_down:
                if not down:
                    self._passed_down.discard(physical)
                    if physical in self._passed_kasa:
                        self._passed_kasa.discard(physical)
                        # A standalone native Insert/Caps Lock is itself a key.
                        if not self._passed_kasa:
                            self._pass_next = False
                return False, None, None
            if physical in self._retired_commands:
                if not down:
                    self._retired_commands.discard(physical)
                    self._swallowed_down.discard(physical)
                    self._app_swallowed_down.discard(physical)
                return True, None, None
            # A formerly native Caps Lock/Insert must finish its original key
            # press even if it becomes the Kasa modifier during that press.
            if physical in self._native_modifier_down and vk in self.kasa_vks:
                if not down:
                    self._native_modifier_down.discard(physical)
                return False, None, None
            if not down:
                self._native_modifier_down.discard(physical)
            if self.standby():
                self._pass_next = False
                if self.take_pass_through is not None and self.pass_through_armed():
                    self.take_pass_through()
                # Finish consumed presses without running any old commands.
                if physical in self._swallowed_down or physical in self._kasa_pressed or physical in self._retired_kasa:
                    if not down:
                        self._swallowed_down.discard(physical)
                        self._app_swallowed_down.discard(physical)
                        self._kasa_pressed.discard(physical)
                        self._retired_kasa.discard(physical)
                        if self.kasa_down == vk:
                            self.kasa_down = next(iter(self._kasa_pressed)) & 0xFF if self._kasa_pressed else None
                    return True, None, None
                if down and vk in KASA_KEY_CHOICES.values():
                    self._native_modifier_down.add(physical)
                return False, None, None
            # Other commands may arm pass-through through the input manager.
            # Transfer that flag exactly once, before routing any physical key.
            if self.take_pass_through is not None and self.pass_through_armed():
                if self.take_pass_through():
                    self._pass_next = True
            if self._pass_next and physical not in self._retired_kasa:
                if down and (physical in self._swallowed_down or physical in self._kasa_pressed):
                    return True, None, None  # autorepeat of an already consumed press
                if vk in _MOD_OF or vk in (VK_LWIN, VK_RWIN):
                    # Track ordinary OS modifiers, but the terminal key consumes
                    # the latch. Do not pause or stop speech as a side effect.
                    self._route_key(vk, down, injected, now, extended, from_kasa, injected_mods)
                    self._shift_clean = False
                    return False, None, None
                if down:
                    self._last_tap = (None, 0.0)
                    self._shift_clean = False
                    if self.kasa_down is not None:
                        self.kasa_used = True
                    self._passed_down.add(physical)
                    if vk in self.kasa_vks:
                        # A new Kasa modifier may be part of the native chord
                        # (or a standalone Insert/Caps Lock); pass it physically.
                        self._passed_kasa.add(physical)
                    else:
                        self._pass_next = False
                    return False, None, None
        repeat_escape = self._escape_down
        if not injected and vk == VK_ESCAPE:
            self._escape_down = down
        help_on = self.help_mode()
        passthrough = self.pass_through_armed()
        was_swallowed = not injected and down and physical in self._swallowed_down
        result = self._route_key(vk, down, injected, now, extended, from_kasa, injected_mods)
        if not injected and down and not result[0] and vk in KASA_KEY_CHOICES.values():
            self._native_modifier_down.add(physical)
        if was_swallowed and (not result[0] or result[1] == "restart:shortcut"):
            # A physical key whose original press was consumed must remain consumed
            # until release. Otherwise focus/mode changes leak an unmatched native press.
            return True, None, None
        if not down or injected or help_on or passthrough or self.win_down or self.kasa_down is not None:
            return result
        mode = self.feedback_mode()
        if mode == "off" or vk in _MOD_OF or vk in LOCK_KEY_NAMES or vk in (VK_LWIN, VK_RWIN):
            return result
        if vk == VK_ESCAPE and not self.mods:
            if not repeat_escape:
                self.command_feedback = "Escape"
            return result
        if mode != "commands" or result[0]:
            return result  # consumed screen reader commands already give their own feedback
        mods = self.mods
        if {"Ctrl", "Alt"} <= mods:
            return result  # AltGr can produce printable (including protected) text
        if vk in NAV_VKS or vk == VK_ESCAPE or 0x70 <= vk <= 0x87 or vk in (VK_INSERT, 0x2C, 0x5D, 0x13) or (
                mods & {"Ctrl", "Alt"} and vk in _KEY_NAMES):
            name = {0x2C: "Print Screen", 0x5D: "Applications", 0x13: "Pause", 0x21: "Page Up",
                    0x22: "Page Down"}.get(vk, key_name(vk))
            self.command_feedback = " plus ".join([m for m in _MOD_ORDER if m in mods] + [name])
        return result

    def _route_key(self, vk: int, down: bool, injected: bool = False, now: Optional[float] = None,
                   extended: bool = True, from_kasa: bool = False,
                   injected_mods: frozenset = frozenset()) -> Tuple[bool, Optional[str], Optional[str]]:
        """Return (swallow, gesture, action). gesture -> InputManager; action -> runtime built-ins."""
        now = time.monotonic() if now is None else now
        physical = _physical_key(vk, extended)
        if injected:
            return False, None, self._injected_action(vk, down, from_kasa, injected_mods)

        # Held keys retired by a profile change remain swallowed until physical release.
        if physical in self._retired_kasa:
            if not down:
                self._retired_kasa.discard(physical)
            return True, None, None

        # Kasa modifier keys may overlap. Keep the remaining physical key active,
        # and never interpret an overlap or an autorepeat as a double tap.
        if vk in self.kasa_vks:
            if down:
                if physical in self._kasa_pressed:
                    return True, None, None
                self._kasa_pressed.add(physical)
                if self.kasa_down is None:
                    self.kasa_down, self.kasa_used = vk, False
                    last_physical, released_at = self._last_tap
                    window = self.CAPS_DOUBLE_TAP_S if vk == VK_CAPITAL else self.DOUBLE_TAP_S
                    self._kasa_second_tap = last_physical == physical and 0 <= now - released_at <= window
                    self._last_tap = (None, 0.0)
                else:
                    self.kasa_used = True
                    self._kasa_second_tap = False
                return True, None, None
            was_pressed = physical in self._kasa_pressed
            self._kasa_pressed.discard(physical)
            if not was_pressed:
                return False, None, None
            if self.kasa_down == vk:
                self.kasa_down = next(iter(self._kasa_pressed)) & 0xFF if self._kasa_pressed else None
            if not self._kasa_pressed and not self.kasa_used:
                if self._kasa_second_tap:
                    self._last_tap = (None, 0.0)
                    return True, None, ("toggle_capslock" if vk == VK_CAPITAL else "send_insert")
                self._last_tap = (physical, now)
            return True, None, None

        if down:
            self._last_tap = (None, 0.0)
            if self.kasa_down is not None:
                self.kasa_used = True

        # Windows shortcuts remain native except specifically bound Classic mouse locks.
        if vk in (VK_LWIN, VK_RWIN):
            if down:
                self.last_win_key = time.monotonic()  # Windows shortcuts count as keys you pressed (0.56.86)
                self._win_keys.add(vk)
                self._shift_clean = False
            else:
                self._win_keys.discard(vk)
            self.win_down = bool(self._win_keys)
            return False, None, None

        # Ordinary modifiers
        mod = _MOD_OF.get(vk)
        if mod is not None:
            action = None
            if down:
                if mod != "Shift":
                    self._shift_clean = False
                if mod not in self.mods and mod == "Ctrl" and self.kasa_down is None and not self.win_down:
                    action = "stop_speech"
                if mod == "Shift" and "Shift" not in self.mods:
                    self._shift_clean = len(self.mods) == 0 and self.kasa_down is None and not self.win_down
                self._mod_keys[mod].add(vk)
                self.mods.add(mod)
            else:
                self._mod_keys[mod].discard(vk)
                if not self._mod_keys[mod]:
                    self.mods.discard(mod)
                    if mod == "Shift" and self._shift_clean:
                        action = "pause_resume_speech"
                    self._shift_clean = False
            return False, None, action

        if down:
            self._shift_clean = False

        # Key up: read lock keys after Windows has processed the physical key press.
        if not down:
            if physical in self._swallowed_down:
                self._swallowed_down.discard(physical)
                self._app_swallowed_down.discard(physical)
                return True, None, None
            if vk in LOCK_KEY_NAMES:
                return False, None, f"lock_state:{vk}"
            return False, None, None

        if self.win_down:
            self.last_win_key = time.monotonic()  # Windows+M, Windows+D...: Kasa must not undo what they did
            if vk in (ord("N"), ord("A")) and not self.mods and self.kasa_down is None:
                self.last_notification_key = self.last_win_key
            # Only the foreground REAPER dialog can reserve its explicit bookmark chords.
            if (vk == VK_TAB and self.mods in (set(), {"Ctrl"}) and self.kasa_down is None
                    and not self.pass_through_armed() and not self.help_mode() and not self.layer_pending()):
                if physical in self._app_swallowed_down:
                    return True, None, None
                app_command = self.app_intercept("ctrl+win+tab" if "Ctrl" in self.mods else "win+tab")
                if app_command:
                    self._swallowed_down.add(physical)
                    self._app_swallowed_down.add(physical)
                    self.mask_menu = True
                    return True, app_command, None
            if (vk in (0x21, 0x22, 0x26, 0x28) and self.mods == {"Ctrl", "Alt"} and self.kasa_down is None
                    and not self.pass_through_armed() and not self.layer_pending()):
                gesture = "ctrl+alt+win+" + ("pageup" if vk in (0x21, 0x26) else "pagedown")
                if self.is_bound(gesture):
                    self._swallowed_down.add(physical)
                    self.mask_menu = True
                    return True, gesture, None
            contextual = ((vk == 0x4B and self.mods in ({"Ctrl"}, {"Alt"}))
                          or (vk == 0x4A and self.mods in ({"Ctrl"}, {"Ctrl", "Shift"}))
                          or (vk in (0x25, 0x26, 0x27, 0x28) and self.mods == {"Alt"})
                          or (vk in (0xBC, 0xBE, 0x0C) and not self.mods))
            if (contextual and self.kasa_down is None
                    and not self.pass_through_armed() and not self.layer_pending() and not self.help_mode()):
                special = self.intercept(vk, self.mods | {"Win"})
                if special:
                    if physical in self._swallowed_down and not special.startswith("browse:table_move_"):
                        return True, None, None
                    self._swallowed_down.add(physical)
                    self.mask_menu = True
                    return True, special, None
            if (vk == 0x58 and not self.mods and self.kasa_down is not None
                    and not self.pass_through_armed() and not self.layer_pending()):
                # JAWS Windows+Insert+X reads the clipboard (0.57.9). Windows+X alone stays Windows' own menu.
                gesture = "kasa+win+x"
                if self.is_bound(gesture):
                    self.kasa_used = True
                    self._swallowed_down.add(physical)
                    self.mask_menu = True
                    return True, gesture, None
            if (vk in (0x38, 0x39) and self.mods == {"Ctrl"} and self.kasa_down is None
                    and not self.pass_through_armed() and not self.layer_pending()):
                gesture = "ctrl+win+" + chr(vk)
                if self.is_bound(gesture):
                    if physical in self._swallowed_down:
                        return True, None, None
                    self._swallowed_down.add(physical)
                    self.mask_menu = True
                    return True, gesture, None
            return False, None, None

        mods = set(self.mods)
        if self.kasa_down is not None:
            self.kasa_used = True
            mods.add("Kasa")
        gesture = canonical_gesture("+".join([m for m in _MOD_ORDER if m in mods] + [key_name(vk)])) \
            if mods else key_name(vk).lower()
        # Windows marks the number pad's Enter as extended, and the number pad's arrows, Home... as not extended.
        pad = ("NumpadEnter" if extended else None) if vk == VK_RETURN else (None if extended else NUMPAD_NAV.get(vk))
        if pad:
            # Only when the profile gives the number pad key a command: otherwise it stays an arrow, Home, Enter...
            pad_gesture = canonical_gesture("+".join([m for m in _MOD_ORDER if m in mods] + [pad])) \
                if mods else pad.lower()
            if self.is_bound(pad_gesture) or pad == "Numpad5":
                gesture = pad_gesture

        if gesture in {"kasa+f12", "kasa+numpadslash", "kasa+numpadstar", "shift+numpadslash", "shift+numpadstar",
                       "kasa+ctrl+numpadslash", "kasa+ctrl+[", "kasa+ctrl+]", "kasa+ctrl+8",
                       "shift+numpadplus", "kasa+shift+;"} and physical in self._swallowed_down:
            return True, None, None  # holding the clock or mouse lock key must not trigger repeated commands
        if self.pass_through_armed():
            return False, gesture, None  # InputManager clears the flag and the key reaches the app
        if physical in self._app_swallowed_down:
            return True, None, None
        if not self.help_mode() and not self.layer_pending():
            app_command = self.app_intercept(gesture)
            if app_command:
                self._swallowed_down.add(physical)
                self._app_swallowed_down.add(physical)
                self.mask_menu = "Alt" in mods
                return True, app_command, None
        if (self.layer_capture(gesture) if self.layer_capture is not None else self.layer_pending()):
            # The next key of a layered command (J after Insert+Space): Kasa's, never the program's.
            self._swallowed_down.add(physical)
            return True, gesture, None
        if "Kasa" in mods and not self.help_mode() and self.pass_through_command(gesture):
            if physical in self._swallowed_down:
                return True, None, None
            self._pass_next = True
            self._swallowed_down.add(physical)
            self.mask_menu = "Alt" in mods
            # Announce asynchronously, but do not dispatch the arm command a
            # second time. The hook has already made the key-routing decision.
            return True, gesture, "pass_through_armed"
        # With Num Lock on, the number pad types digits: those stay digits (Kasa+digit is still a Kasa chord).
        typed_digit = 0x60 <= vk <= 0x69 or vk == 0x6E
        if is_numpad_gesture(gesture) and not typed_digit and self.is_bound(gesture) and self.numpad_free():
            self._swallowed_down.add(physical)
            self.mask_menu = "Alt" in mods
            return True, gesture, None
        # Classic rate adjustments have a documented modifier-only chord; no Kasa key is required.
        if gesture in ("ctrl+alt+pageup", "ctrl+alt+pagedown", "alt+delete") and self.is_bound(gesture):
            self._swallowed_down.add(physical)
            self.mask_menu = True
            return True, gesture, None
        if self.help_mode() or ("Kasa" in mods and self.is_bound(gesture)):
            self._swallowed_down.add(physical)
            self.mask_menu = "Alt" in mods
            return True, gesture, None
        if "Kasa" in mods:
            # Unbound Kasa chord: swallow so stray chords never type into the app.
            self._swallowed_down.add(physical)
            self.mask_menu = "Alt" in mods
            return True, gesture, None
        special = self.intercept(vk, mods)
        if special:
            self._swallowed_down.add(physical)
            self.mask_menu = "Alt" in mods
            return True, special, None
        # Browse mode: navigation keys move Kasa's browse cursor and never reach the page.
        current_mode = self.mode()
        if current_mode == "math" and not mods:
            simple = {0x25: "left", 0x27: "right", 0x26: "up", 0x28: "down",
                      0x24: "home", 0x23: "end", VK_SPACE: "space", VK_RETURN: "enter", VK_ESCAPE: "escape"}
            command = simple.get(vk) or (chr(vk) if 0x31 <= vk <= 0x39 else None)
            if command:
                self._swallowed_down.add(physical)
                return True, "browse:" + command, None
        if current_mode in ("ocr", "elements", "explore", "pick") and vk == VK_ESCAPE and not mods:
            self._swallowed_down.add(physical)
            return True, "browse:escape", None
        if current_mode == "browse" and mods == {"Ctrl", "Alt"} and vk in (0x25, 0x26, 0x27, 0x28, 0x24, 0x23, 0x21, 0x22):
            self._swallowed_down.add(physical)  # table navigation, like NVDA (Home, End, Page Up, Page Down: the edges)
            return True, "browse:cell_" + {0x25: "left", 0x26: "up", 0x27: "right", 0x28: "down", 0x24: "home",
                                           0x23: "end", 0x21: "pageup", 0x22: "pagedown"}[vk], None
        if current_mode in ("browse", "ocr", "elements", "explore", "pick") and "Alt" not in mods:
            if (current_mode == "browse" and not ({"Ctrl", "Alt"} & mods)
                    and (0x41 <= vk <= 0x5A or 0x30 <= vk <= 0x39 or vk in _PUNCTUATION)
                    and not self.single_letter_navigation()):
                return False, None, "native_shortcut"  # native web-app shortcut, not typing echo or quick navigation
            g = self._browse_gesture(vk, mods)
            if g == "browse:select_all" and current_mode not in ("browse", "ocr"):
                g = None
            if g:
                self._swallowed_down.add(physical)
                return True, g, None
        elif current_mode == "focus" and vk == VK_ESCAPE and not mods:
            self._swallowed_down.add(physical)
            return True, "browse:escape", None
        # Observe only native presses after all Kasa consumption/help rules.
        observed = self.native_observer(gesture) if current_mode in ("app", "focus", "focus_locked") else None
        native_action = None
        if (vk == 0x56 and mods == {"Ctrl"}) or (vk == VK_INSERT and mods == {"Shift"}):
            native_action = "paste"
        elif vk == 0x41 and mods == {"Ctrl"}:
            native_action = "edit:select_all"
        elif ((vk in (0x58, 0x59, 0x5A) and mods == {"Ctrl"})
                or (vk == 0x5A and mods == {"Ctrl", "Shift"})):
            native_action = "edit:mutation"
        elif vk in NAV_VKS and "Alt" not in mods:
            modifiers = "".join(f":{mod.lower()}" for mod in ("Ctrl", "Shift") if mod in mods)
            native_action = f"key:{vk}{modifiers}"
        elif not ({"Ctrl", "Alt"} & mods):
            native_action = f"key:{vk}"
        if observed:
            # Preserve existing paste/selection/caret/typing handling alongside observation.
            return False, None, observed + "|" + (native_action or "")
        return False, None, native_action



    @staticmethod
    def _browse_gesture(vk: int, mods: Set[str]) -> Optional[str]:
        ctrl, shift = "Ctrl" in mods, "Shift" in mods
        simple = {0x26: "up", 0x28: "down", 0x25: "left", 0x27: "right", 0x24: "home", 0x23: "end",
                  0x21: "pageup", 0x22: "pagedown", VK_RETURN: "enter", VK_SPACE: "space"}
        if ctrl and not shift and vk == 0x41:
            return "browse:select_all"
        if vk == 0x77 and not ctrl and not shift:
            from ..reading.browse_buffer import PROFILE_QUICK_NAV
            if "f8" in PROFILE_QUICK_NAV:
                return "browse:f8"  # Kasa Classic: JAWS's Select element
        if ctrl and not shift and vk in (0x24, 0x23):
            return {0x24: "browse:top", 0x23: "browse:bottom"}[vk]
        if (ctrl or shift) and vk in (0x25, 0x26, 0x27, 0x28, 0x24, 0x23):
            # Like NVDA: Ctrl moves by word or paragraph, Shift selects (Kasa copies with Ctrl+C).
            return "browse:" + ("ctrl+" if ctrl else "") + ("shift+" if shift else "") + simple[vk]
        if ctrl:
            return None
        if vk in simple:
            return "browse:" + simple[vk]
        if 0x41 <= vk <= 0x5A or 0x30 <= vk <= 0x39:
            return "browse:" + ("shift+" if shift else "") + chr(vk).lower()
        mark = _PUNCTUATION.get(vk)
        if mark:
            # Taken only when the keyboard profile gives it a quick key (Kasa Classic: ' tab control, - separator).
            from ..reading.browse_buffer import PROFILE_QUICK_NAV, QUICK_NAV
            if ("shift+" + mark if shift else mark) in PROFILE_QUICK_NAV:
                return "browse:" + ("shift+" if shift else "") + mark
            if mark in PROFILE_QUICK_NAV or mark in QUICK_NAV:
                return "browse:" + ("shift+" if shift else "") + mark
        return None


_PUNCTUATION = {0xBC: ",", 0xBE: ".", 0xDE: "'", 0xBD: "-", 0xBF: "/", 0xBA: ";"}


def hook_seems_lost(last_input_tick: int, last_hook_tick: int, now_tick: int, last_repair_tick: int,
                    pointer_moved: bool, quiet_ms: int = 3000, repair_gap_ms: int = 10000) -> bool:
    """True when Windows saw input but Kasa's keyboard hook has heard nothing for a while.

    Windows silently removes a low-level hook that once answered too slowly; the screen reader then stops
    hearing keys until it restarts. Ticks are GetTickCount values (milliseconds, wrapping at 2**32).
    Mouse movement also counts as input, so a moving pointer is never taken as a sign of a lost hook, and
    repairs are at least ``repair_gap_ms`` apart so mouse clicks or wheel turns cannot cause a repair loop.
    """
    if pointer_moved:
        return False
    wrap = 0xFFFFFFFF
    input_after_hook = (last_input_tick - last_hook_tick) & wrap
    if input_after_hook > wrap // 2 or input_after_hook < quiet_ms:
        return False  # the hook heard input within the last few seconds of input: it is alive
    if ((now_tick - last_input_tick) & wrap) > 5000:
        return False  # only fresh input counts: someone is pressing keys right now and getting nothing
    return ((now_tick - last_repair_tick) & wrap) >= repair_gap_ms


class Win32KeyboardHook:  # pragma: no cover - Windows only
    WH_KEYBOARD_LL = 13
    WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP, WM_QUIT = 0x100, 0x101, 0x104, 0x105, 0x12
    LLKHF_INJECTED = 0x10

    def __init__(self, tracker: ChordTracker, on_event: Callable[[Optional[str], Union[str, tuple, None]], None]) -> None:
        if sys.platform != "win32":
            raise RuntimeError("Win32KeyboardHook requires Windows")
        import ctypes
        from ctypes import wintypes

        self.ctypes, self.wintypes = ctypes, wintypes
        self.tracker = tracker
        self.on_event = on_event
        self.thread_id = 0
        self._stop_requested = threading.Event()
        self.on_ready = None
        self._hook = None
        self.last_hook_tick = 0
        self.last_repair_tick = 0
        self.repairs = 0
        self._last_pointer = None
        # Raw keyboard input: Windows reports every real key here, apart from hooks. GetLastInputInfo also
        # counts mouse clicks, wheel and touchpad taps, which made Kasa "repair" a healthy hook up to six
        # times a minute (183 times in three hours on 15 December). With raw input only keys count.
        self.raw_ok = False
        self.last_raw_key_tick = 0
        self._raw_proc = None
        self._raw_hwnd = None
        self._raw_class_registered = False
        self._recovery = None

        class KBDLLHOOKSTRUCT(ctypes.Structure):
            _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD), ("flags", wintypes.DWORD),
                        ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

        self.KBD = KBDLLHOOKSTRUCT
        LRESULT = ctypes.c_ssize_t
        self.HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
        u32 = ctypes.WinDLL("user32", use_last_error=True)
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        u32.SetWindowsHookExW.argtypes = [ctypes.c_int, self.HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
        u32.SetWindowsHookExW.restype = ctypes.c_void_p
        u32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
        u32.CallNextHookEx.restype = LRESULT
        u32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
        u32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
        u32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        u32.keybd_event.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ctypes.c_size_t]
        u32.GetKeyState.argtypes = [ctypes.c_int]
        u32.GetKeyState.restype = ctypes.c_short
        u32.GetForegroundWindow.restype = wintypes.HWND
        u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.c_void_p]
        u32.GetWindowThreadProcessId.restype = wintypes.DWORD
        u32.GetKeyboardLayout.argtypes = [wintypes.DWORD]
        u32.GetKeyboardLayout.restype = ctypes.c_void_p
        u32.ToUnicodeEx.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_ubyte), wintypes.LPWSTR,
                                    ctypes.c_int, wintypes.UINT, ctypes.c_void_p]
        k32.GetTickCount.restype = wintypes.DWORD

        class LASTINPUTINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

        self.LASTINPUTINFO = LASTINPUTINFO
        u32.GetLastInputInfo.argtypes = [ctypes.POINTER(LASTINPUTINFO)]
        u32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
        k32.GetModuleHandleW.restype = wintypes.HMODULE
        k32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        self.u32, self.k32 = u32, k32
        self._proc = self.HOOKPROC(self._callback)  # keep a reference: GC would crash the hook

    WM_APP_REHOOK = 0x8000 + 0x4B  # WM_APP + 'K'

    def _callback(self, n_code: int, w_param: int, l_param: int) -> int:
        try:
            self.last_hook_tick = self.k32.GetTickCount()
            if n_code == 0:
                kb = self.ctypes.cast(l_param, self.ctypes.POINTER(self.KBD)).contents
                stamp = (int(kb.vkCode), int(kb.scanCode), int(kb.flags), int(kb.time), int(w_param))
                if stamp == getattr(self, "_last_stamp", None):
                    # While a repaired hook replaces the old one both are installed for a moment, and the same
                    # key reaches Kasa twice: handle it once.
                    return self.u32.CallNextHookEx(None, n_code, w_param, l_param)
                self._last_stamp = stamp
                down = w_param in (self.WM_KEYDOWN, self.WM_SYSKEYDOWN)
                injected = bool(kb.flags & self.LLKHF_INJECTED)
                capture = getattr(self, "remote_capture", None)
                if capture is not None and not injected:
                    # Remote help, controlling the other computer: the key goes there, not here.
                    if capture(int(kb.vkCode), int(kb.scanCode), down, bool(kb.flags & 0x01)):
                        return 1
                from_kasa = injected and int(kb.dwExtraInfo or 0) == KASA_KEY_MARK
                mods = frozenset()
                if injected and not from_kasa:
                    held = self.u32.GetAsyncKeyState
                    mods = frozenset(name for vk_, name in ((0x11, "Ctrl"), (0x10, "Shift"), (0x12, "Alt"))
                                     if held(vk_) & 0x8000)
                swallow, gesture, action = self.tracker.on_key(
                    int(kb.vkCode), down, injected, extended=bool(kb.flags & 0x01), from_kasa=from_kasa,
                    injected_mods=mods)
                if action and action.startswith(("word_feedback:", "office_feedback:")):
                    observation, _, native_action = action.partition("|")
                    if native_action.startswith("key:"):
                        native_action = self._translate(int(kb.vkCode), int(kb.scanCode), native_action)
                    action = observation + "|" + (native_action or "")
                elif action and action.startswith("key:"):
                    action = self._translate(int(kb.vkCode), int(kb.scanCode), action)
                if self.tracker.mask_menu:
                    self.tracker.mask_menu = False
                    self.send_key(0xFF)  # an unused key: Alt is no longer "pressed alone", so no menu opens
                feedback = self.tracker.command_feedback
                if feedback:
                    self.on_event(gesture, ("command_feedback", feedback, action))
                elif gesture or action:
                    self.on_event(gesture, action)
                if swallow:
                    return 1
        except Exception:
            pass
        return self.u32.CallNextHookEx(None, n_code, w_param, l_param)

    def _translate(self, vk: int, scan: int, action: str) -> Optional[str]:
        """Translate printable keys and retain modifiers on navigation keys."""
        if vk in NAV_VKS:
            return "nav:" + action[4:]
        state = (self.ctypes.c_ubyte * 256)()
        if "Shift" in self.tracker.mods:
            state[VK_SHIFT] = 0x80
        if self.u32.GetKeyState(VK_CAPITAL) & 1:
            state[VK_CAPITAL] = 0x01
        hwnd = self.u32.GetForegroundWindow()
        layout = self.u32.GetKeyboardLayout(self.u32.GetWindowThreadProcessId(hwnd, None))
        buf = self.ctypes.create_unicode_buffer(8)
        # wFlags 0x4: do not change kernel keyboard state (keeps dead keys working for the app)
        n = self.u32.ToUnicodeEx(vk, scan, state, buf, 8, 0x4, layout)
        if n == 1 and buf.value and buf.value.isprintable():
            return f"char:{buf.value}"
        return None

    def last_input_tick(self) -> Optional[int]:
        info = self.LASTINPUTINFO()
        info.cbSize = self.ctypes.sizeof(info)
        return info.dwTime if self.u32.GetLastInputInfo(self.ctypes.byref(info)) else None

    def send_key(self, vk: int) -> None:
        self.u32.keybd_event(vk, 0, 0, KASA_KEY_MARK)
        self.u32.keybd_event(vk, 0, 0x0002, KASA_KEY_MARK)  # KEYEVENTF_KEYUP

    def send_chord(self, vks) -> None:
        """Press keys together (Ctrl+Backspace, Shift+End): down in order, up in reverse."""
        # Arrows, the Windows key, Print Screen and the media and volume keys are "extended" keys: without the
        # flag, Windows+Down Arrow or the volume keys can arrive as something else.
        extended = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2C, 0x2D, 0x2E, 0x5B, 0x5C,
                    0xAD, 0xAE, 0xAF, 0xB0, 0xB1, 0xB2, 0xB3}
        for vk in vks:
            self.u32.keybd_event(vk, 0, 0x0001 if vk in extended else 0, KASA_KEY_MARK)
        for vk in reversed(vks):
            self.u32.keybd_event(vk, 0, 0x0002 | (0x0001 if vk in extended else 0), KASA_KEY_MARK)

    def send_remote_key(self, vk: int, scan: int, down: bool, extended: bool) -> None:
        """A key from the helper in a remote session: as if typed here, so Kasa's own commands work too."""
        flags = (0x0001 if extended else 0) | (0 if down else 0x0002)
        self.u32.keybd_event(vk & 0xFF, scan & 0xFF, flags, 0)

    def send_text(self, text: str, *, guard: Optional[Callable[[], bool]] = None) -> bool:
        """Type text into the focused control as Unicode key presses (any language, any symbol). New lines press
        Enter. Kasa's own hook ignores these injected keys, so they are not echoed letter by letter."""
        ctypes, wintypes = self.ctypes, self.wintypes

        class KeyboardInput(ctypes.Structure):
            _fields_ = [("vk", wintypes.WORD), ("scan", wintypes.WORD), ("flags", wintypes.DWORD),
                        ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]

        class MouseInput(ctypes.Structure):
            _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG), ("mouse_data", wintypes.DWORD),
                        ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]

        class InputEvent(ctypes.Union):
            _fields_ = [("keyboard", KeyboardInput), ("mouse", MouseInput)]

        class Input(ctypes.Structure):
            _fields_ = [("type", wintypes.DWORD), ("event", InputEvent)]

        events = []
        for ch in text.replace("\r\n", "\n"):
            if ch == "\n":
                events += [Input(1, InputEvent(keyboard=KeyboardInput(VK_RETURN, 0, 0, 0, KASA_KEY_MARK))),
                           Input(1, InputEvent(keyboard=KeyboardInput(VK_RETURN, 0, 0x0002, 0, KASA_KEY_MARK)))]
                continue
            units = ch.encode("utf-16-le")
            for i in range(0, len(units), 2):
                unit = int.from_bytes(units[i:i + 2], "little")
                events += [Input(1, InputEvent(keyboard=KeyboardInput(0, unit, 0x0004, 0, KASA_KEY_MARK))),
                           Input(1, InputEvent(keyboard=KeyboardInput(0, unit, 0x0004 | 0x0002, 0, KASA_KEY_MARK)))]
        for start in range(0, len(events), 200):  # in batches, so a long message does not flood the queue
            batch = events[start:start + 200]
            if guard is not None and not guard():
                return False
            # SendInput may accept only some events. Never retry or send later batches after a partial write.
            if self.u32.SendInput(len(batch), (Input * len(batch))(*batch), ctypes.sizeof(Input)) != len(batch):
                return False
            time.sleep(0.01)
        return True

    def lock_key_is_on(self, vk: int) -> bool:
        return bool(self.u32.GetKeyState(vk) & 1)

    def toggle_capslock(self) -> bool:
        """Send a physical Caps Lock scan-code pair through Windows."""
        ctypes, wintypes = self.ctypes, self.wintypes

        class KeyboardInput(ctypes.Structure):
            _fields_ = [("vk", wintypes.WORD), ("scan", wintypes.WORD), ("flags", wintypes.DWORD),
                        ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]

        class MouseInput(ctypes.Structure):
            _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG), ("mouse_data", wintypes.DWORD),
                        ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]

        class InputEvent(ctypes.Union):
            _fields_ = [("keyboard", KeyboardInput), ("mouse", MouseInput)]

        class Input(ctypes.Structure):
            _fields_ = [("type", wintypes.DWORD), ("event", InputEvent)]

        scan = self.u32.MapVirtualKeyW(VK_CAPITAL, 0)
        if not scan:
            return False
        events = (Input * 2)(
            Input(1, InputEvent(keyboard=KeyboardInput(0, scan, 0x0008, 0, 0))),
            Input(1, InputEvent(keyboard=KeyboardInput(0, scan, 0x0008 | 0x0002, 0, 0))),
        )
        return self.u32.SendInput(2, events, ctypes.sizeof(Input)) == 2

    def _install(self) -> None:
        self._hook = self.u32.SetWindowsHookExW(self.WH_KEYBOARD_LL, self._proc, self.k32.GetModuleHandleW(None), 0)
        if not self._hook:
            raise OSError(self.ctypes.get_last_error(), "SetWindowsHookExW failed")
        self.last_hook_tick = self.k32.GetTickCount()

    def _raw_input_start(self) -> None:
        """A message-only window on the hook thread that receives raw keyboard input (WM_INPUT) from every
        program. Any failure leaves the older check in place."""
        ctypes, wintypes = self.ctypes, self.wintypes
        LRESULT = ctypes.c_ssize_t
        WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        u32, k32 = self.u32, self.k32
        u32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        u32.DefWindowProcW.restype = LRESULT

        def proc(hwnd, msg, wparam, lparam):
            if msg == 0x00FF:  # WM_INPUT: a real key, from any program
                self.last_raw_key_tick = k32.GetTickCount()
            return u32.DefWindowProcW(hwnd, msg, wparam, lparam)
        self._raw_proc = WNDPROC(proc)

        class WNDCLASSW(ctypes.Structure):
            _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                        ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HANDLE),
                        ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HANDLE),
                        ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]

        class RAWINPUTDEVICE(ctypes.Structure):
            _fields_ = [("usUsagePage", wintypes.USHORT), ("usUsage", wintypes.USHORT),
                        ("dwFlags", wintypes.DWORD), ("hwndTarget", wintypes.HWND)]
        instance = k32.GetModuleHandleW(None)
        wc = WNDCLASSW()
        wc.lpfnWndProc = self._raw_proc
        wc.hInstance = instance
        wc.lpszClassName = "KasaRawKeys"
        u32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
        self._raw_class_registered = bool(u32.RegisterClassW(ctypes.byref(wc)))
        u32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND,
                                        wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
        u32.CreateWindowExW.restype = wintypes.HWND
        hwnd = u32.CreateWindowExW(0, "KasaRawKeys", None, 0, 0, 0, 0, 0, wintypes.HWND(-3), None, instance, None)
        if not hwnd:
            return
        self._raw_hwnd = hwnd  # destroy it even if registration fails
        self._raw_device_type = RAWINPUTDEVICE
        device = RAWINPUTDEVICE(1, 6, 0x00000100, hwnd)  # generic desktop keyboard, RIDEV_INPUTSINK
        u32.RegisterRawInputDevices.argtypes = [ctypes.POINTER(RAWINPUTDEVICE), wintypes.UINT, wintypes.UINT]
        if u32.RegisterRawInputDevices(ctypes.byref(device), 1, ctypes.sizeof(RAWINPUTDEVICE)):
            self.raw_ok = True

    def _raw_input_stop(self) -> None:
        ctypes, wintypes = self.ctypes, self.wintypes
        try:
            if self.raw_ok:
                device = self._raw_device_type(1, 6, 1, None)  # RIDEV_REMOVE
                self.u32.RegisterRawInputDevices(ctypes.byref(device), 1, ctypes.sizeof(device))
        finally:
            self.raw_ok = False
            if self._raw_hwnd:
                self.u32.DestroyWindow.argtypes = [wintypes.HWND]
                self.u32.DestroyWindow(self._raw_hwnd)
                self._raw_hwnd = None
            if self._raw_class_registered:
                self.u32.UnregisterClassW.argtypes = [wintypes.LPCWSTR, wintypes.HINSTANCE]
                self.u32.UnregisterClassW("KasaRawKeys", self.k32.GetModuleHandleW(None))
                self._raw_class_registered = False

    def check_alive(self) -> bool:
        """Called about once a second from the watchdog thread. Asks the hook thread to reinstall the hook
        when keys seem to have stopped reaching Kasa. Returns True when a repair was requested."""
        if not self.thread_id or not self._hook:
            return False
        if self.raw_ok:
            # Real keys arrived but the hook heard none of them for three seconds: the hook is gone.
            now = self.k32.GetTickCount()
            if not self.last_raw_key_tick or not hook_seems_lost(self.last_raw_key_tick, self.last_hook_tick, now,
                                                                 self.last_repair_tick, False):
                return False
            self.last_repair_tick = now
            self.repairs += 1
            self.u32.PostThreadMessageW(self.thread_id, self.WM_APP_REHOOK, 0, 0)
            return True
        info = self.LASTINPUTINFO()
        info.cbSize = self.ctypes.sizeof(info)
        if not self.u32.GetLastInputInfo(self.ctypes.byref(info)):
            return False
        pt = self.wintypes.POINT()
        self.u32.GetCursorPos(self.ctypes.byref(pt))
        pointer = (pt.x, pt.y)
        moved = self._last_pointer is not None and pointer != self._last_pointer
        self._last_pointer = pointer
        now = self.k32.GetTickCount()
        if not hook_seems_lost(int(info.dwTime), self.last_hook_tick, now, self.last_repair_tick, moved):
            return False
        self.last_repair_tick = now
        self.repairs += 1
        self.u32.PostThreadMessageW(self.thread_id, self.WM_APP_REHOOK, 0, 0)
        return True

    def run(self) -> None:
        """Install the hook and pump messages on this thread until stop()."""
        # Make the message queue before publishing the thread ID; early shutdown must not lose WM_QUIT.
        msg = self.wintypes.MSG()
        self.u32.PeekMessageW.argtypes = [self.ctypes.POINTER(self.wintypes.MSG), self.wintypes.HWND,
                                         self.wintypes.UINT, self.wintypes.UINT, self.wintypes.UINT]
        self.u32.PeekMessageW(self.ctypes.byref(msg), None, 0, 0, 0)
        self.thread_id = self.k32.GetCurrentThreadId()
        if self._stop_requested.is_set():
            self.thread_id = 0
            return
        try:
            self._install()
        except Exception:
            self.thread_id = 0
            raise
        try:
            self._raw_input_start()
        except Exception:
            self.raw_ok = False  # the older check stays
        msg = self.wintypes.MSG()
        timer = 0
        last_pulse = 0.0
        safe = getattr(self, "recovery_safe", None)
        if safe is not None:
            try:
                from .process_supervisor import Supervisor
                self.u32.SetTimer.argtypes = [self.wintypes.HWND, self.ctypes.c_size_t,
                                             self.wintypes.UINT, self.ctypes.c_void_p]
                self.u32.SetTimer.restype = self.ctypes.c_size_t
                self.u32.KillTimer.argtypes = [self.wintypes.HWND, self.ctypes.c_size_t]
                timer = self.u32.SetTimer(None, 0, 1000, None)
                if timer:
                    self._recovery = Supervisor.start()
            except Exception:
                pass  # recovery is optional; the input loop must still run
        try:
            if self.on_ready is not None and not self._stop_requested.is_set():
                self.on_ready()  # only a signal, never an optional startup service
            while not self._stop_requested.is_set():
                result = self.u32.GetMessageW(self.ctypes.byref(msg), None, 0, 0)
                if result == 0:
                    break
                if result < 0:
                    raise OSError(self.ctypes.get_last_error(), "Keyboard message pump failed")
                now = time.monotonic()
                if self._recovery is not None and now - last_pulse >= 0.5:
                    self._recovery.pulse(safe)
                    last_pulse = now
                if timer and msg.message == 0x113 and not msg.hWnd and msg.wParam == timer:
                    continue
                if msg.message == self.WM_APP_REHOOK and not msg.hWnd:
                    old = self._hook
                    try:
                        self._install()  # the new hook first, so no key slips through
                    except OSError:
                        continue  # keep the old one
                    if old:
                        self.u32.UnhookWindowsHookEx(old)
                    continue
                self.u32.TranslateMessage(self.ctypes.byref(msg))
                self.u32.DispatchMessageW(self.ctypes.byref(msg))
        finally:
            try:
                self.disarm_recovery()
                if timer:
                    self.u32.KillTimer(None, timer)
                try:
                    self._raw_input_stop()
                except Exception:
                    pass
            finally:
                self.u32.UnhookWindowsHookEx(self._hook)
                self._hook = None
                self.thread_id = 0

    def inhibit_recovery(self) -> None:
        if self._recovery is not None:
            self._recovery.inhibit()

    def disarm_recovery(self) -> None:
        if self._recovery is not None:
            self._recovery.disarm()

    def stop(self) -> None:
        self._stop_requested.set()
        self.disarm_recovery()
        if self.thread_id:
            self.u32.PostThreadMessageW(self.thread_id, self.WM_QUIT, 0, 0)
