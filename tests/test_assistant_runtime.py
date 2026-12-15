import os
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from kasa_sr.platform_win.runtime import ASSISTANT_DONE, WindowsRuntime


def runtime():
    rt = WindowsRuntime.__new__(WindowsRuntime)
    rt.log = Mock()
    rt._alog = Mock()
    rt.say = Mock()
    rt.hook = Mock()
    rt.hook.send_text.return_value = True
    rt.sr = SimpleNamespace(input_manager=SimpleNamespace(_handlers={}))
    return rt


class TestAssistantRuntime(unittest.TestCase):
    def test_kasa_command_runs_after_the_conversation_and_says_its_answer(self):
        rt = runtime()
        handler = Mock(return_value="Clipboard history is empty.")
        rt.sr.input_manager._handlers["clipboard_history"] = handler
        self.assertEqual(rt._assistant_more("What did I copy?"), ASSISTANT_DONE)
        handler.assert_not_called()  # not while the microphone may still be open
        time.sleep(0.6)
        handler.assert_called_once()
        rt.say.assert_called_once()

    def test_typing_refuses_protected_fields_and_needs_a_text_box(self):
        rt = runtime()
        rt._focus_state = lambda: (True, True)
        self.assertIn("password", rt._assistant_type("secret"))
        rt.hook.send_text.assert_not_called()
        rt._focus_state = lambda: (False, False)
        self.assertIn("text box", rt._assistant_type("hello"))
        rt._focus_state = lambda: (False, True)
        self.assertEqual(rt._assistant_type("hello there"), "Typed 2 words.")
        rt.hook.send_text.assert_called_once_with("hello there")

    def test_opens_an_app_by_name_through_the_start_menu(self):
        rt = runtime()
        rt._start_apps = lambda: [("WhatsApp", "5319275A.WhatsAppDesktop!App"), ("Microsoft Word", "Word.exe")]
        with patch("subprocess.Popen") as popen:
            self.assertEqual(rt._assistant_open_named("whatsapp"), "Opening WhatsApp.")
        self.assertTrue(popen.call_args[0][0][1].endswith("5319275A.WhatsAppDesktop!App"))

    def test_finds_your_file_and_never_starts_programs(self):
        rt = runtime()
        rt._start_apps = lambda: []
        with tempfile.TemporaryDirectory() as home:
            docs = Path(home) / "Documents" / "School"
            docs.mkdir(parents=True)
            (docs / "Budget 2026.xlsx").write_text("x")
            (Path(home) / "Downloads").mkdir()
            (Path(home) / "Downloads" / "free music.exe").write_text("x")
            with patch.object(Path, "home", return_value=Path(home)), patch.dict(os.environ, {"OneDrive": ""}):
                opened = []
                with patch("os.startfile", opened.append, create=True):
                    self.assertEqual(rt._assistant_open_named("budget 2026"), "Opening Budget 2026.xlsx.")
                    self.assertIn("program file", rt._assistant_open_named("free music"))
                self.assertEqual([Path(p).name for p in opened], ["Budget 2026.xlsx"])
                self.assertIn("couldn't find", rt._assistant_open_named("tax return"))

    def test_asks_when_several_things_match(self):
        rt = runtime()
        rt._start_apps = lambda: []
        rt._personal_files = lambda: [("report", "/a/report.docx"), ("report", "/b/report.pdf")]
        rt._ask_user = Mock(return_value="Cancel")
        self.assertEqual(rt._assistant_open_named("report"), "")
        labels = rt._ask_user.call_args.kwargs["choices"]
        self.assertEqual(labels[-1], "Cancel")
        self.assertEqual(len(labels), 3)


if __name__ == "__main__":
    unittest.main()
