"""Terminals: VS Code and Cursor output is read; Git Bash, PuTTY and the like are read with screen recognition."""
import unittest

from kasa_sr.core.models import AccessibleNode, Role
from kasa_sr.core.terminals import belongs_to_foreground, no_text_terminal, terminal_tip


class TestWhoseReportIsIt(unittest.TestCase):
    def test_electron_renderer_belongs_to_its_window(self):
        self.assertTrue(belongs_to_foreground("Code", "Code"))      # VS Code terminal output
        self.assertTrue(belongs_to_foreground("Cursor", "cursor"))
        self.assertTrue(belongs_to_foreground("chrome", "msedge"))  # a browser helper while a browser is in front

    def test_background_programs_stay_quiet(self):
        self.assertFalse(belongs_to_foreground("Code", "notepad"))
        self.assertFalse(belongs_to_foreground("msedgewebview2", "notepad"))  # a background widget
        self.assertFalse(belongs_to_foreground("", "Code"))


class TestNoTextTerminals(unittest.TestCase):
    def test_known_terminals(self):
        self.assertEqual(no_text_terminal("mintty"), "Git Bash")
        self.assertEqual(no_text_terminal("PuTTY"), "PuTTY")
        self.assertIsNone(no_text_terminal("WindowsTerminal"))  # has text: read directly
        self.assertIn("Windows Terminal", terminal_tip("mintty"))
        self.assertNotIn("Windows Terminal", terminal_tip("putty"))


class TestRuntimeFollowsTerminals(unittest.TestCase):
    def make(self):
        from kasa_sr.__main__ import KasaScreenReader
        from kasa_sr.platform_win.runtime import WindowsRuntime
        rt = WindowsRuntime(KasaScreenReader())
        self.spoken, self.toggles = [], []
        rt.sr.speech.speak = lambda text, **kw: self.spoken.append(text)

        def toggle():
            self.toggles.append("on")
            rt._ocr_watch_hwnd = 1234
            return ""
        rt._ocr_watch_toggle = toggle
        return rt

    def node(self, app):
        return AccessibleNode(runtime_id=app, name="", role=Role.WINDOW, app_name=app, window_title=app)

    def test_screen_recognition_follows_you_in_and_out(self):
        rt = self.make()
        rt._follow_no_text_terminal(self.node("mintty"))
        self.assertEqual(self.toggles, ["on"])
        self.assertIn("Git Bash", self.spoken[0])
        rt._follow_no_text_terminal(self.node("mintty"))  # still there: nothing more
        self.assertEqual(self.toggles, ["on"])
        rt._follow_no_text_terminal(self.node("notepad"))  # left: stops
        self.assertIsNone(rt._ocr_watch_hwnd)
        rt._follow_no_text_terminal(self.node("mintty"))  # back: on again, tip not repeated
        self.assertEqual(self.toggles, ["on", "on"])
        self.assertEqual(len(self.spoken), 1)

    def test_manual_reading_is_left_alone(self):
        rt = self.make()
        rt._ocr_watch_hwnd = 99  # you switched it on yourself (Kasa+Shift+O) in another program
        rt._follow_no_text_terminal(self.node("notepad"))
        self.assertEqual(rt._ocr_watch_hwnd, 99)

    def test_can_be_switched_off(self):
        rt = self.make()
        rt.sr.settings.auto_read_no_text_terminals = False
        rt._follow_no_text_terminal(self.node("putty"))
        self.assertEqual(self.toggles, [])


if __name__ == "__main__":
    unittest.main()


class ClassicConsoleText(unittest.TestCase):
    """The classic PowerShell and Command Prompt window: its text area often has no class name of its own."""

    def test_console_window_text_area_is_a_terminal(self):
        from kasa_sr.core.terminals import is_console_text
        self.assertTrue(is_console_text("", "ConsoleWindowClass", "document"))
        self.assertTrue(is_console_text("TermControl", "CASCADIA_HOSTING_WINDOW_CLASS", "document"))

    def test_windows_terminal_settings_boxes_are_not(self):
        from kasa_sr.core.terminals import is_console_text
        self.assertFalse(is_console_text("TextBox", "CASCADIA_HOSTING_WINDOW_CLASS", "edit"))
        self.assertFalse(is_console_text("", "ConsoleWindowClass", "button"))
        self.assertFalse(is_console_text("", "WindowsForms10.Window.8.app.0.141b42a_r6_ad1", "list item"))
