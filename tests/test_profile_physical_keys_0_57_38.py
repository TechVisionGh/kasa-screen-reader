"""Profile key presses must retain their physical origin when Windows shares a VK."""
import unittest

from kasa_sr.core.input_manager import InputManager
from kasa_sr.core.keyboard_profiles import LAYOUTS
from kasa_sr.platform_win.keyboard_hook import ChordTracker, VK_CAPITAL, VK_INSERT, VK_RETURN


class PhysicalProfileKeys(unittest.TestCase):
    def manager(self, profile, layout, keys=None):
        im = InputManager()
        im.apply_profile(profile, layout)
        return im, ChordTracker(im.is_bound, kasa_vks=keys)

    def test_numpad_review_does_not_steal_the_main_navigation_keys(self):
        # NVDA-style desktop review is independent of ordinary caret movement.
        for vk in (0x24, 0x26, 0x21, 0x25, 0x27, 0x23, 0x28, 0x22):
            with self.subTest(vk=vk):
                im, t = self.manager("navigator", "desktop")
                consumed, gesture, _ = t.on_key(vk, True, extended=False)
                self.assertTrue(consumed)
                self.assertTrue(gesture.startswith("numpad"))
                self.assertTrue(im.is_bound(gesture))
                self.assertEqual(t.on_key(vk, True, extended=True), (False, None, f"key:{vk}"))
                self.assertEqual(t.on_key(vk, False, extended=True), (False, None, None))
                self.assertEqual(t.on_key(vk, False, extended=False), (True, None, None))

    def test_native_main_key_and_consumed_pad_key_may_overlap_in_either_order(self):
        _, t = self.manager("navigator", "desktop")
        self.assertFalse(t.on_key(0x26, True, extended=True)[0])
        self.assertTrue(t.on_key(0x26, True, extended=False)[0])
        self.assertTrue(t.on_key(0x26, False, extended=False)[0])
        self.assertFalse(t.on_key(0x26, False, extended=True)[0])

    def test_overlapping_insert_keys_remain_active_in_all_four_layouts(self):
        for profile in ("classic", "navigator"):
            for layout in LAYOUTS:
                for released_extended in (True, False):
                    with self.subTest(profile=profile, layout=layout, released=released_extended):
                        _, t = self.manager(profile, layout)
                        self.assertTrue(t.on_key(VK_INSERT, True, extended=True)[0])
                        self.assertTrue(t.on_key(VK_INSERT, True, extended=False)[0])
                        self.assertTrue(t.on_key(VK_INSERT, False, extended=released_extended)[0])
                        self.assertEqual(t.on_key(0x76, True), (True, "kasa+f7", None))
                        self.assertTrue(t.on_key(0x76, False)[0])
                        self.assertTrue(t.on_key(VK_INSERT, False, extended=not released_extended)[0])
                        self.assertFalse(t.on_key(0x76, True)[0])

    def test_double_tap_requires_the_same_physical_insert(self):
        _, t = self.manager("navigator", "desktop")
        for extended, at in ((True, 1.0), (False, 1.1)):
            self.assertEqual(t.on_key(VK_INSERT, True, now=at, extended=extended), (True, None, None))
            self.assertEqual(t.on_key(VK_INSERT, False, now=at + .01, extended=extended), (True, None, None))
        self.assertTrue(t.on_key(VK_INSERT, True, now=1.2, extended=False)[0])
        self.assertEqual(t.on_key(VK_INSERT, False, now=1.21, extended=False), (True, None, "send_insert"))

    def test_held_pad_key_retired_on_switch_does_not_retire_main_key(self):
        im, t = self.manager("navigator", "desktop")
        self.assertTrue(t.on_key(0x26, True, extended=False)[0])
        im.apply_profile("classic", "laptop")
        t.set_kasa_keys({VK_CAPITAL})
        self.assertFalse(t.on_key(0x26, True, extended=True)[0])
        self.assertFalse(t.on_key(0x26, False, extended=True)[0])
        self.assertEqual(t.on_key(0x26, True, extended=False), (True, None, None))
        self.assertTrue(t.on_key(0x26, False, extended=False)[0])

    def test_native_insert_finishes_without_blocking_other_insert_after_switch(self):
        im, t = self.manager("classic", "laptop", {VK_CAPITAL})
        self.assertFalse(t.on_key(VK_INSERT, True, extended=True)[0])
        im.apply_profile("navigator", "desktop")
        t.set_kasa_keys({VK_INSERT})
        self.assertTrue(t.on_key(VK_INSERT, True, extended=False)[0])
        self.assertFalse(t.on_key(VK_INSERT, False, extended=True)[0])
        self.assertEqual(t.on_key(0x76, True), (True, "kasa+f7", None))
        self.assertTrue(t.on_key(0x76, False)[0])
        self.assertTrue(t.on_key(VK_INSERT, False, extended=False)[0])

    def test_main_enter_reaches_application_while_pad_enter_is_retired(self):
        im, t = self.manager("navigator", "desktop")
        t.on_key(VK_INSERT, True)
        self.assertEqual(t.on_key(VK_RETURN, True, extended=True), (True, "kasa+numpadenter", None))
        im.apply_profile("navigator", "laptop")
        t.set_kasa_keys({VK_CAPITAL})
        self.assertFalse(t.on_key(VK_RETURN, True, extended=False)[0])
        self.assertFalse(t.on_key(VK_RETURN, False, extended=False)[0])
        self.assertTrue(t.on_key(VK_RETURN, False, extended=True)[0])
        self.assertTrue(t.on_key(VK_INSERT, False)[0])


if __name__ == "__main__":
    unittest.main()
