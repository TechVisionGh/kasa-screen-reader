"""Assistant mistakes found by running everyday spoken requests (16 December)."""
import unittest

from kasa_sr.speech.assistant_actions import close_target, kasa_command, open_target, split_and, typed_text
from kasa_sr.speech.assistant_commands import interpret_request, is_question, web_search_query


class UnderstandingFixes(unittest.TestCase):
    def test_open_settings_is_windows_settings_not_wifi(self):
        self.assertEqual(interpret_request("open settings"), "settings")
        self.assertEqual(interpret_request("open wifi settings"), "pc_wifi_settings")

    def test_missing_word_must_be_a_general_verb(self):
        self.assertEqual(interpret_request("graph a whatsapp message"), "draft")
        self.assertNotEqual(interpret_request("open settings"), "pc_bluetooth_settings")

    def test_what_app_question_is_not_whatsapp(self):
        self.assertEqual(interpret_request("what app is this"), "window")
        self.assertEqual(interpret_request("what app am I in"), "window")
        self.assertEqual(open_target("open whats app"), ("name", "whatsapp"))
        self.assertEqual(open_target("open what's app"), ("name", "whatsapp"))
        self.assertEqual(interpret_request("draft a what's app message"), "draft")

    def test_ending_the_conversation(self):
        for said in ("no", "cancel that", "never mind that", "that's all", "goodbye", "no thank you"):
            self.assertEqual(interpret_request(said), "cancel", said)

    def test_everyday_phrasings(self):
        self.assertEqual(interpret_request("volume up a bit"), "pc_volume_up")
        self.assertEqual(interpret_request("scroll down"), "pc_scroll_down")
        self.assertEqual(interpret_request("page up"), "pc_scroll_up")
        self.assertEqual(interpret_request("read my last message on WhatsApp"), "latest_message")
        self.assertEqual(kasa_command("how much battery do I have"), "time_and_battery")

    def test_type_with_comma_after_the_verb(self):
        self.assertEqual(typed_text("Type, I am coming."), "I am coming.")

    def test_web_search_without_for(self):
        self.assertEqual(web_search_query("search jobs in Accra"), "jobs in Accra")
        self.assertEqual(web_search_query("google how to bake bread"), "how to bake bread")
        self.assertIsNone(web_search_query("search this page"))
        self.assertEqual(kasa_command("search this page"), "find_text")

    def test_one_step_at_a_time(self):
        self.assertEqual(split_and("open notepad and type hello"), ("open notepad", "type hello"))
        self.assertEqual(split_and("type salt and pepper"), ("type salt and pepper", ""))

    def test_close_by_name(self):
        self.assertEqual(close_target("close WhatsApp"), "whatsapp")
        self.assertIsNone(close_target("close this window"))
        self.assertIsNone(close_target("close it"))

    def test_questions_point_to_search(self):
        self.assertTrue(is_question("What is the weather today?"))
        self.assertFalse(is_question("open notepad"))


if __name__ == "__main__":
    unittest.main()
