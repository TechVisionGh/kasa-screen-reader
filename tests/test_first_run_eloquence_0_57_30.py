"""Fresh Windows settings prefer Eloquence, with safe fallback and no voice migration."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from kasa_sr.core import settings
from kasa_sr.speech import drivers, eloquence


class FirstRunVoice(unittest.TestCase):
    def test_missing_settings_choose_eloquence_even_without_engine(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(settings.sys, "platform", "win32"):
            st = settings.load_settings(Path(folder) / "settings.json")
            self.assertEqual(st.speech_driver, "eloquence")
            self.assertIsNone(st.system_voice)

    def test_legacy_profile_without_speech_driver_keeps_windows_voice(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(settings.sys, "platform", "win32"):
            file = Path(folder) / "settings.json"
            file.write_text('{"version": 2, "filipika_keys": "insert", "pitch": 3}', encoding="utf-8")
            loaded = settings.load_settings(file)
            self.assertEqual(loaded.speech_driver, "sapi5")
            self.assertEqual(loaded.pitch, 3)
            self.assertEqual(loaded.kasa_keys, "insert")

    def test_saved_choices_are_not_replaced_by_new_default(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(settings.sys, "platform", "win32"):
            file = Path(folder) / "settings.json"
            for engine in ("sapi5", "natural", "eloquence", "africa_tts"):
                settings.save_settings(settings.UserSettings(speech_driver=engine, system_voice="Voice choice"), file)
                st = settings.load_settings(file)
                self.assertEqual(st.speech_driver, engine)
                self.assertEqual(st.system_voice, "Voice choice")

    def test_fallback_order_and_preserved_preference(self):
        with patch.object(settings.sys, "platform", "win32"), \
             patch.object(drivers, "factory_for", side_effect=lambda name, *_: name), \
             patch.object(drivers, "find_eci_dll", return_value=None):
            st = settings.UserSettings()
            self.assertEqual(drivers.factories_for(st, plugins={}), ["eloquence", "sapi5", "console"])
            self.assertIn("licensed engine was not found", drivers.eloquence_startup_notice(st, "sapi5"))
            self.assertEqual(st.speech_driver, "eloquence")
            self.assertEqual(drivers.eloquence_startup_notice(st, "eloquence"), "")
            self.assertEqual(drivers.eloquence_startup_notice(settings.UserSettings(speech_driver="sapi5"), "sapi5"), "")
            self.assertEqual(drivers.factories_for(settings.UserSettings(speech_driver="sapi5"), plugins={}),
                             ["sapi5", "console"])

    def test_first_backend_attempt_and_real_worker_fallback(self):
        from kasa_sr.speech.backends import ConsoleBackend
        from kasa_sr.speech.speech_engine import SpeechEngine

        class LicensedEngine(ConsoleBackend):
            name = "eloquence"

        class WindowsEngine(ConsoleBackend):
            name = "sapi5"

        for installed in (True, False):
            with patch.object(settings.sys, "platform", "win32"), \
                 patch.object(drivers, "EloquenceBackend",
                              side_effect=(lambda *a, **k: LicensedEngine(None)) if installed
                              else RuntimeError("ECI not installed")) as preferred, \
                 patch.object(drivers, "Sapi5Backend", side_effect=lambda: WindowsEngine(None)):
                st = settings.UserSettings()
                engine = SpeechEngine()
                try:
                    active = engine.attach_backends(drivers.factories_for(st, plugins={}))
                    self.assertEqual(active, "eloquence" if installed else "sapi5")
                    preferred.assert_called_once()
                    self.assertEqual(st.speech_driver, "eloquence")
                finally:
                    if engine.worker:
                        engine.worker.close()
                        engine.worker.wait_closed(1.0)

    def test_engine_exists_but_failed_start(self):
        with patch.object(settings.sys, "platform", "win32"), patch.object(drivers, "find_eci_dll", return_value="eci.dll"):
            self.assertIn("could not start", drivers.eloquence_startup_notice(settings.UserSettings(), "sapi5"))

    def test_restore_defaults_reselects_preferred_engine(self):
        with patch.object(settings.sys, "platform", "win32"):
            self.assertEqual(settings.restored_defaults(settings.UserSettings(speech_driver="sapi5")).speech_driver,
                             "eloquence")

    def test_licensed_engine_folder_and_explicit_precedence(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(eloquence.os.environ, {"APPDATA": folder}):
            own = Path(folder) / "KasaScreenReader" / "eloquence" / "ECI.DLL"
            own.parent.mkdir(parents=True)
            own.touch()
            nvda = Path(folder) / "nvda" / "addons" / "ibmtts" / "synthDrivers" / "eci.dll"
            nvda.parent.mkdir(parents=True)
            nvda.touch()
            self.assertEqual(eloquence.find_eci_dll(), str(own))
            self.assertEqual(eloquence.find_eci_dll(str(nvda)), str(nvda))
            own.unlink()
            self.assertEqual(eloquence.find_eci_dll(), str(nvda))

    def test_no_implicit_working_directory_search(self):
        with patch.dict(eloquence.os.environ, {"APPDATA": ""}), patch.object(eloquence.glob, "glob") as scan:
            self.assertIsNone(eloquence.find_eci_dll())
            scan.assert_not_called()
