"""Secure-desktop reader packaging and privilege regression checks."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class SecureReaderRegistration(unittest.TestCase):
    def test_registration_uses_separate_protected_helper(self):
        iss = (ROOT / "installer/kasa_sr.iss").read_text(encoding="utf-8")
        for line in iss.splitlines():
            if "Accessibility\\ATs\\techvisiongh_kasa_v1" in line:
                self.assertIn("Check: IsAdminInstallMode", line)
                self.assertIn("Root: HKLM64", line)
        self.assertIn('ValueName: "StartExe"; ValueData: "{commonpf}\\Kasa Screen Reader\\Secure\\KasaSecureReader.exe"', iss)
        self.assertIn('ValueName: "StartParams"; ValueData: ""', iss)
        self.assertIn('ValueName: "TerminateOnDesktopSwitch"; ValueData: "0"', iss)
        self.assertIn('Excludes: "Secure\\*"', iss)
        self.assertNotIn("EnableLUA", iss)
        self.assertNotIn("PromptOnSecureDesktop", iss)

    def test_reader_does_not_send_input_or_read_password_values(self):
        reader = (ROOT / "secure_reader/Program.cs").read_text(encoding="utf-8")
        self.assertIn("IsSecureName(DesktopName(GetThreadDesktop", reader)
        self.assertIn("if (node.Current.IsPassword)", reader)
        self.assertIn("Environment.Exit(0)", reader)
        for forbidden in ("SendInput(", "keybd_event(", "GetCurrentPattern(", "TryGetCurrentPattern(", "InvokePattern.", "Process.Start("):
            self.assertNotIn(forbidden, reader)
        build = (ROOT / "scripts/build_windows.ps1").read_text(encoding="utf-8")
        self.assertIn("KasaSecureReader.csproj", build)
        self.assertIn("--self-test", build)

if __name__ == "__main__":
    unittest.main()
