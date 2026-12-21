import ctypes
from ctypes import wintypes
import subprocess
import unittest
from unittest.mock import Mock, patch

from kasa_sr.platform_win.keyboard_hook import Win32KeyboardHook
from kasa_sr.platform_win import offline_dictation as od


class TestGuardedTyping(unittest.TestCase):
    def hook(self):
        hook = Win32KeyboardHook.__new__(Win32KeyboardHook)
        hook.ctypes, hook.wintypes = ctypes, wintypes
        hook.u32 = Mock()
        hook.u32.SendInput.side_effect = lambda count, events, size: count
        return hook

    def test_guard_checks_between_batches_and_stops(self):
        hook = self.hook()
        guard = Mock(side_effect=[True, False])
        self.assertFalse(hook.send_text("a" * 250, guard=guard))
        self.assertEqual(hook.u32.SendInput.call_count, 1)

    def test_no_retry_after_partial_input(self):
        hook = self.hook()
        hook.u32.SendInput.side_effect = None
        hook.u32.SendInput.return_value = 2
        self.assertFalse(hook.send_text("a" * 250))
        self.assertEqual(hook.u32.SendInput.call_count, 1)

    def test_no_input_when_guard_already_invalid(self):
        hook = self.hook()
        self.assertFalse(hook.send_text("hello", guard=lambda: False))
        hook.u32.SendInput.assert_not_called()

    def test_recognizer_process_exit_is_recoverable(self):
        with patch.object(od, "microphone_block", return_value=None), patch.object(od, "NATURAL_LISTEN", False), patch.object(od, "_listen_cancellable", side_effect=subprocess.CalledProcessError(1, "ps")):
            with self.assertRaises(od.RecognitionUnavailable) as err:
                od.listen("", command=True, canceled=lambda: False)
        self.assertEqual(err.exception.stage, "recognizer-response")
