"""Rapid typing should only schedule one verified autocomplete request."""
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from kasa_sr.__main__ import KasaScreenReader
from kasa_sr.core.models import AccessibleNode, Role
from kasa_sr.platform_win.runtime import WindowsRuntime
from kasa_sr.speech.speech_engine import SpeechPriority


class TestAutofillDebounce(unittest.TestCase):
    def setUp(self):
        self.rt = WindowsRuntime(KasaScreenReader())
        self.node = AccessibleNode("address", "Address", Role.EDIT, app_name="chrome")
        self.rt._focus_node = Mock(return_value=self.node)
        self.rt._loop_state = {"last_node": self.node}
        self.rt._focused_hwnd = 10
        self.rt.sr.speech.speak = Mock()
        self.rt.sr.speech.stop_for_typing = Mock()
        self.rt.say = Mock()
        self.reader = SimpleNamespace(focus_event_count=1, read_selection=Mock(return_value="tube.com"))

    def test_rapid_typing_replaces_pending_suggestion_check(self):
        rt = self.rt
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10), \
             patch("kasa_sr.platform_win.runtime.time.monotonic", return_value=100) as clock, \
             patch("kasa_sr.platform_win.runtime.threading.Timer") as timer:
            for index, letter in enumerate("youtube"):
                clock.return_value = 100 + index * .01
                rt._key_event_sequence = index
                rt._last_key_time = clock.return_value
                rt._handle_typing("char:" + letter, key_context=(10, rt._last_key_time))
            self.assertEqual(rt._pending_autofill[4], 6)
            self.assertTrue(rt._uia_requests.empty())
            timer.assert_not_called()
            rt._check_pending_autofill(self.reader, self.node, 10)
            self.reader.read_selection.assert_not_called()
            clock.return_value = 100.25
            rt._check_pending_autofill(self.reader, self.node, 10)
            rt._check_pending_autofill(self.reader, self.node, 10)
            self.reader.read_selection.assert_called_once()
            rt.sr.speech.speak.assert_called_once_with("tube.com", priority=SpeechPriority.KEYBOARD_NAV,
                                                      app_name="chrome", after=True)

    def test_stale_dispatcher_character_does_not_schedule_autofill(self):
        rt = self.rt
        rt._last_key_time = 101
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10):
            rt._schedule_autofill("address", 100.5, key_context=(10, 100))
        self.assertIsNone(rt._pending_autofill)

    def test_result_discarded_when_window_focus_key_or_protection_changes(self):
        for kind in ("window", "focus", "key", "protected"):
            with self.subTest(kind=kind):
                rt = self.rt
                rt._key_event_sequence = 10
                rt._last_char_time = time.monotonic()
                self.reader.focus_event_count = 1
                rt._secret_box_open = False
                hwnd = [10]
                def read():
                    if kind == "window":
                        hwnd[0] = 20
                    elif kind == "focus":
                        self.reader.focus_event_count += 1
                    elif kind == "key":
                        rt._key_event_sequence += 1
                    else:
                        rt._secret_box_open = True
                    return "stale suggested text"
                self.reader.read_selection.side_effect = read
                with patch("kasa_sr.platform_win.winevents.foreground_window", side_effect=lambda: hwnd[0]):
                    rt._autofill_check(self.reader, "address", rt._last_char_time)
                rt.sr.speech.speak.assert_not_called()

    def test_unverified_same_window_focus_does_not_echo_or_store_typed_text(self):
        rt = self.rt
        rt._uia_reader = self.reader
        rt._focus_observed_event_count = 0
        rt._handle_typing("char:p")
        rt.say.assert_not_called()
        self.assertEqual(rt.echo._typed, [])
        self.assertIsNone(rt._pending_autofill)

    def test_typing_without_character_echo_resumes_pending_speech(self):
        rt = self.rt
        rt.sr.settings.interrupt_on_typing = True
        rt.echo.echo_characters = False
        rt.echo.echo_words = False
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10):
            rt._handle_typing("char:a")
        rt.sr.speech.stop_for_typing.assert_called_once_with(resume_pending=True)
        rt.say.assert_not_called()

    def test_urgent_new_key_drops_pending_autofill(self):
        rt = self.rt
        rt._key_event_sequence = 1
        rt._last_char_time = time.monotonic()
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10):
            rt._schedule_autofill("address", rt._last_char_time)
            rt._key_event_sequence += 1
            rt._check_pending_autofill(self.reader, self.node, 10)
        self.assertIsNone(rt._pending_autofill)
        self.reader.read_selection.assert_not_called()


if __name__ == "__main__":
    unittest.main()
