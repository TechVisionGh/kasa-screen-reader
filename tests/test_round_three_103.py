"""Final planned source-stabilization round: Braille, release identity and packaging."""
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from kasa_sr.__main__ import KasaScreenReader
from kasa_sr.core import updater
from kasa_sr.core.braille_keys import braille_action
from kasa_sr.core.braille_view import BrailleView
from kasa_sr.platform_win.runtime import WindowsRuntime

ROOT = Path(__file__).resolve().parents[1]


class BrailleTests(unittest.TestCase):
    def test_ambiguous_router_chord_does_not_activate(self):
        for keys, routers in ((["dot1"], [0]), ([], [0, 1]), ([], [-1]), (["dot9"], [])):
            self.assertEqual(braille_action(keys, routers), ("none", None))

    def test_stale_window_output_does_not_reach_display(self):
        rt = WindowsRuntime(KasaScreenReader())
        rt._braille_display, rt._braille_view = Mock(), BrailleView()
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=11):
            rt._deliver_braille(rt._braille_display, rt._braille_view, "old", None, (10, None, None))
        rt._braille_display.write.assert_not_called()

    def test_native_route_never_reads_previous_window(self):
        rt = WindowsRuntime(KasaScreenReader())
        rt._braille_display, rt._braille_view = Mock(), BrailleView()
        rt.say = Mock()
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10):
            rt._deliver_braille(rt._braille_display, rt._braille_view, "old", None, (10, None, None))
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=11):
            rt._braille_keys([], [0])
        rt.say.assert_not_called()


class LowVisionTests(unittest.TestCase):
    def test_curtain_keeps_retry_available_if_restoration_fails(self):
        from kasa_sr.platform_win import system_tools
        from types import SimpleNamespace
        mag = Mock()
        mag.MagSetFullscreenColorEffect.side_effect = [False, True]
        curtain = system_tools.ScreenCurtain()
        curtain.on = True
        with patch.object(system_tools.ctypes, "windll", SimpleNamespace(magnification=mag), create=True):
            self.assertIn("did not confirm", curtain.toggle())
            self.assertTrue(curtain.on)
            mag.MagUninitialize.assert_not_called()
            self.assertIn("off", curtain.toggle())
        self.assertFalse(curtain.on)
        mag.MagUninitialize.assert_called_once()


class ReleaseTests(unittest.TestCase):
    def test_only_version_matched_official_release_accepted(self):
        v = "0.55.103"
        url = f"https://github.com/{updater.REPO}/releases/download/v{v}/KasaSetup-{v}-x64.exe"
        valid = updater.UpdateInfo(v, url, "a" * 64)
        self.assertTrue(updater.official_release(valid))
        for bad in (url.replace("github.com", "example.invalid"), url.replace("v0.55.103", "v0.55.102"), url + "?redirect=1", url.replace("https:", "http:")):
            self.assertFalse(updater.official_release(updater.UpdateInfo(v, bad, "a" * 64)))

    def test_release_staging_does_not_modify_source(self):
        spec = importlib.util.spec_from_file_location("protect_release", ROOT / "scripts/protect_release.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as d:
            source, stage = Path(d) / "src", Path(d) / "stage"
            source.mkdir()
            (source / "module.py").write_text("x = 1")
            (source / "__pycache__").mkdir()
            module.stage_release(source, stage)
            (stage / "module.py").unlink()
            self.assertEqual((source / "module.py").read_text(), "x = 1")
            self.assertFalse((stage / "__pycache__").exists())

    def test_protection_gates_before_windows_publishing(self):
        script = (ROOT / "scripts/build_windows.ps1").read_text()
        self.assertIn('scripts/protect_release.py', script)
        self.assertIn('Protected-source regression tests failed', script)
        self.assertIn('--protection-self-test', script)
        self.assertLess(script.index('--protection-self-test'), script.index('if (-not $SkipInstaller)'))
