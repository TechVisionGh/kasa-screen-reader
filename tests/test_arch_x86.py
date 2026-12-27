"""Legacy architecture safety and the supported x64 distribution."""
import unittest
from unittest import mock

from kasa_sr.core import arch, updater

GOOD = "a" * 64
X86 = "b" * 64
FEED = {
    "version": "0.56.0",
    "url": "https://github.com/TechVisionGh/kasa-screen-reader/releases/download/v0.56.0/KasaSetup-0.56.0-x64.exe",
    "sha256": GOOD,
    "x86": {"url": "https://github.com/TechVisionGh/kasa-screen-reader/releases/download/v0.56.0/"
                   "KasaSetup-0.56.0-x86.exe", "sha256": X86},
}


class Folders(unittest.TestCase):
    def test_64_bit_kasa(self):
        self.assertTrue(arch.windows_folder("x86", 64, r"C:\Windows").endswith("SysWOW64"))
        self.assertTrue(arch.windows_folder("x64", 64, r"C:\Windows").endswith("System32"))

    def test_32_bit_kasa_uses_its_own_system32_and_sysnative(self):
        # 32-bit Windows has no SysWOW64; on 64-bit Windows a 32-bit program's System32 is the 32-bit folder.
        self.assertTrue(arch.windows_folder("x86", 32, r"C:\Windows").endswith("System32"))
        self.assertTrue(arch.windows_folder("x64", 32, r"C:\Windows").endswith("Sysnative"))


class Updates(unittest.TestCase):
    def test_64_bit_kasa_takes_the_main_installer(self):
        info = updater.parse_info(FEED, "x64")
        self.assertTrue(info.url.endswith("-x64.exe"))
        self.assertTrue(updater.official_release(info))

    def test_legacy_32_bit_installer_is_rejected_even_if_old_feed_has_it(self):
        self.assertIsNone(updater.parse_info(FEED, "x86"))
        self.assertFalse(updater.official_release(updater.UpdateInfo(
            FEED["version"], FEED["x86"]["url"], X86)))

    def test_no_unsupported_architecture_update(self):
        self.assertIsNone(updater.parse_info(FEED, "ARM64"))

    def test_32_bit_kasa_gets_no_update_without_an_x86_installer(self):
        feed = {k: v for k, v in FEED.items() if k != "x86"}
        self.assertIsNone(updater.parse_info(feed, "x86"))


class Packs(unittest.TestCase):
    def test_32_bit_kasa_on_64_bit_windows_does_not_download_64_bit_packs(self):
        with mock.patch.object(arch, "process_bits", return_value=32), \
             mock.patch("platform.machine", return_value="AMD64"):
            self.assertFalse(arch.can_use_amd64_packs())
            self.assertEqual(arch.build_arch(), "x86")
            from kasa_sr.vision_comm import vision_pack
            from kasa_sr.speech import natural_voices
            with mock.patch("sys.platform", "win32"):
                self.assertIn("64-bit", vision_pack.unsupported_reason())
                self.assertIn("64-bit", natural_voices.unsupported_reason())


if __name__ == "__main__":
    unittest.main()
