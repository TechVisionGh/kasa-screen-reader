import io
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from kasa_sr import __version__
from kasa_sr.core import updater
from kasa_sr.core.settings import UserSettings
from kasa_sr.core.whats_new import WHATS_NEW
from kasa_sr.platform_win.runtime import WindowsRuntime


def runtime(settings):
    rt = WindowsRuntime.__new__(WindowsRuntime)
    rt.log = Mock()
    rt._save_settings_soon = Mock()
    rt._stop = SimpleNamespace(wait=lambda s: True)  # do not wait in tests
    rt.sr = SimpleNamespace(settings=settings, speech=Mock())
    return rt


class TestUpdateExperience(unittest.TestCase):
    def test_says_the_new_version_once_after_an_update(self):
        st = UserSettings(welcomed=True, last_run_version="0.44.44")
        rt = runtime(st)
        self.assertEqual(rt._welcome_line(), f"Kasa is updated to version {__version__}, and ready.")
        self.assertEqual(st.last_run_version, __version__)
        self.assertEqual(rt._welcome_line(), "Welcome to Kasa. Kasa is ready.")

    def test_updating_from_a_version_before_this_note_still_says_it(self):
        rt = runtime(UserSettings(welcomed=True, last_run_version=""))
        self.assertIn("updated to version", rt._welcome_line())

    def test_a_new_installation_is_not_called_an_update(self):
        rt = runtime(UserSettings(welcomed=False, last_run_version=""))
        self.assertEqual(rt._welcome_line(), "Welcome to Kasa. Kasa is ready.")

    def test_this_version_has_a_short_whats_new(self):
        self.assertIn(__version__, WHATS_NEW)
        self.assertLess(len(WHATS_NEW[__version__].split()), 60)

    def test_download_reports_its_size_once(self):
        body = b"x" * 3000
        import hashlib

        class Resp(io.BytesIO):
            status = 200
            headers = {"Content-Length": str(len(body))}

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        sizes = []
        info = updater.UpdateInfo("9.9.9", "https://example.invalid/setup.exe", hashlib.sha256(body).hexdigest())
        path = updater.download(info, opener=lambda req, timeout: Resp(body), sized=sizes.append)
        self.assertEqual(sizes, [3000])
        import os
        os.remove(path)

    def test_installer_gets_the_windows_voice_and_speed(self):
        st = UserSettings(system_voice="Microsoft Zira Desktop")
        rt = runtime(st)
        rt.sr.speech = SimpleNamespace(backend_name="sapi5", system_voice_override=None, rate_multiplier=1.2,
                                       volume=80)
        self.assertEqual(rt._update_installer_args(),
                         ["/KASAVOICE=Microsoft Zira Desktop", "/KASARATE=2", "/KASAVOLUME=80"])
        rt.sr.speech.backend_name = "eloquence"
        self.assertNotIn("/KASAVOICE=Microsoft Zira Desktop", rt._update_installer_args())
        self.assertNotIn("/KASAQUIETUPDATE", rt._update_installer_args())


if __name__ == "__main__":
    unittest.main()
