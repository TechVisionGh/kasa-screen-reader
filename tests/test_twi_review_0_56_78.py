"""0.56.78, Twi Batch 2: the pronunciation database (approved, unverified, wrong) and its use by KTPE."""
import tempfile
import unittest
from pathlib import Path

from kasa_sr.speech.twi_phonetic import EnglishLexicon, TwiPhonetic
from kasa_sr.speech.twi_pronunciations import (APPROVED, BENCHMARK, UNVERIFIED, WRONG, TwiPronunciations,
                                               recording_name)
from kasa_sr.speech.twi_words import TwiWords


class Database(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "twi_pronunciations.json"
        self.db = TwiPronunciations(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_only_approved_fixes_are_used(self):
        self.db.suggest("Mepa", "mmepa")
        self.assertEqual(self.db.status("Mepa"), UNVERIFIED)
        self.assertEqual(self.db.fixes(), {})
        self.db.approve("Mepa", said_as="mmepa")
        self.assertEqual(self.db.fixes(), {"mepa": "mmepa"})

    def test_suggestion_never_replaces_approved(self):
        self.db.approve("Maaha", said_as="maa ha")
        self.assertFalse(self.db.suggest("Maaha", "maha"))
        self.assertEqual(self.db.fixes()["maaha"], "maa ha")

    def test_rejected_fix_stops_being_used_but_is_kept(self):
        self.db.approve("Bue", said_as="bwe")
        self.db.mark_wrong("Bue")
        self.assertEqual(self.db.status("Bue"), WRONG)
        self.assertNotIn("bue", self.db.fixes())
        self.assertEqual(self.db.entries["bue"]["rejected_fix"], "bwe")

    def test_saved_and_loaded(self):
        self.db.approve("Akwaaba")
        self.db.mark_wrong("Gyae", note="tone")
        again = TwiPronunciations(self.path)
        self.assertEqual(again.status("akwaaba"), APPROVED)
        self.assertEqual(again.status("Gyae"), WRONG)

    def test_review_order_and_release_gate(self):
        self.db.mark_wrong("Kasa")
        order = self.db.to_review()
        self.assertEqual(order[0], "Kasa")
        self.assertEqual(len(order), len(BENCHMARK))
        self.assertFalse(self.db.ready_for_release())
        for t in BENCHMARK:
            self.db.approve(t)
        self.assertTrue(self.db.ready_for_release())
        self.assertIn("passed", self.db.summary())

    def test_export_has_entries_and_recordings(self):
        rec = Path(self.tmp.name) / "rec"
        rec.mkdir()
        name = recording_name("Mepa wo kyɛw")
        (rec / name).write_bytes(b"RIFF")
        self.db.add_recording("Mepa wo kyɛw", name)
        out = self.db.export(Path(self.tmp.name) / "out", rec)
        self.assertTrue((out / "twi_pronunciations.json").exists())
        self.assertTrue((out / "recordings" / name).exists())
        self.assertTrue(name.endswith(".wav") and "/" not in name)


class UsedByTheVoice(unittest.TestCase):
    def test_word_fix_and_phrase_fix(self):
        k = TwiPhonetic(EnglishLexicon())
        k.fixes = {"mepa": "mmepa", "maaha": "ipa:maːha"}
        self.assertEqual(k.to_ipa("Mepa wo kyɛw"), "mmepa wo t͡ɕɛw.")
        self.assertEqual(k.to_ipa("Maaha"), "maːha.")
        k.fixes = {"wo ho te sɛn": "wo ho te sɛn ni"}
        self.assertEqual(k.to_ipa("Wo ho te sɛn?"), "wo ho te sɛn ni?")

    def test_gemini_twi_spellings_not_used_for_africa_voice(self):
        words = TwiWords(None)
        words.learned["desktop"] = "dɛskitɔp"
        words.mine["kofi"] = "kɔfi"
        self.assertEqual(words.apply("desktop kofi", mine_only=True), "desktop kɔfi")
        self.assertEqual(words.apply("desktop kofi"), "dɛskitɔp kɔfi")


if __name__ == "__main__":
    unittest.main()
