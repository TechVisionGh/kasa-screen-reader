"""0.55.25: WhatsApp said "End of messages" in the middle of a chat, and a loaded page was announced twice."""
import unittest

from kasa_sr.apps.chat_rows import is_message_row
from kasa_sr.core.calm import RepeatGuard

LONG_MESSAGE = ("Kwame: Good morning everyone. " + "Please remember the meeting moves to the hall this week. " * 7
                + "Thank you. 10:42 AM")
QUOTED_REPLY = "Ama: Replying to Kwame, see you at 3:15. Sure, I will be there early. 10:45 AM"
MESSAGE_LIST = " ".join(f"Person {i}: message number {i} 10:{i:02d} AM" for i in range(12))


class LongMessagesAreMessages(unittest.TestCase):
    def test_a_long_message_without_class_names(self):
        self.assertGreater(len(LONG_MESSAGE), 300)
        self.assertTrue(is_message_row("", "region", LONG_MESSAGE))

    def test_a_message_quoting_a_reply(self):
        self.assertTrue(is_message_row("", "region", QUOTED_REPLY))

    def test_marked_rows_are_messages(self):
        self.assertTrue(is_message_row("x78zum5 focusable-list-item", "region", "Hi 9:00 AM"))

    def test_the_message_list_itself_is_not(self):
        self.assertFalse(is_message_row("", "region", MESSAGE_LIST))

    def test_other_things_are_not(self):
        self.assertFalse(is_message_row("x1n2onr6 xyz", "region", LONG_MESSAGE))  # another styled container
        self.assertFalse(is_message_row("", "button", "Send"))


class OnePageOneAnnouncement(unittest.TestCase):
    def test_same_page_title_with_a_new_id_is_said_once(self):
        now = [0.0]
        guard = RepeatGuard(1.5, clock=lambda: now[0])
        page = ("document", "chrome", "Netwave Data")
        self.assertTrue(guard.allow("Netwave Data, document", page))
        now[0] = 0.08
        self.assertFalse(guard.allow("Netwave Data, document", ("document", "chrome", "Netwave Data")))
        now[0] = 3.0
        self.assertTrue(guard.allow("Netwave Data, document", page))


if __name__ == "__main__":
    unittest.main()
