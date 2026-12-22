"""Low-vision pointer routing and updater recovery regressions."""
import hashlib
import io
import os
import unittest
from unittest.mock import Mock, patch

from kasa_sr.__main__ import KasaScreenReader
from kasa_sr.core import updater
from kasa_sr.core.models import AccessibleNode, Bounds, Role
from kasa_sr.platform_win.runtime import WindowsRuntime


class TestMagnifierSync(unittest.TestCase):
    def setUp(self):
        self.rt = WindowsRuntime(KasaScreenReader())
        self.rt._focus_node = Mock(return_value=AccessibleNode(runtime_id="save", role=Role.BUTTON, name="Save",
                                                              bounds=Bounds(10, 20, 30, 40)))
        self.rt._focus_state = Mock(return_value=(False, False))
        self.rt._braille_follow = Mock()
        self.rt._keyboard_focus_is_current = Mock(return_value=True)

    def test_offscreen_control_does_not_move_pointer_or_braille(self):
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=8), \
             patch("kasa_sr.platform_win.mouse.pointer_target_is_safe", return_value=False), \
             patch("kasa_sr.platform_win.mouse.move") as move:
            self.assertIn("not visible", self.rt._sync_view())
            move.assert_not_called()
            self.rt._braille_follow.assert_not_called()

    def test_pointer_failure_never_claims_success(self):
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=8), \
             patch("kasa_sr.platform_win.mouse.pointer_target_is_safe", return_value=True), \
             patch("kasa_sr.platform_win.mouse.move", return_value=False):
            self.assertIn("could not move", self.rt._sync_view())
            self.rt._braille_follow.assert_not_called()

    def test_visible_control_synchronizes_pointer_and_braille(self):
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=8), \
             patch("kasa_sr.platform_win.mouse.pointer_target_is_safe", return_value=True), \
             patch("kasa_sr.platform_win.mouse.move", return_value=True) as move, \
             patch("kasa_sr.platform_win.runtime._process_running", return_value=True):
            self.assertIn("Pointer moved", self.rt._sync_view())
            move.assert_called_once_with(25, 40)
            self.rt._braille_follow.assert_called_once()

    def test_startup_permission_failure_keeps_existing_preference(self):
        self.rt.sr.settings.start_at_sign_in = True
        self.rt._save_settings_soon = Mock()
        with patch("kasa_sr.platform_win.autostart.set_enabled", return_value=False):
            self.assertIn("previous startup setting", self.rt._start_at_sign_in_toggle())
        self.assertTrue(self.rt.sr.settings.start_at_sign_in)
        self.rt._save_settings_soon.assert_not_called()


class TestRangeRecovery(unittest.TestCase):
    def test_mismatched_resume_restarts_from_zero(self):
        body = b"abcd" * 50000
        info = updater.UpdateInfo("9.0.0", "https://example.invalid/k.exe", hashlib.sha256(body).hexdigest())
        calls = []

        class Response(io.BytesIO):
            def __init__(self, content, status, headers):
                super().__init__(content)
                self.status, self.headers = status, headers

        def opener(req, timeout):
            request_range = req.get_header("Range")
            calls.append(request_range)
            if len(calls) == 1:
                return Response(body[:65536], 200, {"Content-Length": str(len(body))})
            if len(calls) == 2:
                return Response(body[1:], 206, {"Content-Range": f"bytes 1-{len(body)-1}/{len(body)}"})
            return Response(body, 200, {"Content-Length": str(len(body))})

        with patch.object(updater.time, "sleep"):
            path = updater.download(info, opener=opener, attempts=3)
        try:
            with open(path, "rb") as file:
                self.assertEqual(file.read(), body)
            self.assertEqual(calls, [None, "bytes=65536-", None])
        finally:
            os.remove(path)
