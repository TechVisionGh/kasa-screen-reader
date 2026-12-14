"""Exercise chat closing without a WhatsApp UIA monitor."""
import unittest
from unittest.mock import Mock

from kasa_sr.apps.wa_actions import close_chat
from kasa_sr.platform_win.runtime import WindowsRuntime


class TestCloseChat(unittest.TestCase):
    def test_waits_until_control_is_released(self):
        escape = Mock()
        wait = Mock(side_effect=lambda delay: escape.called)
        close_chat(lambda: True, Mock(side_effect=[True, True, False]), escape, lambda: False, lambda: False, wait)
        self.assertEqual(wait.call_count, 2)
        escape.assert_called_once()

    def test_never_sends_escape_to_another_window(self):
        escape = Mock()
        close_chat(Mock(side_effect=[True, False]), Mock(side_effect=[True, False]),
                   escape, lambda: False, lambda: False, Mock(return_value=False))
        escape.assert_not_called()

    def test_retries_from_a_message_only_if_focus_stays_in_the_chat(self):
        for remains_focused in (False, True):
            with self.subTest(remains_focused=remains_focused):
                escape = Mock()
                close_chat(lambda: True, lambda: False, escape, lambda: True, lambda: remains_focused,
                           Mock(return_value=False))
                self.assertEqual(escape.call_count, 2 if remains_focused else 1)

    def test_restart_hotkey_does_not_require_application_focus(self):
        runtime = WindowsRuntime.__new__(WindowsRuntime)
        runtime._keyboard_focus_is_current = Mock(return_value=False)
        self.assertEqual(runtime._intercept_key(0x4B, {"Ctrl", "Alt"}), "restart:shortcut")
        runtime._keyboard_focus_is_current.assert_not_called()
