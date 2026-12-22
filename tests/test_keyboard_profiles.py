"""Keyboard profiles: Kasa Standard, Kasa Classic (JAWS keys) and Kasa Navigator (NVDA keys)."""
import re
import unittest
from pathlib import Path

from kasa_sr.core.input_manager import InputManager, canonical_gesture
from kasa_sr.core.keyboard_profiles import (GLOBAL, LAYERS, LAYOUTS, PROFILES, QUICK_NAV_CHANGES, ROWS, SOURCES,
                                            announcement, bindings_for, coverage)
from kasa_sr.core.keyboard_catalog import JAWS, NVDA, kasa_gesture
from kasa_sr.core.keyboard_profiles import bindable
from kasa_sr.platform_win.keyboard_hook import ChordTracker, VK_INSERT

SRC = Path(__file__).resolve().parent.parent / "src" / "kasa_sr"
HANDLERS = set(re.findall(r'register_handler\("([a-z_0-9]+)"',
                          (SRC / "platform_win" / "runtime.py").read_text() + (SRC / "__main__.py").read_text()))
HANDLERS |= {"toggle_keyboard_help", "pass_through_next"}  # handled inside the input manager
STATUSES = {"implemented", "app owned", "needs capability", "product specific", "alternative key"}


def manager(profile, layout, calls):
    im = InputManager()
    for command in HANDLERS:
        im.register_handler(command, lambda c=command: (calls.append(c), "")[1])
    im.apply_profile(profile, layout)
    return im


class TestManifest(unittest.TestCase):
    def test_every_row_has_a_disposition_and_source(self):
        for row in ROWS:
            self.assertIn(row.status, STATUSES, row)
            self.assertIn(row.source, SOURCES, row)
            self.assertIn(row.profile, PROFILES, row)
            self.assertTrue(row.description and row.section, row)

    def test_every_implemented_row_has_a_handler(self):
        for row in ROWS:
            if row.status == "implemented" and not row.command.startswith("builtin:"):
                self.assertIn(row.command, HANDLERS, row)
        for layer in LAYERS.values():
            for target in layer.values():
                self.assertTrue(target.startswith("layer:") or target in HANDLERS, target)

    def test_no_key_has_two_actions_in_one_layout(self):
        for profile in ("classic", "navigator"):
            for layout in LAYOUTS:
                keys = [canonical_gesture(g) for g, _, _ in bindings_for(profile, layout)]
                self.assertEqual(len(keys), len(set(keys)), (profile, layout))

    def test_coverage_report_counts_every_layout(self):
        report = coverage()
        for profile in ("classic", "navigator"):
            for layout in LAYOUTS:
                self.assertGreater(report[(profile, layout)].get("implemented", 0), 10)


class ClassicKeys(unittest.TestCase):
    def test_desktop_reading_help_and_layers(self):
        calls = []
        im = manager("classic", "desktop", calls)
        im.process_gesture("Kasa+Down")
        im.process_gesture("Kasa+T")
        self.assertEqual(im.process_gesture("Kasa+Space"), "")  # opens the layer, silently
        self.assertTrue(im.pending_layer)
        im.process_gesture("j")
        self.assertIsNone(im.pending_layer)
        im.process_gesture("Kasa+Space")
        im.process_gesture("o")
        im.process_gesture("w")
        self.assertEqual(calls, ["say_all", "read_window_title", "open_help_search", "ocr_focused"])
        im.process_gesture("Kasa+Space")
        self.assertEqual(im.process_gesture("escape"), "Layer closed.")
        self.assertEqual(im.process_gesture("Kasa+3"), "Pass-through armed for next keystroke.")

    def test_laptop_keys_differ_from_desktop(self):
        calls = []
        im = manager("classic", "laptop", calls)
        for gesture in ("Kasa+A", "Kasa+;", "Kasa+P"):
            im.process_gesture(gesture)
        self.assertEqual(calls, ["say_all", "pc_cursor", "review_cursor"])
        self.assertNotIn("numpadplus", im.bindings)
        self.assertIn("numpadplus", manager("classic", "desktop", []).bindings)

    def test_web_lists_and_virtual_cursor(self):
        calls = []
        im = manager("classic", "desktop", calls)
        for gesture in ("Kasa+F6", "Kasa+F7", "Kasa+Z"):
            im.process_gesture(gesture)
        self.assertEqual(calls, ["elements_headings", "elements_links", "toggle_browse_focus"])
        self.assertEqual(QUICK_NAV_CHANGES["classic"]["a"][0], "radio button")
        self.assertEqual(QUICK_NAV_CHANGES["classic"]["r"][0], "landmark")


