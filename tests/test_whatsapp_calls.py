import unittest

from kasa_sr.apps.chat_rows import call_words, row_message


class TestWhatsAppCalls(unittest.TestCase):
    def test_missed(self):
        self.assertEqual(call_words("Missed voice call", ["10:42 AM"]), ("Missed voice call, at 10:42 AM", True))

    def test_length(self):
        self.assertEqual(call_words("", ["Voice call", "1 min", "9:05"])[0], "Voice call, 1 minute, at 9:05")
        self.assertEqual(call_words("Outgoing video call, 12 minutes 3:15 PM"),
                         ("Outgoing video call, 12 minutes, at 3:15 PM", False))

    def test_no_answer(self):
        self.assertEqual(call_words("", ["Voice call", "No answer", "08:12"])[0], "Voice call, no answer, at 08:12")

    def test_row_with_no_text_but_a_call_is_spoken(self):
        msg = row_message("k", "", texts=["Missed voice call", "08:12"])
        self.assertEqual(msg.text, "Missed voice call, at 08:12")
        self.assertTrue(msg.incoming)

    def test_ordinary_message_untouched(self):
        self.assertIsNone(call_words("I will call you at 5"))
        self.assertIsNone(call_words("See you, 10:42"))
        self.assertIsNone(call_words("Please join the video call at 10:42"))


if __name__ == "__main__":
    unittest.main()
