"""Release-specific regressions for settings, installer, update and audio changes."""
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from kasa_sr.core import updater
from kasa_sr.core.settings import UserSettings
from kasa_sr.core.settings_menu import CATEGORIES
from kasa_sr.platform_win.audio_sessions import OutputChangeTracker
from kasa_sr.platform_win.update_dialog import choose_update


class TestOutputChange(unittest.TestCase):
    @staticmethod
    def fp(default, active):
        return repr(((default, default, default), tuple(sorted(active))))

    def test_stable_endpoint_change_announces_once(self):
        tracker = OutputChangeTracker()
        a, b = self.fp("speakers", ["speakers"]), self.fp("speakers", ["speakers", "headset"])
        self.assertFalse(tracker.update(a))
        self.assertFalse(tracker.update(b))
        self.assertFalse(tracker.update(a))  # transient enumeration is not an arrival
        self.assertFalse(tracker.update(b))
        self.assertTrue(tracker.update(b))
        self.assertEqual(tracker.last_message, "Audio output connected.")
        self.assertFalse(tracker.update(b))
        self.assertFalse(tracker.update(a))
        self.assertTrue(tracker.update(a))
        self.assertEqual(tracker.last_message, "Audio output disconnected.")

    def test_default_only_and_ambiguous_change(self):
        speakers = self.fp("speakers", ["speakers", "headset"])
        headset = self.fp("headset", ["speakers", "headset"])
        self.assertEqual(OutputChangeTracker.describe(speakers, headset), "Windows default audio output changed.")
        self.assertEqual(OutputChangeTracker.describe(speakers, "none"), "Audio output changed.")
        communications = repr((("speakers", "speakers", "headset"), ("headset", "speakers")))
        self.assertEqual(OutputChangeTracker.describe(speakers, communications), "")

    def test_audio_notice_switch_is_separate_from_speech(self):
        pairs = dict(CATEGORIES)
        self.assertIn("audio_device_alerts", dict(pairs["Audio and headset"]))
        self.assertTrue(UserSettings().audio_device_alerts)

    def test_disconnected_preferred_device_is_retained(self):
        from kasa_sr.platform_win.runtime import WindowsRuntime
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.sr = SimpleNamespace(settings=UserSettings(output_device="USB headset"))
        with patch("kasa_sr.platform_win.wave_out.list_output_devices", return_value=[("Speakers", 0)]):
            data = rt._audio_mix_choices()
        self.assertEqual(data["output"], "USB headset (not currently connected)")
        self.assertEqual(data["output_names"][data["output_labels"].index(data["output"])], "USB headset")



class TestEditedSettings(unittest.TestCase):
    def test_non_speech_apply_does_not_reapply_speech_driver_or_device(self):
        from kasa_sr.platform_win.runtime import WindowsRuntime
        rt = WindowsRuntime.__new__(WindowsRuntime)
        st = UserSettings(output_device="USB headset")
        rt.sr = SimpleNamespace(settings=st, speech=Mock(), switch_driver=Mock())
        rt.say = Mock()
        rt._save_settings_soon = Mock()
        rt._apply_setting = Mock()
        rt._apply_audio_mix = Mock()
        rt._apply_output_device = Mock()
        rt._apply_speech_boost = Mock()
        rt._apply_settings_draft({"driver": st.speech_driver, "rate": 100, "volume": 20,
                                  "output_device": "", "boost": 200,
                                  "switches": {"audio_device_alerts": False},
                                  "edited": ["switches"], "category": "Audio and headset"}, (), 100)
        self.assertFalse(st.audio_device_alerts)
        self.assertEqual(st.output_device, "USB headset")
        rt.sr.switch_driver.assert_not_called()
        rt.sr.speech.adjust_volume.assert_not_called()
        rt._apply_output_device.assert_not_called()
        rt._apply_speech_boost.assert_not_called()
        rt._apply_setting.assert_called_once_with("audio_device_alerts")

class TestUpdateConfirmation(unittest.TestCase):
    def test_actual_channel_and_stable_tie(self):
        def fetch(url, *_):
            return updater.UpdateInfo("1.2.3" if url == updater.BETA_URL else "1.2.2", "", "")
        with patch.object(updater, "_fetch", side_effect=fetch):
            self.assertEqual(updater.check("1.2.0", beta=True).channel, "beta")
            self.assertEqual(updater.check("1.2.0").channel, "stable")
        with patch.object(updater, "_fetch", side_effect=lambda *_: updater.UpdateInfo("1.2.3", "", "")):
            self.assertEqual(updater.check("1.2.0", beta=True).channel, "stable")

    def test_consent_is_fail_closed(self):
        info = updater.UpdateInfo("9.0.0", "", "", "A very long release note.", "beta")
        with patch("kasa_sr.platform_win.update_dialog.script_file", return_value="mock.ps1"), \
                patch("kasa_sr.platform_win.update_dialog.subprocess.run") as run:
            run.return_value = SimpleNamespace(returncode=0, stdout="install\n")
            self.assertEqual(choose_update("8.0.0", info), "install")
            data = json.loads(run.call_args.kwargs["input"])
            self.assertEqual(data["channel"], "Beta (test release)")
            self.assertEqual(data["current"], "8.0.0")
            run.return_value = SimpleNamespace(returncode=1, stdout="install\n")
            self.assertEqual(choose_update("8.0.0", info), "later")
            run.return_value = SimpleNamespace(returncode=0, stdout="unexpected")
            self.assertEqual(choose_update("8.0.0", info), "later")

    @unittest.skipUnless(sys.platform == "win32", "native settings/update windows require Windows")
    def test_native_update_dialog_has_readable_notes_safe_default_and_buttons(self):
        import subprocess
        from kasa_sr.platform_win.settings_dialog import powershell_file_command, script_file
        from kasa_sr.platform_win.update_dialog import _SCRIPT
        notes = "Long notes that must remain readable. " * 100
        data = dict(current="1.0.0", version="1.1.0", channel="Beta", notes=notes, selftest=True)
        result = subprocess.run(powershell_file_command(script_file(_SCRIPT, "kasa_update_test")),
                                input=json.dumps(data) + "\n", capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        report, answer = result.stdout.lstrip("\ufeff").strip().splitlines()
        got = json.loads(report)
        self.assertEqual(got["notes"], notes)
        self.assertTrue(got["read_only"])
        self.assertTrue(got["visible"])
        self.assertIn("Installed: Kasa 1.0.0", got["header"])
        self.assertEqual(got["default"], "Remind me later")
        self.assertEqual(got["focused"], "Remind me later")
        self.assertEqual(got["buttons"], ["Install now", "Remind me later", "Skip this version"])
        self.assertEqual(answer, "later")

    def test_first_install_uses_the_same_real_progress_callback(self):
        installer = Path(__file__).resolve().parents[1] / "installer" / "kasa_sr.iss"
        text = installer.read_text(encoding="utf-8")
        self.assertIn("if not InstallStarted or (MaxProgress <= 0) then", text)
        self.assertIn("Kasa installation progress: ", text)
        self.assertIn("Kasa installation did not finish", text)
        self.assertIn("function UpdateReadyMemo", text)
        self.assertIn("DisableReadyPage=no", text)
