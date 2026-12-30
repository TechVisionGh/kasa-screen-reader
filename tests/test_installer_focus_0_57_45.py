"""Regression checks for owner-reported installer speech and unexpected reader launch."""
import ast
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ISS = (ROOT / "installer/kasa_sr.iss").read_text(encoding="utf-8")
SECURE = (ROOT / "src/kasa_sr/platform_win/secure_screens.py").read_text(encoding="utf-8")


class InstallerSpeechTests(unittest.TestCase):
    def test_interactive_focus_speech_uses_actual_native_controls(self):
        self.assertIn("WizardForm.ActiveControl", ISS)
        self.assertIn("DescribeSetupControl(Control)", ISS)
        self.assertIn("TButton(Control).Caption", ISS)
        self.assertIn("TRadioButton(Control).Checked", ISS)
        self.assertIn("CheckedWords(Choices.State[Item])", ISS)
        self.assertIn("WizardForm.DirEdit.Text", ISS)
        self.assertIn("WizardForm.ReadyMemo.Text", ISS)
        self.assertIn("SetupFindChild(Foreground, 0, 'TNewPathEdit', 0)", ISS)
        self.assertIn("Folder tree, ", ISS)
        self.assertIn("CreateCallback(@SetupFocusTick)", ISS)

    def test_speech_is_scoped_to_the_setup_thread_and_retires_on_exit(self):
        self.assertIn("SetupWindowThread(Foreground, 0) <> SetupCurrentThread()", ISS)
        self.assertIn("SetupWindowThread(Focused, 0) <> SetupCurrentThread()", ISS)
        self.assertIn("SetupFocusBusy or WizardSilent() or (InstallStarted and not UpdateFinished)", ISS)
        self.assertIn("if SameFocus and (Words = LastSetupWords)", ISS)
        self.assertIn("if SameFocus and (Pos('edit', Kind) > 0)", ISS)
        self.assertIn("Protected edit field", ISS)
        self.assertIn("SetupKillTimer(0, SetupFocusTimer)", ISS)
        self.assertRegex(ISS, r"procedure DeinitializeSetup\(\);[\s\S]{0,100}StopSetupFocus\(\);")

    def test_real_windows_installer_runs_native_focus_description_test(self):
        build = (ROOT / "scripts/build_windows.ps1").read_text(encoding="utf-8")
        for text in ("Browse..., button", "Back, button", "Next, button", "Finish, button",
                     "radio button, selected", "Updates, checked", "Updates, not checked",
                     "Installation folder, edit field"):
            self.assertIn(text, ISS)
        self.assertIn("/KASAFOCUSSELFTEST", build)
        self.assertIn("Kasa installer focus self-test passed", build)

    def test_no_launch_or_mutation_of_another_screen_reader(self):
        # The old Windows+U trigger was capable of starting unrelated ATs.
        tree = ast.parse(SECURE)
        notify = next(node for node in tree.body
                      if isinstance(node, ast.FunctionDef) and node.name == "notify")
        self.assertEqual([type(node) for node in notify.body], [ast.Expr, ast.Return])
        self.assertNotIn("def _old_notify", SECURE)
        self.assertNotIn("keybd_event(", SECURE)
        self.assertNotIn("SendInput(", SECURE)
        self.assertNotIn("taskkill.exe'), '/f /im nvda", ISS.lower())
        self.assertIn("RegDeleteValue(HKCU, 'Software\\Microsoft\\Windows NT\\CurrentVersion\\AccessibilityTemp', 'techvisiongh_kasa_v1')", ISS)
        self.assertIn("LogWindowsReaderPreference();", ISS)
        for line in ISS.splitlines():
            if re.search(r"Reg(?:Delete|Write|Create)|^Root:", line, re.I):
                self.assertNotIn("nvda_nvda_v1", line.lower())
        self.assertNotIn("EnableLUA", ISS)
        self.assertNotIn("PromptOnSecureDesktop", ISS)


if __name__ == "__main__":
    unittest.main()
