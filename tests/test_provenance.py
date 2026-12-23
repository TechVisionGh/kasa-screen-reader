import json
import unittest
from pathlib import Path

from kasa_sr import __author__, __version__
from kasa_sr.core import provenance as p
from kasa_sr.core.kasa_menu import flatten, help_buttons, menu_entries


class ProvenanceTests(unittest.TestCase):
    def test_about_names_author_org_and_licence(self):
        text = p.about_text(__version__)
        self.assertIn("Benjamin Ofori", text)
        self.assertIn("Tech Vision GH", text)
        self.assertIn("MIT licence", text)
        self.assertIn(__version__, text)
        self.assertIn(p.PROJECT_URL, text)

    def test_fingerprint_is_stable_and_short(self):
        self.assertEqual(p.fingerprint("1.2.3", {"commit": "abc"}), p.fingerprint("1.2.3", {"commit": "abc"}))
        self.assertNotEqual(p.fingerprint("1.2.3", {"commit": "abc"}), p.fingerprint("1.2.4", {"commit": "abc"}))
        self.assertEqual(len(p.fingerprint("1.2.3", {})), 8)

    def test_canaries_are_in_the_shipped_package(self):
        init = (Path(p.__file__).resolve().parent.parent / "__init__.py").read_text(encoding="utf-8")
        self.assertTrue(p.canaries_present(init))
        self.assertFalse(p.canaries_present("some other program's code"))

    def test_build_stamp_handles_source_and_built(self):
        self.assertIn("source", p.build_stamp({}))
        self.assertIn("commit 1234567", p.build_stamp({"commit": "1234567abc", "built_at": "2026-12-23T00:00:00Z"}))

    def test_verify_source_matches_a_fresh_hash(self):
        pkg = Path(p.__file__).resolve().parent.parent
        info = {"source_hash": p.source_hash(pkg), "source_file_count": len(p._iter_source_files(pkg))}
        self.assertEqual(p.verify_source(info, pkg), "match")
        info["source_hash"] = "0" * 64
        self.assertEqual(p.verify_source(info, pkg), "modified")
        self.assertEqual(p.verify_source({}, pkg), "unknown")

    def test_about_is_in_the_menu(self):
        self.assertIn("about_kasa", flatten(menu_entries({})))
        self.assertIn("about_kasa", [command for _, command in help_buttons()])

    def test_author_constant_carries_the_name(self):
        self.assertIn("Ofori", __author__)


class VersionShortcutTests(unittest.TestCase):
    """The version key: once names the program in front, twice names Kasa itself."""

    def _runtime(self):
        import types
        from kasa_sr.platform_win.runtime import WindowsRuntime
        rt = WindowsRuntime.__new__(WindowsRuntime)
        return rt

    def test_double_press_reports_kasa(self):
        import kasa_sr.platform_win.runtime as R
        rt = self._runtime()
        times = iter([100.0, 100.2])  # two presses within half a second
        orig = R.time.monotonic
        R.time.monotonic = lambda: next(times)
        try:
            import kasa_sr.platform_win.system_tools as st
            st.program_version_words = lambda hwnd: "Some App, version 1.2."
            R.foreground_window = lambda: 1 if hasattr(R, "foreground_window") else 1
            first = rt._app_version()
            second = rt._app_version()
        finally:
            R.time.monotonic = orig
        self.assertIn("version", first)
        self.assertIn("Kasa Screen Reader", second)

    def test_kasa_version_names_the_current_version(self):
        from kasa_sr import __version__
        rt = self._runtime()
        self.assertEqual(rt._kasa_version(), f"Kasa Screen Reader, version {__version__}.")
