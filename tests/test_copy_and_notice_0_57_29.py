"""Regression tests for message-body copy and notification/typed-key races."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from kasa_sr.apps.wa_actions import message_text
from kasa_sr.speech.speech_engine import SpeechEngine, SpeechPriority as P
from kasa_sr.platform_win.uia_adapter import UIAReader


class MessageCopy(unittest.TestCase):
    def test_sender_from_row_menu_no_colon(self):
        self.assertEqual(message_text("Ama Mensah Hello!\nCome at 5:30. 10:42 AM",
                         sender_control="Context menu for message from Ama Mensah"),
                         "Hello!\nCome at 5:30.")

    def test_sender_from_row_tail(self):
        self.assertEqual(message_text("Ama Mensah Hello there 14:30 Context menu for message from Ama Mensah React"),
                         "Hello there")

    def test_sender_only_removed_at_boundary(self):
        self.assertEqual(message_text("Subject: rehearsal."), "Subject: rehearsal.")
        self.assertEqual(message_text("Amateur rehearsal 14:30", sender_control="Context menu for message from Ama"),
                         "Amateur rehearsal 14:30")

    def test_exact_row_only(self):
        reader = UIAReader.__new__(UIAReader)
        reader.last_focus_el = Mock()
        reader.runtime_key = Mock(return_value="other")
        self.assertEqual(reader.wa_copy_label("message"), ("", "", ""))


class KeyFirst(unittest.TestCase):
    def engine(self):
        e = SpeechEngine()
        e.typing_quiet_s = 0
        e.worker = Mock()
        e.worker.is_healthy.return_value = True
        e._schedule_release = Mock()
        return e

    def test_all_ordinary_notice_sources_respect_hook_timestamp(self):
        for source in ("notification", "whatsapp", "app", "live"):
            e = self.engine()
            e.mark_input_activity()
            n = e.speak("Incoming", P.KEYBOARD_NAV, notice_source=source)
            k = e.speak("a", P.KEYBOARD_NAV, key_feedback=True)
            self.assertIs(e.current_utterance, k)
            self.assertIn(n, e._typing_held)
            e.worker.cancel.assert_not_called()

    def test_queued_notice_checked_again_at_completion(self):
        e = self.engine()
        e.speak("Reading", P.DIRECT_REQUEST)
        n = e.speak("Incoming", P.KEYBOARD_NAV, notice_source="app")
        self.assertIn(n, e.deferred_queue)
        e.mark_input_activity()
        e._on_backend_idle()
        self.assertIn(n, e._typing_held)

    def test_notice_in_progress_yields_to_next_key_even_with_wait_off(self):
        e = self.engine()
        n = e.speak("Incoming", P.KEYBOARD_NAV, notice_source="live")
        e.stop_for_typing()
        self.assertIn(n, e._typing_held)
        self.assertIsNone(e.current_utterance)

    def test_no_genuine_urgent_alert_regression(self):
        e = self.engine()
        e.mark_input_activity()
        n = e.speak("Emergency", P.URGENT_ALERT)
        self.assertIs(e.current_utterance, n)


class ToastEditorFocus(unittest.TestCase):
    def test_reconfirm_only_same_non_password_editor(self):
        reader = UIAReader.__new__(UIAReader)
        reader._latest_event_el = SimpleNamespace(CurrentProcessId=2, CurrentClassName="ToastView",
                                                  CurrentFrameworkId="XAML")
        actual = SimpleNamespace(CurrentIsPassword=False, CurrentHasKeyboardFocus=True)
        reader._uia = Mock()
        reader._uia.GetFocusedElement.return_value = actual
        reader.runtime_key = Mock(return_value="editor")
        reader._event_belongs_to_foreground = Mock(return_value=True)
        reader.focus_event_count = 3
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=9), \
             patch("kasa_sr.platform_win.uia_adapter.process_name", return_value="ShellExperienceHost"):
            self.assertTrue(reader.editor_still_focused_after_toast("editor", 9, 3))
            self.assertFalse(reader.editor_still_focused_after_toast("other", 9, 3))
            self.assertFalse(reader.editor_still_focused_after_toast("editor", 9, 2))
            actual.CurrentIsPassword = True
            self.assertFalse(reader.editor_still_focused_after_toast("editor", 9, 3))
