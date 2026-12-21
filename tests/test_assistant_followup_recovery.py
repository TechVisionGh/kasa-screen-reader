"""Continued listening, deterministic command resolution and contextual retries."""
import unittest
from unittest.mock import Mock, patch

from kasa_sr.__main__ import KasaScreenReader
from kasa_sr.platform_win.runtime import WindowsRuntime
from kasa_sr.platform_win import offline_dictation as od
from kasa_sr.speech import assistant_commands as commands, assistant_actions as actions


class TestFollowupRecovery(unittest.TestCase):
    def setUp(self):
        self.rt = WindowsRuntime(KasaScreenReader())
        self.rt.say = Mock()
        self.rt.log = Mock()
        self.rt._assistant_busy = True
        self.rt._assistant_wake_canceled = Mock(return_value=False)

    def test_whatsapp_result_leaves_conversation_open(self):
        self.rt._assistant_send_whatsapp = Mock(return_value="No message sent.")
        self.rt._assistant_do_request = Mock(return_value="It is five.")
        listen = Mock(side_effect=["send a whatsapp message", "what time is it", "cancel"])
        self.rt._assistant_conversation(listen)
        self.rt._assistant_send_whatsapp.assert_called_once()
        self.assertIn("No message sent. Anything else?", listen.call_args_list[1].args[0])
        self.rt._assistant_do_request.assert_called_once_with("what time is it")

    def test_battery_and_rate_queries_continue_without_reawakening(self):
        battery = Mock(return_value="Battery is 50 percent.")
        rate = Mock(return_value="Speech rate increased.")
        self.rt.sr.input_manager._handlers["time_and_battery"] = battery
        self.rt.sr.input_manager._handlers["speech_rate_up"] = rate
        listen = Mock(side_effect=["how much battery", "speak faster", "cancel"])
        self.rt._assistant_conversation(listen)
        battery.assert_called_once()
        rate.assert_called_once()
        self.assertIn("Battery is 50 percent. Anything else?", listen.call_args_list[1].args[0])
        self.assertIn("Speech rate increased. Anything else?", listen.call_args_list[2].args[0])

    def test_confirmation_retry_repeats_actual_question(self):
        question = "Close this window? Say yes or no."
        listen = Mock(side_effect=[od.RecognitionUnavailable("recognizer-response"), "no"])
        self.assertEqual(self.rt._assistant_turn_listener(listen)(question, confirm=True, confirmation="yes_no"), "no")
        self.assertEqual([c.args[0] for c in listen.call_args_list], [question, question])
        self.assertFalse(self.rt.sr.speech.assistant_listening)

    def test_no_second_attempt_after_cancellation(self):
        canceled = Mock(return_value=True)
        listen = Mock(side_effect=od.RecognitionUnavailable("recognizer-response"))
        with self.assertRaises(od.RecognitionUnavailable):
            self.rt._assistant_turn_listener(listen)("Prompt", canceled=canceled)
        listen.assert_called_once()
        self.assertFalse(self.rt.sr.speech.assistant_listening)

    def test_ambiguous_fuzzy_intent_is_rejected(self):
        with patch.object(commands, "COMMAND_PHRASES", {"a": {"open buttona"}, "b": {"open buttonb"}}):
            self.assertIsNone(commands.interpret_request("open buttonx"))
            self.assertEqual(commands.interpret_request("open buttona"), "a")

    def test_ambiguous_fuzzy_kasa_command_is_rejected(self):
        with patch.object(actions, "KASA_COMMANDS", {"a": {"read buttona"}, "b": {"read buttonb"}}):
            self.assertIsNone(actions.kasa_command("read buttonx"))
            self.assertEqual(actions.kasa_command("read buttonb"), "b")
