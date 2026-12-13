"""Kasa keys pressed with Alt (Kasa+Alt+P) must not open the menus of Word and other programs."""
import unittest

from kasa_sr.platform_win.keyboard_hook import VK_CAPITAL, ChordTracker

VK_ALT, VK_P = 0x12, 0x50


class TestMenuMasking(unittest.TestCase):
    def test_kasa_alt_chord_masks_the_menu(self):
        t = ChordTracker(lambda g: True)
        t.on_key(VK_CAPITAL, True)
        t.on_key(VK_ALT, True)
        swallow, gesture, _ = t.on_key(VK_P, True)
        self.assertTrue(swallow)
        self.assertTrue(t.mask_menu)

    def test_plain_kasa_chord_does_not(self):
        t = ChordTracker(lambda g: True)
        t.on_key(VK_CAPITAL, True)
        t.on_key(VK_P, True)
        self.assertFalse(t.mask_menu)

    def test_alt_tab_and_alt_f4_are_left_alone(self):
        t = ChordTracker(lambda g: False)
        t.on_key(VK_ALT, True)
        swallow, _, _ = t.on_key(0x73, True)  # F4
        self.assertFalse(swallow)
        self.assertFalse(t.mask_menu)


if __name__ == "__main__":
    unittest.main()
