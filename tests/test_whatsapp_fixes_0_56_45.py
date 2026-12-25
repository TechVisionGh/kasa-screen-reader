import unittest
from types import SimpleNamespace


class ReadMoreWithEllipsis(unittest.TestCase):
    def test_leading_ellipsis(self):
        from kasa_sr.apps.chat_rows import is_read_more_button
        for name in ("… Read more", "...Read more", "…Read more…"):
            self.assertTrue(is_read_more_button(name), name)
        self.assertFalse(is_read_more_button("… Read more about it"))


class TypingFocusEvents(unittest.TestCase):
    def _reader(self, rid):
        from kasa_sr.platform_win.uia_adapter import UIAReader
        reader = UIAReader.__new__(UIAReader)
        reader._latest_event_el = SimpleNamespace(GetRuntimeId=lambda: rid)
        return reader

    def test_same_box_is_not_a_move(self):
        self.assertTrue(self._reader([42, 7, 1]).latest_focus_event_is("42.7.1"))

    def test_other_element_is_a_move(self):
        self.assertFalse(self._reader([42, 7, 2]).latest_focus_event_is("42.7.1"))

    def test_no_event(self):
        from kasa_sr.platform_win.uia_adapter import UIAReader
        reader = UIAReader.__new__(UIAReader)
        self.assertFalse(reader.latest_focus_event_is("42.7.1"))


if __name__ == "__main__":
    unittest.main()


class ReadMoreTextEnd(unittest.TestCase):
    def test_pattern(self):
        from kasa_sr.platform_win.uia_adapter import _ENDS_READ_MORE
        self.assertTrue(_ENDS_READ_MORE.search("a long status caption… Read more"))
        self.assertFalse(_ENDS_READ_MORE.search("I will read more tomorrow."))


class EloquenceSteadyStream(unittest.TestCase):
    def test_host_opens_default_device(self):
        from kasa_sr.speech.eloquence import HOST_SCRIPT
        self.assertIn('device == "default"', HOST_SCRIPT)
        self.assertIn("0xFFFFFFFFu", HOST_SCRIPT)


class RestAfterReadMore(unittest.TestCase):
    def test_continues_from_last_words_heard(self):
        from kasa_sr.apps.chat_rows import rest_after_expand
        short = "DJ C Fresh: May the new year bring you good health, long life, success and answered … Read more 08:44"
        full = ("May the new year bring you good health, long life, success and answered prayers. "
                "Merry Christmas to my family and friends.")
        rest = rest_after_expand(short, full)
        self.assertTrue(rest.startswith("prayers."), rest)
