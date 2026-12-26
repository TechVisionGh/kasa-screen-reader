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


def rt(name):
    r = types.SimpleNamespace()
    r._last_key_time = 1.0
    r._wa_refocus_quiet = (time.monotonic() - 10, name[:60])
    return r


LABEL = "Ama: The meeting moved to Friday and everyone must bring the reports and the budget"


class NoRestart(unittest.TestCase):
    def test_rebuilt_message_stays_quiet_after_a_slow_opening(self):
        r = rt(LABEL)
        node = types.SimpleNamespace(name=LABEL + " and the plan. 10:42")
        self.assertTrue(WindowsRuntime._wa_refocused_here(r, node))

    def test_another_message_or_a_key_is_read(self):
        r = rt(LABEL)
        self.assertFalse(WindowsRuntime._wa_refocused_here(r, types.SimpleNamespace(name="Kofi: something else entirely here")))
        r._last_key_time = time.monotonic()
        self.assertFalse(WindowsRuntime._wa_refocused_here(r, types.SimpleNamespace(name=LABEL)))


class OpenedBeforeIsInstant(unittest.TestCase):
    def test_cache_per_conversation(self):
        r = types.SimpleNamespace(_wa_chat_generation=1)
        r.__dict__["_wa_full_texts"] = {}
        WindowsRuntime._wa_remember_full(r, LABEL + "… Read more 10:42", LABEL + " and the plan. 10:42")
        self.assertTrue(WindowsRuntime._wa_full_cached(r, LABEL + "… Read more 10:42"))
        r._wa_chat_generation = 2
        self.assertEqual(WindowsRuntime._wa_full_cached(r, LABEL + "… Read more 10:42"), "")


if __name__ == "__main__":
    unittest.main()
