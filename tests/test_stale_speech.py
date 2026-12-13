"""Talkative's lesson for Kasa: when you move on, speech still waiting for the item you left is dropped."""
import unittest

from kasa_sr.speech.speech_engine import SpeechEngine, SpeechPriority


class TestStaleSpeech(unittest.TestCase):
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
        eng.speak("new chat focus", priority=SpeechPriority.KEYBOARD_NAV, app_name="WhatsApp.Root")
        self.assertEqual(eng.drop_from("WhatsApp"), 2)
        eng._on_backend_idle()
        self.assertEqual(eng.last_spoken.original_text, "new chat focus")


if __name__ == "__main__":
    unittest.main()
