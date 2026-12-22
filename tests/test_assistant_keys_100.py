"""Regressions for silent follow-up, failed recognizer launch and held modifier keys."""
import unittest
from unittest.mock import Mock, patch
from kasa_sr.__main__ import KasaScreenReader
from kasa_sr.platform_win.runtime import WindowsRuntime
from kasa_sr.platform_win import offline_dictation as od
from kasa_sr.platform_win.keyboard_hook import ChordTracker, VK_CAPITAL, VK_INSERT


class AssistantAndKeys(unittest.TestCase):
    def test_idle_after_answer_returns_to_wake_without_extra_prompt(self):
        rt = WindowsRuntime(KasaScreenReader())
        rt.sr.settings.assistant_wake_phrase = True
        rt._assistant_wake_canceled = Mock(return_value=False)
        rt._assistant_do_request = Mock(return_value="It is five.")
        rt.say, rt.log = Mock(), Mock()
        listen = Mock(side_effect=["what time is it", ""])
        with patch.object(od, "MIC_PROBLEM", ""):
            rt._assistant_conversation(listen)
        self.assertEqual(listen.call_count, 2)
        rt.say.assert_not_called()

    def test_recognizer_launch_error_becomes_recoverable(self):
        with patch.object(od, "NATURAL_LISTEN", False), patch.object(od, "microphone_block", return_value=None), patch.object(od.subprocess, "run", side_effect=OSError("private path")):
            with self.assertRaises(od.RecognitionUnavailable) as result:
                od.listen("")
        self.assertEqual(result.exception.stage, "recognizer-response")

    def test_mic_log_excludes_private_device_name(self):
        log = Mock()
        with patch.object(od, "LOG", log), patch.object(od, "MIC_FAILED_AT", 0), patch.object(od, "MIC_PROBLEM", ""), patch("kasa_sr.platform_win.microphone_check.diagnose", return_value="Private device name"):
            od.note_mic_failure(OSError("private path"))
        self.assertNotIn("private", log.call_args.args[0].lower())

    def test_overlapping_modifiers_keep_remaining_key_active(self):
        tracker = ChordTracker(lambda gesture: gesture == "kasa+f1")
        tracker.on_key(VK_CAPITAL, True, now=1)
        tracker.on_key(VK_INSERT, True, now=1.1)
        self.assertEqual(tracker.on_key(VK_CAPITAL, False, now=1.2), (True, None, None))
        self.assertEqual(tracker.kasa_down, VK_INSERT)
        self.assertEqual(tracker.on_key(0x70, True, now=1.3)[:2], (True, "kasa+f1"))
        self.assertEqual(tracker.on_key(VK_INSERT, False, now=1.4), (True, None, None))
        self.assertIsNone(tracker.kasa_down)

    def test_profile_change_retires_held_modifier_until_release(self):
        tracker = ChordTracker(lambda _: False)
        tracker.on_key(VK_CAPITAL, True, now=1)
        tracker.set_kasa_keys({VK_INSERT})
        self.assertEqual(tracker.on_key(VK_CAPITAL, True, now=2), (True, None, None))
        self.assertEqual(tracker.on_key(VK_CAPITAL, False, now=2.1), (True, None, None))
        self.assertFalse(tracker.on_key(VK_CAPITAL, True, now=3)[0])
