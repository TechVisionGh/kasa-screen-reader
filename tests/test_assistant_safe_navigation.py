"""Plain-language navigation, reject negative commands, and prompt-specific listening."""
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace

from kasa_sr.__main__ import KasaScreenReader
from kasa_sr.platform_win.runtime import WindowsRuntime
from kasa_sr.platform_win import offline_dictation as od
from kasa_sr.speech.assistant_commands import interpret_request
from kasa_sr.speech.assistant_actions import kasa_command, typed_text


class TestSafeAssistant(unittest.TestCase):
    def setUp(self):
        self.rt = WindowsRuntime(KasaScreenReader())
        self.rt.say = Mock()
        self.rt.log = Mock()
        self.rt._assistant_wake_canceled = Mock(return_value=False)
        self.rt._assistant_target = Mock(return_value=(10, "field"))
        self.rt._assistant_target_current = Mock(return_value=True)
        self.rt._assistant_edit_problem = Mock(return_value="")
        self.rt._assistant_edit = Mock(return_value="")
        self.rt._assistant_pc = Mock(return_value="")

    def test_spoken_prohibitions_never_match_an_action(self):
        for request in ("do not close this tab", "never click the mouse", "please don't cut",
                        "don't refresh the page", "I do not want you to close the window",
                        "no don't press enter"):
            with self.subTest(request=request):
                self.assertIsNone(interpret_request(request))
                self.assertIsNone(kasa_command(request))
        self.assertEqual(typed_text("type do not enter"), "do not enter")
        self.assertEqual(interpret_request("why will this form not submit"), "form_problems")

    def test_negative_request_keeps_conversation_open_without_action(self):
        listen = Mock(side_effect=["do not close this tab", "cancel"])
        self.rt._assistant_conversation(listen)
        self.rt._assistant_pc.assert_not_called()
        self.assertIn("will not do that", listen.call_args_list[1].args[0])

    def test_consecutive_navigation_by_plain_english(self):
        self.rt._assistant_conversation(Mock(side_effect=["next field", "previous control", "cancel"]))
        self.assertEqual([c.args[0] for c in self.rt._assistant_edit.call_args_list],
                         ["edit_tab", "edit_previous_tab"])

    def test_tab_feedback_reads_new_verified_control(self):
        from kasa_sr.core.models import AccessibleNode, Role
        node = AccessibleNode("new", "Search", Role.EDIT)
        self.rt._focus_node = Mock(return_value=node)
        self.rt._assistant_focus_verified = Mock(return_value=True)
        self.rt._focus_state = Mock(return_value=(False, True))
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10):
            self.assertIn("Search", self.rt._assistant_focus_after_tab((10, "old")))

    def test_enter_cannot_send_without_confirmation(self):
        listen = Mock(side_effect=["press enter", "no", "cancel"])
        self.rt._assistant_conversation(listen)
        self.rt._assistant_edit.assert_not_called()
        self.assertIn("sends a message", listen.call_args_list[1].args[0])

    def test_close_tab_requires_confirmation_and_same_focus(self):
        listen = Mock(side_effect=["close this tab", "yes", "cancel"])
        self.rt._assistant_target_current.return_value = False
        self.rt._assistant_conversation(listen)
        self.rt._assistant_target_current.assert_called_once_with((10, "field"), editor=True)
        self.rt._assistant_pc.assert_not_called()

    def test_unidentified_mouse_click_refuses_instead_of_running_handler(self):
        handler = Mock()
        self.rt.sr.input_manager._handlers["mouse_left_click"] = handler
        self.assertIn("unidentified", self.rt._assistant_more("click the mouse"))
        handler.assert_not_called()

    def test_prompt_waits_for_its_record_not_entire_queue(self):
        eng = self.rt.sr.speech = Mock()
        record = eng.speak.return_value
        eng.wait_for_utterance.side_effect = [None, True]
        self.assertTrue(self.rt._assistant_speak_and_wait("Ready"))
        eng.wait_for_utterance.assert_called_with(record, .05)
        eng.cancel_utterance.assert_not_called()

    def test_interrupted_prompt_does_not_claim_it_was_heard(self):
        eng = self.rt.sr.speech = Mock()
        eng.wait_for_utterance.return_value = False
        self.assertFalse(self.rt._assistant_speak_and_wait("Ready"))

    def test_cancel_prompt_only_cancels_its_own_record(self):
        eng = self.rt.sr.speech = Mock()
        self.assertFalse(self.rt._assistant_speak_and_wait("Ready", stop=lambda: True))
        eng.cancel_utterance.assert_called_once_with(eng.speak.return_value)
        eng.stop.assert_not_called()

    def test_failed_voice_prompt_falls_back_once(self):
        speak = Mock(return_value=False)
        with patch.object(od, "SPEAK_PROMPT", speak), patch.object(od, "NATURAL_LISTEN", False), \
                patch.object(od.subprocess, "run", return_value=SimpleNamespace(stdout='"cancel"')) as run:
            self.assertEqual(od.listen("Confirm this?", confirm=True), "cancel")
        speak.assert_called_once()
        self.assertIn("Confirm this?", run.call_args.kwargs["input"])
