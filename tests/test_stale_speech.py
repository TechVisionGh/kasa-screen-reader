"""Talkative's lesson for Kasa: when you move on, speech still waiting for the item you left is dropped."""
import unittest

from kasa_sr.speech.speech_engine import SpeechEngine, SpeechPriority, UtteranceStatus


class TestStaleSpeech(unittest.TestCase):
    def test_queued_key_feedback_keeps_original_priority_pitch_and_history(self):
        from unittest.mock import Mock
        eng = SpeechEngine()
        eng._emit = Mock()
        eng.speak("Alert", SpeechPriority.URGENT_ALERT)
        key = eng.speak("Escape", SpeechPriority.KEYBOARD_NAV, key_feedback=True, pitch_delta=4)
        eng.speak("Old control", SpeechPriority.KEYBOARD_NAV)
        self.assertEqual(eng.drop_stale(SpeechPriority.KEYBOARD_NAV, keep_key_feedback=True), 1)
        focus = eng.speak("New control", SpeechPriority.KEYBOARD_NAV)
        eng._on_backend_idle()
        self.assertIs(eng.current_utterance, key)
        self.assertTrue(key.key_feedback)
        eng._emit.assert_called_with(key, 4, False)
        self.assertEqual(key.status, UtteranceStatus.SPOKEN)
        self.assertEqual(len(eng.search_history("Escape")), 1)
        self.assertEqual(list(eng.deferred_queue), [focus])
        eng._on_backend_idle()
        self.assertIs(eng.current_utterance, focus)
        self.assertEqual(len(eng.search_history("New control")), 1)

    def test_key_pressed_before_deferred_focus_starts_still_cancels_it(self):
        import time
        eng = SpeechEngine()
        eng.speak("Alert", SpeechPriority.URGENT_ALERT)
        old = eng.speak("Old control", SpeechPriority.KEYBOARD_NAV)
        cutoff = time.perf_counter()
        eng._on_backend_idle()
        self.assertIs(eng.current_utterance, old)
        self.assertTrue(eng.stop_if_older(cutoff))
        self.assertIsNone(eng.current_utterance)

    def test_navigation_boundary_continues_with_retained_alert(self):
        from time import perf_counter

        eng = SpeechEngine()
        eng.speak("Old control", SpeechPriority.KEYBOARD_NAV)
        old_focus = eng.speak("Stale focus", SpeechPriority.KEYBOARD_NAV, defer_if_busy=True)
        alert = eng.speak("New notification", SpeechPriority.BACKGROUND, defer_if_busy=True)

        self.assertTrue(eng.stop_if_older(perf_counter()))
        self.assertIs(eng.current_utterance, alert)
        self.assertNotIn(old_focus, eng.deferred_queue)

    def test_forced_mode_confirmation_survives_defer_and_muted_items_do_not(self):
        eng = SpeechEngine()
        eng.speak("Alert", SpeechPriority.URGENT_ALERT)
        old = eng.speak("Old control", SpeechPriority.KEYBOARD_NAV)
        eng.speech_mode = "off"
        confirm = eng.speak("Speech mode off", force=True)
        eng._on_backend_idle()
        self.assertEqual(old.status, UtteranceStatus.SILENCED)
        self.assertIs(eng.current_utterance, confirm)
        self.assertEqual(confirm.status, UtteranceStatus.SPOKEN)
        eng._on_backend_idle()
        self.assertIsNone(eng.current_utterance)

    def test_only_old_focus_readings_are_dropped(self):
        eng = SpeechEngine()
        eng.attach_backends([])
        eng.speak("Loading", priority=SpeechPriority.URGENT_ALERT)
        eng.speak("Kasa ready", priority=SpeechPriority.DIRECT_REQUEST)
        eng.speak("old item", priority=SpeechPriority.KEYBOARD_NAV, defer_if_busy=True)
        eng.speak("Kofi: hello", priority=SpeechPriority.BACKGROUND, defer_if_busy=True)
        if eng.current_utterance is None:
            self.skipTest("no speech backend to keep the first phrase busy here")
        self.assertEqual(eng.drop_stale(SpeechPriority.KEYBOARD_NAV), 1)
        left = [r.original_text for r in eng.deferred_queue]
        self.assertIn("Kasa ready", left)
        self.assertIn("Kofi: hello", left)
        self.assertNotIn("old item", left)


    def test_manual_stop_clears_deferred_speech_before_backend_idle(self):
        eng = SpeechEngine()
        eng.speak("current phrase", priority=SpeechPriority.URGENT_ALERT)
        queued = eng.speak("queued provider name", priority=SpeechPriority.BACKGROUND)
        self.assertEqual(list(eng.deferred_queue), [queued])
        eng.stop(clear_pending=True)
        eng._on_backend_idle()
        self.assertIsNone(eng.current_utterance)
        self.assertFalse(eng.deferred_queue)
        self.assertEqual(eng.last_spoken.original_text, "current phrase")

    def test_ordinary_stop_preserves_deferred_speech(self):
        eng = SpeechEngine()
        eng.speak("current phrase", priority=SpeechPriority.URGENT_ALERT)
        queued = eng.speak("background alert", priority=SpeechPriority.BACKGROUND)
        eng.stop()
        self.assertEqual(list(eng.deferred_queue), [queued])

    def test_leaving_chat_only_cancels_old_chat_speech(self):
        eng = SpeechEngine()
        eng.speak("old chat message", priority=SpeechPriority.URGENT_ALERT, app_name="WhatsApp")
        eng.speak("another old chat message", priority=SpeechPriority.BACKGROUND, app_name="WhatsApp")
        next_focus = eng.speak("new chat focus", priority=SpeechPriority.KEYBOARD_NAV, app_name="WhatsApp.Root")
        self.assertEqual(eng.drop_from("WhatsApp"), 2)
        self.assertIs(eng.current_utterance, next_focus)
        self.assertFalse(eng.deferred_queue)


