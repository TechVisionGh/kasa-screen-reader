"""0.57.9: JAWS 2026 keystrokes that were missing from Kasa Classic."""
import unittest

from kasa_sr.core import touch_cursor
from kasa_sr.core.keyboard_catalog import JAWS, kasa_gesture
from kasa_sr.core.keyboard_profiles import LAYERS, bindings_for


class JawsGaps(unittest.TestCase):
    def test_new_rows_are_in_the_catalogue(self):
        names = {row[1] for row in JAWS}
        for name in ("Return to temporary PlaceMarker", "Speech on demand or mute", "Read clipboard contents",
                     "Virtualize clipboard contents", "Virtualize current control (JAWS 2026 key)",
                     "Element types", "First and last element"):
            self.assertIn(name, names)
        self.assertNotIn("todo", {row[4] for row in JAWS if row[0] == "Touch cursor"})

    def test_layered_shift_step_keeps_shift(self):
        self.assertEqual(kasa_gesture("INSERT+SPACEBAR SHIFT+S"), "Kasa+Space Shift+S")
        self.assertEqual(kasa_gesture("INSERT+SPACEBAR O W"), "Kasa+Space O W")
        self.assertEqual(LAYERS["classic.space"]["shift+s"], "cycle_speech_mode")
        self.assertEqual(LAYERS["classic.space"]["c"], "view_clipboard")

    def test_bindings_in_both_layouts(self):
        for layout in ("desktop", "laptop"):
            b = {g: a for g, a, _ in bindings_for("classic", layout)}
            self.assertEqual(b.get("Kasa+Win+X"), "read_clipboard")
            self.assertEqual(b.get("Kasa+Shift+V"), "classic_virtual_control")

    def test_kasa_win_x_reaches_kasa_but_win_x_stays_with_windows(self):
        from kasa_sr.platform_win.keyboard_hook import ChordTracker, VK_INSERT
        bound = {"kasa+win+x"}
        tracker = ChordTracker(lambda g: g in bound, kasa_vks={VK_INSERT})
        tracker.on_key(0x5B, True)
        swallowed, gesture, _ = tracker.on_key(0x58, True)
        self.assertEqual((swallowed, gesture), (False, None))
        tracker.on_key(0x58, False)
        tracker.on_key(0x5B, False)
        tracker.on_key(VK_INSERT, True)
        tracker.on_key(0x5B, True)
        swallowed, gesture, _ = tracker.on_key(0x58, True)
        self.assertEqual((swallowed, gesture), (True, "kasa+win+x"))

    def test_touch_types_cycle_and_match(self):
        self.assertEqual(touch_cursor.cycle(0, False), len(touch_cursor.TYPES) - 1)
        self.assertEqual(touch_cursor.cycle(len(touch_cursor.TYPES) - 1, True), 0)
        self.assertTrue(touch_cursor.matches(0, None))
        buttons = [n for n, (name, _) in enumerate(touch_cursor.TYPES) if name == "Buttons"][0]
        self.assertTrue(touch_cursor.matches(buttons, 50000))
        self.assertFalse(touch_cursor.matches(buttons, 50005))


if __name__ == "__main__":
    unittest.main()


class ToastWhileTyping(unittest.TestCase):
    def _rt(self, in_front, last_key, *, opened=False):
        import time
        from types import SimpleNamespace
        from kasa_sr.platform_win.runtime import WindowsRuntime
        rt = SimpleNamespace(_notifications_in_front=lambda: in_front,
                             _last_any_key=lambda: time.monotonic() - last_key,
                             hook=SimpleNamespace(tracker=SimpleNamespace(
                                 last_notification_key=time.monotonic() - last_key if opened else 0.0)))
        return WindowsRuntime._browsing_notifications(rt)

    def test_toast_that_shows_by_itself_is_a_popup(self):
        self.assertFalse(self._rt(True, 20.0))

    def test_moving_in_the_notification_area_is_normal_focus(self):
        self.assertFalse(self._rt(True, 0.5))  # ordinary typing does not open the centre
        self.assertTrue(self._rt(True, 0.5, opened=True))
        self.assertFalse(self._rt(False, 0.5, opened=True))


class AltWinK(unittest.TestCase):
    def test_alt_win_k_asks_the_runtime(self):
        from kasa_sr.platform_win.keyboard_hook import ChordTracker
        asked = []
        tracker = ChordTracker(lambda g: False)
        tracker.intercept = lambda vk, mods: asked.append((vk, frozenset(mods))) or "browse:marker_return"
        tracker.on_key(0x12, True)
        tracker.on_key(0x5B, True)
        swallowed, gesture, _ = tracker.on_key(0x4B, True)
        self.assertEqual((swallowed, gesture), (True, "browse:marker_return"))
        self.assertEqual(asked, [(0x4B, frozenset({"Alt", "Win"}))])
