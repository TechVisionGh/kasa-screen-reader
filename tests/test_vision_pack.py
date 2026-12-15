import hashlib
import io
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from kasa_sr.vision_comm import vision_pack
from kasa_sr.vision_comm.vision_pack import PackFile

REAL_PINS = vision_pack.FILES_X64


def _wheel(files: dict) -> bytes:
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        for name, body in files.items():
            archive.writestr(name, body)
    return data.getvalue()


class TestVisionPack(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        patcher = patch.dict(os.environ, {"KASA_ADDONS_DIR": self.temp.name})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(setattr, vision_pack, "_activated", False)
        vision_pack._activated = False
        bodies = {
            "numpy": _wheel({"numpy/__init__.py": "", "numpy-2.5.5.dist-info/METADATA": "x",
                             "numpy-2.5.5.data/scripts/f2py": "skipped"}),
            "OpenCV": _wheel({"cv2/__init__.py": "", "../escape.txt": "bad", "/absolute.txt": "bad",
                              "C:/drive.txt": "bad"}),
            "ONNX Runtime": _wheel({"onnxruntime/__init__.py": "", "onnxruntime/capi/x.dll": "dll"}),
            "tokenizers": _wheel({"tokenizers/__init__.py": ""}),
            "encoder_model_quantized.onnx": b"encoder",
            "decoder_model_quantized.onnx": b"decoder",
            "tokenizer.json": b"{}",
        }
        self.bodies = bodies
        self.files = tuple(
            PackFile(name, f"https://example.invalid/{index}", hashlib.sha256(body).hexdigest(), len(body),
                     "model" if name in vision_pack.MODEL_FILES else "wheel")
            for index, (name, body) in enumerate(bodies.items()))
        patcher = patch.object(vision_pack, "FILES_X64", self.files)
        patcher.start()
        self.addCleanup(patcher.stop)

    def downloader(self, item):
        fd, path = tempfile.mkstemp(dir=self.temp.name)
        with os.fdopen(fd, "wb") as out:
            out.write(self.bodies[item.name])
        return path

    def test_install_unpacks_verified_files_and_activates(self):
        self.assertFalse(vision_pack.installed())
        said = []
        vision_pack.install(progress=said.append, downloader=self.downloader)
        self.assertTrue(vision_pack.installed())
        site = vision_pack.site_dir()
        self.assertTrue((site / "onnxruntime" / "capi" / "x.dll").is_file())
        self.assertFalse((site / "numpy-2.5.5.data").exists())
        self.assertFalse((Path(self.temp.name) / "escape.txt").exists())
        self.assertFalse(any(p.name in ("absolute.txt", "drive.txt") for p in site.rglob("*")))
        self.assertEqual(vision_pack.handwriting_model_dir(), vision_pack.model_dir())
        self.assertEqual(said[-1], "The vision pack is ready.")
        self.assertEqual([p.name for p in Path(self.temp.name).iterdir()], [vision_pack.PACK_SET])
        try:
            self.assertTrue(vision_pack.activate())
            self.assertEqual(sys.path[0], str(site))
        finally:
            if str(site) in sys.path:
                sys.path.remove(str(site))

    def test_bad_fingerprint_installs_nothing(self):
        self.bodies["tokenizer.json"] = b"tampered"
        with self.assertRaises(ValueError):
            vision_pack.install(downloader=self.downloader)
        self.assertFalse(vision_pack.installed())
        self.assertEqual(list(Path(self.temp.name).iterdir()), [])

    def test_cancel_stops_before_anything_is_ready(self):
        with self.assertRaises(vision_pack.PackCanceled):
            vision_pack.install(canceled=lambda: True, downloader=self.downloader)
        self.assertFalse(vision_pack.installed())

    def test_older_pack_sets_are_replaced(self):
        old = Path(self.temp.name) / "vision-0-cp311"
        old.mkdir()
        vision_pack.install(downloader=self.downloader)
        self.assertFalse(old.exists())

    def test_pinned_files_are_https_and_fingerprinted(self):
        for item in REAL_PINS:
            self.assertTrue(item.url.startswith("https://"), item.url)
            self.assertRegex(item.sha256, r"\A[0-9a-f]{64}\Z")
        self.assertEqual(set(vision_pack.MODEL_FILES),
                         {"encoder_model_quantized.onnx", "decoder_model_quantized.onnx", "tokenizer.json"})
        self.assertLess(sum(item.size for item in REAL_PINS) / 1e6, 200)


class TestVisionPackBuild(unittest.TestCase):
    def test_build_ships_the_dlls_and_modules_the_pack_needs(self):
        root = Path(__file__).resolve().parent.parent
        script = (root / "scripts" / "build_windows.ps1").read_text(encoding="utf-8")
        for dll in ("python3.dll", "msvcp140.dll", "msvcp140_1.dll", "vcruntime140_1.dll"):
            self.assertIn(f'"{dll}"' if dll != "python3.dll" else '"python3.dll"', script)
        for module in ("numpy", "cv2", "onnxruntime", "tokenizers"):
            self.assertIn(f'"--exclude-module", "{module}"', script)
        listed = [line.strip() for line in (root / "packaging" / "vision_pack_stdlib.txt").read_text().splitlines()
                  if line.strip() and not line.startswith("#")]
        self.assertTrue({"ctypes", "pickle", "json", "importlib.metadata", "uuid"} <= set(listed))
        self.assertEqual(len(listed), len(set(listed)))


if __name__ == "__main__":
    unittest.main()
