"""15 December: scrolling through yesterday's WhatsApp chat read old messages aloud as if they had just come."""
import unittest
from datetime import datetime

from kasa_sr.apps.chat_rows import old_message_time
from kasa_sr.apps.chat_tracker import Message, Tracker


def msg(key, text="hello 09:15", incoming=True):
    return Message(key=key, text=text, incoming=incoming)


class TestScrollIsQuiet(unittest.TestCase):
    def test_rows_scrolled_back_into_view_are_not_read(self):
        t = Tracker()
        ctx = ("whatsapp", 1)
        t.update(ctx, [msg("a"), msg("b"), msg("c")], 0, continuity="kofi")
        t.update(ctx, [msg("x"), msg("a")], 1, continuity="kofi")      # scrolled up: b and c dropped
        t.update(ctx, [msg("a"), msg("b"), msg("c")], 2, continuity="kofi")  # scrolled back down
        self.assertEqual(list(t.pending), [])

    def test_old_messages_loaded_while_scrolling_are_not_read(self):
        t = Tracker()
        ctx = ("whatsapp", 1)
        t.update(ctx, [msg("a")], 0, continuity="kofi")
        t.update(ctx, [msg("a"), msg("y", "from yesterday 08:01")], 1, continuity="kofi",
                 text_announcement=lambda s: s, old_message=lambda m: True)
        self.assertEqual(list(t.pending), [])

    def test_a_new_message_is_still_read(self):
        t = Tracker()
        ctx = ("whatsapp", 1)
        t.update(ctx, [msg("a")], 0, continuity="kofi")
        t.update(ctx, [msg("a"), msg("n", "are you there 12:31")], 1, continuity="kofi",
                 text_announcement=lambda s: s, old_message=lambda m: False)
        self.assertEqual(len(t.pending), 1)

    def test_old_time_check(self):
        now = datetime(2026, 12, 15, 12, 31)
        self.assertTrue(old_message_time(msg("k", "see you 08:01"), now))
        self.assertFalse(old_message_time(msg("k", "see you 12:31"), now))
        self.assertFalse(old_message_time(msg("k", "no time here"), now))


if __name__ == "__main__":
    unittest.main()


class TestCopyOnlyTheMessage(unittest.TestCase):
    def test_group_message_from_an_unsaved_number(self):
        from kasa_sr.apps.wa_actions import message_text
        label = ("Maybe neanchebson +233 24 448 1034 KEYBOARDIST NEEDED, CALL 0277151706 12:37 "
                 "For more options, press left or right arrow key to access context menu")
        self.assertEqual(message_text(label), "KEYBOARDIST NEEDED, CALL 0277151706")

    def test_new_hint_wording_with_a_saved_contact(self):
        from kasa_sr.apps.wa_actions import message_text
        self.assertEqual(message_text("Kofi: see you at 5 12:30 For more options, press left or right arrow key "
                                      "to access context menu"), "see you at 5")
