"""Eloquent is discoverable in Settings even if an installed runtime needs repair."""
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from kasa_sr.core.settings import UserSettings
from kasa_sr.speech import drivers, eloquence


class InstalledEloquent(unittest.TestCase):
    def test_complete_bundle_visible_and_missing_file_explains_repair(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            bundle = root / "Eloquence"
            bundle.mkdir()
            for name in eloquence.BUNDLED_RUNTIME_FILES:
                (bundle / name).write_bytes(b"test")
            st = UserSettings(speech_driver="sapi5", system_voice="Linda")
            with patch.object(eloquence.sys, "frozen", True, create=True), \
                 patch.object(eloquence.sys, "executable", str(root / "KasaConsole.exe")), \
                 patch.dict(os.environ, {"APPDATA": str(root / "isolated-appdata")}):
                self.assertEqual(drivers.eloquence_installation_status(st),
                                 {"available": True, "source": "bundled", "missing_bundled_files": []})
                entry = drivers.eloquence_settings_entry(st)
                self.assertEqual(entry["label"], "Eloquent (Eloquence)")
                self.assertIn("Reed", entry["voices"])
                self.assertEqual(drivers.eloquence_repair_notice(st), "")
                (bundle / "ENU.SYN").unlink()
                self.assertIsNone(eloquence.find_eci_dll())
                self.assertEqual(drivers.eloquence_installation_status(st),
                                 {"available": False, "source": "missing", "missing_bundled_files": ["ENU.SYN"]})
                entry = drivers.eloquence_settings_entry(st)
                self.assertEqual(entry["id"], "eloquence")
                self.assertEqual(entry["label"], "Eloquent (Eloquence) - repair required")
                self.assertFalse(entry["voices"])
                self.assertIn("official installer", drivers.eloquence_repair_notice(st))
                self.assertIn("current voice is unchanged", drivers.eloquence_repair_notice(st))
                self.assertEqual((st.speech_driver, st.system_voice), ("sapi5", "Linda"))

    def test_saved_eloquence_voice_shown_if_engine_available(self):
        st = UserSettings(speech_driver="eloquence", system_voice="Shelley")
        with patch.object(drivers, "eloquence_installation_status", return_value={"available": True}):
            self.assertEqual(drivers.eloquence_settings_entry(st)["selected"], "Shelley")

    def test_missing_driver_selection_does_not_replace_working_speech(self):
        from kasa_sr.platform_win.runtime import WindowsRuntime
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.sr = SimpleNamespace(settings=UserSettings(speech_driver="sapi5", system_voice="Linda"),
                                speech=Mock(), switch_driver=Mock())
        rt._apply_audio_mix_draft = Mock(return_value="")
        rt._save_settings_soon = Mock()
        rt.say = Mock()
        with patch.object(drivers, "eloquence_installation_status", return_value={"available": False}):
            rt._apply_settings_draft({"driver": "eloquence", "voice": "Reed",
                                      "edited": ["driver", "voice"]}, (), 100)
        rt.sr.switch_driver.assert_not_called()
        self.assertEqual((rt.sr.settings.speech_driver, rt.sr.settings.system_voice), ("sapi5", "Linda"))
        self.assertIn("official installer", rt.say.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
