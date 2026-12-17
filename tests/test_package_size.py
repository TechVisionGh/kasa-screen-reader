import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("check_package_size",
    Path(__file__).resolve().parents[1] / "scripts" / "check_package_size.py")
size = importlib.util.module_from_spec(spec)
spec.loader.exec_module(size)


class PackageSize(unittest.TestCase):
    def test_program_counts_nested_files_and_exact_budget(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "nested").mkdir()
            (root / "app.exe").write_bytes(b"a" * 5)
            (root / "nested" / "lib.dll").write_bytes(b"b" * 10)
            ok, total, top = size.check_package(root, 15, directory=True)
            self.assertTrue(ok)
            self.assertEqual(total, 15)
            self.assertEqual(top[0], ("nested/lib.dll", 10))
            self.assertFalse(size.check_package(root, 14, directory=True)[0])

    def test_installer_is_measured_alone_and_missing_empty_fail(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            asset = root / "setup.exe"
            self.assertFalse(size.check_package(root, 5, directory=True)[0])
            with self.assertRaises(FileNotFoundError):
                size.check_package(asset, 5, directory=False)
            asset.write_bytes(b"")
            self.assertFalse(size.check_package(asset, 5, directory=False)[0])
            asset.write_bytes(b"12345")
            (root / "unrelated.zip").write_bytes(b"12345678")
            self.assertTrue(size.check_package(asset, 5, directory=False)[0])
            self.assertFalse(size.check_package(asset, 4, directory=False)[0])
