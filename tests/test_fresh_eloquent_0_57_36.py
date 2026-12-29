"""Fresh installer voice hand-off and bounded cold startup regression tests."""
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from kasa_sr.core import settings, setup_choices
from kasa_sr.speech import drivers, eloquence
from kasa_sr.speech.backends import BackendWorker, ConsoleBackend
from kasa_sr.speech.speech_engine import SpeechEngine


class FirstInstallChoice(unittest.TestCase):
    def test_installer_marks_eloquent_reed_on_fresh_profile(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            ini = root / "setup_choices.ini"
            ini.write_text("[choices]\nfirst_run_speech_driver=eloquence\n", encoding="utf-16")
            with patch.object(settings.sys, "platform", "win32"), patch.object(settings, "default_config_dir", return_value=root):
                st = settings.load_settings()
                changed = setup_choices.apply_from(root, st)
                self.assertEqual(st.speech_driver, "eloquence")
                self.assertEqual(st.system_voice, "Reed")
                self.assertEqual(changed["speech_driver"], "eloquence")
                settings.save_settings(st)
                # Once saved, an explicit user choice wins over every later setup hand-off.
                st.speech_driver, st.system_voice = "sapi5", "My Windows voice"
                settings.save_settings(st)
                loaded = settings.load_settings()
                self.assertEqual(setup_choices.apply_from(root, loaded), {})
                self.assertEqual((loaded.speech_driver, loaded.system_voice), ("sapi5", "My Windows voice"))

    def test_reinstall_with_old_settings_never_resets_voice_even_if_never_welcomed(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "setup_choices.ini").write_text("[choices]\nfirst_run_speech_driver=eloquence\n", encoding="utf-8-sig")
            with patch.object(settings.sys, "platform", "win32"), patch.object(settings, "default_config_dir", return_value=root):
                for driver, voice in (("sapi5", "Linda"), ("natural", "Voice"), ("eloquence", "Shelley")):
                    st = settings.UserSettings(speech_driver=driver, system_voice=voice, welcomed=False)
                    settings.save_settings(st)
                    loaded = settings.load_settings()
                    self.assertEqual(setup_choices.apply_from(root, loaded), {})
                    self.assertEqual((loaded.speech_driver, loaded.system_voice), (driver, voice))

    def test_invalid_install_voice_marker_ignored(self):
        st = settings.UserSettings(speech_driver="sapi5")
        changed = setup_choices.apply(st, {"first_run_speech_driver": "unknown"}, fresh_profile=True)
        self.assertEqual(changed, {})
        self.assertEqual(st.speech_driver, "sapi5")


class ColdVoiceStart(unittest.TestCase):
    def test_eloquence_budget_covers_its_own_bounded_initialization(self):
        factory = drivers.factory_for("eloquence", settings.UserSettings(), plugins={})
        self.assertGreater(factory.startup_timeout_s,
                           eloquence.HOST_READY_TIMEOUT_S + eloquence.DICTIONARY_READY_TIMEOUT_S)
        self.assertLessEqual(factory.startup_timeout_s, 30.0)
        self.assertFalse(hasattr(drivers.factory_for("sapi5", settings.UserSettings()), "startup_timeout_s"))

    def test_cold_eloquence_can_exceed_generic_timeout_without_windows_fallback(self):
        class Reed(ConsoleBackend):
            name = "eloquence"

        class WindowsVoice(ConsoleBackend):
            name = "sapi5"

        def cold_start(*args, **kwargs):
            time.sleep(0.12)  # intentionally longer than the generic deadline below
            return Reed(None)

        with patch.object(settings.sys, "platform", "win32"), \
             patch.object(BackendWorker, "STARTUP_TIMEOUT_S", 0.04), \
             patch.object(drivers, "ELOQUENCE_WORKER_STARTUP_S", 0.8), \
             patch.object(drivers, "EloquenceBackend", side_effect=cold_start), \
             patch.object(drivers, "Sapi5Backend", side_effect=lambda: WindowsVoice(None)) as fallback:
            engine = SpeechEngine()
            try:
                st = settings.UserSettings()
                self.assertEqual(engine.attach_backends(drivers.factories_for(st, plugins={})), "eloquence")
                self.assertEqual(st.speech_driver, "eloquence")
                fallback.assert_not_called()
            finally:
                if engine.worker:
                    engine.worker.close()
                    engine.worker.wait_closed(1)

    def test_engine_that_exceeds_its_own_deadline_falls_back_without_changing_preference(self):
        release = threading.Event()

        class Reed(ConsoleBackend):
            name = "eloquence"

        class WindowsVoice(ConsoleBackend):
            name = "sapi5"

        def stuck(*args, **kwargs):
            release.wait(3)
            return Reed(None)

        with patch.object(settings.sys, "platform", "win32"), \
             patch.object(BackendWorker, "STARTUP_TIMEOUT_S", 0.04), \
             patch.object(drivers, "ELOQUENCE_WORKER_STARTUP_S", 0.12), \
             patch.object(drivers, "EloquenceBackend", side_effect=stuck), \
             patch.object(drivers, "Sapi5Backend", side_effect=lambda: WindowsVoice(None)):
            engine = SpeechEngine()
            try:
                st = settings.UserSettings()
                self.assertEqual(engine.attach_backends(drivers.factories_for(st, plugins={})), "sapi5")
                self.assertEqual(st.speech_driver, "eloquence")
                self.assertTrue(any("did not finish starting" in line for line in engine.recovery_events))
            finally:
                release.set()
                for _, worker in list(engine._worker_registry.values()):
                    if worker is not None:
                        worker.close()
                        worker.wait_closed(1)


if __name__ == "__main__":
    unittest.main()
