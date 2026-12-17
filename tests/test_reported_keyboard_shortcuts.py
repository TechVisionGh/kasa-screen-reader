"""Regression tests for reported JAWS/NVDA compatibility failures."""
import unittest
from unittest.mock import Mock, patch

from kasa_sr.core.models import AccessibleNode, Role
from kasa_sr.core.settings import UserSettings, migrate
from kasa_sr.core.status import Battery
from kasa_sr.platform_win.keyboard_hook import (
    ChordTracker, VK_CAPITAL, VK_INSERT, VK_CONTROL, VK_SHIFT, VK_MENU, VK_LWIN,
)
from kasa_sr.reading.browse_buffer import BrowseBuffer, BrowseItem
from test_keyboard_profiles import manager
from test_profile_application_keys import runtime


class ReportedShortcuts(unittest.TestCase):
    def test_both_modifier_keys_and_layouts(self):
        for profile in ("classic", "navigator"):
            self.assertEqual(getattr(UserSettings(), profile + "_modifier"), "capslock,insert")
            self.assertEqual(migrate({"version": 7, profile + "_modifier": "insert"})[profile + "_modifier"],
                             "capslock,insert")
            self.assertEqual(migrate({"version": 8, profile + "_modifier": "insert"})[profile + "_modifier"],
                             "insert")
            for layout in ("desktop", "laptop"):
                for modifier in (VK_CAPITAL, VK_INSERT):
                    calls = []
                    im = manager(profile, layout, calls)
                    tracker = ChordTracker(im.is_bound, layer_capture=im.capture_layer_key,
                                           layer_pending=lambda: bool(im.pending_layer))
                    def chord(vk, *mods):
                        for key in (*mods, modifier):
                            tracker.on_key(key, True)
                        swallowed, gesture, _ = tracker.on_key(vk, True)
                        self.assertTrue(swallowed)
                        im.process_gesture(gesture)
                        for key in (vk, modifier, *reversed(mods)):
                            self.assertTrue(tracker.on_key(key, False)[0] if key in (vk, modifier) else True)
                            if key not in (vk, modifier):
                                tracker.on_key(key, False)
                    chord(0x42, VK_SHIFT)  # B
                    chord(0x7B)  # F12
                    chord(0x4B, VK_CONTROL, VK_SHIFT)
                    if profile == "classic":
                        chord(0x36)
                        chord(0x56)
                        chord(0x38)
                        chord(0x38, VK_MENU)
                        expected = ["open_settings", "open_settings", "open_settings", "mouse_left_click"]
                    else:
                        chord(0x4E)
                        chord(0x4B, VK_CONTROL)
                        chord(0x47, VK_CONTROL)
                        chord(0x56, VK_CONTROL)
                        for key in (0x44, 0x42, 0x4D, 0x4F):
                            chord(key, VK_CONTROL)
                        expected = ["open_settings", "profile_keyboard_settings", "profile_general_settings",
                                    "profile_speech_settings", "profile_document_settings", "profile_browse_settings",
                                    "profile_mouse_settings", "profile_object_settings"]
                    self.assertEqual(calls, ["profile_battery", "profile_time_date", "keyboard_profile_chooser"] + expected)

    def test_profile_recovery_from_layer_and_input_help(self):
        calls = []
        im = manager("classic", "desktop", calls)
        im.process_gesture("kasa+space")
        im.capture_layer = im.pending_layer
        self.assertTrue(im.pending_layer)
        self.assertFalse(im.capture_layer_key("kasa+ctrl+shift+k"))
        im.process_gesture("kasa+ctrl+shift+k")
        self.assertIsNone(im.pending_layer)
        im.process_gesture("kasa+1")
        im.process_gesture("kasa+ctrl+shift+k")
        self.assertFalse(im.keyboard_help_mode)
        self.assertEqual(calls, ["keyboard_profile_chooser", "keyboard_profile_chooser"])

    def test_clock_hold_is_not_double_press(self):
        im = manager("classic", "desktop", [])
        tr = ChordTracker(im.is_bound)
        tr.on_key(VK_INSERT, True)
        self.assertEqual(tr.on_key(0x7B, True), (True, "kasa+f12", None))
        self.assertEqual(tr.on_key(0x7B, True), (True, None, None))
        self.assertTrue(tr.on_key(0x7B, False)[0])
        self.assertEqual(tr.on_key(0x7B, True), (True, "kasa+f12", None))

    def test_clock_and_battery_dispatch(self):
        rt = runtime("classic", AccessibleNode("1", "Text", Role.TEXT, "test"))
        with patch("kasa_sr.core.status.read_battery", return_value=Battery(71, True)):
            rt.sr.settings.classic_network_status = False
            self.assertEqual(rt._profile_battery(), "Battery 71 percent, plugged in.")
        rt._profile_clock_double = False
        self.assertRegex(rt._profile_time_date(), r"\d+:\d{2}")
        rt._profile_clock_double = True
        self.assertRegex(rt._profile_time_date(), r"\w+, \d{2} \w+ \d{4}")

    def test_classic_network_followup_and_navigator_battery_only(self):
        from kasa_sr.core.status import Network
        rt = runtime("classic", AccessibleNode("1", "Text", Role.TEXT, "test"))
        rt.sr.speech.speak = Mock()
        def start_inline(*args, target, **kwargs):
            return Mock(start=target)
        with patch("kasa_sr.platform_win.runtime.threading.Thread", side_effect=start_inline), \
             patch("kasa_sr.core.status.read_battery", return_value=Battery(55, False)), \
             patch("kasa_sr.core.status.read_networks", return_value=[Network("Phone hotspot", "Wi-Fi", True)]) as net:
            self.assertEqual(rt._profile_battery(), "")
            self.assertIn("Battery 55 percent", rt.say.call_args.args[0])
            self.assertIn("Wi-Fi, connected to Phone hotspot, Internet available", rt.sr.speech.speak.call_args.args[0])
            self.assertTrue(rt.sr.speech.speak.call_args.kwargs["after"])
            rt.sr.input_manager.apply_profile("navigator", "desktop")
            self.assertEqual(rt._profile_battery(), "Battery 55 percent, on battery.")
            net.assert_called_once()

    def test_temporary_rate_stays_out_of_autosaves(self):
        rt = runtime("classic", AccessibleNode("1", "Text", Role.TEXT, "test"))
        rt._save_settings_soon = Mock()
        rt.sr.speech.rate_multiplier = 1.0
        rt._classic_temp_rate(1)
        self.assertGreater(rt.sr.speech.rate_multiplier, 1)
        self.assertEqual(rt.sr.capture_settings().rate_multiplier, 1.0)
        rt._classic_save_rate(1)
        self.assertEqual(rt.sr.capture_settings().rate_multiplier, rt.sr.speech.rate_multiplier)

    def test_rate_arrows_do_not_take_table_keys_or_nvda_keys(self):
        rt = runtime("classic", AccessibleNode("1", "Text", Role.TEXT, "test"))
        rt._keyboard_mode = lambda: rt.mode
        rt.mode = "app"
        im = rt.sr.input_manager
        tr = ChordTracker(im.is_bound, intercept=rt._intercept_key, mode=rt._keyboard_mode)
        tr.on_key(VK_CONTROL, True)
        tr.on_key(VK_MENU, True)
        self.assertEqual(tr.on_key(0x26, True)[:2], (True, "ctrl+alt+pageup"))
        tr.on_key(0x26, False)
        rt.mode = "browse"
        rt.buffer = BrowseBuffer([BrowseItem("text", "Cell", cell=("t", 0, 0))])
        self.assertEqual(tr.on_key(0x26, True)[:2], (True, "browse:cell_up"))
        tr.on_key(0x26, False)
        tr.on_key(VK_LWIN, True)
        self.assertEqual(tr.on_key(0x28, True)[:2], (True, "ctrl+alt+win+pagedown"))
        tr.on_key(0x28, False)
        tr.on_key(VK_LWIN, False)
        im.apply_profile("navigator", "desktop")
        rt.mode = "app"
        self.assertFalse(tr.on_key(0x26, True)[0])
