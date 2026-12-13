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


if __name__ == "__main__":
    unittest.main()