class NavigatorKeys(unittest.TestCase):
    def test_desktop_and_laptop(self):
        for layout, keys in (("desktop", ["Kasa+Down", "Kasa+Up", "Kasa+Shift+Up", "Kasa+Numpad5", "Kasa+R"]),
                             ("laptop", ["Kasa+A", "Kasa+L", "Kasa+Shift+S", "Kasa+Shift+O", "Kasa+R"])):
            calls = []
            im = manager("navigator", layout, calls)
            for gesture in keys:
                im.process_gesture(gesture)
            self.assertEqual(calls, ["say_all", "read_line_nvda", "read_edit_selection", "report_navigator_object",
                                     "ocr_focused"], layout)

    def test_shared_keys(self):
        calls = []
        im = manager("navigator", "laptop", calls)
        for gesture in ("Kasa+Tab", "Kasa+T", "Kasa+Space", "Kasa+F7", "Kasa+Ctrl+F"):
            im.process_gesture(gesture)
        self.assertEqual(calls, ["say_focus", "read_window_title", "toggle_browse_focus", "elements_list", "find_text"])


class SwitchingProfiles(unittest.TestCase):
    def test_global_keys_stay_in_every_profile(self):
        for profile in PROFILES:
            for layout in LAYOUTS:
                im = InputManager()
                im.apply_profile(profile, layout)
                for gesture, command in GLOBAL.items():
                    expected = "profile_keyboard_settings" if profile == "navigator" and gesture == "kasa+ctrl+k" else command
                    self.assertEqual(im.bindings[gesture].command, expected, (profile, layout))

    def test_back_to_standard_restores_its_keys(self):
        im = InputManager()
        standard = {k: b.command for k, b in im.bindings.items()}
        im.apply_profile("navigator", "laptop")
        self.assertEqual(im.bindings["kasa+a"].command, "say_all")
        im.apply_profile("standard")
        self.assertEqual({k: b.command for k, b in im.bindings.items()}, standard)

    def test_unknown_profile_is_standard(self):
        im = InputManager()
        im.apply_profile("nonsense")
        self.assertEqual(im.profile, "standard")

    def test_announcement(self):
        self.assertEqual(announcement("navigator", "laptop", "capslock"),
                         "Kasa Navigator, Laptop layout, Caps Lock modifier.")
        self.assertEqual(announcement("classic", "desktop", "insert"), "Kasa Classic, Desktop layout, Insert modifier.")

    def test_upgrades_start_in_standard(self):
        from kasa_sr.core.settings import UserSettings
        self.assertEqual(UserSettings().keyboard_profile, "standard")

    def test_keyboard_help_explains_a_layer_without_running_it(self):
        calls = []
        im = manager("classic", "desktop", calls)
        im.process_gesture("Kasa+1")
        self.assertIn("layered", im.process_gesture("Kasa+Space"))
        self.assertIn("open help search", im.process_gesture("j"))
        self.assertEqual(calls, [])


class HookLayersAndNumpad(unittest.TestCase):
    def tracker(self, im, typing=False):
        return ChordTracker(im.is_bound, lambda: im.keyboard_help_mode, lambda: im.pass_through_next, {VK_INSERT},
                            layer_pending=lambda: bool(im.pending_layer), numpad_free=lambda: not typing)

    def test_next_key_of_a_layer_never_reaches_the_program(self):
        im = InputManager()
        im.apply_profile("classic", "desktop")
        im.pending_layer = "classic.space"
        swallow, gesture, _ = self.tracker(im).on_key(0x4A, True, now=1.0)  # J
        self.assertTrue(swallow)
        self.assertEqual(gesture, "j")

    def test_numpad_plus_switches_cursor_except_while_typing(self):
        im = InputManager()
        im.apply_profile("classic", "desktop")
        self.assertTrue(self.tracker(im).on_key(0x6B, True, now=1.0)[0])
        self.assertFalse(self.tracker(im, typing=True).on_key(0x6B, True, now=1.0)[0])
        im.apply_profile("standard")
        self.assertFalse(self.tracker(im).on_key(0x6B, True, now=1.0)[0])


if __name__ == "__main__":
    unittest.main()


