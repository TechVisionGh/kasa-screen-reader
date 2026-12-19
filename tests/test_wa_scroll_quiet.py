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


class TestCalmerGroupReading(unittest.TestCase):
    def test_unsaved_sender_is_read_by_name(self):
        from kasa_sr.apps.chat_rows import hide_sender_number, tidy_row_for_speech
        row = "Maybe Ama +233 24 448 1034 Meeting at 5 12:37 For more options press Enter"
        self.assertEqual(tidy_row_for_speech(row), "Ama: Meeting at 5 12:37")
        self.assertTrue(hide_sender_number(row, hide=False).startswith("Maybe Ama +233"))

    def test_every_way_whatsapp_writes_an_unsaved_sender(self):
        from kasa_sr.apps.chat_rows import hide_sender_number as h
        nb, mark_l, mark_r = "\u00a0", "\u202a", "\u202c"
        self.assertEqual(h("Maybe Ama +233 24 448 1034 Meeting at 5", hide=True), "Ama: Meeting at 5")
        self.assertEqual(h(f"Maybe Ama {mark_l}+233{nb}24{nb}448{nb}1034{mark_r} Meeting at 5", hide=True),
                         "Ama: Meeting at 5")
        self.assertEqual(h("~ Ama +233 24 448 1034: Meeting at 5", hide=True), "Ama: Meeting at 5")
        self.assertEqual(h("+233 24 448 1034 ~Ama Meeting at 5", hide=True), "Ama Meeting at 5")
        self.assertEqual(h("+233 24 448 1034 Maybe Ama Meeting at 5", hide=True), "Ama Meeting at 5")
        self.assertEqual(h("Keyboardists GH, Maybe Kofi Mensah Junior Snr 🎹 +233 20 111 2233: hi, 12:37", hide=True),
                         "Keyboardists GH, Kofi Mensah Junior Snr 🎹: hi, 12:37")
        self.assertEqual(h("Maybe Ama +233 24 448 1034", hide=True), "Ama")

    def test_numbers_that_are_not_a_sender_stay(self):
        from kasa_sr.apps.chat_rows import hide_sender_number as h
        for kept in ("+233 24 448 1034: hello", "+233 24 448 1034", "Please call +233 24 448 1034 now",
                     "Pay to 0244481034 maybe tomorrow"):
            self.assertEqual(h(kept, hide=True), kept)
        self.assertEqual(h("Maybe Ama +233 24 448 1034 hi", hide=False), "Maybe Ama +233 24 448 1034 hi")

    def test_numbers_inside_messages_stay(self):
        from kasa_sr.apps.chat_rows import tidy_row_for_speech
        self.assertEqual(tidy_row_for_speech("Please call +233 24 448 1034 now 12:37"),
                         "Please call +233 24 448 1034 now 12:37")

    def test_emoji_rows_are_counted(self):
        from kasa_sr.speech.emoji_speech import speak_emoji
        self.assertEqual(speak_emoji("😂🤣😂🤣"), "2 face with tears of joy, 2 rolling on the floor laughing")
        self.assertEqual(speak_emoji("🎉🎊🥳🎈🎁🎂 happy birthday"),
                         "party popper, confetti ball, partying face, and 3 more emoji, happy birthday")
