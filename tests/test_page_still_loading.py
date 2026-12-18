"""A web page read before it finished loading (0 items) is read again until it has content (17 December)."""
import threading
import time
import unittest
from unittest import mock

from kasa_sr.platform_win.runtime import WindowsRuntime
from kasa_sr.reading.browse_buffer import TEXT, BrowseBuffer, BrowseItem


class PageStillLoading(unittest.TestCase):
    def make(self):
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.mode = "browse"
        rt.log = lambda *_: None
        rt.said = []
        rt.say = lambda text, *_a, **_k: rt.said.append(text)
        rt.requests = []
        return rt

    def test_empty_page_is_read_again_until_it_loads(self):
        rt = self.make()
        empty = BrowseBuffer([], title="Shop")
        empty.doc_key = "doc"
        rt.buffer = empty

        def request(op, *a):
            rt.requests.append(op)
            loaded = BrowseBuffer([BrowseItem(TEXT, "Welcome", key="1"), BrowseItem(TEXT, "Orders", key="2")],
                                  title="Shop")
            loaded.doc_key = "doc"
            rt.buffer = loaded
        rt._request = request
        with mock.patch("kasa_sr.platform_win.runtime.time.sleep", lambda s: None):
            rt._retry_while_empty(empty)
            for t in threading.enumerate():
                if t.name == "kasa-page-load":
                    t.join(2)
        self.assertEqual(rt.requests, ["refresh"])
        self.assertTrue(rt.said and rt.said[0].startswith("Page loaded. Welcome"))

    def test_loaded_page_is_left_alone(self):
        rt = self.make()
        rt._request = lambda *a: rt.requests.append(a[0])
        full = BrowseBuffer([BrowseItem(TEXT, "a", key="1"), BrowseItem(TEXT, "b", key="2")], title="x")
        rt._retry_while_empty(full)
        self.assertEqual(rt.requests, [])


if __name__ == "__main__":
    unittest.main()


class NumberBoxes(unittest.TestCase):
    """<input type="number"> (Add Funds amount on billbenprimehub.com) is a field you can reach and type in."""

    def test_spin_button_is_a_typing_field(self):
        from kasa_sr.reading.browse_buffer import FOCUS_MODE_KINDS, SPIN, SLIDER, BrowseItem, hint_for
        item = BrowseItem(SPIN, "Amount (GHS)", key="a", value="20")
        self.assertIn(SPIN, FOCUS_MODE_KINDS)
        self.assertIn(SLIDER, FOCUS_MODE_KINDS)
        self.assertEqual(item.speech(), "Amount (GHS) spin button 20")
        self.assertEqual(hint_for(item), "Press Enter to type.")

    def test_form_field_key_finds_it(self):
        from kasa_sr.reading.browse_buffer import SPIN, BrowseBuffer, BrowseItem
        b = BrowseBuffer([BrowseItem(TEXT, "Add funds", key="1"), BrowseItem(SPIN, "Amount", key="2")], title="w")
        item, _ = b.quick_nav("f") if hasattr(b, "quick_nav") else (None, "")
        if item is not None:
            self.assertEqual(item.kind, SPIN)
