import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock

from kasa_sr.core.input_manager import InputManager
from kasa_sr.core.settings import UserSettings
from kasa_sr.platform_win.keyboard_hook import ChordTracker, VK_INSERT, VK_CAPITAL, VK_CONTROL, VK_SHIFT, VK_MENU
from kasa_sr.platform_win.runtime import WindowsRuntime
from kasa_sr.reading.browse_buffer import BrowseBuffer, BrowseItem


class ProfileKeys(unittest.TestCase):
    def setup_profile(self, profile, layout, mod):
        im = InputManager()
        im.apply_profile(profile, layout)
        calls = []
        for b in im.bindings.values():
            im.register_handler(b.command, lambda cmd=b.command: (calls.append(cmd), "")[1])
        im.register_handler("table_move_right", lambda: (calls.append("table_move_right"), "")[1])
        tracker = ChordTracker(im.is_bound, lambda: im.keyboard_help_mode, lambda: im.pass_through_next,
                               {mod}, layer_capture=im.capture_layer_key)
        return im, tracker, calls

    def tap(self, tracker, vk, extended=True):
        swallowed, gesture, action = tracker.on_key(vk, True, extended=extended)
        tracker.on_key(vk, False, extended=extended)
        return swallowed, gesture

    def chord(self, tracker, mod, vk, others=(), extended=True):
        tracker.on_key(mod, True)
        for key in others:
            tracker.on_key(key, True)
        out = self.tap(tracker, vk, extended)
        for key in reversed(others):
            tracker.on_key(key, False)
        tracker.on_key(mod, False)
        return out

    def test_all_bindable_chords_reach_the_hook_in_four_layouts(self):
        from kasa_sr.core.input_manager import canonical_gesture
        from kasa_sr.core.keyboard_profiles import bindings_for
        from kasa_sr.platform_win.keyboard_hook import _KEY_NAMES, NUMPAD_NAV
        inverse = {v.lower(): k for k, v in _KEY_NAMES.items()}
        inverse["numpadenter"] = 0x0D
        nav = {v.lower(): k for k, v in NUMPAD_NAV.items()}
        for profile in ("classic", "navigator"):
            for layout in ("desktop", "laptop"):
                mod = VK_INSERT if layout == "desktop" else VK_CAPITAL
                im = InputManager()
                im.apply_profile(profile, layout)
                for gesture, _, _ in bindings_for(profile, layout):
                    key = canonical_gesture(gesture)
                    parts = key.split("+")
                    base = parts.pop()
                    tracker = ChordTracker(im.is_bound, kasa_vks={mod})
                    for part in parts:
                        tracker.on_key({"kasa": mod, "ctrl": VK_CONTROL, "alt": VK_MENU, "shift": VK_SHIFT, "win": 0x5B}[part], True)
                    vk = nav.get(base, inverse[base])
                    swallowed, actual, _ = tracker.on_key(vk, True, extended=base not in nav)
                    self.assertEqual((swallowed, actual), (True, key), (profile, layout, gesture))

    def test_classic_laptop_radio_list_and_assistant_are_distinct(self):
        im, t, calls = self.setup_profile("classic", "laptop", VK_CAPITAL)
        for vk, others in ((0x41, (VK_CONTROL,)), (0x41, (VK_MENU, VK_SHIFT))):
            swallowed, g = self.chord(t, VK_CAPITAL, vk, others)
            self.assertTrue(swallowed)
            im.process_gesture(g)
        self.assertEqual(calls, ["elements_radios", "assistant_summon"])

    def test_classic_desktop_word_line_continuous(self):
        im, t, calls = self.setup_profile("classic", "desktop", VK_INSERT)
        for vk, extended in ((0x0C, False), (0x26, True), (0x28, True)):
            swallowed, g = self.chord(t, VK_INSERT, vk, extended=extended)
            self.assertTrue(swallowed)
            im.process_gesture(g)
        self.assertEqual(calls, ["read_word", "read_line", "say_all"])

    def test_navigator_laptop_current_line_and_object(self):
        im, t, calls = self.setup_profile("navigator", "laptop", VK_CAPITAL)
        for vk, others in ((0x4C, ()), (0x4F, (VK_SHIFT,))):
            swallowed, g = self.chord(t, VK_CAPITAL, vk, others)
            self.assertTrue(swallowed)
            im.process_gesture(g)
        self.assertEqual(calls, ["read_line_nvda", "report_navigator_object"])

    def test_navigator_desktop_review_uses_review_cursor(self):
        im, t, calls = self.setup_profile("navigator", "desktop", VK_INSERT)
        for vk in (0x26, 0x0C, 0x28):
            swallowed, g = self.tap(t, vk, extended=False)
            self.assertTrue(swallowed)
            im.process_gesture(g)
        self.assertEqual(calls, ["review_current_line", "review_current_word", "review_current_char"])
        self.assertFalse(self.tap(t, 0x65)[0])  # Num Lock on still types digits

    def test_layer_keys_captured_before_dispatcher_runs(self):
        im, t, calls = self.setup_profile("classic", "desktop", VK_INSERT)
        events = [self.chord(t, VK_INSERT, 0x20), self.tap(t, 0x54),
                  self.tap(t, 0x27), self.tap(t, 0x27), self.tap(t, 0x1B)]
        self.assertTrue(all(swallowed for swallowed, _ in events))
        self.assertIsNone(im.pending_layer)  # nothing dispatched yet
        for _, gesture in events:
            im.process_gesture(gesture)
        self.assertEqual(calls, ["table_move_right", "table_move_right"])
        self.assertIsNone(im.pending_layer)
        self.assertFalse(self.tap(t, 0x54)[0])

    def test_touch_style_cursor_dispatches_new_command(self):
        im, t, calls = self.setup_profile("classic", "laptop", VK_CAPITAL)
        swallowed, g = self.chord(t, VK_CAPITAL, 0xBA, (VK_SHIFT,))
        self.assertTrue(swallowed)
        im.process_gesture(g)
        self.assertEqual(calls, ["classic_touch_cursor"])

    def test_classic_restrict_review_dispatches_new_command(self):
        im, t, calls = self.setup_profile("classic", "desktop", VK_INSERT)
        swallowed, g = self.chord(t, VK_INSERT, 0x52)
        self.assertTrue(swallowed)
        im.process_gesture(g)
        self.assertEqual(calls, ["classic_restrict_review"])

    def test_switch_clears_pending_and_capture_layers(self):
        im, t, _ = self.setup_profile("classic", "desktop", VK_INSERT)
        _, g = self.chord(t, VK_INSERT, 0x20)
        im.process_gesture(g)
        im.apply_profile("navigator", "desktop")
        self.assertIsNone(im.pending_layer)
        self.assertIsNone(im.capture_layer)
        self.assertFalse(self.tap(t, 0x54)[0])


