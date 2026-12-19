"""Kasa Standard: Kasa+K opens settings (like NVDA+N and JAWS Insert+J), Kasa+Comma reads the word (Kasa+Ctrl+S is gone)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from kasa_sr.core.input_manager import InputManager, canonical_gesture  # noqa: E402


class SettingsShortcutTests(unittest.TestCase):
    def test_kasa_k_opens_settings(self):
        im = InputManager()
        self.assertEqual(im.bindings[canonical_gesture("Kasa+K")].command, "open_settings")

    def test_settings_has_one_key(self):
        im = InputManager()
        keys = [b.gesture for b in im.bindings.values() if b.command == "open_settings"]
        self.assertEqual(keys, ["Kasa+K"])

    def test_read_word_moved_to_comma(self):
        im = InputManager()
        self.assertEqual(im.bindings[canonical_gesture("Kasa+,")].command, "read_word")

    def test_classic_and_navigator_keep_their_own_keys(self):
        for profile, gesture in (("classic", "Kasa+K"), ("navigator", "Kasa+K")):
            im = InputManager()
            im.apply_profile(profile, "laptop")
            self.assertNotEqual(im.bindings[canonical_gesture(gesture)].command, "open_settings", profile)


if __name__ == "__main__":
    unittest.main()
