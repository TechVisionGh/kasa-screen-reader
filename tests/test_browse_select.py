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


class TestBrowserCopy(unittest.TestCase):
    def test_copy_uses_the_existing_selection_even_when_page_updates(self):
        import time
        from unittest.mock import Mock, patch
        from kasa_sr.platform_win.runtime import WindowsRuntime
        from kasa_sr.reading.browse_buffer import BrowseBuffer, BrowseItem

        runtime = WindowsRuntime.__new__(WindowsRuntime)
        runtime.mode = "browse"
        runtime.buffer = BrowseBuffer([BrowseItem("text", "Selected announcement"), BrowseItem("text", "Next")])
        runtime.buffer.built_at = time.monotonic() - 10
        runtime._page_changed = time.monotonic()
        runtime.say = Mock()
        runtime._request = Mock()
        caret = runtime._browse_caret(runtime.buffer)
        caret.line(1, select=True)
        runtime.buffer.index = caret.pos[0]
        with patch("kasa_sr.platform_win.runtime.set_clipboard_text", return_value=True) as write:
            runtime._handle_browse("copy")
        write.assert_called_once_with("Selected announcement\n")
        runtime._request.assert_not_called()

    def test_windows_clipboard_roundtrips_multiline_unicode(self):
        import os
        import sys

        if sys.platform != "win32" or os.environ.get("GITHUB_ACTIONS") != "true":
            self.skipTest("requires the disposable Windows CI clipboard")
        from kasa_sr.platform_win.runtime import get_clipboard_text, set_clipboard_text

        text = "Kasa update — new features\nGa, Twi and English."
        self.assertTrue(set_clipboard_text(text))
        self.assertEqual(get_clipboard_text(), text)


if __name__ == "__main__":
    unittest.main()
