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
