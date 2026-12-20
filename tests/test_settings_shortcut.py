"""Kasa+K opens the Kasa menu in every profile (like NVDA+N and JAWS Insert+J), Kasa+Comma reads the word."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from kasa_sr.core.input_manager import InputManager, canonical_gesture  # noqa: E402


class SettingsShortcutTests(unittest.TestCase):
    def test_kasa_k_opens_the_kasa_menu(self):
        im = InputManager()
        self.assertEqual(im.bindings[canonical_gesture("Kasa+K")].command, "kasa_menu")

    def test_menu_has_one_key(self):
        im = InputManager()
        keys = [b.gesture for b in im.bindings.values() if b.command == "kasa_menu"]
        self.assertEqual(keys, ["Kasa+K"])

    def test_menu_holds_settings_tools_help_and_exit(self):
        from kasa_sr.core.kasa_menu import flatten, menu_entries
        actions = flatten(menu_entries())
        for action in ("settings:", "settings:Speech", "natural_voices", "restart_speech", "quit", "open_help_search",
                       "set:profile:navigator", "set:duck:speech", "set:split:speech_left", "set:punct:most",
                       "toggle:echo_words", "restore_defaults"):
            self.assertIn(action, actions)

    def test_current_choices_are_ticked(self):
        from kasa_sr.core.kasa_menu import menu_entries
        prefs = dict((e[0], e[1]) for e in menu_entries({"profile": "navigator", "duck": "always"})[0][1])
        ticked = [e[1] for e in prefs["&Keyboard profile"] if e[2]]
        self.assertEqual(ticked, ["set:profile:navigator"])
        self.assertEqual([e[1] for e in prefs["Audio &ducking"] if e[2]], ["set:duck:always"])

    def test_read_word_moved_to_comma(self):
        im = InputManager()
        self.assertEqual(im.bindings[canonical_gesture("Kasa+,")].command, "read_word")

    def test_menu_key_in_each_profile(self):
        for profile, layout, gesture, command in (("navigator", "laptop", "Kasa+K", "kasa_menu"),
                                                  ("navigator", "desktop", "Kasa+N", "kasa_menu"),
                                                  ("navigator", "desktop", "Kasa+Shift+K", "link_destination"),
                                                  ("classic", "desktop", "Kasa+K", "kasa_menu"),
                                                  ("classic", "laptop", "Kasa+K", "read_word")):
            im = InputManager()
            im.apply_profile(profile, layout)
            self.assertEqual(im.bindings[canonical_gesture(gesture)].command, command, (profile, layout, gesture))


@unittest.skipUnless(sys.platform == "win32", "Windows menu")
class KasaMenuOnWindows(unittest.TestCase):
    def test_menu_opens_with_submenus_and_returns_the_choice(self):
        from kasa_sr.core.kasa_menu import menu_entries
        from kasa_sr.platform_win.kasa_menu_win import open_menu
        out = open_menu(menu_entries(), selftest=True)
        self.assertIn("items=5;", out)
        self.assertIn("visible=True", out)
        self.assertEqual(out.splitlines()[-1], "quit")


if __name__ == "__main__":
    unittest.main()
