"""Batch 1, NVDA-style reading: say all, line, word and letter (twice to spell), elements list, find, tables."""
import time
import unittest

from kasa_sr.reading.browse_buffer import BrowseBuffer, BrowseItem
from kasa_sr.reading.reading_tools import (ElementsList, find_index, phonetic, sentences, spell, word_at)


def page():
    items = [
        BrowseItem("heading", "Welcome", level=1, key="h1"),
        BrowseItem("text", "Netwave Store sells phones and data.", key="t1"),
        BrowseItem("link", "Prices", key="l1"),
        BrowseItem("heading", "Contact", level=2, key="h2"),
        BrowseItem("edit", "Email", key="e1"),
        BrowseItem("button", "Send", key="b1"),
        BrowseItem("link", "Privacy", key="l2"),
    ]
    return BrowseBuffer(items, title="Shop")


class TestWordsAndLetters(unittest.TestCase):
    def test_spell_and_phonetic(self):
        self.assertEqual(spell("Hi 5"), "cap H, i, space, 5")
        self.assertEqual(phonetic("a"), "a, alpha")
        self.assertEqual(phonetic("K"), "cap K, kilo")

    def test_word_at(self):
        self.assertEqual(word_at("send money now", 6), "money")
        self.assertEqual(word_at("send money now", -1), "send")
        self.assertEqual(word_at("send money", 4), "money")  # on the space: the next word

    def test_sentences_for_documents(self):
        self.assertEqual(sentences("One. Two!\nThree"), ["One.", "Two!", "Three"])
        long = "word " * 200
        self.assertTrue(all(len(p) <= 400 for p in sentences(long)))


class TestFind(unittest.TestCase):
    def test_wraps_both_ways(self):
        texts = ["Apple", "banana", "apple pie", "Cherry"]
        self.assertEqual(find_index(texts, "APPLE", 0), 2)
        self.assertEqual(find_index(texts, "apple", 2), 0)  # wrapped round
        self.assertEqual(find_index(texts, "apple", 2, backwards=True), 0)
        self.assertIsNone(find_index(texts, "mango", 0))


class TestElementsList(unittest.TestCase):
    def test_kinds_moving_and_choosing(self):
        b = page()
        b.index = 2  # on "Prices"
        el = ElementsList(b)
        self.assertIn("headings, 2", el.switch("heading"))
        self.assertIn("Contact", el.current_speech())  # starts at the first heading after where you were
        self.assertIn("Welcome", el.move(-1))
        self.assertIn("Top", el.move(-1))
        self.assertIn("links, 2", el.switch_letter("k"))
        self.assertIn("1 of 2", el.current_speech())
        self.assertEqual(el.choose(), 2)
        self.assertIn("none on this page", el.switch_letter("g"))
        self.assertIsNone(el.choose())
        self.assertIsNone(el.switch_letter("z"))


class TestTables(unittest.TestCase):
    def test_ctrl_alt_arrows(self):
        items = []
        for r in range(3):
            for c in range(2):
                items.append(BrowseItem("text", f"r{r}c{c}", key=f"{r}{c}", cell=(0, r, c)))
        b = BrowseBuffer(items)
        b.index = 0
        item, said = b.move_cell(1, 0)
        self.assertEqual(item.name, "r1c0")
        self.assertTrue(said.startswith("row 2, column 1"))
        item, said = b.move_cell(0, 1)
        self.assertEqual(item.name, "r1c1")
        self.assertEqual(b.move_cell(0, 1), (None, "Edge of table."))
        b.items.append(BrowseItem("text", "after"))
        b.index = len(b.items) - 1
        self.assertEqual(b.move_cell(1, 0), (None, "Not in a table."))


