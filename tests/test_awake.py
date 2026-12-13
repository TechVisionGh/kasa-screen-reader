"""Kasa stays awake after idle: a silent stream keeps the sound device on, and Kasa and its voice helper opt out
of Windows 11's efficiency mode."""
import unittest

from kasa_sr.platform_win.awake import RATE, silence, stay_responsive, whisper


class TestAwake(unittest.TestCase):
    def test_silence_is_silent_pcm(self):
        data = silence(0.5)
        self.assertEqual(len(data), RATE)  # 0.5 s of 16-bit mono
        self.assertEqual(set(data), {0})

    def test_whisper_is_never_exact_silence_and_never_audible(self):
        import struct
        data = whisper(0.5)
        self.assertEqual(len(data), RATE)
        samples = struct.unpack(f"<{len(data) // 2}h", data)
        self.assertLessEqual(max(abs(v) for v in samples), 1)  # about 90 dB below full volume
        self.assertGreater(sum(1 for v in samples if v), len(samples) // 3)  # never the silence cards switch off on

    def test_harmless_where_not_windows(self):
        import sys
        if sys.platform != "win32":
            self.assertFalse(stay_responsive())

    def test_setting_on_by_default(self):
        from kasa_sr.core.settings import UserSettings
        self.assertTrue(UserSettings().keep_audio_awake)


if __name__ == "__main__":
    unittest.main()
