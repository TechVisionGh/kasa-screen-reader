"""Regression tests for startup, concurrent settings writes, and natural voice recovery."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from kasa_sr.core.settings import UserSettings, load_settings, save_settings
from kasa_sr.platform_win.wave_out import SilentOut
from kasa_sr.speech import natural_voices as nv
from kasa_sr.speech.natural_backend import NaturalSpeaker, NaturalVoiceBackend


class SettingsRecovery(unittest.TestCase):
    def test_non_object_and_invalid_version_never_crash_startup(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "settings.json"
            for value in (None, [], 1, "settings"):
                p.write_text(json.dumps(value), encoding="utf-8")
                self.assertEqual(load_settings(p), UserSettings())
            p.write_text(json.dumps({"version": {}, "volume": 72, "echo_words": True,
                                     "browse_mode_off_apps": None, "rate_multiplier": "fast",
                                     "muted_notification_apps": ["whatsapp", 5]}), encoding="utf-8")
            settings = load_settings(p)
            self.assertEqual(settings.volume, 72)
            self.assertTrue(settings.echo_words)
            self.assertIsNone(settings.rate_multiplier)
            self.assertEqual(settings.muted_notification_apps, ["whatsapp"])
            self.assertEqual(settings.browse_mode_off_apps, UserSettings().browse_mode_off_apps)

    def test_invalid_legacy_list_does_not_lose_legacy_modifier(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "settings.json"
            p.write_text('{"version":1,"nvda_key":"insert","browse_mode_off_apps":42}', encoding="utf-8")
            settings = load_settings(p)
            self.assertEqual(settings.kasa_keys, "insert")
            self.assertEqual(settings.version, UserSettings().version)

    def test_two_writers_use_independent_atomic_temps(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "settings.json"
            barrier = threading.Barrier(2)
            errors = []
            import os
            replace = os.replace
            first_attempt = threading.local()
            def overlap(src, dst):
                if not getattr(first_attempt, 'seen', False):
                    first_attempt.seen = True
                    barrier.wait(5)
                replace(src, dst)
            def save(volume):
                try:
                    save_settings(UserSettings(volume=volume), p)
                except Exception as error:
                    errors.append(error)
            with patch("kasa_sr.core.settings.os.replace", side_effect=overlap):
                a = threading.Thread(target=save, args=(44,))
                b = threading.Thread(target=save, args=(81,))
                a.start(); b.start(); a.join(8); b.join(8)
            self.assertFalse(a.is_alive() or b.is_alive())
            self.assertEqual(errors, [])
            self.assertIn(load_settings(p).volume, (44, 81))
            self.assertEqual(list(Path(folder).glob("*.tmp")), [])


    def test_transient_replace_denial_retries_without_losing_settings(self):
        import os
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "settings.json"
            save_settings(UserSettings(volume=44), p)
            replace = os.replace
            calls = []
            def denied_once(src, dst):
                calls.append(src)
                if len(calls) == 1:
                    raise PermissionError(13, "Access is denied")
                replace(src, dst)
            with patch("kasa_sr.core.settings.os.replace", side_effect=denied_once):
                save_settings(UserSettings(volume=81), p)
            self.assertEqual(len(calls), 2)
            self.assertEqual(load_settings(p).volume, 81)
            self.assertEqual(list(Path(folder).glob("*.tmp")), [])

    def test_persistent_denial_preserves_previous_settings(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "settings.json"
            save_settings(UserSettings(volume=44), p)
            with patch("kasa_sr.core.settings.os.replace", side_effect=PermissionError(13, "Access is denied")) as replace, \
                    patch("kasa_sr.core.settings.time.sleep"):
                with self.assertRaises(PermissionError):
                    save_settings(UserSettings(volume=81), p)
            self.assertEqual(replace.call_count, 5)
            self.assertEqual(load_settings(p).volume, 44)
            self.assertEqual(list(Path(folder).glob("*.tmp")), [])


class NaturalVoiceRecovery(unittest.TestCase):
    def test_failed_model_load_does_not_create_worker(self):
        with patch.object(nv, "voices_installed", return_value=[nv.VOICES[0]]), \
                patch.object(nv, "engine", side_effect=RuntimeError("bad model")), \
                patch("kasa_sr.speech.natural_backend.NaturalSpeaker") as speaker:
            with self.assertRaises(RuntimeError):
                NaturalVoiceBackend()
            speaker.assert_not_called()

    def test_failed_callback_does_not_kill_playback_worker(self):
        speaker = NaturalSpeaker(nv.VOICES[0], output_factory=SilentOut,
                                 synthesize=lambda *a: ([0.1] * 10, 1000))
        self.addCleanup(speaker.close)
        sink = Mock(side_effect=RuntimeError("observer"))
        gen = speaker.speak("One.", event_sink=sink)
        self.assertTrue(speaker.wait(timeout=3, generation=gen))
        gen = speaker.speak("Two.")
        self.assertTrue(speaker.wait(timeout=3, generation=gen))

    def test_broken_audio_stop_does_not_leave_worker_or_block_next_speech(self):
        bad = Mock()
        bad.stop.side_effect = RuntimeError("device gone")
        speaker = NaturalSpeaker(nv.VOICES[0], output_factory=SilentOut,
                                 synthesize=lambda *a: ([0.1] * 10, 1000))
        self.addCleanup(speaker.close)
        with speaker._lock:
            speaker._outputs[1000] = bad
        gen = speaker.speak("New device.")
        self.assertTrue(speaker.wait(timeout=3, generation=gen))
        bad.close.assert_called_once()
        self.assertIsInstance(speaker._outputs[1000], SilentOut)


class HelperProtocolRecovery(unittest.TestCase):
    def test_bad_helper_line_does_not_end_reader(self):
        from types import SimpleNamespace
        from kasa_sr.platform_win.uia_helper_client import UiaHelperClient
        client = UiaHelperClient.__new__(UiaHelperClient)
        client._on_answer = Mock(side_effect=[ValueError("invalid metric"), None])
        proc = SimpleNamespace(stdout=["[]", "{not json", '{"id":1}', '{"id":2}'])
        client._read(proc)
        self.assertEqual(client._on_answer.call_count, 2)
        self.assertEqual(client._on_answer.call_args.args[0], {"id":2})


if __name__ == "__main__":
    unittest.main()