class TestRuntime(unittest.TestCase):
    def make(self):
        from kasa_sr.__main__ import KasaScreenReader
        from kasa_sr.platform_win.runtime import WindowsRuntime
        rt = WindowsRuntime(KasaScreenReader())
        rt.sr.settings.debug_log = False
        self.spoken = []
        eng = rt.sr.speech

        def speak(text, **kw):
            self.spoken.append(text)
            eng.current_utterance = None  # spoken at once in this pretend voice
        eng.speak = speak
        rt.say = lambda text, *a, **kw: self.spoken.append(text)
        rt.buffer, rt.mode = page(), "browse"
        rt._request = lambda *a: None
        return rt

    def wait(self, cond, t=3):
        end = time.monotonic() + t
        while not cond() and time.monotonic() < end:
            time.sleep(0.02)
        return cond()

    def test_say_all_reads_to_the_end_and_moves_the_cursor(self):
        rt = self.make()
        rt._say_all_request()
        self.assertTrue(self.wait(lambda: len(self.spoken) == 7), self.spoken)
        self.assertEqual(self.spoken[0], "Welcome heading level 1")
        self.assertEqual(rt.buffer.index, 6)

    def test_a_key_stops_say_all_where_it_is(self):
        rt = self.make()
        real = rt.sr.speech.speak

        def slow(text, **kw):
            real(text, **kw)
            rt.sr.speech.current_utterance = object()  # still speaking
        rt.sr.speech.speak = slow
        rt._say_all_request()
        self.assertTrue(self.wait(lambda: self.spoken))
        rt._on_key_event(None, "nav:40")  # any key
        time.sleep(0.2)
        self.assertEqual(len(self.spoken), 1)
        self.assertEqual(rt.buffer.index, 0)  # stays on the item that was being read

    def test_line_word_letter_twice_to_spell(self):
        rt = self.make()
        rt.buffer.index = 2
        self.assertEqual(rt._read_unit_request("line"), "Prices link")
        self.assertEqual(rt._read_unit_request("line"), spell("Prices link"))  # pressed twice
        rt._char_pos = 0
        self.assertEqual(rt._read_unit_request("word"), "Prices")
        time.sleep(0.55)
        self.assertEqual(rt._read_unit_request("char"), "P")
        self.assertEqual(rt._read_unit_request("char"), "cap P, papa")

    def test_elements_list_goes_to_the_link(self):
        rt = self.make()
        said = rt._elements_request()
        self.assertIn("Elements list, headings", said)
        rt._handle_browse("k")
        self.assertIn("Prices", self.spoken[-1])
        rt._handle_browse("down")
        self.assertIn("Privacy", self.spoken[-1])
        rt._handle_browse("enter")
        self.assertEqual(rt.mode, "browse")
        self.assertEqual(rt.buffer.current.name, "Privacy")

    def test_elements_list_escape_goes_back(self):
        rt = self.make()
        rt.buffer.index = 1
        rt._elements_request()
        rt._handle_browse("escape")
        self.assertEqual(rt.mode, "browse")
        self.assertEqual(rt.buffer.index, 1)

    def test_find_next_and_previous(self):
        rt = self.make()
        rt._find_query = "pri"
        self.assertEqual(rt._find_again(False), "Prices link")
        self.assertEqual(rt._find_again(False), "Privacy link")
        self.assertTrue(rt._find_again(False).startswith("Wrapped. Prices"))
        self.assertEqual(rt._find_again(True), "Wrapped. Privacy link")
        rt._find_query = "mango"
        self.assertEqual(rt._find_again(False), "mango not found.")

    def test_table_keys_in_browse_mode(self):
        rt = self.make()
        rt.buffer = BrowseBuffer([BrowseItem("text", "Name", cell=(0, 0, 0)), BrowseItem("text", "Price", cell=(0, 0, 1)),
                                  BrowseItem("text", "Phone", cell=(0, 1, 0)), BrowseItem("text", "GHS 900", cell=(0, 1, 1))])
        rt._handle_browse("cell_down")
        self.assertEqual(self.spoken[-1], "row 2, column 1. Phone")
        rt._handle_browse("cell_right")
        self.assertEqual(self.spoken[-1], "row 2, column 2. GHS 900")


class TestKeys(unittest.TestCase):
    def test_bound_and_hook_sends_table_keys(self):
        from kasa_sr.core.input_manager import InputManager
        im = InputManager()
        for g in ("Kasa+Down", "Kasa+L", "Kasa+K", "Kasa+.", "Kasa+F7", "Kasa+Ctrl+F", "Kasa+F3", "Kasa+Shift+F3"):
            self.assertTrue(im.is_bound(g), g)


if __name__ == "__main__":
    unittest.main()


class TestHookKeys(unittest.TestCase):
    def tracker(self, mode):
        from kasa_sr.core.input_manager import InputManager
        from kasa_sr.platform_win.keyboard_hook import ChordTracker
        im = InputManager()
        return ChordTracker(im.is_bound, lambda: False, lambda: False, {0x14, 0x2D}, mode=lambda: mode,
                            intercept=lambda vk, m: None)

    def test_ctrl_alt_arrows_in_browse_mode(self):
        t = self.tracker("browse")
        t.on_key(0x11, True)
        t.on_key(0x12, True)
        self.assertEqual(t.on_key(0x28, True), (True, "browse:cell_down", None))

    def test_elements_list_keys(self):
        t = self.tracker("elements")
        self.assertEqual(t.on_key(0x48, True), (True, "browse:h", None))
        t.on_key(0x48, False)
        self.assertEqual(t.on_key(0x1B, True), (True, "browse:escape", None))

    def test_kasa_period(self):
        t = self.tracker("app")
        t.on_key(0x2D, True)
        self.assertEqual(t.on_key(0xBE, True), (True, "kasa+.", None))
