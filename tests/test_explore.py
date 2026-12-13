"""Batch 2: object navigation (Kasa+N), mouse tracking (Kasa+Ctrl+M), copy from a mark (Kasa+F9, Kasa+F10)."""
import unittest

from kasa_sr.reading.browse_buffer import BrowseBuffer, BrowseItem
from kasa_sr.reading.reading_tools import MouseSettle, copy_range


class TestCopyRange(unittest.TestCase):
    def test_items_and_letters(self):
        texts = ["Hello world", "Second line", "Third"]
        self.assertEqual(copy_range(texts, (0, -1), (2, -1)), "Hello world\nSecond line\nThird")
        self.assertEqual(copy_range(texts, (2, -1), (0, -1)), "Hello world\nSecond line\nThird")  # any order
        self.assertEqual(copy_range(texts, (0, 6), (0, 10)), "world")
        self.assertEqual(copy_range(texts, (0, 6), (1, 5)), "world\nSecond")
        self.assertEqual(copy_range([], (0, -1), (0, -1)), "")


class TestMouseSettle(unittest.TestCase):
    def test_reports_once_when_it_comes_to_rest(self):
        m = MouseSettle()
        self.assertIsNone(m.update(10, 10, 0.0))
        self.assertIsNone(m.update(200, 80, 0.05))  # moving
        self.assertIsNone(m.update(201, 80, 0.10))  # settling
        self.assertEqual(m.update(201, 80, 0.30), (201, 80))
        self.assertIsNone(m.update(201, 81, 0.60))  # still there: nothing new
        self.assertIsNone(m.update(400, 300, 0.70))
        self.assertEqual(m.update(400, 300, 0.90), (400, 300))


class FakeReader:
    """A pretend screen: a window with a toolbar of two buttons."""
    tree = {"window": (None, "toolbar", None, None), "toolbar": ("window", "save", None, None),
            "save": ("toolbar", None, "print", None), "print": ("toolbar", None, None, "save")}
    names = {"window": "Notepad window", "toolbar": "Formatting tool bar", "save": "Save button",
             "print": "Print button"}

    def __init__(self):
        self.last_focus_el = "save"
        self.activated = []

    def explore_move(self, el, where):
        parent, child, nxt, prev = self.tree[el]
        return {"parent": parent, "child": child, "next": nxt, "previous": prev}[where]

    def describe(self, el):
        return self.names[el]

    def activate(self, item, focus_only=False):
        self.activated.append(item.handle)
        return "invoke"

    def element_text(self, el):
        return self.names[el]

    def focused_element(self):
        return "save"


class TestRuntimeExplore(unittest.TestCase):
    def make(self):
        from kasa_sr.__main__ import KasaScreenReader
        from kasa_sr.platform_win import runtime
        rt = runtime.WindowsRuntime(KasaScreenReader())
        self.spoken, self.copied = [], []
        rt.say = lambda text, *a, **kw: self.spoken.append(text)
        rt.sr.speech.speak = lambda text, **kw: self.spoken.append(text)
        self.real_clip = runtime.set_clipboard_text
        runtime.set_clipboard_text = lambda t: (self.copied.append(t), True)[1]
        self.addCleanup(lambda: setattr(runtime, "set_clipboard_text", self.real_clip))
        return rt

    def test_explore_without_moving_focus(self):
        rt = self.make()
        reader = FakeReader()
        rt._explore_start(reader)
        self.assertEqual(rt.mode, "explore")
        self.assertTrue(self.spoken[-1].startswith("Object navigation. Save button"))
        rt._explore_key(reader, "right")
        self.assertEqual(self.spoken[-1], "Print button")
        rt._explore_key(reader, "right")
        self.assertEqual(self.spoken[-1], "No next object.")
        rt._explore_key(reader, "up")
        self.assertEqual(self.spoken[-1], "Formatting tool bar")
        rt._explore_key(reader, "up")
        rt._explore_key(reader, "up")
        self.assertEqual(self.spoken[-1], "No parent object.")
        rt._explore_key(reader, "down")
        rt._explore_key(reader, "down")
        self.assertEqual(self.spoken[-1], "Save button")
        rt._explore_key(reader, "enter")
        self.assertEqual(reader.activated, ["save"])
        rt._explore_key(reader, "escape")
        self.assertEqual(rt.mode, "app")

    def test_copy_object_and_page_range(self):
        rt = self.make()
        rt._explore_el = "print"
        rt._process_uia_requests  # exists
        rt._copy_text(FakeReader().element_text("print"))
        self.assertEqual(self.copied[-1], "Print button")
        rt.buffer = BrowseBuffer([BrowseItem("text", "One"), BrowseItem("text", "Two"), BrowseItem("text", "Three")])
        rt.mode = "browse"
        self.assertEqual(rt._copy_to_here(), "No start marked on this page. Kasa plus F9 marks it.")
        rt.buffer.index = 0
        self.assertEqual(rt._copy_mark(), "Start marked.")
        rt.buffer.index = 1
        rt._copy_to_here()
        self.assertEqual(self.copied[-1], "One\nTwo")
        self.assertEqual(self.spoken[-1], "Copied, 2 words.")

    def test_mouse_toggle_saved(self):
        rt = self.make()
        rt._start_mouse_thread = lambda: None
        rt._save_settings_soon = lambda: None
        self.assertTrue(rt._mouse_on())  # on from the start, like touch on a phone
        self.assertEqual(rt._mouse_toggle(), "Mouse reading off.")
        self.assertFalse(rt.sr.settings.mouse_reading)
        self.assertFalse(rt._mouse_on())
        self.assertEqual(rt._mouse_toggle(), "Mouse reading on.")
        self.assertTrue(rt.sr.settings.mouse_reading)


class TestKeys(unittest.TestCase):
    def test_bound_and_explore_mode_keys(self):
        from kasa_sr.core.input_manager import InputManager
        from kasa_sr.platform_win.keyboard_hook import ChordTracker
        im = InputManager()
        for g in ("Kasa+N", "Kasa+Ctrl+M", "Kasa+F9", "Kasa+F10"):
            self.assertTrue(im.is_bound(g), g)
        t = ChordTracker(im.is_bound, lambda: False, lambda: False, {0x14, 0x2D}, mode=lambda: "explore",
                         intercept=lambda vk, m: None)
        self.assertEqual(t.on_key(0x26, True), (True, "browse:up", None))
        t.on_key(0x26, False)
        self.assertEqual(t.on_key(0x1B, True), (True, "browse:escape", None))


if __name__ == "__main__":
    unittest.main()
