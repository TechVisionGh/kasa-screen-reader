"""NVDA UAC restart compatibility regression tests (never modify the real NVDA key)."""
import base64
import subprocess
import sys
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from kasa_sr.platform_win import nvda_restart as nr


class RestartPolicyTests(unittest.TestCase):
    def test_status_only_offers_applicable_actions(self):
        self.assertTrue(nr.RestartStatus("legacy").can_repair)
        self.assertFalse(nr.RestartStatus("legacy", True).can_restore)
        self.assertFalse(nr.RestartStatus("modern").can_repair)
        self.assertFalse(nr.RestartStatus("modern").can_restore)
        self.assertTrue(nr.RestartStatus("modern", True).can_restore)
        for value in ("unknown", "not_registered"):
            self.assertFalse(nr.RestartStatus(value, True).can_repair)
            self.assertFalse(nr.RestartStatus(value, True).can_restore)

    def test_scripts_only_change_policy_and_backup(self):
        for restore in (False, True):
            script = nr.repair_script(restore=restore)
            self.assertIn("RegistryView]::Registry64", script)
            self.assertIn("nvda_nvda_v1", script)
            self.assertIn("PassiveAutoStartBehavior", script)
            self.assertIn("OriginalPolicy", script)
            for forbidden in ("Configuration", "TerminateOnDesktopSwitch", "SecureDesktopAccommodation",
                              "EnableLUA", "PromptOnSecureDesktop", "Stop-Process", "Start-Process",
                              "SendInput", "keybd_event", "AccessibilityTemp"):
                self.assertNotIn(forbidden, script)
            repair = script[script.index("if ($current -eq 1)"):]
            self.assertLess(repair.index("$backup.Flush()"), repair.index("$at.SetValue($name, 1"))

    def test_read_only_registry_diagnosis(self):
        class Key:
            def __init__(self, values):
                self.values = values

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                pass

        reg = SimpleNamespace(HKEY_LOCAL_MACHINE=1, KEY_READ=2, KEY_WOW64_64KEY=4,
                              REG_SZ=1, REG_DWORD=4)
        data = {nr._NVDA_KEY: {"ATExe": ("nvda.exe", 1)}}

        def open_key(hive, path, reserved, access):
            self.assertEqual((hive, access), (1, 6))
            if path not in data:
                raise FileNotFoundError(path)
            return Key(data[path])

        def read(key, name):
            if name not in key.values:
                raise FileNotFoundError(name)
            return key.values[name]

        reg.OpenKey, reg.QueryValueEx = open_key, read
        with patch.dict(sys.modules, {"winreg": reg}):
            self.assertEqual(nr.restart_status(), nr.RestartStatus("legacy"))
            data[nr._NVDA_KEY][nr._POLICY] = (1, 4)
            self.assertEqual(nr.restart_status(), nr.RestartStatus("modern"))
            data[nr._BACKUP_KEY] = {nr._ORIGINAL: (2, 4)}
            self.assertTrue(nr.restart_status().can_restore)
            data[nr._NVDA_KEY][nr._POLICY] = (0, 4)
            self.assertEqual(nr.restart_status().policy, "unknown")  # conflicting backup
            del data[nr._NVDA_KEY][nr._POLICY]
            self.assertTrue(nr.restart_status().can_repair)  # exact absent-value backup
            data[nr._NVDA_KEY][nr._POLICY] = ("1", 1)
            self.assertEqual(nr.restart_status().policy, "unknown")
            del data[nr._NVDA_KEY]
            self.assertEqual(nr.restart_status().policy, "not_registered")

    def test_menu_is_opt_in_not_automatic(self):
        source = (Path(__file__).resolve().parents[1] / "src/kasa_sr/platform_win/runtime.py").read_text(encoding="utf-8")
        menu = source[source.index("    def _nvda_restart_menu"):source.index("    def _uac_hint")]
        self.assertIn("selected=len(choices) - 1", menu)
        self.assertIn("answer == repair and status.can_repair", menu)
        self.assertIn("answer == restore and status.can_restore", menu)
        self.assertIn("run_elevated(nr.repair_script", menu)
        self.assertIn("after = nr.restart_status()", menu)
        self.assertEqual(source.count("nr.repair_script("), 1)
        self.assertEqual(source.count("self._nvda_restart_menu()"), 2)  # secure-screen menu and explicit Settings action


