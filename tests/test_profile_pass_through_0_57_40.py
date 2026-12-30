"""A pass-next-key command must not depend on dispatcher timing."""
import unittest

from kasa_sr.core.input_manager import InputManager
from kasa_sr.platform_win.keyboard_hook import (
    ChordTracker, VK_CAPITAL, VK_CONTROL, VK_INSERT, VK_LWIN, VK_SHIFT,
)


class PassThroughTiming(unittest.TestCase):
    def tracker(self, profile="navigator", layout="desktop", mode="browse"):
        im = InputManager()
        im.apply_profile(profile, layout)
        t = ChordTracker(
            im.is_bound, lambda: im.keyboard_help_mode, lambda: im.pass_through_next,
            mode=lambda: mode, layer_pending=lambda: bool(im.pending_layer),
            layer_capture=im.capture_layer_key, pass_through_command=im.is_pass_through_command,
            take_pass_through=im.take_pass_through,
        )
        return im, t

    def arm(self, im, t, mod=None):
        mod = mod or (VK_CAPITAL if im.profile_layout == "laptop" else VK_INSERT)
        key = 0x33 if im.profile == "classic" else 0x71
        expected = "kasa+3" if im.profile == "classic" else "kasa+f2"
        self.assertTrue(t.on_key(mod, True)[0])
        self.assertEqual(t.on_key(key, True), (True, expected, "pass_through_armed"))
        self.assertTrue(t.on_key(key, False)[0])
        self.assertTrue(t.on_key(mod, False)[0])
        self.assertTrue(t.pass_through_pending)
        self.assertFalse(im.pass_through_next)  # dispatcher has nothing left to arm

    def test_next_key_exactly_once_before_dispatch_all_layouts(self):
        for profile in ("standard", "classic", "navigator"):
            for layout in ("desktop", "laptop"):
                with self.subTest(profile=profile, layout=layout):
                    im, t = self.tracker(profile, layout)
                    self.arm(im, t)
                    # Fast input: no dispatcher has handled the arm announcement yet.
                    self.assertEqual(t.on_key(0x48, True), (False, None, None))
                    self.assertFalse(t.pass_through_pending)
                    self.assertEqual(t.on_key(0x48, False), (False, None, None))
                    self.assertEqual(t.on_key(0x48, True), (True, "browse:h", None))
                    self.assertTrue(t.on_key(0x48, False)[0])

    def test_held_passed_key_repeats_and_release_remain_native(self):
        im, t = self.tracker()
        self.arm(im, t)
        self.assertFalse(t.on_key(0x48, True)[0])
        for _ in range(3):
            self.assertEqual(t.on_key(0x48, True), (False, None, None))
        # Distinct next key is not passed, even before the first key is released.
        self.assertTrue(t.on_key(0x4A, True)[0])
        self.assertTrue(t.on_key(0x4A, False)[0])
        self.assertFalse(t.on_key(0x48, False)[0])
        self.assertTrue(t.on_key(0x48, True)[0])

    def test_arm_key_autorepeat_does_not_consume_or_rearm(self):
        im, t = self.tracker()
        t.on_key(VK_INSERT, True)
        self.assertEqual(t.on_key(0x71, True), (True, "kasa+f2", "pass_through_armed"))
        self.assertEqual(t.on_key(0x71, True), (True, None, None))
        t.on_key(0x71, False)
        t.on_key(VK_INSERT, False)
        self.assertTrue(t.pass_through_pending)
        self.assertFalse(t.on_key(0x48, True)[0])
        self.assertFalse(t.pass_through_pending)

    def test_ordinary_and_windows_modifier_chords_consume_only_terminal_key(self):
        for modifiers in ((VK_CONTROL,), (VK_SHIFT,), (VK_LWIN,), (VK_CONTROL, VK_LWIN)):
            with self.subTest(modifiers=modifiers):
                im, t = self.tracker()
                self.arm(im, t)
                for mod in modifiers:
                    self.assertEqual(t.on_key(mod, True), (False, None, None))
                    self.assertTrue(t.pass_through_pending)
                self.assertEqual(t.on_key(0x48, True), (False, None, None))
                self.assertFalse(t.pass_through_pending)
                self.assertFalse(t.on_key(0x48, False)[0])
                for mod in reversed(modifiers):
                    self.assertEqual(t.on_key(mod, False), (False, None, None))
                self.assertEqual(t.on_key(0x48, True), (True, "browse:h", None))

    def test_fresh_kasa_modifier_and_native_chord_are_passed(self):
        for mod in (VK_INSERT, VK_CAPITAL):
            with self.subTest(modifier=mod):
                im, t = self.tracker()
                self.arm(im, t)
                self.assertEqual(t.on_key(mod, True), (False, None, None))
                self.assertTrue(t.pass_through_pending)
                self.assertEqual(t.on_key(0x70, True), (False, None, None))
                self.assertFalse(t.pass_through_pending)
                self.assertFalse(t.on_key(0x70, False)[0])
                self.assertFalse(t.on_key(mod, False)[0])
                self.assertTrue(t.on_key(mod, True)[0])
                self.assertEqual(t.on_key(0x70, True)[:2], (True, "kasa+f1"))

    def test_standalone_native_insert_consumes_latch_on_release(self):
        im, t = self.tracker()
        self.arm(im, t)
        self.assertFalse(t.on_key(VK_INSERT, True)[0])
        self.assertFalse(t.on_key(VK_INSERT, False)[0])
        self.assertFalse(t.pass_through_pending)
        self.assertTrue(t.on_key(0x48, True)[0])

    def test_passed_physical_press_stays_native_through_profile_change(self):
        im, t = self.tracker()
        self.arm(im, t)
        self.assertFalse(t.on_key(0x26, True, extended=False)[0])
        im.apply_profile("classic", "laptop")
        t.set_kasa_keys({VK_CAPITAL})
        self.assertTrue(t.on_key(0x26, True, extended=True)[0])
        self.assertTrue(t.on_key(0x26, False, extended=True)[0])
        self.assertFalse(t.on_key(0x26, True, extended=False)[0])
        self.assertFalse(t.on_key(0x26, False, extended=False)[0])

    def test_profile_switch_and_standby_discard_unused_arm(self):
        im, t = self.tracker()
        self.arm(im, t)
        im.apply_profile("classic", "laptop")
        t.set_kasa_keys({VK_CAPITAL})
        self.assertFalse(t.pass_through_pending)
        self.assertTrue(t.on_key(0x48, True)[0])
        t.on_key(0x48, False)
        self.arm(im, t)
        t.wake()
        self.assertFalse(t.pass_through_pending)
        self.assertTrue(t.on_key(0x48, True)[0])

    def test_injected_keys_do_not_consume_physical_pass(self):
        im, t = self.tracker()
        self.arm(im, t)
        self.assertFalse(t.on_key(0x48, True, injected=True)[0])
        self.assertTrue(t.pass_through_pending)
        self.assertFalse(t.on_key(0x48, True)[0])
        self.assertFalse(t.pass_through_pending)

    def test_input_help_and_classic_layer_do_not_arm_passthrough(self):
        im, t = self.tracker("classic")
        im.keyboard_help_mode = True
        t.on_key(VK_INSERT, True)
        self.assertEqual(t.on_key(0x33, True), (True, "kasa+3", None))
        t.on_key(0x33, False); t.on_key(VK_INSERT, False)
        self.assertFalse(t.pass_through_pending)
        im.keyboard_help_mode = False
        t.on_key(VK_INSERT, True); t.on_key(0x20, True)
        t.on_key(0x20, False); t.on_key(VK_INSERT, False)
        t.on_key(VK_INSERT, True)
        self.assertEqual(t.on_key(0x33, True), (True, "kasa+3", None))
        self.assertFalse(t.pass_through_pending)

    def test_dispatcher_armed_external_pass_transfers_exactly_once(self):
        im, t = self.tracker()
        im.pass_through_next = True
        self.assertEqual(t.on_key(0x48, True), (False, None, None))
        self.assertFalse(im.pass_through_next)
        self.assertFalse(t.pass_through_pending)
        self.assertFalse(t.on_key(0x48, False)[0])
        self.assertEqual(t.on_key(0x48, True), (True, "browse:h", None))


if __name__ == "__main__":
    unittest.main()
