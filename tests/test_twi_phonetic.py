"""KTPE, the Kasa Twi Phonetic Engine: the owner's validation phrases, English mixed in, and the voice pack."""

import unittest

from kasa_sr.speech import natural_voices as nv
from kasa_sr.speech.twi_phonetic import (EnglishLexicon, TwiPhonetic, arpabet_to_ipa, number_words, strip_tone,
                                         twi_graphemes, twi_word_ipa)

ENGLISH = {
    "open": "OW1 P AH0 N", "microsoft": "M AY1 K R OW2 S AO1 F T", "word": "W ER1 D",
    "screen": "S K R IY1 N", "reader": "R IY1 D ER0", "document": "D AA1 K Y AH0 M EH0 N T",
    "whatsapp": "W AH2 T S AA1 P", "to": "T UW1", "the": "DH AH0", "file": "F AY1 L", "save": "S EY1 V",
    "desktop": "D EH1 S K T AA2 P", "me": "M IY1", "no": "N OW1", "tie": "T AY1", "five": "F AY1 V",
}


def ktpe() -> TwiPhonetic:
    return TwiPhonetic(EnglishLexicon({w: arpabet_to_ipa(p.split()) for w, p in ENGLISH.items()}))


class OwnersPhrases(unittest.TestCase):
    """The 17 phrases from the Twi pronunciation report. A change here must be heard by a native speaker."""

    EXPECTED = {
        "Akwaaba": "akʷaaba.", "Mepa wo kyɛw": "mepa wo t͡ɕɛw.", "Meda wo ase": "meda wo ase.",
        "Maakye": "maat͡ɕe.", "Maaha": "maaha.", "Maadwo": "maad͡ʑʷo.", "Wo ho te sɛn?": "wo ho te sɛn?",
        "Me ho yɛ": "me ho jɛ.", "Bra ha": "bɾa ha.", "Kasa": "kasa.", "Tie": "tie.", "Kenkan": "keŋkan.",
        "Kyerɛw": "t͡ɕeɾɛw.", "Bue": "bue.", "To mu": "to mu.", "San yɛ": "san jɛ.", "Gyae": "d͡ʑae.",
    }

    def test_each_phrase(self):
        engine = ktpe()
        for text, ipa in self.EXPECTED.items():
            self.assertEqual(engine.to_ipa(text), ipa, text)


class Rules(unittest.TestCase):
    def test_longest_match(self):
        self.assertEqual(twi_graphemes("kyerɛw"), ["ky", "e", "r", "ɛ", "w"])
        self.assertEqual(twi_graphemes("twerɛ"), ["tw", "e", "r", "ɛ"])

    def test_nasal_assimilation(self):
        self.assertEqual(twi_word_ipa("nkɔ"), "ŋkɔ")
        self.assertEqual(twi_word_ipa("nkwa"), "ŋkʷa")
        self.assertEqual(twi_word_ipa("nhyehyɛe")[:1], "n")
        self.assertEqual(twi_word_ipa("anbɔ"), "ambɔ")
        self.assertEqual(twi_word_ipa("ngo"), "ŋɡo")

    def test_tone_marks_off_letters_kept(self):
        self.assertEqual(strip_tone("Mɛ́ pɛ́ àdwúmá"), "Mɛ pɛ adwuma")

    def test_numbers_and_capitals(self):
        self.assertEqual(number_words(125), "one hundred and twenty five")
        self.assertIn("faɪv", ktpe().to_ipa("Wowɔ nkrataa 5"))
        self.assertIn("piːdiːɛf", ktpe().to_ipa("Bue PDF no"))


