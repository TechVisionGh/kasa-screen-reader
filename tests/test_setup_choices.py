"""Installer setup choices reach Kasa's settings once, and never undo a later change made inside Kasa."""
import tempfile
import unittest
from pathlib import Path

from kasa_sr.core.settings import UserSettings
from kasa_sr.core.setup_choices import apply, apply_from


INI = """[choices]
start_at_sign_in=0
kasa_keys=insert
check_updates=1
describe_pictures=1
community_ai=0
speak_emoji=1
"""


class TestSetupChoices(unittest.TestCase):
    def test_first_install_applies_everything_that_differs(self):
        st = UserSettings()
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "setup_choices.ini").write_text(INI, encoding="utf-8")
            changed = apply_from(Path(d), st)
        self.assertFalse(st.start_at_sign_in)
        self.assertEqual(st.kasa_keys, "insert")
        self.assertFalse(st.community_ai)
        self.assertIn("kasa_keys", changed)

    def test_update_does_not_undo_changes_made_in_kasa(self):
        st = UserSettings()
        choices = {"kasa_keys": "insert", "start_at_sign_in": "0"}
        apply(st, choices)
        st.kasa_keys = "capslock,insert"  # changed later inside Kasa
        st.start_at_sign_in = True
        self.assertEqual(apply(st, dict(choices)), {})  # the same installer choices again: nothing undone
        self.assertEqual(st.kasa_keys, "capslock,insert")
        apply(st, {"kasa_keys": "capslock"})  # a new choice in a later install does apply
        self.assertEqual(st.kasa_keys, "capslock")

    def test_bad_values_ignored_and_missing_file_is_fine(self):
        st = UserSettings()
        apply(st, {"kasa_keys": "escape"})
        self.assertEqual(st.kasa_keys, "capslock,insert")
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(apply_from(Path(d), st))

    def test_defaults(self):
        st = UserSettings()
        self.assertTrue(st.start_at_sign_in)
        self.assertTrue(st.check_updates)
        self.assertEqual(st.skip_update_version, "")


class TestRuntimeWelcome(unittest.TestCase):
    def test_installer_choices_skip_duplicate_questions_and_announce_help_once(self):
        from types import SimpleNamespace
        from unittest.mock import Mock, patch
        from kasa_sr.platform_win.runtime import WindowsRuntime

        runtime = WindowsRuntime.__new__(WindowsRuntime)
        runtime.sr = SimpleNamespace(settings=UserSettings(kasa_keys="insert"), speech=Mock())
        runtime._save_settings_soon = Mock()
        with patch("kasa_sr.platform_win.runtime.threading.Thread") as thread:
            runtime._welcome_after_setup(installed_setup=True)
            runtime._welcome_after_setup(installed_setup=True)
            thread.assert_called_once()
            self.assertEqual(thread.call_args.kwargs["args"], (True,))
            thread.return_value.start.assert_called_once()
        runtime.sr.speech.speak.assert_not_called()
        self.assertEqual(runtime.sr.settings.kasa_keys, "insert")
        runtime._save_settings_soon.assert_called_once()


if __name__ == "__main__":
    unittest.main()
