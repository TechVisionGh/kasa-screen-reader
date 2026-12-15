"""Keyboard profiles: Kasa Standard, Kasa Classic (JAWS keys) and Kasa Navigator (NVDA keys)."""
import re
import unittest
from pathlib import Path

from kasa_sr.core.input_manager import InputManager, canonical_gesture
from kasa_sr.core.keyboard_profiles import (GLOBAL, LAYERS, LAYOUTS, PROFILES, QUICK_NAV_CHANGES, ROWS, SOURCES,
                                            announcement, bindings_for, coverage)
from kasa_sr.platform_win.keyboard_hook import ChordTracker, VK_INSERT

SRC = Path(__file__).resolve().parent.parent / "src" / "kasa_sr"
HANDLERS = set(re.findall(r'register_handler\("([a-z_0-9]+)"',
                          (SRC / "platform_win" / "runtime.py").read_text() + (SRC / "__main__.py").read_text()))
HANDLERS |= {"toggle_keyboard_help", "pass_through_next"}  # handled inside the input manager
STATUSES = {"implemented", "app owned", "needs capability", "product specific"}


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
            if row.status == "implemented":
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
                    self.assertEqual(im.bindings[gesture].command, command, (profile, layout))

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
