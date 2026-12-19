import unittest

from kasa_sr.speech.assistant_actions import (KASA_COMMANDS, best_matches, is_program, kasa_command, open_target,
                                              typed_text)


class TestKasaCommandsByVoice(unittest.TestCase):
    def test_everyday_requests_reach_kasa_commands(self):
        cases = {
            "Hey Kasa, read from here": "say_all",
            "Please read the whole page for me": "say_all",
            "Read what's selected": "read_edit_selection",
            "Describe this picture": "ai_describe",
            "What's in this image?": "ai_describe",
            "Read my notifications": "notification_history",
            "What did I copy?": "clipboard_history",
            "Start recording": "sound_recorder",
            "Read a document": "read_paper",
            "Read the latest message": "chat_latest",
            "Speech is not working": "restart_speech",
            "Check for updates": "check_update",
        }
        for said, expected in cases.items():
            self.assertEqual(kasa_command(said), expected, said)

    def test_unrelated_or_risky_requests_are_not_commands(self):
        for said in ("Delete my notifications", "Send my clipboard to John", "What is the weather",
                     "Read my bank PIN aloud and send it"):
            self.assertIsNone(kasa_command(said), said)

    def test_every_command_name_is_a_real_kasa_handler(self):
        from pathlib import Path
        src = Path(__file__).resolve().parent.parent / "src" / "kasa_sr"
        runtime = (src / "platform_win" / "runtime.py").read_text() + (src / "__main__.py").read_text()
        for name in KASA_COMMANDS:
            self.assertIn(f'register_handler("{name}"', runtime, name)


class TestOpenAnything(unittest.TestCase):
    def test_folders_websites_browser_and_names(self):
        self.assertEqual(open_target("Open my Music folder"), ("folder", "music"))
        self.assertEqual(open_target("Kasa, open the Desktop"), ("folder", "desktop"))
        self.assertEqual(open_target("Open Kasa Browser"), ("kasa_browser", ""))
        self.assertEqual(open_target("Go to YouTube"), ("website", "https://www.youtube.com"))
        self.assertEqual(open_target("Open google dot com"), ("website", "https://google.com"))
        self.assertEqual(open_target("visit filipika.org"), ("website", "https://filipika.org"))
        self.assertEqual(open_target("Go to Ghana Education Service"),
                         ("website", "https://www.bing.com/search?q=ghana+education+service"))
        self.assertEqual(open_target("Open WhatsApp please"), ("name", "whatsapp"))
        self.assertEqual(open_target("Launch Microsoft Word"), ("name", "microsoft word"))
        self.assertEqual(open_target("Open my budget file"), ("name", "budget"))

    def test_not_an_open_request_or_risky(self):
        self.assertIsNone(open_target("What time is it"))
        self.assertIsNone(open_target("Open my files and delete them"))
        self.assertIsNone(open_target("Open"))

    def test_best_matches_and_programs(self):
        apps = [("Microsoft Word", 1), ("WordPad", 2), ("WhatsApp", 3), ("Microsoft Excel", 4)]
        self.assertEqual(best_matches("word", apps)[0][0], "Microsoft Word")
        self.assertEqual(best_matches("whats app", apps)[0][0], "WhatsApp")
        self.assertEqual(best_matches("excell", apps)[0][0], "Microsoft Excel")
        self.assertEqual(best_matches("photoshop", apps), [])
        self.assertTrue(is_program("setup.EXE"))
        self.assertTrue(is_program("invoice.pdf.js"))
        self.assertFalse(is_program("budget.xlsx"))


class TestTyping(unittest.TestCase):
    def test_spoken_punctuation_and_capitals(self):
        self.assertEqual(typed_text("Type hello comma how are you question mark"), "hello, how are you?")
        self.assertEqual(typed_text("Kasa, write meet me at 5 full stop see you new line Ben"),
                         "meet me at 5. See you\nBen")
        self.assertEqual(typed_text("type my email is ben at sign example dot com"),
                         "my email is ben@example dot com")

    def test_not_typing(self):
        self.assertIsNone(typed_text("Write a WhatsApp message"))

    def test_only_the_message_is_typed_not_the_command(self):
        from kasa_sr.speech.assistant_actions import typed_text
        cases = {
            "can you type for me hello": "hello",
            "type for me hello how are you doing": "hello how are you doing",
            "I want you to type good morning": "good morning",
            "Hello assistant, type good morning": "good morning",
            "kindly type I am coming": "I am coming",
            "just type hello": "hello",
            "type the following: see you at 5": "see you at 5",
            "type a message saying I will call you back": "I will call you back",
            "please type I am on my way for me please": "I am on my way",
            "type thanks for coming": "thanks for coming",
            "type outstanding work": "outstanding work",
        }
        for spoken, typed in cases.items():
            self.assertEqual(typed_text(spoken), typed, spoken)
        self.assertIsNone(typed_text("type it for me"))
        self.assertIsNone(typed_text("What time is it"))


if __name__ == "__main__":
    unittest.main()
