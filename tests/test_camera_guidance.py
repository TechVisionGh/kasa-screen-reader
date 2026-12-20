"""15 December: the camera took the picture before the page was placed. Now it guides, and captures on request."""
import unittest

from kasa_sr.vision_comm.read_paper import page_guidance


class TestCameraGuidance(unittest.TestCase):
    def test_no_page(self):
        self.assertIn("No page seen", page_guidance(None, 1920, 1080, 100))

    def test_cut_off_side_is_named(self):
        self.assertEqual(page_guidance((0, 200, 900, 700), 1920, 1080, 100),
                         "The page is cut off at the left. Move it toward the middle.")

    def test_too_close(self):
        self.assertIn("fills the view", page_guidance((0, 0, 1920, 1080), 1920, 1080, 100))

    def test_small_page(self):
        self.assertIn("small", page_guidance((800, 400, 300, 200), 1920, 1080, 100))

    def test_blurry(self):
        self.assertIn("Hold steady", page_guidance((400, 150, 1100, 800), 1920, 1080, 10))

    def test_ready(self):
        self.assertEqual(page_guidance((400, 150, 1100, 800), 1920, 1080, 100), "Page in view. Ready to capture.")


try:
    import cv2
    import numpy as np
except ImportError:  # the vision pack is downloaded on demand; CI may not have it
    cv2 = None


@unittest.skipIf(cv2 is None, "OpenCV not installed")
class TestFindPage(unittest.TestCase):
    def frame(self, box=None, base=60):
        f = np.full((1080, 1920, 3), base, np.uint8)
        if box:
            cv2.rectangle(f, box[:2], box[2:], (240, 240, 240), -1)
        return f

    def test_page_in_the_middle(self):
        from kasa_sr.vision_comm.read_paper import find_page
        x, y, w, h = find_page(self.frame((500, 150, 1400, 950)))
        self.assertLess(abs(x - 500), 20)
        self.assertLess(abs(w - 900), 30)

    def test_page_off_the_left_edge(self):
        from kasa_sr.vision_comm.read_paper import find_page
        self.assertEqual(find_page(self.frame((0, 150, 900, 950)))[0], 0)

    def test_empty_desk_and_noise(self):
        from kasa_sr.vision_comm.read_paper import find_page
        self.assertIsNone(find_page(self.frame()))
        noisy = self.frame() + np.random.default_rng(1).integers(0, 30, (1080, 1920, 3), dtype=np.uint8)
        self.assertIsNone(find_page(noisy))


if __name__ == "__main__":
    unittest.main()


class TestFullScreenCameraBox(unittest.TestCase):
    def script(self):
        import io
        from types import SimpleNamespace
        from unittest.mock import Mock, patch
        from kasa_sr.platform_win.runtime import WindowsRuntime
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.sr = SimpleNamespace(speech=Mock())
        rt.say, rt.log, rt._bring_to_front, rt._front_hwnd = Mock(), Mock(), Mock(), Mock()
        seen = {}

        import base64
        from kasa_sr.platform_win import ps_spare
        ps_spare.SPARE = None

        class Stdin:
            def write(self, b):
                if b.strip():
                    seen["script"] = base64.b64decode(b.strip()).decode("utf-8")
            def flush(self):
                pass
            def close(self):
                pass

        def popen(args, **kw):
            if args[-1] != ps_spare.BOOT:
                seen["script"] = args[-1]
            return SimpleNamespace(stdout=io.BytesIO(b"TEXT Capture\n"), stderr=None, returncode=0, stdin=Stdin(),
                                   wait=lambda timeout=None: 0, kill=lambda: None, poll=lambda: None)
        with patch("subprocess.Popen", popen), patch("ctypes.windll", create=True):
            answer = rt._ask_user("Camera on", "Kasa camera", choices=["Capture", "Cancel"],
                                  preview=r"C:\Temp\kasa-camera-1.jpg", restore=False)
            import time
            time.sleep(0.2)  # the spare started in the background is a fake too: drop it
        ps_spare.SPARE = None
        return answer, seen["script"]

    def test_box_is_full_screen_with_the_live_picture(self):
        answer, script = self.script()
        self.assertEqual(answer, "Capture")
        self.assertIn("$f.WindowState='Maximized'", script)
        self.assertIn("PictureBox", script)
        self.assertIn("kasa-camera-1.jpg", script)
        self.assertNotIn("$f.AcceptButton=$ok", script)  # Enter goes to the list's own handler

    @unittest.skipUnless(__import__("sys").platform == "win32", "PowerShell syntax check runs on Windows")
    def test_script_parses_in_powershell(self):
        import subprocess
        _, script = self.script()
        check = subprocess.run(["powershell", "-NoProfile", "-Command",
                                "$e=$null; [void][Management.Automation.PSParser]::Tokenize($env:KASA_S,[ref]$e); "
                                "if ($e.Count) { $e | % { $_.Message }; exit 1 }"],
                               env={**__import__("os").environ, "KASA_S": script}, capture_output=True, text=True)
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)


class TestBoxAndSystemPrompts(unittest.TestCase):
    def test_windows_prompts_are_not_covered_by_the_box(self):
        from kasa_sr.core.dialog_focus import outside_box
        self.assertFalse(outside_box("Kasa camera", "", "ShellExperienceHost"))
        self.assertTrue(outside_box("Kasa camera", "Google Chrome", "chrome"))


class TestScanOpensInNotepad(unittest.TestCase):
    def test_scan_is_saved_and_opened(self):
        import os
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from unittest.mock import Mock, patch
        from kasa_sr.platform_win.runtime import WindowsRuntime
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.say, rt.log, rt._say_all_pieces = Mock(), Mock(), Mock()
        with tempfile.TemporaryDirectory() as home, \
                patch("pathlib.Path.home", return_value=Path(home)), \
                patch("subprocess.Popen") as popen, \
                patch("kasa_sr.platform_win.uia_adapter.foreground_process_id", return_value=1), \
                patch("kasa_sr.platform_win.uia_adapter.process_name", return_value="notepad"), \
                patch("time.sleep"):
            rt._open_scan(["Line one", "Line two"], 0)
            files = list((Path(home) / "Documents" / "Kasa Scans").glob("Scan *.txt"))
            self.assertEqual(len(files), 1)
            self.assertEqual(files[0].read_bytes().decode("utf-8-sig"), "Line one\r\nLine two")
            self.assertEqual(popen.call_args[0][0][0], "notepad.exe")
        rt._say_all_pieces.assert_called_once()


@unittest.skipUnless(__import__("sys").platform == "win32", "shows a real window on Windows")
class TestCameraBoxShowsFullScreen(unittest.TestCase):
    def test_form_opens_maximized(self):
        import subprocess
        script = TestFullScreenCameraBox().script()[1]
        shown = "$f.Add_Shown({$f.Activate(); $t.Focus()});"
        self.assertIn(shown, script)
        script = script.replace(shown, "$f.Add_Shown({[Console]::Out.WriteLine('STATE ' + $f.WindowState); "
                                       "$f.Close()});")
        out = subprocess.run(["powershell", "-NoProfile", "-STA", "-Command", script], capture_output=True,
                             text=True, timeout=60)
        self.assertIn("STATE Maximized", out.stdout, out.stderr)
