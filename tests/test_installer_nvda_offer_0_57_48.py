"""Installer offers the shared opt-in NVDA repair only where appropriate."""
import base64
import importlib.util
import re
import unittest
from pathlib import Path

from kasa_sr.platform_win import nvda_restart as nr

ROOT = Path(__file__).resolve().parents[1]
ISS = (ROOT / "installer/kasa_sr.iss").read_text(encoding="utf-8")


class InstallCompatibility(unittest.TestCase):
    def test_embedded_payload_is_exact_shared_repair_script(self):
        spec = importlib.util.spec_from_file_location(
            "kasa_nvda_include_generator", ROOT / "scripts/generate_nvda_setup_include.py")
        generator = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(generator)
        content = generator.render()
        parts = re.findall(r"'([A-Za-z0-9+/=]+)'", content)
        decoded = base64.b64decode("".join(parts), validate=True).decode("utf-16-le")
        self.assertEqual(decoded, nr.repair_script())
        self.assertLess(max(map(len, parts)), 128)
        self.assertIn('#include "..\\build\\nvda-repair.inc"', ISS)

    def test_installer_offer_is_after_success_and_requires_explicit_yes(self):
        offer = ISS[ISS.index("procedure OfferNvdaRestartRepair();"):ISS.index("procedure NvdaOfferSelfTest();")]
        post = ISS[ISS.index("procedure CurStepChanged("):ISS.index("procedure DeinitializeSetup();")]
        self.assertLess(post.index("UpdateFinished := True;"), post.index("OfferNvdaRestartRepair();"))
        self.assertIn("if NvdaOfferChecked then Exit;", offer)
        self.assertIn("MB_YESNO or MB_DEFBUTTON2", offer)
        self.assertIn(") <> IDYES then", offer)
        self.assertLess(offer.index(") <> IDYES then"), offer.index("NvdaRepairEncodedCommand()"))
        self.assertIn("NvdaRepairNeeded(HKLM64, NvdaAtKey, NvdaBackupKey)", offer)
        self.assertIn("if Started and (Code = 0) and NvdaRepairVerified()", offer)
        self.assertIn("SpeakSetupAlways(Question", offer)
        self.assertIn("ShellExec('runas'", offer)
        self.assertIn("Optional NVDA compatibility repair could not be completed", offer)
        self.assertNotIn("Stop-Process", offer)
        self.assertNotIn("taskkill", offer)
        self.assertNotIn("RegWrite", offer)

    def test_plain_silent_deployment_opts_out_and_smoke_runs(self):
        gate = ISS[ISS.index("function ShouldOfferNvdaRepair"):ISS.index("procedure OfferNvdaRestartRepair")]
        self.assertIn("NeedsRepair and not SuppressOffer and (not SilentInstall or InAppUpdate)", gate)
        self.assertIn("HasSwitch('/KASANOCOMPATIBILITYPROMPT')", ISS)
        for filename in ("scripts/test_installer_focus.ps1", "scripts/build_windows.ps1"):
            script = (ROOT / filename).read_text(encoding="utf-8")
            self.assertIn("python scripts/generate_nvda_setup_include.py", script)
            self.assertIn("Kasa NVDA compatibility offer self-test passed", script)
        self.assertIn("if HasSwitch('/KASAFOCUSSELFTEST') then NvdaOfferSelfTest();", ISS)


if __name__ == "__main__":
    unittest.main()
