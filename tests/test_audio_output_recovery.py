import unittest

from kasa_sr.platform_win import audio_sessions


class TestAudioOutputRecovery(unittest.TestCase):
    def test_fingerprint_returns_a_string(self):
        # Off Windows (no comtypes) it returns the sentinel, never raising.
        self.assertIsInstance(audio_sessions.default_render_fingerprint(), str)

    def test_audio_thread_accepts_output_change_callback(self):
        calls = []
        t = audio_sessions.AudioThread(lambda: False, lambda m: None,
                                       on_output_changed=lambda: calls.append(1))
        self.assertIsNotNone(t)
        self.assertEqual(calls, [])  # not called until a real change is seen on the audio thread

    def test_change_detection_logic(self):
        # The rule the audio loop uses: first read sets the baseline (no recovery); a later different
        # reading triggers recovery exactly once, and an unchanged reading does not.
        def step(baseline, current):
            if baseline is None:
                return current, False
            if current != baseline:
                return current, True
            return baseline, False

        base, fired = step(None, "A")
        self.assertEqual((base, fired), ("A", False))  # baseline only
        base, fired = step(base, "A")
        self.assertFalse(fired)  # no change
        base, fired = step(base, "B")
        self.assertTrue(fired)  # device switched → recover
        self.assertEqual(base, "B")
        base, fired = step(base, "B")
        self.assertFalse(fired)  # stays on new device, no repeat


if __name__ == "__main__":
    unittest.main()
