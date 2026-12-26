"""0.55.23: seven more quick natural voices (Piper), offered in settings and downloaded only when chosen."""
import unittest

from kasa_sr.speech import natural_voices as nv


class MoreVoices(unittest.TestCase):
    def test_new_voices_are_listed_and_quick(self):
        names = [v.name for v in nv.VOICES]
        for name in ("Natural Grace, US female, fast", "Natural David, US male, fast",
                     "Natural Cori, British female, fast"):
            self.assertIn(name, names)
        quick = [v for v in nv.VOICES if v.model not in ("kokoro", "afritts")]
        self.assertEqual(len(quick), 9)  # eight English voices and the Twi voice
        self.assertTrue(all(v.name.endswith(", fast") for v in quick))
        # quick voices come before the slow Kokoro ones, so they are found first
        first_kokoro = next(i for i, v in enumerate(nv.VOICES) if v.model == "kokoro")
        self.assertTrue(all(nv.VOICES.index(v) < first_kokoro for v in quick))

    def test_each_voice_knows_its_download(self):
        self.assertEqual(nv.part_for("Natural Linda, US female, fast"), "reading")
        self.assertEqual(nv.part_for("Natural Grace, US female, fast"), "more")
        self.assertEqual(nv.part_for("Natural Cori, British female, fast"), "more")
        self.assertEqual(nv.part_for("Natural Adam, US male"), "assistant")
        self.assertEqual(nv.part_for("Default"), "reading")
        self.assertEqual(nv.part_for(""), "reading")

    def test_downloads_are_checked_and_separate(self):
        more = nv.PARTS["more"]
        self.assertIn(nv.LIBRITTS, more)
        self.assertIn(nv.CORI, more)
        self.assertNotIn(nv.LIBRITTS, nv.PARTS["reading"])  # Linda keeps working without the new download
        for pack in (nv.LIBRITTS, nv.CORI):
            self.assertEqual(len(pack.sha256), 64)
            self.assertTrue(pack.url.startswith("https://github.com/k2-fsa/sherpa-onnx/releases/download/"))
        self.assertTrue(140 <= nv.megabytes((nv.LIBRITTS, nv.CORI)) <= 160)

    def test_every_model_has_files_and_a_part(self):
        for voice in nv.VOICES:
            self.assertIn(voice.model, nv.MODEL_PART)
            if voice.model not in ("kokoro", "nanotwi", "afritts"):
                self.assertIn(voice.model, nv.PIPER_MODELS)
        self.assertEqual(len({v.speaker for v in nv.VOICES if v.model == "libritts"}), 6)


if __name__ == "__main__":
    unittest.main()