if __name__ == "__main__":
    unittest.main()


class TestBackendPauseRecovery(unittest.TestCase):
    def test_new_navigation_speech_resumes_paused_windows_voice(self):
        from unittest.mock import Mock, call
        from kasa_sr.speech.backends import BackendWorker

        worker = BackendWorker.__new__(BackendWorker)
        from collections import deque
        from threading import Event, Lock
        worker._events_lock = Lock()
        worker._events = deque()
        worker._submit_lock = Lock()
        worker._stop = Event()
        worker._discard_before_generation = 0
        worker.backend = Mock()
        worker._dispatch_id = 0
        worker._active_generation = 0
        worker._paused = False
        worker._speaking = True
        worker.max_extra_s = 3
        worker.max_s_per_char = 0.125
        worker._execute(("pause",))
        worker._execute(("speak", "Focused control", 0, 0, False, 1, None, False))
        self.assertEqual([c for c in worker.backend.method_calls if c[0] != "set_event_sink"],
                         [call.pause(), call.resume(), call.speak("Focused control", 0, 0)])
        self.assertFalse(worker._paused)

    def test_cancel_clears_backend_pause_even_without_explicit_resume(self):
        from unittest.mock import Mock, call
        from kasa_sr.speech.backends import BackendWorker

        worker = BackendWorker.__new__(BackendWorker)
        from collections import deque
        from threading import Lock
        worker._events_lock = Lock()
        worker._events = deque()
        worker.backend = Mock()
        worker._dispatch_id = 0
        worker._active_generation = 0
        worker._paused = True
        worker._speaking = True
        worker._execute(("cancel", None, 1))
        self.assertEqual([c for c in worker.backend.method_calls if c[0] != "set_event_sink"],
                         [call.cancel(), call.resume()])
        self.assertFalse(worker._paused)
        self.assertFalse(worker._speaking)

    def test_shift_with_another_modifier_does_not_pause(self):
        from kasa_sr.platform_win.keyboard_hook import ChordTracker, VK_SHIFT, VK_LCONTROL

        tracker = ChordTracker(lambda gesture: False)
        tracker.on_key(VK_SHIFT, True)
        tracker.on_key(VK_LCONTROL, True)
        tracker.on_key(VK_LCONTROL, False)
        self.assertEqual(tracker.on_key(VK_SHIFT, False), (False, None, None))

    def test_ephemeral_meter_never_interrupts_or_queues(self):
        eng = SpeechEngine()
        eng.speak("Existing reading", priority=SpeechPriority.DIRECT_REQUEST)
        self.assertFalse(eng.speak_if_idle("Old meter", app_name="meter"))
        self.assertEqual(len(eng.deferred_queue), 0)
        self.assertEqual(eng.current_utterance.original_text, "Existing reading")
        eng.finish_current()
        self.assertTrue(eng.speak_if_idle("Fresh meter", app_name="meter"))
        self.assertEqual(eng.current_utterance.original_text, "Fresh meter")
        self.assertEqual(eng.drop_from("meter"), 1)


class TestSpeechViewer(unittest.TestCase):
    def test_session_transcript_logs_started_speech_only(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as folder:
            path = Path(folder) / "speech_viewer.txt"
            speech = SpeechEngine()
            speech.speak("Before viewer")
            self.assertFalse(path.exists())
            speech.toggle_speech_viewer(path)
            speech.speak("Current alert", priority=SpeechPriority.URGENT_ALERT)
            speech.speak("Canceled background", priority=SpeechPriority.BACKGROUND)
            speech.stop(clear_pending=True)
            speech.toggle_speech_viewer(path)
            speech.speak("After viewer")
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 1)
            self.assertTrue(lines[0].endswith(" Current alert"))
