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


class TestWhatsAppVoiceSend(unittest.TestCase):
    def setUp(self):
        from queue import Queue
        from kasa_sr.apps.whatsapp import WhatsAppMonitor

        self.rt = runtime()
        self.rt._assistant_wake_canceled = Mock(return_value=False)
        self.rt.hook.last_input_tick.return_value = 100
        self.rt.hook.u32.GetAsyncKeyState.return_value = 0
        self.monitor = WhatsAppMonitor(Mock(), Mock(), Mock(), lambda: "WhatsApp",
                                       lambda: True, Mock(), foreground_window=lambda: 12)
        self.identity = (12, 0, (1,), (2,), "Work group")
        self.monitor._composer_snapshot = Mock(side_effect=[
            (self.identity, ""), (self.identity, ""), (self.identity, "Hello there"),
            (self.identity, "Hello there"),
        ])

        def step(canceled, action=None, expected=None):
            reply = Queue()
            self.monitor._composer_step_now(time.monotonic() + 1, canceled, action, expected, reply)
            return reply.get_nowait()

        self.monitor.composer_step = step
        self.rt.chat = self.monitor

    def test_sends_only_after_spoken_confirmation(self):
        listen = Mock(side_effect=["Hello there", "Send message."])
        result = self.rt._assistant_send_whatsapp(listen)
        self.rt.hook.send_text.assert_called_once_with("Hello there")
        self.rt.hook.send_key.assert_called_once_with(13)
        self.assertIn("Work group", listen.call_args.args[0])
        self.assertIn("verified", result)

    def test_changed_draft_or_recipient_blocks_send(self):
        for last in ((self.identity, "Changed text"), (self.identity[:-1] + ("Different group",), "Hello there")):
            with self.subTest(last=last):
                self.monitor._composer_snapshot.side_effect = [
                    (self.identity, ""), (self.identity, ""), (self.identity, "Hello there"), last,
                ]
                self.assertIn("No message sent", self.rt._assistant_send_whatsapp(
                    Mock(side_effect=["Hello there", "send message"])))
        self.rt.hook.send_key.assert_not_called()

    def test_cancel_leaves_draft_in_composer(self):
        result = self.rt._assistant_send_whatsapp(Mock(side_effect=["Hello there", "cancel"]))
        self.assertIn("No message sent", result)
        self.rt.hook.send_text.assert_called_once()
        self.rt.hook.send_key.assert_not_called()

    def test_other_keyboard_or_mouse_input_cancels_confirmation(self):
        def listen(prompt, **kwargs):
            if kwargs.get("confirm"):
                self.rt.hook.last_input_tick.return_value = 101
                return "send message"
            return "Hello there"

        self.assertIn("No message sent", self.rt._assistant_send_whatsapp(listen))
        self.rt.hook.send_key.assert_not_called()
