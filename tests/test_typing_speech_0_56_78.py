"""0.56.78, speech stability while typing (engineering directive, batch 2): notifications wait while you type
and are said whole when you pause; no cancellation is sent to a quiet synthesizer; a typing report in the log."""

import time
import unittest
from unittest.mock import Mock

from kasa_sr.speech.speech_engine import SpeechEngine, SpeechPriority, UtteranceStatus


def engine(quiet=0.2):
    e = SpeechEngine()
    e.worker = Mock()
    e.worker.is_healthy.return_value = True
    e.typing_quiet_s = quiet
    return e


def wait_for(check, timeout=2.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(0.02)
    return False


class NotificationsWaitForTyping(unittest.TestCase):
    def test_notice_during_typing_waits_then_is_said(self):
        e = engine()
        e.stop_for_typing()
        notice = e.speak("Ama: are you coming?", SpeechPriority.DIRECT_REQUEST, defer_if_busy=True,
                         hold_while_typing=True)
        self.assertEqual(notice.status, UtteranceStatus.DEFERRED)
        self.assertIsNone(e.current_utterance)
        self.assertTrue(wait_for(lambda: e.current_utterance is notice))
        e.worker.speak.assert_called()
        self.assertEqual(e.worker.speak.call_args.args[0], "Ama: are you coming?")

    def test_typing_keeps_holding_until_a_real_pause(self):
        e = engine(quiet=0.3)
        e.stop_for_typing()
        notice = e.speak("New message", SpeechPriority.DIRECT_REQUEST, hold_while_typing=True)
        for _ in range(4):
            time.sleep(0.15)
            e.stop_for_typing()  # still typing
        self.assertIsNot(e.current_utterance, notice)
        self.assertTrue(wait_for(lambda: e.current_utterance is notice))

    def test_notice_cut_by_a_key_is_said_again_whole(self):
        e = engine()
        notice = e.speak("Kofi: the meeting moved to three", SpeechPriority.DIRECT_REQUEST,
                         hold_while_typing=True)
        self.assertIs(e.current_utterance, notice)
        e.stop_for_typing()  # a key while it is being said
        self.assertIsNone(e.current_utterance)
        self.assertEqual(notice.status, UtteranceStatus.DEFERRED)
        self.assertTrue(wait_for(lambda: e.current_utterance is notice))
        self.assertEqual(e.worker.speak.call_count, 2)  # from the start again, not lost

    def test_same_notice_twice_is_said_once(self):
        e = engine()
        e.stop_for_typing()
        e.speak("Battery low", SpeechPriority.DIRECT_REQUEST, hold_while_typing=True)
        e.speak("Battery low", SpeechPriority.DIRECT_REQUEST, hold_while_typing=True)
        self.assertEqual(len(e._typing_held), 1)

    def test_background_speech_waits_by_itself(self):
        e = engine()
        e.stop_for_typing()
        rec = e.speak("Update 50 percent.", SpeechPriority.BACKGROUND, defer_if_busy=True)
        self.assertEqual(e._typing_held, [rec])

    def test_turned_off_behaves_as_before(self):
        e = engine(quiet=0)
        e.stop_for_typing()
        notice = e.speak("New message", SpeechPriority.DIRECT_REQUEST, hold_while_typing=True)
        self.assertIs(e.current_utterance, notice)

    def test_typed_letters_are_never_held(self):
        e = engine()
        e.stop_for_typing()
        letter = e.speak("a", SpeechPriority.KEYBOARD_NAV, key_feedback=True)
        self.assertIs(e.current_utterance, letter)


class NoNeedlessCancels(unittest.TestCase):
    def test_quiet_synthesizer_gets_no_cancel(self):
        e = engine()
        for _ in range(5):
            e.stop_for_typing()
        e.worker.cancel.assert_not_called()

    def test_speaking_letter_is_replaced(self):
        e = engine()
        e.speak("a", SpeechPriority.KEYBOARD_NAV, key_feedback=True)
        e.stop_for_typing()
        e.worker.cancel.assert_called_once()


class TypingReport(unittest.TestCase):
    def test_report_has_counts_and_timing_but_no_text(self):
        e = engine()
        lines = []
        e.on_typing_report = lines.append
        e.stop_for_typing()
        e.note_key_latency(0.02)
        e.speak("secret words", SpeechPriority.DIRECT_REQUEST, hold_while_typing=True)
        e.stop_for_typing()
        e.note_key_latency(0.2)
        self.assertTrue(wait_for(lambda: lines))
        self.assertIn("keys 2", lines[0])
        self.assertIn("notices held 1", lines[0])
        self.assertIn("over 150 ms 1", lines[0])
        self.assertNotIn("secret", lines[0])


if __name__ == "__main__":
    unittest.main()