class FirstStartAndTable(unittest.TestCase):
    def test_installed_first_start_chooses_classic_laptop_and_saves(self):
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.sr = NS(settings=UserSettings(), input_manager=InputManager())
        rt._stop = Mock()
        rt._stop.wait.return_value = False
        rt._ask_user = Mock(side_effect=["Kasa Classic: I know JAWS keyboard commands",
                                        "Laptop keyboard or no number pad", "Caps Lock"])
        rt._save_settings_soon = Mock()
        rt._say_after_box = Mock()
        rt.say = Mock()
        rt.log = Mock()
        rt.hook = None
        rt._first_run_questions(True)
        self.assertEqual(rt._profile_choice(), ("classic", "laptop", "capslock"))
        self.assertEqual(rt.sr.input_manager.bindings["kasa+i"].command, "read_line")
        self.assertEqual(rt._ask_user.call_count, 3)
        rt._save_settings_soon.assert_called()

    def test_table_layer_moves_real_browse_cursor(self):
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.mode = "browse"
        rt.buffer = BrowseBuffer([BrowseItem("text", "A", cell=(0, 0, 0)),
                                  BrowseItem("text", "B", cell=(0, 0, 1))])
        rt._request = Mock()
        self.assertIn("B", rt._profile_table_move(0, 1))
        self.assertEqual(rt.buffer.index, 1)
        self.assertIn("A", rt._profile_table_cell("first"))
        self.assertEqual(rt.buffer.index, 0)


if __name__ == "__main__":
    unittest.main()
