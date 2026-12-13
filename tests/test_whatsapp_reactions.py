import unittest

from kasa_sr.apps import chat_format as fmt
from kasa_sr.apps.chat_rows import reactions_of, row_message


class TestReactions(unittest.TestCase):
    def test_reactions_from_buttons_and_labels(self):
        self.assertEqual(reactions_of(["Forward", "❤️ 2"]), "❤️ 2")
        self.assertEqual(reactions_of(["Reactions: ❤️ 1, view reactions"]), "❤️ 1")
        self.assertEqual(reactions_of([], ["😂"]), "")  # a message that is only an emoji is not a reaction
        self.assertEqual(reactions_of(["Reply", "Forward"]), "")

    def test_reaction_does_not_make_a_new_message(self):
        a = row_message("1", "Kofi: See you at 5 10:15 AM", "focusable-list-item")
        b = row_message("1", "Kofi: See you at 5 10:15 AM", "focusable-list-item", controls=["👍 1"])
        self.assertEqual(a, b)  # the tracker must not announce the message again
        self.assertEqual(b.reactions, "👍 1")

    def test_announcements(self):
        inc = row_message("1", "Kofi: See you at 5 10:15 AM", "focusable-list-item", controls=["👍 1"])
        self.assertEqual(fmt.reaction_announcement(inc, inc.reactions), "Reaction 👍 1 on the message: Kofi: See you at 5")
        out = row_message("2", "You: on my way 10:16 AM", "focusable-list-item")
        self.assertEqual(fmt.reaction_announcement(out, "❤️ 1"), "Reaction ❤️ 1 on your message: on my way")
        self.assertEqual(fmt.reaction_announcement(out, ""), "Reaction removed from your message: on my way")

    def test_chat_events_are_spoken(self):
        self.assertEqual(row_message("7", "Kofi added Ama", "focusable-list-item").text, "Kofi added Ama")
        self.assertEqual(row_message("8", "This message was deleted", "focusable-list-item").text,
                         "This message was deleted")
        self.assertIsNone(row_message("9", "TODAY", "focusable-list-item"))

    def test_media_wording(self):
        photo = row_message("5", "Ama photo 10:21 AM", "focusable-list-item")
        self.assertEqual(fmt.media_announcement(photo), "Image from Ama.")


if __name__ == "__main__":
    unittest.main()
