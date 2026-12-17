"""Profile-specific browser shortcuts must not accidentally activate another profile's command."""
import unittest
from unittest.mock import Mock
from kasa_sr.core.input_manager import InputManager
from kasa_sr.core.keyboard_profiles import QUICK_NAV_CHANGES
from kasa_sr.platform_win.keyboard_hook import ChordTracker, VK_INSERT, VK_CAPITAL, VK_SHIFT, VK_CONTROL
from kasa_sr.platform_win.runtime import WindowsRuntime
from kasa_sr.reading import browse_buffer
from kasa_sr.reading.browse_buffer import BrowseBuffer, BrowseItem


class BrowseShortcuts(unittest.TestCase):
    def setUp(self):
        self.addCleanup(browse_buffer.PROFILE_QUICK_NAV.clear)
        browse_buffer.PROFILE_QUICK_NAV.clear()

    def runtime(self):
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.sr = Mock()
        rt.sr.input_manager = InputManager()
        rt.sr.input_manager.apply_profile("navigator", "desktop")
        rt.buffer = BrowseBuffer([BrowseItem("heading", "Page", key="1")], doc_key="one")
        rt.mode = "browse"
        rt._keyboard_mode = lambda: rt.mode
        return rt

    def test_toggle_both_layouts_and_per_document(self):
        for layout, modifier in (("desktop", VK_INSERT), ("laptop", VK_CAPITAL)):
            rt = self.runtime()
            im = rt.sr.input_manager
            im.apply_profile("navigator", layout)
            im.register_handler("toggle_single_letter_navigation", rt._toggle_single_letter_navigation)
            t = ChordTracker(im.is_bound, kasa_vks={modifier}, mode=rt._keyboard_mode,
                             single_letter_navigation=rt._single_letter_navigation_enabled)
            t.on_key(modifier, True)
            t.on_key(VK_SHIFT, True)
            swallowed, gesture, _ = t.on_key(0x20, True)
            self.assertTrue(swallowed)
            self.assertEqual(gesture, "kasa+shift+space")
            im.process_gesture(gesture)
            t.on_key(0x20, False)
            t.on_key(VK_SHIFT, False)
            t.on_key(modifier, False)
            self.assertFalse(rt.buffer.single_letter_navigation)
            for vk in (0x48, 0x31, 0xBC, 0xBE):
                self.assertEqual(t.on_key(vk, True), (False, None, "native_shortcut"))
                self.assertFalse(t.on_key(vk, False)[0])
            self.assertEqual(t.on_key(0x28, True), (True, "browse:down", None))
            t.on_key(0x28, False)
            t.on_key(VK_CONTROL, True)
            self.assertEqual(t.on_key(0x41, True), (True, "browse:select_all", None))
            t.on_key(0x41, False)
            t.on_key(VK_CONTROL, False)
            previous = rt.buffer
            rt.buffer = BrowseBuffer(doc_key="two")
            self.assertTrue(rt._single_letter_navigation_enabled())
            rt.buffer = previous
            self.assertFalse(rt._single_letter_navigation_enabled())
            self.assertEqual(rt._toggle_single_letter_navigation(), "Single-letter navigation on.")
            self.assertEqual(t.on_key(0x48, True), (True, "browse:h", None))

    def test_only_browse_mode_passes_single_letters(self):
        rt = self.runtime()
        rt.buffer.single_letter_navigation = False
        t = ChordTracker(lambda _: False, mode=rt._keyboard_mode,
                         single_letter_navigation=rt._single_letter_navigation_enabled)
        for mode in ("ocr", "elements", "pick", "explore"):
            rt.mode = mode
            self.assertTrue(t.on_key(0x48, True)[0])
            t.on_key(0x48, False)
        rt.mode = "focus"
        self.assertEqual(t.on_key(0x48, True), (False, None, "key:72"))
        rt.mode = "browse"
        rt.sr.input_manager.apply_profile("classic", "desktop")
        self.assertTrue(t.on_key(0x48, True)[0])

    def test_classic_element_keys_skip_wrapped_parts(self):
        browse_buffer.PROFILE_QUICK_NAV.update(QUICK_NAV_CHANGES["classic"])
        b = BrowseBuffer([BrowseItem("text", "First", key="a"),
                          BrowseItem("text", "wrapped", key="a#1"),
                          BrowseItem("button", "Send", key="b"),
                          BrowseItem("heading", "Deep", level=8, key="c")])
        t = ChordTracker(lambda _: False, mode=lambda: "browse")
        t.on_key(VK_SHIFT, True)
        self.assertEqual(t.on_key(0xBE, True), (True, "browse:shift+.", None))
        self.assertEqual(b.quick_nav(".", backwards=True)[0], b.items[2])
        # Shift+period is forward, despite Shift denoting reverse on ordinary quick keys.
        self.assertEqual(t.on_key(0xBC, True), (True, "browse:shift+,", None))
        self.assertEqual(b.quick_nav(",", backwards=True)[0], b.items[0])
        b.index = 0
        self.assertEqual(b.quick_nav("8")[1], "Use Classic PlaceMarker commands in a web document.")
        self.assertEqual(b.index, 0)

if __name__ == "__main__":
    unittest.main()
