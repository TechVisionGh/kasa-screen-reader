"""0.56.80: Kasa's own words in Twi for the Africa-TTS voices; screen text stays as written."""
import unittest

from kasa_sr.speech.twi_interface import TWI_UI, translate, twi_for, twi_words, ui_key
from kasa_sr.speech.twi_phonetic import EnglishLexicon, TwiPhonetic, arpabet_to_ipa


class KasasWords(unittest.TestCase):
    def test_roles_and_states_become_twi(self):
        self.assertEqual(translate("Save, button, Alt S"), "Save, bɔtɔn, Alt S")
        self.assertEqual(translate("Read notifications, check box, checked"),
                         "Read notifications, adaka a wopaw, wɔapaw")
        self.assertEqual(translate("Documents, list item, 3 of 12"), "Documents, nhyehyɛe mu adeɛ, 3 wɔ 12 mu")
        self.assertEqual(translate("Welcome, heading level 2"), "Welcome, asɛmti, gyinabea 2")
        self.assertEqual(translate("Kasa ready."), "Kasa ayɛ krado.")

    def test_screen_text_is_left_as_written(self):
        for text in ("Press the button to save", "My shopping list", "Window cleaning prices",
                     "Ama: the link is broken"):
            self.assertEqual(translate(text), text)

    def test_owner_correction_wins(self):
        fixes = {ui_key("button"): "bɔtɔn ketewa"}
        self.assertEqual(twi_for("button", fixes), "bɔtɔn ketewa")
        self.assertEqual(translate("OK, button", fixes), "OK, bɔtɔn ketewa")

    def test_translations_are_read_as_twi(self):
        english = EnglishLexicon({"list": arpabet_to_ipa("L IH1 S T".split()),
                                  "pon": arpabet_to_ipa("P AA1 N".split())})
        k = TwiPhonetic(english, extra_twi=twi_words())
        self.assertEqual(k.word_language("nhyehyɛe"), "twi")
        self.assertEqual(k.languages(["pon"]), ["twi"])

    def test_every_entry_is_lower_case_and_non_empty(self):
        for english, twi in TWI_UI.items():
            self.assertEqual(english, english.casefold())
            self.assertTrue(twi.strip())


if __name__ == "__main__":
    unittest.main()


class TwiNumbers(unittest.TestCase):
    """Checked against learnakan.com, Omniglot, BU 200 Word Project, Harvard ELIAS and Wikivoyage."""

    def test_number_words(self):
        from kasa_sr.speech.twi_phonetic import twi_number_words as t
        cases = {0: "hwee", 1: "baako", 2: "mmienu", 3: "mmiɛnsa", 4: "ɛnan", 5: "enum", 8: "nwɔtwe", 10: "edu",
                 11: "dubaako", 12: "dumienu", 19: "dunkron", 20: "aduonu", 24: "aduonu nan", 25: "aduonu num",
                 70: "aduɔson", 100: "ɔha", 101: "ɔha ne baako", 104: "ɔha ne nan", 132: "ɔha ne aduasa mmienu",
                 200: "ahanu", 1000: "apem", 1005: "apem ne num", 2000: "mpem mmienu", 4000: "mpem nan",
                 10000: "mpem du", 100000: "mpem ɔha", 1000000: "ɔpepem", 10000000: "ɔpepem du"}
        for number, words in cases.items():
            self.assertEqual(t(number), words, number)

    def test_africa_voice_says_numbers_in_twi(self):
        k = TwiPhonetic(EnglishLexicon(), twi_numbers=True)
        self.assertEqual(k.to_ipa("3 wɔ 12 mu"), "mmiɛnsa wɔ dumienu mu.")
        self.assertIn("hʷee enum ɛnan", k.to_ipa("0540"))  # a phone number, digit by digit
        self.assertIn("pɔint", k.to_ipa("2.5"))
        english = TwiPhonetic(EnglishLexicon())
        self.assertNotIn("mmiɛnsa", english.to_ipa("3"))  # off unless asked for