@unittest.skipUnless(sys.platform == "win32", "Requires Windows registry and PowerShell")
class RealRegistryRepairTests(unittest.TestCase):
    """Exercise the actual generated elevated script on disposable HKCU test keys only."""
    def setUp(self):
        import winreg
        self.reg = winreg
        self.prefix = r"Software\TechVisionGh\KasaRestartTest_" + uuid.uuid4().hex
        self.at_path = self.prefix + r"\AT"
        self.backup_path = self.prefix + r"\Backup"
        self.access = winreg.KEY_ALL_ACCESS | winreg.KEY_WOW64_64KEY
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, self.at_path, 0, self.access) as key:
            winreg.SetValueEx(key, "ATExe", 0, winreg.REG_SZ, "nvda.exe")
            winreg.SetValueEx(key, "StartExe", 0, winreg.REG_SZ, r"C:\Example\nvda.exe")
            winreg.SetValueEx(key, "Configuration", 0, winreg.REG_SZ, "other,nvda_nvda_v1")
            winreg.SetValueEx(key, "TerminateOnDesktopSwitch", 0, winreg.REG_DWORD, 0)

    def tearDown(self):
        for path in (self.backup_path, self.at_path, self.prefix):
            try:
                self.reg.DeleteKeyEx(self.reg.HKEY_CURRENT_USER, path, self.reg.KEY_WOW64_64KEY)
            except FileNotFoundError:
                pass

    def read(self, path, name):
        try:
            with self.reg.OpenKey(self.reg.HKEY_CURRENT_USER, path, 0, self.access) as key:
                return self.reg.QueryValueEx(key, name)[0]
        except FileNotFoundError:
            return None

    def write(self, name, value, kind=None):
        with self.reg.OpenKey(self.reg.HKEY_CURRENT_USER, self.at_path, 0, self.access) as key:
            self.reg.SetValueEx(key, name, 0, kind or self.reg.REG_DWORD, value)

    def run_script(self, restore=False, ok=True):
        script = nr.repair_script(restore=restore)
        script = (script.replace("RegistryHive]::LocalMachine", "RegistryHive]::CurrentUser")
                  .replace(nr._NVDA_KEY, self.at_path).replace(nr._BACKUP_KEY, self.backup_path))
        self.assertNotIn("LocalMachine", script)
        self.assertNotIn(nr._NVDA_KEY, script)
        encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
        result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
                                capture_output=True, text=True, timeout=60)
        if ok:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_absent_policy_repair_repeat_and_exact_restore(self):
        self.assertIsNone(self.read(self.at_path, nr._POLICY))
        self.run_script()
        self.assertEqual(self.read(self.at_path, nr._POLICY), 1)
        self.assertEqual(self.read(self.backup_path, nr._ORIGINAL), 2)
        self.run_script()
        self.assertEqual(self.read(self.backup_path, nr._ORIGINAL), 2)
        self.run_script(restore=True)
        self.assertIsNone(self.read(self.at_path, nr._POLICY))
        self.assertIsNone(self.read(self.backup_path, nr._ORIGINAL))
        self.assertEqual(self.read(self.at_path, "Configuration"), "other,nvda_nvda_v1")
        self.assertEqual(self.read(self.at_path, "TerminateOnDesktopSwitch"), 0)
        self.assertEqual(self.read(self.at_path, "StartExe"), r"C:\Example\nvda.exe")

    def test_zero_restores_zero(self):
        self.write(nr._POLICY, 0)
        self.run_script()
        self.assertEqual(self.read(self.backup_path, nr._ORIGINAL), 0)
        self.run_script(restore=True)
        self.assertEqual(self.read(self.at_path, nr._POLICY), 0)

    def test_modern_existing_policy_not_claimed_or_restored(self):
        self.write(nr._POLICY, 1)
        self.run_script()
        self.assertIsNone(self.read(self.backup_path, nr._ORIGINAL))
        self.run_script(restore=True, ok=False)
        self.assertEqual(self.read(self.at_path, nr._POLICY), 1)

    def test_unknown_policy_or_registration_untouched(self):
        self.write(nr._POLICY, "0", self.reg.REG_SZ)
        self.run_script(ok=False)
        self.assertEqual(self.read(self.at_path, nr._POLICY), "0")
        self.assertIsNone(self.read(self.backup_path, nr._ORIGINAL))
        self.write(nr._POLICY, 0)
        self.write("ATExe", "other.exe", self.reg.REG_SZ)
        self.run_script(ok=False)
        self.assertEqual(self.read(self.at_path, nr._POLICY), 0)

    def test_no_restore_over_external_change(self):
        self.run_script()
        self.write(nr._POLICY, 0)
        self.run_script(restore=True, ok=False)
        self.assertEqual(self.read(self.at_path, nr._POLICY), 0)
        self.assertEqual(self.read(self.backup_path, nr._ORIGINAL), 2)


if __name__ == "__main__":
    unittest.main()
