"""Owner's Windows report: passive notifications must not silence typed characters."""
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from kasa_sr.speech.speech_engine import SpeechEngine, SpeechPriority as P, UtteranceStatus as S
from kasa_sr.platform_win.runtime import WindowsRuntime


class NoticeTypingPriority(unittest.TestCase):
    def engine(self):
        e = SpeechEngine()
        e.worker = Mock()
        e.worker.is_healthy.return_value = True
        e._schedule_release = Mock()
        return e

    def test_hook_activity_blocks_notice_before_dispatch(self):
        e = self.engine()
        e.mark_input_activity()
        n = e.speak("Incoming message", P.URGENT_ALERT, hold_while_typing=True)
        k = e.speak("a", P.KEYBOARD_NAV, key_feedback=True)
        self.assertIs(e.current_utterance, k)
        self.assertIn(n, e._typing_held)
        e.worker.cancel.assert_not_called()

    def test_busy_key_echo_is_not_cut_even_after_pause(self):
        e = self.engine()
        k = e.speak("a", P.KEYBOARD_NAV, key_feedback=True)
        n = e.speak("Incoming message", P.URGENT_ALERT, hold_while_typing=True)
        self.assertIs(e.current_utterance, k)
        self.assertIn(n, e._typing_held)
        e._last_user_speech = 0
        e._release_held()
        self.assertIs(e.current_utterance, k)
        e._on_backend_idle()
        e._release_held()
        self.assertIs(e.current_utterance, n)

    def test_queued_notice_is_rechecked_at_completion(self):
        e = self.engine()
        e.speak("Reading", P.KEYBOARD_NAV)
        n = e.speak("Message", P.DIRECT_REQUEST, hold_while_typing=True)
        self.assertIn(n, e.deferred_queue)
        e.mark_input_activity()
        e._on_backend_idle()
        self.assertIsNone(e.current_utterance)
        self.assertIn(n, e._typing_held)

    def test_summary_is_still_a_notice(self):
        e = self.engine()
        e.mark_input_activity()
        for msg in ("one", "two", "three"):
            e.speak(msg, P.DIRECT_REQUEST, hold_while_typing=True)
        e._last_activity = 0
        e._release_held()
        summary = e.current_utterance
        self.assertTrue(summary.hold_while_typing)
        e.mark_input_activity()
        k = e.speak("b", P.KEYBOARD_NAV, key_feedback=True)
        self.assertIs(e.current_utterance, k)
        self.assertIn(summary, e._typing_held)

    def test_passive_urgent_notice_yields_to_typing(self):
        e = self.engine()
        n = e.speak("Incoming alert", P.URGENT_ALERT, hold_while_typing=True)
        self.assertTrue(e.stop_for_typing())
        self.assertIn(n, e._typing_held)
        self.assertIsNone(e.current_utterance)

    def test_navigation_reholds_notice_not_drops_it(self):
        e = self.engine()
        n = e.speak("Incoming chat", P.KEYBOARD_NAV, hold_while_typing=True)
        e.mark_input_activity()
        e.stop_if_older(time.perf_counter())
        self.assertIn(n, e._typing_held)
        self.assertIsNone(e.current_utterance)

    def test_explicit_urgent_alert_still_works(self):
        e = self.engine()
        n = e.speak("Emergency", P.URGENT_ALERT)
        e.stop_for_typing()
        self.assertIs(e.current_utterance, n)


class ToastIntent(unittest.TestCase):
    def test_typing_is_not_notification_centre_intent(self):
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt._notifications_in_front = lambda: True
        rt._last_key_time = time.monotonic()
        rt.hook = SimpleNamespace(tracker=SimpleNamespace(last_notification_key=0.0))
        self.assertFalse(rt._browsing_notifications())
        rt.hook.tracker.last_notification_key = time.monotonic()
        self.assertTrue(rt._browsing_notifications())

    def test_app_notification_uses_typing_guard(self):
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.sr = SimpleNamespace(settings=SimpleNamespace(debug_log=False, notifications_wait_for_typing=True),
                                speech=Mock())
        rt._on_uia_notification(0, 0, 0, "New message")
        self.assertTrue(rt.sr.speech.speak.call_args.kwargs["hold_while_typing"])
        self.assertTrue(rt.sr.speech.speak.call_args.kwargs["defer_if_busy"])


if __name__ == "__main__":
    unittest.main()
