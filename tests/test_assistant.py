import unittest
from dataclasses import replace
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock, patch

from kasa_sr.platform_win.runtime import WindowsRuntime
from kasa_sr.speech.assistant import EditTarget, command_for, confirmed


class TestAssistant(unittest.TestCase):
    def test_only_bounded_local_commands_and_clear_affirmation(self):
        self.assertEqual(command_for("Chat with this person."), "message")
        self.assertEqual(command_for("Type a command for me."), "dictate")
        self.assertEqual(command_for("Read paper"), "paper")
        self.assertEqual(command_for("Run the command I gave you"), "unknown")
        self.assertTrue(confirmed("Yes", 0.9))
        self.assertFalse(confirmed("yes", 0.6))
        self.assertFalse(confirmed("yes no", 0.99))

    def test_send_requires_unmodified_chat_control_text_and_input(self):
        expected = EditTarget(1, "composer", 100, "Hello", "Ama")
        self.assertTrue(expected.matches(expected))
        for change in ({"hwnd": 2}, {"control": "search"}, {"activity": 101},
                       {"draft": "Hello again"}, {"chat": "Yaw"}):
            self.assertFalse(expected.matches(replace(expected, **change)))
        self.assertTrue(expected.same_editor(replace(expected, draft="Different text")))
        self.assertFalse(expected.same_editor(replace(expected, chat="Yaw")))

    def test_stale_tab_request_is_not_announced(self):
        runtime = WindowsRuntime.__new__(WindowsRuntime)
        runtime._tab_request = ("new tab", "Tab B", "focus-b")
        runtime._stop = Event()
        runtime.say = Mock()
        runtime._after_tab_key(("tab closed", "Tab A", "focus-a"))
        runtime.say.assert_not_called()

    def test_camera_releases_device_if_unavailable(self):
        camera = Mock()
        camera.isOpened.return_value = False
        cv2 = SimpleNamespace(VideoCapture=Mock(return_value=camera), CAP_DSHOW=0, error=ValueError)
        from kasa_sr.vision_comm.read_paper import capture_page_png
        with patch.dict("sys.modules", cv2=cv2), self.assertRaises(RuntimeError):
            capture_page_png(1600)
        camera.release.assert_called_once()


    def test_powershell_helpers_parse_on_windows(self):
        import base64
        import subprocess
        import sys
        from kasa_sr.platform_win.local_voice import _SCRIPT
        from kasa_sr.vision_comm.windows_ocr import OCR_SCRIPT

        if sys.platform != "win32":
            self.skipTest("Windows PowerShell is required to parse the microphone and OCR scripts")
        parser = (
            "$source = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String([Console]::ReadLine())); "
            "$tokens = $null; $errors = $null; "
            "[System.Management.Automation.Language.Parser]::ParseInput($source, [ref]$tokens, [ref]$errors) "
            "| Out-Null; if ($errors.Count -gt 0) { $errors | Out-String | Write-Error; exit 1 }"
        )
        for script in (_SCRIPT, OCR_SCRIPT):
            checked = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", parser],
                                     input=base64.b64encode(script.encode("utf-8")) + b"\n",
                                     capture_output=True, timeout=20)
            self.assertEqual(checked.returncode, 0, checked.stderr.decode(errors="replace"))

    def test_confirmed_send_rechecks_live_draft_and_recipient(self):
        from queue import Queue
        from time import monotonic
        from kasa_sr.core.models import AccessibleNode, Role

        runtime = WindowsRuntime.__new__(WindowsRuntime)
        runtime._assistant_cancel = Event()
        runtime._focus_state = lambda: (False, True)
        runtime.chat = SimpleNamespace(title="Ama")
        runtime.hook = Mock()
        runtime.log = Mock()
        node = AccessibleNode("composer", "Type a message", Role.EDIT, app_name="WhatsApp")
        element = SimpleNamespace(CurrentHasKeyboardFocus=True, CurrentIsPassword=False)
        reader = Mock()
        reader.focused_element.return_value = element
        reader.element_to_node.return_value = node
        reader.edit_text.return_value = "Hello"
        target = EditTarget(1, "composer", 100, "Hello", "Ama")

        def send():
            reply = Queue()
            with patch("kasa_sr.platform_win.voice_input.input_tick", return_value=100), \
                    patch("kasa_sr.platform_win.winevents.foreground_window", return_value=1):
                runtime._assistant_edit_now(reader, "send", "message", target, "", reply, monotonic() + 1)
            return reply.get_nowait()

        runtime.chat.title = "Yaw"
        self.assertIsNone(send())
        runtime.chat.title = "Ama"
        reader.edit_text.return_value = "Changed draft"
        self.assertIsNone(send())
        runtime.hook.send_key.assert_not_called()
        reader.edit_text.return_value = "Hello"
        self.assertTrue(send())
        runtime.hook.send_key.assert_called_once_with(13)