class EnglishInTwi(unittest.TestCase):
    def test_english_words_are_english(self):
        ipa = ktpe().to_ipa("Mepa wo kyɛw, open Microsoft Word.")
        self.assertEqual(ipa, "mepa wo t͡ɕɛw, oʊpən maɪkɹoʊsɔːft wɜːd.")
        self.assertNotIn("mit͡ʃɾosoft", ipa)  # what the AfriSpeech step used to say

    def test_shared_spellings_follow_their_neighbours(self):
        engine = ktpe()
        self.assertEqual(engine.to_ipa("Me ho yɛ"), "me ho jɛ.")          # Twi "me"
        self.assertEqual(engine.to_ipa("Kenkan document no."), "keŋkan dɑːkjəmɛnt no.")  # Twi "no"
        self.assertIn("tuː ðə", engine.to_ipa("Save the file to the desktop."))     # English "to"
        self.assertEqual(engine.to_ipa("Tie"), "tie.")                    # Twi "tie" (listen), not "tai"

    def test_letters_never_in_twi_mean_english(self):
        engine = ktpe()
        self.assertEqual(engine.word_language("Zoom"), "eng")
        self.assertEqual(engine.word_language("Kwaku"), "twi")

    def test_unknown_symbols_dropped(self):
        engine = TwiPhonetic(EnglishLexicon(), vocab=["a", "k", "b", "ʷ", "."])
        self.assertEqual(engine.to_ipa("Akwaaba"), "akʷaaba.")
        self.assertEqual(engine.to_ipa("ɛyɛ"), "")


class VoicePack(unittest.TestCase):
    def test_voices_listed_and_downloadable(self):
        africa = [v for v in nv.VOICES if v.model == "afritts"]
        self.assertGreaterEqual(len(africa), 3)
        self.assertEqual(len({v.name for v in africa}), len(africa))
        for voice in africa:
            self.assertEqual(nv.part_for(voice.name), "africa_voice")
        self.assertIn(nv.AFRITTS, nv.PARTS["africa_voice"])
        # AfriSpeech's own export, at a fixed revision, checked by its fingerprint
        self.assertTrue(nv.AFRITTS.url.startswith("https://huggingface.co/AfriSpeech/africa-tts-40m/resolve/0a8f"))
        self.assertEqual(nv.AFRITTS.sha256, "45795ff983dc3fb750504e15220de98aa7c12838277ae4502c32fa5701fdea1d")

    def test_english_words_ship_with_kasa(self):
        from pathlib import Path
        from kasa_sr.speech.twi_phonetic import for_voice_folder
        engine = for_voice_folder(Path("no-such-folder"))
        self.assertEqual(engine.to_ipa("Open Microsoft Word"), "oʊpən maɪkɹoʊsɔːft wɜːd.")

    def test_zip_unpacks_safely(self):
        import tempfile, zipfile
        from pathlib import Path
        from kasa_sr.core.addons import extract_archive
        with tempfile.TemporaryDirectory() as tmp:
            pack = Path(tmp) / "v.zip"
            with zipfile.ZipFile(pack, "w") as z:
                z.writestr("sherpa-onnx/vocab.json", "{}")
                z.writestr("sherpa-onnx/voices/twi.wav", b"RIFF")
                z.writestr("../evil.txt", "x")
            extract_archive(str(pack), Path(tmp) / "out")
            self.assertTrue((Path(tmp) / "out/sherpa-onnx/voices/twi.wav").exists())
            self.assertFalse((Path(tmp) / "evil.txt").exists())

    def test_stretch_keeps_length_in_step_with_speed(self):
        import math
        tone = [math.sin(i / 10) * 0.5 for i in range(24000)]
        self.assertEqual(nv.stretch(tone, 24000, 1.0), tone)
        self.assertAlmostEqual(len(nv.stretch(tone, 24000, 2.0)) / 24000, 0.5, delta=0.06)
        self.assertAlmostEqual(len(nv.stretch(tone, 24000, 0.8)) / 24000, 1.25, delta=0.08)


if __name__ == "__main__":
    unittest.main()


class SwitchingToTheVoice(unittest.TestCase):
    def test_twi_voices_come_first_once_downloaded(self):
        from unittest.mock import patch
        have = {"reading", "africa_voice"}
        with patch.object(nv, "installed", side_effect=lambda part: part in have):
            names = [v.model for v in nv.voices_installed()]
        self.assertEqual(names[0], "afritts")
        self.assertEqual(names[-1], "piper")

    def test_switch_log_line_does_not_crash_on_the_recovery_list(self):
        from collections import deque
        events = deque(["a", "b", "c"], maxlen=50)
        self.assertEqual("; ".join(list(events)[-2:]), "b; c")
        import inspect
        from kasa_sr.platform_win import runtime
        source = inspect.getsource(runtime)
        self.assertNotIn("recovery_events[-", source)  # a deque cannot be sliced (0.56.78 crash)