class TestCatalogue(unittest.TestCase):
    """Stage 2: every documented key of the two references has a row with a status, in both layouts."""

    def test_every_reference_key_has_a_row_in_both_layouts(self):
        for profile, entries in (("classic", JAWS), ("navigator", NVDA)):
            for section, name, desk, lap, _ in entries:
                for layout, ref in (("desktop", desk), ("laptop", lap)):
                    gesture = (kasa_gesture(ref) or ref).lower()
                    self.assertTrue(any(r.profile == profile and r.layout == layout and r.gesture.lower() == gesture
                                        for r in ROWS), (profile, layout, section, name))

    def test_catalogue_size(self):
        self.assertGreaterEqual(len(NVDA), 160)  # 199 rows less keyless, touch, repeated and math-interaction rows
        self.assertGreaterEqual(len(JAWS), 170)  # Windows and editing keys grouped

    def test_reference_keys_are_spelled_the_kasa_way(self):
        self.assertEqual(kasa_gesture("INSERT+NUM PAD 5"), "Kasa+Numpad5")
        self.assertEqual(kasa_gesture("CTRL+INSERT+F"), "Kasa+Ctrl+F")
        self.assertEqual(kasa_gesture("CAPS LOCK+COMMA"), "Kasa+,")
        self.assertEqual(kasa_gesture("INSERT+SPACEBAR O W"), "Kasa+Space O W")
        self.assertEqual(kasa_gesture("NVDA+shift+upArrow"), "Kasa+Shift+Up")
        self.assertEqual(kasa_gesture("numpadDivide"), "NumpadSlash")
        self.assertEqual(kasa_gesture("ALT+CTRL+PAGE UP"), "Ctrl+Alt+PageUp")
        self.assertIsNone(kasa_gesture("1 to 6"))

    def test_kasa_takes_keys_only_with_its_modifier_or_on_the_number_pad(self):
        self.assertTrue(bindable("Kasa+F7"))
        self.assertTrue(bindable("NumpadPlus"))
        self.assertTrue(bindable("Ctrl+Alt+PageUp"))
        self.assertFalse(bindable("F3"))
        for profile in ("classic", "navigator"):
            for layout in LAYOUTS:
                for gesture, _, _ in bindings_for(profile, layout):
                    self.assertTrue(bindable(gesture), gesture)

    def test_no_reference_name_is_used_as_a_description_of_a_working_key(self):
        for row in ROWS:
            if row.status == "implemented" and row.source in ("jaws-keystrokes", "nvda-userguide"):
                self.assertTrue(row.description.endswith("."), row)

    def test_catalogue_keys_run_their_actions(self):
        for profile, layout, gesture, command in (
                ("classic", "desktop", "Kasa+B", "read_window"), ("classic", "laptop", "Kasa+I", "read_line"),
                ("classic", "laptop", "Kasa+K", "read_word"), ("classic", "laptop", "Kasa+,", "read_char"),
                ("classic", "desktop", "Kasa+F5", "elements_fields"), ("classic", "desktop", "Kasa+F12", "profile_time_date"),
                ("navigator", "desktop", "Kasa+Numpad8", "nav_parent"), ("navigator", "laptop", "Kasa+Shift+Up",
                                                                         "nav_parent"),
                ("navigator", "desktop", "Kasa+C", "read_clipboard"), ("navigator", "desktop", "Kasa+X",
                                                                       "repeat_last_spoken"),
                ("navigator", "desktop", "NumpadPlus", "say_all_review"), ("navigator", "laptop", "Kasa+Ctrl+A",
                                                                    "assistant_summon")):
            calls = []
            im = manager(profile, layout, calls)
            im.process_gesture(gesture)
            self.assertEqual(calls, [command], (profile, layout, gesture))

    def test_classic_layer_reaches_ocr_and_picture_commands(self):
        calls = []
        im = manager("classic", "laptop", calls)
        for key in ("Kasa+Space", "O", "D"):
            im.process_gesture(key)
        self.assertEqual(calls, ["read_pdf"])

    def test_number_pad_keys_with_num_lock_off_become_commands(self):
        tracker = ChordTracker(kasa_vks={VK_INSERT}, is_bound=lambda g: g in ("numpad8", "numpad5"))
        self.assertEqual(tracker.on_key(0x26, True, extended=False)[:2], (True, "numpad8"))  # pad 8 = Up
        tracker.on_key(0x26, False, extended=False)
        self.assertFalse(tracker.on_key(0x26, True, extended=True)[0])  # the arrow key reaches the program
        tracker.on_key(0x26, False, extended=True)
        self.assertEqual(tracker.on_key(0x0C, True, extended=False)[:2], (True, "numpad5"))

    def test_number_pad_digits_with_num_lock_on_stay_digits(self):
        tracker = ChordTracker(kasa_vks={VK_INSERT}, is_bound=lambda g: g == "numpad5")
        swallow, gesture, _ = tracker.on_key(0x65, True)
        self.assertFalse(swallow)

    def test_number_pad_commands_leave_text_boxes_alone(self):
        tracker = ChordTracker(kasa_vks={VK_INSERT}, is_bound=lambda g: g == "numpad8", numpad_free=lambda: False)
        self.assertFalse(tracker.on_key(0x26, True, extended=False)[0])
