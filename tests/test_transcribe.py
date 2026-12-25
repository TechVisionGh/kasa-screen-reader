import array
import struct
import unittest

from kasa_sr.platform_win.loopback import loudness, to_mono_16k, wav_bytes


class Conversion(unittest.TestCase):
    def test_float_stereo_48k_to_16k_mono(self):
        frames = 4800  # 0.1 s
        raw = array.array("f", [0.5, -0.5] * frames).tobytes()
        out = to_mono_16k(raw, 2, 48000, True, 32)
        self.assertAlmostEqual(len(out), 1600, delta=2)
        self.assertAlmostEqual(max(abs(x) for x in out), 0.0, places=5)  # the two channels cancel

    def test_int16_mono(self):
        raw = array.array("h", [16384] * 1600).tobytes()
        out = to_mono_16k(raw, 1, 16000, False, 16)
        self.assertEqual(len(out), 1600)
        self.assertAlmostEqual(out[0], 0.5, places=3)
        self.assertAlmostEqual(loudness(out), 0.5, places=3)

    def test_44100(self):
        raw = array.array("h", [1000] * 4410).tobytes()
        self.assertAlmostEqual(len(to_mono_16k(raw, 1, 44100, False, 16)), 1600, delta=2)

    def test_wav(self):
        wav = wav_bytes([0.0, 0.5, -0.5])
        self.assertEqual(wav[:4], b"RIFF")
        self.assertEqual(struct.unpack("<I", wav[24:28])[0], 16000)
        self.assertEqual(len(wav), 44 + 6)


class VoicePhrases(unittest.TestCase):
    def test_transcribe_phrases(self):
        from kasa_sr.speech.assistant_actions import KASA_COMMANDS
        self.assertIn("transcribe this voice message", KASA_COMMANDS["transcribe_audio"])


if __name__ == "__main__":
    unittest.main()
