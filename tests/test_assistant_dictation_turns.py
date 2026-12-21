"""Regression coverage for literal typing, wake phrases and short listening turns."""
import json
import unittest
from unittest.mock import ANY, Mock, patch
from types import SimpleNamespace

from kasa_sr.__main__ import KasaScreenReader
from kasa_sr.platform_win.runtime import WindowsRuntime
from kasa_sr.platform_win import offline_dictation as od
from kasa_sr.speech.assistant_actions import typed_text, wants_dictation
from kasa_sr.speech.natural_listen import wake_words


class TestDictationTurns(unittest.TestCase):
    def setUp(self):
        self.rt = WindowsRuntime(KasaScreenReader())
        self.rt.say = Mock()
        self.rt.log = Mock()
        self.rt._assistant_wake_canceled = Mock(return_value=False)
        self.rt._assistant_focus_verified = Mock(return_value=True)
        self.rt._focus_state = Mock(return_value=(False, True))
        self.rt._assistant_target = Mock(return_value=(10, "editor"))
        self.rt._assistant_target_current = Mock(return_value=True)
        self.rt._assistant_type = Mock(return_value="Typed 4 words.")

    def test_inline_request_passes_only_literal_payload(self):
        self.rt._assistant_conversation(Mock(side_effect=["type how are you doing?", "cancel"]))
        self.rt._assistant_type.assert_called_once_with("how are you doing?", guard=ANY)

    def test_typing_content_is_not_a_command(self):
        self.rt._assistant_conversation(Mock(side_effect=["type what is the date", "cancel"]))
        self.rt._assistant_type.assert_called_once_with("what is the date", guard=ANY)

    def test_two_step_dictation_preserves_literal_words(self):
        listen = Mock(side_effect=["I want to type something", "Type this for me please.", "cancel"])
        self.rt._assistant_conversation(listen)
        self.assertEqual(listen.call_args_list[1].args[0], "What do you want to type?")
        self.assertFalse(listen.call_args_list[1].kwargs.get("command", False))
        self.rt._assistant_type.assert_called_once_with("Type this for me please.", guard=ANY)

    def test_changed_editor_blocks_dictation(self):
        self.rt._assistant_target_current.side_effect = [True, False]
        self.rt._assistant_conversation(Mock(side_effect=["type something", "Private notes", "cancel"]))
        self.rt._assistant_type.assert_not_called()

    def test_recording_cancels_when_user_moves_to_another_control(self):
        self.rt._assistant_target_current.side_effect = [True, False]
        def listen(prompt, **kwargs):
            self.assertTrue(kwargs["canceled"]())
            return ""
        self.assertEqual(self.rt._assistant_dictation_turn(listen, None), "Nothing was typed.")
        self.rt._assistant_type.assert_not_called()

    def test_keyboard_activity_aborts_before_typing(self):
        def listen(prompt, **kwargs):
            self.rt._key_event_sequence = 10
            return "Do not insert"
        result = self.rt._assistant_dictation_turn(listen, None)
        self.assertIn("Nothing was typed", result)
        self.rt._assistant_type.assert_not_called()

    def test_dictation_never_injects_newline_that_could_submit(self):
        self.assertIn("one line at a time", self.rt._assistant_dictation_turn(Mock(), "one\ntwo"))
        self.rt._assistant_type.assert_not_called()

    def test_cancel_dictation_does_not_type_cancel(self):
        self.rt._assistant_conversation(Mock(side_effect=["type something", "cancel dictation", "cancel"]))
        self.rt._assistant_type.assert_not_called()

    def test_protected_input_never_opens_dictation(self):
        self.rt._focus_state.return_value = (True, True)
        listen = Mock(side_effect=["type something", "cancel"])
        self.rt._assistant_conversation(listen)
        self.rt._assistant_type.assert_not_called()
        self.assertEqual(listen.call_count, 2)

    def test_duplicate_instruction_and_unicode(self):
        self.assertEqual(typed_text("type type how are you doing?"), "how are you doing?")
        self.assertEqual(typed_text("Type Straße"), "Straße")
        self.assertTrue(wants_dictation("I want to type something"))

    def test_silent_turn_ends_without_speaking_wake_phrase(self):
        self.rt.sr.settings.assistant_wake_phrase = True
        listen = Mock(side_effect=["", ""])
        with patch("kasa_sr.platform_win.microphone_check.diagnose", return_value=""), patch.object(od, "MIC_PROBLEM", ""):
            self.rt._assistant_conversation(listen)
        self.assertEqual(listen.call_count, 2)
        self.rt.say.assert_not_called()

    def test_missing_microphone_is_reported_even_when_hands_free(self):
        from kasa_sr.platform_win.microphone_check import NO_DEVICE
        self.rt.sr.settings.assistant_wake_phrase = True
        with patch("kasa_sr.platform_win.microphone_check.diagnose", return_value=NO_DEVICE), patch.object(od, "MIC_PROBLEM", ""):
            self.rt._assistant_conversation(Mock(side_effect=["", ""]))
        self.assertIn(NO_DEVICE, self.rt.say.call_args.args[0])


class TestWakeAndLatency(unittest.TestCase):
    def test_wake_requires_greeting(self):
        for phrase in ("Kasa", "Assistant", "okay Kasa", "I said hello Kasa"):
            self.assertIsNone(wake_words(phrase))
        for phrase in ("Hey Kasa", "Hi Kasa", "Hello Kasa", "Hello Assistant"):
            self.assertEqual(wake_words(phrase), "")
        self.assertEqual(wake_words("Hi Kasa, open Notepad"), "open Notepad")

    def test_background_toggle_explicitly_enables_mic_without_manual_summon(self):
        rt = WindowsRuntime(KasaScreenReader())
        rt._assistant_microphone_allowed = Mock(return_value=True)
        rt._assistant_mic_blocked = Mock(return_value="")
        rt._save_settings_soon = Mock()
        self.assertIn("Hands-free listening on", rt._assistant_wake_toggle())
        self.assertTrue(rt.sr.settings.offline_assistant)
        self.assertTrue(rt.sr.settings.assistant_wake_phrase)
        self.assertIn("off", rt._assistant_wake_toggle())
        self.assertFalse(rt.sr.settings.assistant_wake_phrase)

    def test_command_timeout_is_shorter_than_wake_or_dictation(self):
        self.assertEqual(od._session_timeout(json.dumps({"commands": ["type something"]})), 15)
        self.assertEqual(od._session_timeout(json.dumps({"confirm": True})), 15)
        self.assertEqual(od._session_timeout(json.dumps({"wake": True})), 35)
        self.assertEqual(od._session_timeout("{}"), 35)
        self.assertIn("'hey kasa'", od._SCRIPT)
        self.assertIn("'hi kasa'", od._SCRIPT)

    def test_greeting_is_spoken_even_with_accurate_recognition(self):
        from kasa_sr.speech import natural_listen as nl
        speak = Mock(return_value=True)
        with patch.object(od, "NATURAL_LISTEN", True), patch.object(od, "MIC_FAILED_AT", 0), patch.object(nl, "ready", return_value=True), patch.object(nl, "recognizer"), patch.object(od, "SPEAK_PROMPT", speak), patch.object(od, "_listen_natural", return_value="open notepad"):
            self.assertEqual(od.listen(od.ATTENTION, command=True), "open notepad")
        speak.assert_called_once()
        self.assertEqual(speak.call_args.args[0], "I'm here. How may I help you?")
