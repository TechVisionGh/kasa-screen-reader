"""0.55.21: Backspace never names placeholder characters, deletions follow the typing echo you chose, and the
assistant and notifications speak in your own voice (reported by the owner on 19 December)."""
import unittest


class TestBackspacePlaceholders(unittest.TestCase):
    def test_placeholders_are_not_named(self):
        from kasa_sr.core.typing_echo import speakable_char
        for ch in ("\ufffc", "\u200b", "\u200d", "\u202c", "\ufeff", "\ufe0f"):
            self.assertEqual(speakable_char(ch), "", repr(ch))
        self.assertEqual(speakable_char("a"), "a")
        self.assertEqual(speakable_char(" "), "space")

    def test_arrowing_onto_an_embedded_object_says_blank(self):
        from kasa_sr.core.typing_echo import speakable_text
        self.assertEqual(speakable_text("\ufffc"), "blank")
        self.assertEqual(speakable_text("\ufffc\n"), "blank")
        self.assertEqual(speakable_text("hi\ufffc there"), "hi there")

    def test_backspace_over_a_typed_placeholder_is_quiet(self):
        from kasa_sr.core.typing_echo import TypingEcho, VK_BACK
        echo = TypingEcho()
        echo.on_char("a")
        echo.note_typed("\ufffc") if hasattr(echo, "note_typed") else echo.on_char("\ufffc")
        self.assertFalse(echo.on_nav(VK_BACK).speak)
        self.assertEqual(echo.on_nav(VK_BACK).speak, "a")

    def test_backspace_follows_the_typing_echo_you_chose(self):
        from kasa_sr.core.typing_echo import TypingEcho, VK_BACK
        quiet = TypingEcho(echo_characters=False)
        quiet.on_char("a")
        self.assertIsNone(quiet.on_nav(VK_BACK).speak)
        talking = TypingEcho(echo_characters=True)
        talking.on_char("a")
        self.assertEqual(talking.on_nav(VK_BACK).speak, "a")


class TestOneVoice(unittest.TestCase):
    def test_old_notification_pitch_goes_back_to_your_voice(self):
        from kasa_sr.core.settings import migrate, UserSettings
        self.assertEqual(UserSettings().notification_pitch, 0)
        self.assertEqual(migrate({"version": 8, "notification_pitch": 4})["notification_pitch"], 0)
        self.assertEqual(migrate({"version": 8, "notification_pitch": 7})["notification_pitch"], 7)

    def test_assistant_prompt_uses_kasa_voice_not_a_second_program(self):
        from kasa_sr.platform_win import offline_dictation as od
        said, ran = [], []
        old = (od.SPEAK_PROMPT, od.NATURAL_VOICE, od.NATURAL_LISTEN, od._say_with_windows, od.microphone_block)
        try:
            od.SPEAK_PROMPT = lambda text, stop: said.append(text) or True
            od.NATURAL_VOICE = "Natural Adam, US male"
            od.NATURAL_LISTEN = False
            od._say_with_windows = lambda *a, **k: ran.append(a) or True
            od.microphone_block = lambda: None
            od.listen("What can I do for you?", canceled=lambda: bool(said))  # stop before Windows listens
        finally:
            od.SPEAK_PROMPT, od.NATURAL_VOICE, od.NATURAL_LISTEN, od._say_with_windows, od.microphone_block = old
        self.assertEqual(said, ["What can I do for you?"])
        self.assertEqual(ran, [])

    def test_installer_stays_quiet_in_updates_except_a_failed_one(self):
        from pathlib import Path
        iss = (Path(__file__).resolve().parents[1] / "installer" / "kasa_sr.iss").read_text(encoding="utf-8")
        self.assertIn("/KASAQUIETUPDATE", iss)
        self.assertIn("SpeakSetupAlways('The Kasa update did not finish.", iss)
        self.assertLess(iss.index("function HasSwitch"), iss.index("function QuietUpdate"))
        self.assertLess(iss.index("procedure SpeakSetupAlways"), iss.index("procedure SpeakSetupWithFlags"))


if __name__ == "__main__":
    unittest.main()
