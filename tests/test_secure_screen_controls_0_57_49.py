"""Always-discoverable settings and read-only NVDA launch diagnosis."""
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from kasa_sr.core.kasa_menu import flatten, menu_entries, tool_buttons
from kasa_sr.platform_win import nvda_restart as nr
from kasa_sr.platform_win import settings_dialog


class PermissionControls(unittest.TestCase):
    def test_both_controls_are_permanent_general_actions(self):
        self.assertIn("Add-SettingsAction $flow 'Windows &permission screens...' 'secure_screens'", settings_dialog._SCRIPT)
        self.assertIn("Add-SettingsAction $flow '&NVDA automatic restart diagnosis and repair...' 'nvda_restart_repair'", settings_dialog._SCRIPT)
        self.assertIn("if ($cat.name -eq 'General')", settings_dialog._SCRIPT)
        self.assertEqual(sum(a == "nvda_restart_repair" for _, a in tool_buttons()), 1)
        self.assertIn("nvda_restart_repair", flatten(menu_entries()))
        self.assertIn("secure_screens", flatten(menu_entries()))

    def test_settings_actions_open_the_correct_dialog(self):
        from kasa_sr.platform_win.runtime import WindowsRuntime
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.log, rt._secure_screens_menu, rt._nvda_restart_menu = Mock(), Mock(), Mock()
        rt._kasa_menu_action("nvda_restart_repair")
        rt._nvda_restart_menu.assert_called_once()
        rt._secure_screens_menu.assert_not_called()
        rt._kasa_menu_action("secure_screens")
        rt._secure_screens_menu.assert_called_once()

    def test_missing_helper_does_not_hide_nvda_diagnosis(self):
        from kasa_sr.platform_win.runtime import WindowsRuntime
        from kasa_sr.platform_win import secure_screens as ss
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt._ask_user = Mock(return_value="Check or repair NVDA starting after permission prompts")
        rt._nvda_restart_menu = Mock()
        with patch.object(ss, "reader_installed", return_value=False):
            rt._secure_screens_menu()
        self.assertIn("not installed", rt._ask_user.call_args.args[0])
        self.assertIn("How to enable Kasa on Windows permission screens", rt._ask_user.call_args.kwargs["choices"])
        rt._nvda_restart_menu.assert_called_once()

    def test_registered_helper_keeps_admin_and_sign_in_controls(self):
        from kasa_sr.platform_win.runtime import WindowsRuntime
        from kasa_sr.platform_win import secure_screens as ss
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt._ask_user = Mock(return_value="Close")
        with patch.object(ss, "reader_installed", return_value=True), \
                patch.object(ss, "is_registered", return_value=True), \
                patch.object(ss, "logon_enabled", return_value=True):
            rt._secure_screens_menu()
        self.assertEqual(rt._ask_user.call_args.kwargs["choices"][:3],
                         ["Admin prompts only", "Sign-in screen and admin prompts", "Disable secure-screen reader"])
        self.assertEqual(rt._ask_user.call_args.kwargs["selected"], 1)

    def test_modern_or_unknown_policy_diagnoses_without_write(self):
        from kasa_sr.platform_win.runtime import WindowsRuntime
        from kasa_sr.platform_win import secure_screens as ss
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt._ask_user = Mock(return_value="Close")
        rt._uac_hint = Mock()
        for policy in ("modern", "unknown", "not_registered"):
            with patch.object(nr, "restart_status", return_value=nr.RestartStatus(policy)), \
                    patch.object(nr, "autostart_preferences", return_value=nr.AutoStartPreferences(True, False)), \
                    patch.object(ss, "run_elevated") as elevate:
                rt._nvda_restart_menu()
                self.assertEqual(rt._ask_user.call_args.kwargs["choices"], ["Close"])
                self.assertIn("No legacy repair is applicable", rt._ask_user.call_args.args[0])
                self.assertIn("after sign-in for this Windows account: on", rt._ask_user.call_args.args[0])
                elevate.assert_not_called()
        rt._uac_hint.assert_not_called()


class ReadOnlyPreferences(unittest.TestCase):
    def test_exact_nvda_token_in_separate_user_and_machine_configuration(self):
        class Key:
            def __init__(self, value):
                self.value = value
            def __enter__(self):
                return self
            def __exit__(self, *exc):
                pass

        data = {1: ("other,nvda_nvda_v1", 1), 2: ("nvda_nvda_v10,narrator", 1)}
        reg = SimpleNamespace(HKEY_CURRENT_USER=1, HKEY_LOCAL_MACHINE=2,
                              KEY_READ=8, KEY_WOW64_64KEY=16, REG_SZ=1)
        def open_key(hive, path, reserved, access):
            self.assertEqual(access, 24)
            self.assertTrue(path.endswith("Accessibility"))
            if hive not in data:
                raise FileNotFoundError()
            if data[hive] is None:
                raise PermissionError()
            return Key(data[hive])
        def read(key, name):
            self.assertEqual(name, "Configuration")
            return key.value
        reg.OpenKey, reg.QueryValueEx = open_key, read
        with patch.dict(sys.modules, {"winreg": reg}):
            self.assertEqual(nr.autostart_preferences(), nr.AutoStartPreferences(True, False))
            data[2] = (" NVDA_NVDA_V1 ", 1)
            self.assertEqual(nr.autostart_preferences(), nr.AutoStartPreferences(True, True))
            data[1] = None
            data[2] = ("nvda_nvda_v1", 4)
            self.assertEqual(nr.autostart_preferences(), nr.AutoStartPreferences(None, None))
            del data[1]
            self.assertEqual(nr.autostart_preferences(), nr.AutoStartPreferences(False, None))


if __name__ == "__main__":
    unittest.main()
