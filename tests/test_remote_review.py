"""Remote desktop snapshots are readable but never native controls."""
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
from kasa_sr.vision_comm.remote_review import remote_client_name
from kasa_sr.vision_comm.windows_ocr import OcrLine
from kasa_sr.core.models import AccessibleNode, Role
from test_profile_application_keys import runtime


class RemoteClientTests(unittest.TestCase):
    def test_executable_names_only(self):
        self.assertEqual(remote_client_name(r"C:\\Windows\\System32\\MSTSC.EXE"), "Remote Desktop")
        self.assertEqual(remote_client_name("wfica32"), "Citrix")
        self.assertEqual(remote_client_name("vmware-view.exe"), "Horizon")
        self.assertEqual(remote_client_name("Remote Desktop settings"), "")
        self.assertEqual(remote_client_name("mstsc-helper.exe"), "")

    def make(self):
        rt = runtime("classic", AccessibleNode("1", "Remote surface", Role.REGION, "mstsc"))
        rt._get_ocr = Mock()
        rt._get_ocr.return_value.recognize.return_value = [OcrLine("Account summary", 0, 0, 10, 10)]
        return rt

    @patch("kasa_sr.platform_win.uia_adapter.process_name", return_value="mstsc")
    @patch("kasa_sr.vision_comm.windows_ocr.foreground_window_rect", return_value=(10,0,0,100,100))
    def test_remote_window_scan_does_not_expose_click(self, rect, proc):
        rt = self.make()
        rt._ocr_review()
        self.assertIsNone(rt.buffer.current.handle)
        self.assertEqual(rt._ocr_capture, (None, None))
        self.assertIn("read only", rt.say.call_args.args[0])
        self.assertNotIn("Enter to click", rt.say.call_args.args[0])

    @patch("kasa_sr.platform_win.uia_adapter.process_name", return_value="wfica32")
    @patch("kasa_sr.vision_comm.windows_ocr.foreground_window_rect", return_value=(10,0,0,100,100))
    def test_remote_focus_change_discards_capture(self, rect, proc):
        rt = self.make()
        original = rt.buffer
        rt._uia_reader = SimpleNamespace(focus_event_count=1)
        def recognize(*args):
            rt._uia_reader.focus_event_count += 1
            return [OcrLine("stale", 0, 0, 10, 10)]
        rt._get_ocr.return_value.recognize.side_effect = recognize
        self.assertIn("changed", rt._capture_ocr_review())
        self.assertIs(rt.buffer, original)

    @patch("kasa_sr.platform_win.uia_adapter.process_name", return_value="mstsc")
    @patch("kasa_sr.vision_comm.windows_ocr.foreground_window_rect", return_value=(10,0,0,100,100))
    def test_switching_window_releases_keyboard_capture(self, rect, proc):
        rt = self.make()
        rt._capture_ocr_review()
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=11):
            self.assertEqual(rt._keyboard_mode(), "app")
