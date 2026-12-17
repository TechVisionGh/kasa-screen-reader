"""Physical keys keep their native actions while profile-specific key names are spoken."""
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock

from kasa_sr.core.settings import UserSettings
from kasa_sr.core.input_manager import InputManager
from kasa_sr.core.typing_echo import TypingEcho
from kasa_sr.platform_win.keyboard_hook import ChordTracker, VK_ESCAPE, VK_INSERT, VK_CAPITAL, VK_CONTROL
from kasa_sr.platform_win.runtime import WindowsRuntime as Runtime
from kasa_sr.speech.speech_engine import SpeechEngine, SpeechPriority, UtteranceStatus


class ProfileFeedback(unittest.TestCase):
    def test_escape_native_or_consumed_without_changing_routing(self):
        for mode in ("app", "browse", "focus", "ocr", "explore", "pick", "elements"):
            for feedback in ("off", "escape", "commands"):
                with self.subTest(mode=mode, feedback=feedback):
                    t = ChordTracker(lambda _: False, mode=lambda: mode, feedback_mode=lambda: feedback)
                    reference = ChordTracker(lambda _: False, mode=lambda: mode)
                    self.assertEqual(t.on_key(VK_ESCAPE, True), reference.on_key(VK_ESCAPE, True))
                    self.assertEqual(t.command_feedback, "Escape" if feedback != "off" else None)
                    t.on_key(VK_ESCAPE, True)
                    self.assertIsNone(t.command_feedback)
                    self.assertEqual(t.on_key(VK_ESCAPE, False), reference.on_key(VK_ESCAPE, False))
                    t.on_key(VK_ESCAPE, True)
                    self.assertEqual(t.command_feedback, "Escape" if feedback != "off" else None)

    def test_wa_escape_routes_to_close_and_echoes(self):
        t = ChordTracker(lambda _: False, intercept=lambda vk, mods: "wa:close:123",
                         feedback_mode=lambda: "escape")
        self.assertEqual(t.on_key(VK_ESCAPE, True), (True, "wa:close:123", None))
        self.assertEqual(t.command_feedback, "Escape")

    def test_no_echo_for_injected_help_passthrough_or_modifier_chord(self):
        for flags in ({"help_mode": lambda: True}, {"pass_through_armed": lambda: True}, {}):
            t = ChordTracker(lambda _: True, feedback_mode=lambda: "escape", **flags)
            t.on_key(VK_ESCAPE, True, injected=not flags)
            self.assertIsNone(t.command_feedback)
        for modifier in (VK_INSERT, VK_CAPITAL):
            t = ChordTracker(lambda _: True, kasa_vks={modifier}, feedback_mode=lambda: "escape")
            t.on_key(modifier, True)
            self.assertEqual(t.on_key(VK_ESCAPE, True), (True, "kasa+escape", None))
            self.assertIsNone(t.command_feedback)

    def test_navigator_command_echo_never_replaces_native_shortcut(self):
        t = ChordTracker(lambda _: False, feedback_mode=lambda: "commands")
        t.on_key(VK_CONTROL, True)
        self.assertEqual(t.on_key(0x56, True), (False, None, "paste"))
        self.assertEqual(t.command_feedback, "Ctrl plus V")
        t.on_key(VK_CONTROL, False)
        self.assertEqual(t.on_key(0x41, True), (False, None, "key:65"))
        self.assertIsNone(t.command_feedback)
        t.on_key(0x70, True)
        self.assertEqual(t.command_feedback, "F1")
        t.on_key(VK_CONTROL, True)
        t.on_key(0x12, True)
        t.on_key(0x41, True)
        self.assertIsNone(t.command_feedback)  # AltGr

    def test_profile_shortcuts_and_settings_are_independent(self):
        im = InputManager()
        for layout in ("desktop", "laptop"):
            im.apply_profile("classic", layout)
            self.assertEqual(im.bindings["kasa+2"].command, "classic_typing_echo")
            self.assertEqual(im.bindings["kasa+3"].command, "pass_through_next")
            im.apply_profile("navigator", layout)
            self.assertEqual(im.bindings["kasa+2"].command, "toggle_echo_characters")
            self.assertEqual(im.bindings["kasa+3"].command, "toggle_echo_words")
            self.assertEqual(im.bindings["kasa+4"].command, "navigator_command_feedback")
        st = UserSettings()
        runtime = SimpleNamespace(sr=SimpleNamespace(settings=st, input_manager=im),
                                  echo=TypingEcho(), _save_settings_soon=MagicMock())
        self.assertEqual(Runtime._key_feedback_mode(runtime), "off")
        self.assertEqual(Runtime._toggle_navigator_command_feedback(runtime), "Speak command keys on.")
        self.assertEqual(Runtime._key_feedback_mode(runtime), "commands")
        im.apply_profile("classic", "desktop")
        self.assertEqual(Runtime._key_feedback_mode(runtime), "escape")
        st.classic_escape_feedback = False
        self.assertEqual(Runtime._key_feedback_mode(runtime), "off")
        im.apply_profile("navigator", "desktop")
        self.assertEqual(Runtime._key_feedback_mode(runtime), "commands")
        im.apply_profile("standard")
        self.assertEqual(Runtime._key_feedback_mode(runtime), "off")

    def test_typing_echo_cycle_updates_runtime_and_settings(self):
        st = UserSettings()
        runtime = SimpleNamespace(sr=SimpleNamespace(settings=st),
                                  echo=TypingEcho(), _save_settings_soon=MagicMock())
        for text, c, w in (("Words", False, True), ("Characters and words", True, True),
                           ("Off", False, False), ("Characters", True, False)):
            self.assertEqual(Runtime._classic_typing_echo(runtime), "Typing echo: " + text + ".")
            self.assertEqual((st.echo_characters, st.echo_words), (c, w))
            self.assertEqual((runtime.echo.echo_characters, runtime.echo.echo_words), (c, w))

    def test_runtime_enqueues_native_feedback_without_extra_key_action(self):
        import queue
        obj = SimpleNamespace(sr=SimpleNamespace(settings=UserSettings()),
                              _urgent=queue.Queue(), _commands=queue.Queue(), _wake=MagicMock())
        Runtime._on_key_event(obj, None, ("command_feedback", "Escape", None))
        self.assertEqual(obj._commands.get_nowait(), (None, ("command_feedback", "Escape", obj._key_event_sequence)))
        self.assertTrue(obj._commands.empty())
        self.assertEqual(obj._urgent.get_nowait()[0], "nav_stop")
        obj._wake.set.assert_called_once()

    def test_late_feedback_does_not_interrupt_new_key(self):
        obj = SimpleNamespace(sr=SimpleNamespace(speech=MagicMock()), _key_event_sequence=2)
        Runtime._speak_current_key_feedback(obj, "Escape", 1)
        obj.sr.speech.speak.assert_not_called()
        Runtime._speak_current_key_feedback(obj, "Tab", 2)
        obj.sr.speech.speak.assert_called_once_with("Tab", priority=SpeechPriority.KEYBOARD_NAV, key_feedback=True)

    def test_focus_does_not_cut_off_key_name_but_next_key_can(self):
        speech = SpeechEngine()
        current = speech.speak("Escape", priority=SpeechPriority.KEYBOARD_NAV, key_feedback=True)
        focus = speech.speak("Dialog closed", priority=SpeechPriority.KEYBOARD_NAV)
        self.assertEqual(focus.status, UtteranceStatus.DEFERRED)
        self.assertIs(speech.current_utterance, current)
        speech.speak("Tab", priority=SpeechPriority.KEYBOARD_NAV, key_feedback=True)
        self.assertEqual(current.status, UtteranceStatus.INTERRUPTED)
        self.assertEqual(speech.current_utterance.original_text, "Tab")


if __name__ == "__main__":
    unittest.main()
