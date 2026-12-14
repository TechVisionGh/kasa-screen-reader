"""Browse mode: Ctrl+arrows by word and paragraph, Shift to select, Ctrl+C to copy."""
import unittest

from kasa_sr.reading.browse_select import BrowseCaret

LINES = ["Hello big world", "Second line here", "End"]


class TestCaret(unittest.TestCase):
    def setUp(self):
        self.c = BrowseCaret(lambda: LINES)

    def test_words_cross_lines(self):
        self.assertEqual(self.c.word(1), ("big", True))
        self.assertEqual(self.c.word(1), ("world", True))
        self.assertEqual(self.c.word(1), ("Second", True))
        self.assertEqual(self.c.word(-1), ("world", True))

    def test_word_edges(self):
        self.c.place(2, 0)
        self.assertEqual(self.c.word(1), ("Bottom", False))
        self.c.place(0, 0)
        self.assertEqual(self.c.word(-1), ("Top", False))

    def test_letters_cross_lines(self):
        self.c.place(0, 14)
        self.assertEqual(self.c.char(1), ("S", True))
        self.assertEqual(self.c.char(-1), ("d", True))

    def test_select_words_and_copy(self):
        self.c.word(1, select=True)
        self.c.word(1, select=True)
        self.assertEqual(self.c.selected_text(), "Hello big ")
        self.assertEqual(self.c.selection_words(), "Hello big selected")

    def test_select_lines(self):
        self.c.line(1, select=True)
        self.c.line(1, select=True)
        self.assertEqual(self.c.selected_text(), "Hello big world\nSecond line here\n")
        self.assertEqual(self.c.selection_words(), "Hello big world\nSecond line here selected")

    def test_extend_and_shrink_speaks_the_text_that_changed(self):
        previous = self.c.pos
        self.c.line(1, select=True)
        self.assertEqual(self.c.selection_words(previous), "Hello big world selected")
        previous = self.c.pos
        self.c.line(1, select=True)
        self.assertEqual(self.c.selection_words(previous), "Second line here selected")
        previous = self.c.pos
        self.c.line(-1, select=True)
        self.assertEqual(self.c.selection_words(previous), "Second line here unselected")
        self.assertEqual(self.c.selected_text(), "Hello big world\n")
        previous = self.c.pos
        self.c.line(-1, select=True)
        self.assertEqual(self.c.selection_words(previous), "Hello big world unselected")

    def test_extending_backwards_announces_the_paragraph_that_enters_the_selection(self):
        self.c.place(2)
        previous = self.c.pos
        self.c.line(-1, select=True)
        self.assertEqual(self.c.selection_words(previous), "Second line here selected")

    def test_select_to_end_of_page_and_reset(self):
        self.c.edge(True, whole_page=True, select=True)
        self.assertEqual(self.c.selected_text(), "\n".join(LINES))
        self.c.char(1)  # a move without Shift ends the selection
        self.assertFalse(self.c.selecting)


if __name__ == "__main__":
    unittest.main()
