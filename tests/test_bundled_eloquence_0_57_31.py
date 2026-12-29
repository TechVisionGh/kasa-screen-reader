"""Bundled licensed runtime selection, packaging integrity and voice tuning."""
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import Mock, patch

from kasa_sr.speech import eloquence

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("stage_eloquence", ROOT / "scripts" / "stage_eloquence.py")
stage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stage)
SOURCE = ROOT / "packaging" / "eloquence_runtime"


class RuntimePackaging(unittest.TestCase):
    def test_runtime_files_are_verified_and_staged(self):
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder) / "Eloquence"
            stage.stage(SOURCE, dest)
            manifest = json.loads((dest / "manifest.json").read_text())
            self.assertEqual(set(manifest), stage.NAMES)
            for name, item in manifest.items():
                self.assertEqual(hashlib.sha256((dest / name).read_bytes()).hexdigest(), item["sha256"])
            self.assertEqual(eloquence.pe_machine(str(dest / "ECI.DLL")), "x86")

    def test_tampered_runtime_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "source"
            shutil.copytree(SOURCE, source)
            with (source / "ECI.DLL").open("ab") as stream:
                stream.write(b"modified")
            with self.assertRaisesRegex(ValueError, "integrity"):
                stage.stage(source, Path(folder) / "output")

    def test_bundled_engine_replaces_older_copy_and_falls_back_if_incomplete(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            own = root / "Eloquence"
            own.mkdir()
            for name in stage.NAMES:
                (own / name).touch()
            older = root / "older.dll"
            older.touch()
            with patch.object(eloquence.sys, "frozen", True, create=True), \
                 patch.object(eloquence.sys, "executable", str(root / "KasaScreenReader.exe")):
                self.assertEqual(Path(eloquence.find_eci_dll(str(older))).resolve(), (own / "ECI.DLL").resolve())
                (own / "ENG.SYN").unlink()
                self.assertEqual(eloquence.find_eci_dll(str(older)), str(older))


class Tuning(unittest.TestCase):
    def test_voice_switch_reapplies_speed_volume_and_shape(self):
        backend = eloquence.EloquenceBackend.__new__(eloquence.EloquenceBackend)
        backend._last = {"R": 110, "V": 65, "PO": 2}
        backend._volume = 65
        backend._shape = {"head_size": 55}
        backend._send = Mock()
        self.assertEqual(backend.select_voice(("Shelley",)), "Shelley")
        sent = [call.args for call in backend._send.call_args_list]
        self.assertEqual(sent, [("C", "2"), ("VP", "1 55"), ("R", "110"), ("V", "65")])
        self.assertIsNone(backend._last["PO"])

    def test_pitch_uses_helper_owned_voice_baseline(self):
        self.assertIn('voiceBase = eciGetVoiceParam(h, 0, 2)', eloquence.HOST_SCRIPT)
        self.assertIn('voiceBase + 3 * int.Parse(arg)', eloquence.HOST_SCRIPT)
        backend = eloquence.EloquenceBackend.__new__(eloquence.EloquenceBackend)
        backend._ensure_alive = Mock()
        backend._param = Mock()
        backend._send_request = Mock()
        backend.speak("Ready.", 0, 4)
        backend._param.assert_any_call("PO", 4)


class SampleRate(unittest.TestCase):
    def test_host_sets_rate_before_the_voice_and_reports_the_real_one(self):
        host = eloquence.HOST_SCRIPT
        self.assertLess(host.index("eciSetDefaultParam(5, rate)"), host.index("IntPtr h = eciNewEx(dialect)"))
        self.assertIn('Say("RATE "', host)

    def test_build_check_accepts_the_engines_own_rate(self):
        main = (ROOT / "src" / "kasa_sr" / "__main__.py").read_text()
        self.assertNotIn("hz != 22050", main)
        self.assertIn("hz * 1.5 <= samples <= hz * 12", main)
