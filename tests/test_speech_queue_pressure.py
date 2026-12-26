"""Queue pressure and cancellation must not strand or misreport speech."""
from collections import deque
import threading
import unittest

from kasa_sr.speech.speech_engine import SpeechEngine, SpeechPriority as P, UtteranceStatus as S


class TestSpeechQueuePressure(unittest.TestCase):
    def engine(self):
        e = SpeechEngine()
        e.deferred_queue = deque(maxlen=3)
        e.speak("Current alert", P.URGENT_ALERT)
        return e

    def test_background_flood_cannot_evict_waiting_urgent_alert(self):
        e = self.engine()
        alert = e.speak("Important", P.URGENT_ALERT, after=True)
        bg = e.speak("Old background", P.BACKGROUND)
        e.speak("Other background", P.BACKGROUND)
        latest = e.speak("Latest background", P.BACKGROUND)
        self.assertEqual(bg.status, S.HELD_FOR_REVIEW)
        self.assertFalse(e.wait_for_utterance(bg, 0))
        self.assertIn(alert, e.deferred_queue)
        self.assertIn(latest, e.deferred_queue)
        e._on_backend_idle()
        self.assertIs(e.current_utterance, alert)

    def test_lower_rank_rejected_if_all_pending_more_important(self):
        e = self.engine()
        for i in range(3):
            e.speak(str(i), P.URGENT_ALERT, after=True)
        rejected = e.speak("Noise", P.BACKGROUND)
        self.assertEqual(rejected.status, S.HELD_FOR_REVIEW)
        self.assertNotIn(rejected, e.deferred_queue)
        self.assertEqual(len(e.deferred_queue), 3)

    def test_forced_mode_confirmation_survives_queue_pressure(self):
        e = self.engine()
        forced = e.speak("Speech mode off", P.DIRECT_REQUEST, force=True)
        for i in range(6):
            e.speak(str(i), P.URGENT_ALERT, after=True)
        self.assertIn(forced, e.deferred_queue)
        self.assertEqual(forced.status, S.DEFERRED)

    def test_removed_focus_and_chat_records_are_interrupted(self):
        e = self.engine()
        old_focus = e.speak("Old field", P.KEYBOARD_NAV)
        old_chat = e.speak("Old message", P.BACKGROUND, app_name="chat")
        retained = e.speak("Other", P.BACKGROUND)
        e.drop_stale(P.KEYBOARD_NAV)
        e.drop_from("chat")
        self.assertEqual(old_focus.status, S.INTERRUPTED)
        self.assertEqual(old_chat.status, S.INTERRUPTED)
        self.assertEqual(retained.status, S.DEFERRED)
        e.stop(clear_pending=True)
        self.assertEqual(retained.status, S.INTERRUPTED)

    def test_cancellation_wakes_waiter(self):
        e = self.engine()
        rec = e.speak("Old field", P.KEYBOARD_NAV)
        entered = threading.Event()
        original = e._completion_changed.wait
        def waiting(timeout=None):
            entered.set()
            return original(timeout)
        e._completion_changed.wait = waiting
        result = []
        thread = threading.Thread(target=lambda: result.append(e.wait_for_utterance(rec, 10)), daemon=True)
        thread.start()
        self.assertTrue(entered.wait(2))
        e.drop_stale(P.KEYBOARD_NAV)
        thread.join(2)
        self.assertEqual(result, [False])

    def test_typing_without_echo_releases_pending_alert(self):
        e = self.engine()
        stale = e.speak("Old navigation", P.KEYBOARD_NAV)
        alert = e.speak("Queued important alert", P.URGENT_ALERT, after=True)
        current = e.current_utterance
        e.stop_for_typing(resume_pending=True)
        self.assertEqual(stale.status, S.INTERRUPTED)
        # 0.56.83 (senior engineering decision 2): typing never cuts an urgent alert; the queued one follows it.
        self.assertIs(e.current_utterance, current)
        self.assertIn(alert, e.deferred_queue)

    def test_restart_marks_pending_canceled(self):
        e = self.engine()
        rec = e.speak("Old focus", P.KEYBOARD_NAV)
        e.restart_speech()
        self.assertEqual(rec.status, S.INTERRUPTED)
        self.assertFalse(e.wait_for_utterance(rec, 0))
