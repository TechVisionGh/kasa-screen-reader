"""Owner, 26 December 21:30: the reading restarted after Read more, the time was read at the join, and long
messages took long to be read on every visit."""
import time
import types
import unittest

from kasa_sr.platform_win.runtime import WindowsRuntime, _without_tail_time


class NoTimeAtTheJoin(unittest.TestCase):
    def test_time_and_ticks_after_read_more_are_dropped(self):
        self.assertEqual(_without_tail_time("Ama, The meeting is on… Read more 10:42 AM"), "Ama, The meeting is on")
        self.assertEqual(_without_tail_time("we must all read… 10:42, Delivered"), "we must all read")

    def test_words_are_never_dropped(self):
        self.assertEqual(_without_tail_time("You: Please read"), "You: Please read")


def rt(name, keys=1.0):
    r = types.SimpleNamespace()
    r._last_any_key = lambda: keys
    r._wa_chat_generation = 3
    r._wa_refocus_quiet = {"id": 1, "label": name, "keys": 1.0, "chat": 3, "window": 0,
                           "until": time.monotonic() + 5}
    return r


LABEL = ("Ama: The meeting moved to Friday and everyone must bring the reports and the budget for the "
         "planning session… Read more 10:42")


class ExpansionTransaction(unittest.TestCase):
    """Third senior review: only Kasa's own expansion echo is kept quiet, not every focus change."""

    def test_rebuilt_message_stays_quiet(self):
        r = rt(LABEL)
        node = types.SimpleNamespace(name="The meeting moved to Friday and everyone must bring the reports and "
                                          "the budget for the planning session next week. 10:42")
        self.assertTrue(WindowsRuntime._wa_refocused_here(r, node))

    def test_another_message_is_read(self):
        r = rt(LABEL)
        self.assertFalse(WindowsRuntime._wa_refocused_here(
            r, types.SimpleNamespace(name="Kofi: something else entirely here about lunch and travel plans")))

    def test_any_key_ends_it(self):
        r = rt(LABEL, keys=2.0)  # a key (Alt+Tab, Windows+M, Escape, an arrow) after it began
        self.assertFalse(WindowsRuntime._wa_refocused_here(r, types.SimpleNamespace(name=LABEL)))
        self.assertIsNone(r._wa_refocus_quiet)

    def test_conversation_change_or_deadline_ends_it(self):
        r = rt(LABEL)
        r._wa_chat_generation = 4
        self.assertFalse(WindowsRuntime._wa_refocused_here(r, types.SimpleNamespace(name=LABEL)))
        r = rt(LABEL)
        r._wa_refocus_quiet["until"] = time.monotonic() - 1
        self.assertFalse(WindowsRuntime._wa_refocused_here(r, types.SimpleNamespace(name=LABEL)))


class OpenedBeforeIsInstant(unittest.TestCase):
    def make(self):
        r = types.SimpleNamespace(_wa_chat_generation=1, log=lambda *_: None, _wa_edited=WindowsRuntime._wa_edited)
        r.__dict__["_wa_full_texts"] = {}
        return r

    def test_cache_per_conversation(self):
        r = self.make()
        WindowsRuntime._wa_remember_full(r, LABEL, LABEL.replace("… Read more", " next week and more.") )
        self.assertTrue(WindowsRuntime._wa_full_cached(r, LABEL))
        r._wa_chat_generation = 2
        self.assertEqual(WindowsRuntime._wa_full_cached(r, LABEL), "")

    def test_edited_message_is_opened_again(self):
        r = self.make()
        WindowsRuntime._wa_remember_full(r, LABEL, LABEL.replace("… Read more", " next week and more."))
        self.assertEqual(WindowsRuntime._wa_full_cached(r, LABEL.replace("10:42", "Edited 10:42")), "")

    def test_text_that_no_longer_matches_is_dropped(self):
        r = self.make()
        WindowsRuntime._wa_remember_full(r, LABEL, "Totally different words that do not belong to this message at all")
        self.assertEqual(WindowsRuntime._wa_full_cached(r, LABEL), "")

if __name__ == "__main__":
    unittest.main()
