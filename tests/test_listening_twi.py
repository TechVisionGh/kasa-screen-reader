import unittest

from kasa_sr.speech import natural_listen as nl
from kasa_sr.speech import natural_voices as nv


class Twi(unittest.TestCase):
    def test_bytes_text(self):
        original = "wɔn a wɔgyina hɔ ɛna"
        as_latin1 = original.encode("utf-8").decode("latin-1")
        self.assertEqual(nl.bytes_text(as_latin1), original)
        self.assertEqual(nl.bytes_text("plain words"), "plain words")
        self.assertEqual(nl.bytes_text("ɛ already"), "ɛ already")  # not Latin-1: left as it is

    def test_pack(self):
        names = [f.name for f in nv.PARTS["twi"]]
        self.assertIn("Twi speech recognition", names)
        self.assertIn("silero_vad.onnx", names)
        self.assertTrue(nv.AKAN.url.startswith("https://github.com/TechVisionGh/kasa-screen-reader/releases/download/"))


class QuietMicrophone(unittest.TestCase):
    def test_quiet_speech_is_raised(self):
        g = nl.Gain()
        out = g([0.02, -0.03, 0.01])
        self.assertGreater(max(abs(x) for x in out), 0.2)

    def test_loud_speech_untouched(self):
        g = nl.Gain()
        chunk = [0.5, -0.6, 0.4]
        self.assertEqual(g(chunk), chunk)

    def test_silence_not_blown_up(self):
        g = nl.Gain()
        chunk = [0.001, -0.002]
        self.assertEqual(g(chunk), chunk)

    def test_never_clips_past_one(self):
        g = nl.Gain()
        self.assertTrue(all(-1.0 <= x <= 1.0 for x in g([0.05, 0.2, -0.2])))


if __name__ == "__main__":
    unittest.main()


class TwiVoice(unittest.TestCase):
    def test_voice_and_download(self):
        self.assertEqual(nv.part_for("Natural Twi, Asante Twi, fast"), "twi_voice")
        self.assertIn(nv.NANOTWI, nv.PARTS["twi_voice"])
        self.assertTrue(nv.NANOTWI.url.endswith("/models-twi-voice-1/kasa-nano-twi.tar.bz2"))


class TwiLoudness(unittest.TestCase):
    def test_quiet_voice_is_raised(self):
        out = nv.louder([0.2, -0.1, 0.05])
        self.assertAlmostEqual(max(abs(x) for x in out), 0.9, places=3)

    def test_gain_is_capped_and_silence_left(self):
        self.assertAlmostEqual(max(abs(x) for x in nv.louder([0.01, -0.01])), 0.06, places=3)
        self.assertEqual(nv.louder([0.0, 0.0]), [0.0, 0.0])
        self.assertEqual(nv.louder([0.9, -0.5]), [0.9, -0.5])


class BothLanguages(unittest.TestCase):
    def test_english_kept_when_understood(self):
        known = {"what time is it"}
        self.assertEqual(nl.choose_heard("what time is it", "wɔ taim", known.__contains__), "what time is it")
        self.assertEqual(nl.choose_heard("war tie me", "mepa wo kyɛw", known.__contains__), "mepa wo kyɛw")
        self.assertEqual(nl.choose_heard("open word", "", known.__contains__), "open word")
