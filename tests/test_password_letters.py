"""Password boxes: "star" by default; with the setting on, the letter is heard but kept nowhere."""
import unittest

from kasa_sr.core.typing_echo import TypingEcho


class PasswordEcho(unittest.TestCase):
    def test_star_by_default(self):
        echo = TypingEcho()
        res = echo.on_char("k", protected=True)
        self.assertEqual(res.speak, "star")
        self.assertFalse(res.secret)

    def test_letters_when_chosen(self):
        echo = TypingEcho()
        echo.password_letters = True
        res = echo.on_char("k", protected=True)
        self.assertEqual(res.speak, "k")
        self.assertTrue(res.secret)
        self.assertEqual(echo._typed, [])  # not kept for Backspace or anything else

    def test_letters_follow_the_typed_characters_setting(self):
        echo = TypingEcho(echo_characters=False)
        echo.password_letters = True
        self.assertEqual(echo.on_char("k", protected=True).speak, "star")


class SecretSpeech(unittest.TestCase):
    def test_secret_letter_is_kept_nowhere(self):
        from kasa_sr.speech.speech_engine import SpeechEngine
        engine = SpeechEngine()
        heard = []
        engine.on_spoken = heard.append
        engine.speak("q", secret=True)
        self.assertNotIn("q", [r.original_text for r in engine.history])
        self.assertEqual(engine.history[-1].original_text, "star")
        self.assertEqual(heard, ["star"])
        self.assertEqual(engine.last_spoken.original_text, "star")
        engine.speak("hello")
        self.assertEqual(engine.history[-1].original_text, "hello")


if __name__ == "__main__":
    unittest.main()
