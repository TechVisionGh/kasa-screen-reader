"""Guard the x64-only release and manual acceptance gate."""
import json
import unittest
from pathlib import Path
from kasa_sr.core import updater

ROOT = Path(__file__).resolve().parents[1]

class ReleasePolicy(unittest.TestCase):
    def test_feeds_only_offer_x64(self):
        for name in ("beta.json", "version.json"):
            data = json.loads((ROOT / name).read_text(encoding="utf-8"))
            self.assertNotIn("x86", data)
            self.assertTrue(updater.official_release(updater.parse_info(data, "x64")))
            self.assertIsNone(updater.parse_info(data, "x86"))

    def test_build_does_not_publish_x86_or_stable(self):
        ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        self.assertNotIn("x86", ci)
        self.assertNotIn("KASA_STABLE", ci)
        self.assertIn('Path("beta.json").write_text', ci)
        self.assertNotIn('Path("version.json").write_text', ci)
        self.assertIn('[ValidateSet("x64")]', (ROOT / "scripts/build_windows.ps1").read_text(encoding="utf-8"))

    def test_stable_promotion_is_explicit(self):
        workflow = (ROOT / ".github/workflows/promote-stable.yml").read_text(encoding="utf-8")
        self.assertNotIn("schedule:", workflow)
        self.assertIn("workflow_dispatch:", workflow)
        self.assertIn("approved_version:", workflow)
        self.assertIn("tested_on_windows:", workflow)
        self.assertIn('"$APPROVED_VERSION" != "$beta"', workflow)
