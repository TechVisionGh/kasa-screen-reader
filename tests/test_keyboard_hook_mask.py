"""Kasa keys pressed with Alt (Kasa+Alt+P) must not open the menus of Word and other programs."""
import unittest

from kasa_sr.platform_win.keyboard_hook import VK_CAPITAL, VK_INSERT, ChordTracker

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

    def test_held_command_cannot_repeat_into_new_profile(self):
        t = ChordTracker(lambda g: g in {"kasa+p", "p"})
        t.on_key(VK_CAPITAL, True)
        self.assertEqual(t.on_key(VK_P, True)[:2], (True, "kasa+p"))
        t.set_kasa_keys({VK_INSERT})
        self.assertEqual(t.on_key(VK_P, True), (True, None, None))
        self.assertEqual(t.on_key(VK_P, False), (True, None, None))
        t.on_key(VK_CAPITAL, False)
        t.on_key(VK_INSERT, True)
        self.assertEqual(t.on_key(VK_P, True)[:2], (True, "kasa+p"))

    def test_native_insert_finishes_before_becoming_modifier(self):
        t = ChordTracker(lambda g: g == "kasa+p", kasa_vks={VK_CAPITAL})
        self.assertFalse(t.on_key(VK_INSERT, True)[0])
        t.set_kasa_keys({VK_INSERT})
        self.assertEqual(t.on_key(VK_INSERT, True), (False, None, None))
        self.assertEqual(t.on_key(VK_INSERT, False), (False, None, None))
        self.assertTrue(t.on_key(VK_INSERT, True)[0])
        self.assertEqual(t.on_key(VK_P, True)[:2], (True, "kasa+p"))

    def test_standby_consumes_old_key_without_dispatch(self):
        t = ChordTracker(lambda g: g == "kasa+p")
        t.on_key(VK_CAPITAL, True)
        self.assertEqual(t.on_key(VK_P, True)[:2], (True, "kasa+p"))
        t.standby = lambda: True
        self.assertEqual(t.on_key(VK_P, True), (True, None, None))
        self.assertEqual(t.on_key(VK_P, False), (True, None, None))
        self.assertEqual(t.on_key(VK_CAPITAL, False), (True, None, None))
        self.assertEqual(t.on_key(VK_P, True), (False, None, None))

    def test_alt_tab_and_alt_f4_are_left_alone(self):
        t = ChordTracker(lambda g: False)
        t.on_key(VK_ALT, True)
        swallow, _, _ = t.on_key(0x73, True)  # F4
        self.assertFalse(swallow)
        self.assertFalse(t.mask_menu)


if __name__ == "__main__":
    unittest.main()
