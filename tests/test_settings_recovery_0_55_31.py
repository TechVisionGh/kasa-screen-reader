"""0.55.31: a voice with no sound can never be chosen on Windows; restore defaults; download natural voices
from settings (owner, 20 December: settings left him with no speech)."""
import unittest
from unittest.mock import patch

from kasa_sr.core.settings import UserSettings, restored_defaults
from kasa_sr.speech import drivers


class NoSilentVoiceOnWindows(unittest.TestCase):
    def test_console_is_not_offered_on_windows(self):
        with patch.object(drivers.sys, "platform", "win32"), \
                patch("kasa_sr.speech.natural_voices.unsupported_reason", return_value=""), \
                patch.object(drivers, "find_eci_dll", return_value="eci.dll"):
            names = drivers.available_driver_names(UserSettings(), plugins={})
        self.assertNotIn("console", names)
        self.assertIn("eloquence", names)

    def test_a_saved_silent_voice_comes_back_as_a_real_one(self):
        with patch.object(drivers.sys, "platform", "win32"):
            with patch.object(drivers, "find_eci_dll", return_value="eci.dll"):
                self.assertEqual(drivers.audible_driver("console", UserSettings()), "eloquence")
            with patch.object(drivers, "find_eci_dll", return_value=None):
                self.assertEqual(drivers.audible_driver("console", UserSettings()), "sapi5")
                self.assertEqual(drivers.audible_driver("natural", UserSettings()), "natural")

    def test_other_systems_keep_console_for_tests(self):
        with patch.object(drivers.sys, "platform", "linux"):
            self.assertEqual(drivers.audible_driver("console", UserSettings()), "console")


class RestoreDefaults(unittest.TestCase):
    def test_preferences_reset_and_your_own_things_kept(self):
        mine = UserSettings()
        mine.rate_multiplier, mine.speech_driver, mine.keyboard_profile = 1.39, "console", "navigator"
        mine.custom_labels = {"chrome": {"btn": "Send"}}
        mine.clipboard_favourites = ["account number note"]
        mine.eloquence_dll = r"C:\\eci.dll"
        fresh = restored_defaults(mine, "eloquence")
        self.assertIsNone(fresh.rate_multiplier)
        self.assertEqual(fresh.keyboard_profile, "standard")
        self.assertEqual(fresh.speech_driver, "eloquence")
        self.assertEqual(fresh.custom_labels, {"chrome": {"btn": "Send"}})
        self.assertEqual(fresh.clipboard_favourites, ["account number note"])
        self.assertEqual(fresh.eloquence_dll, r"C:\\eci.dll")
        fresh.custom_labels["chrome"]["btn"] = "changed"
        self.assertEqual(mine.custom_labels["chrome"]["btn"], "Send")  # a copy, not shared


class SettingsButtons(unittest.TestCase):
    def test_the_dialog_offers_both(self):
        from kasa_sr.platform_win import settings_dialog
        script = settings_dialog._SCRIPT
        self.assertIn('{"natural_download":true}', script)
        self.assertIn('{"restore_defaults":true}', script)
        self.assertIn("Download &natural voices...", script)
        self.assertIn("Restore &default settings...", script)


if __name__ == "__main__":
    unittest.main()
