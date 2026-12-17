import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from collections import deque

from kasa_sr.core.models import AccessibleNode, Role
from kasa_sr.core.typing_echo import TypingEcho, describe_selection, SELECTION_LIMIT, VK_BACK
from kasa_sr.platform_win.keyboard_hook import ChordTracker, VK_LCONTROL, VK_LSHIFT, VK_INSERT
from kasa_sr.platform_win.runtime import WindowsRuntime
from kasa_sr.platform_win.uia_adapter import UIAReader


class TestEditingReliability(unittest.TestCase):
    def setUp(self):
        self.rt = WindowsRuntime.__new__(WindowsRuntime)
        self.rt.say = Mock()
        self.rt._describe_caret_pictures = Mock()
        self.rt.sr = SimpleNamespace(settings=SimpleNamespace(clipboard_history=True), speech=Mock())
        self.rt._focus_state = Mock(return_value=(False, True))
        self.node = AccessibleNode("edit", "Message", Role.EDIT, value="hello")
        self.rt._focus_node = Mock(return_value=self.node)
        self.rt._last_key_time = 5.0
        self.rt._wake = Mock()
        self.rt._caret_requests = deque(maxlen=1)
        self.rt.echo = TypingEcho()
        self.reader = Mock(focus_event_count=0)
        self.reader.char_before_caret.return_value = None
        self.reader.text_before_caret.return_value = None

    def test_long_selection_reads_words_instead_of_count(self):
        selected = "The selected paragraph contains useful text. " * 8
        self.assertEqual(describe_selection(None, selected, False), selected + " selected")

    def test_truncated_selection_announces_actual_excerpt(self):
        selected = "x" * (SELECTION_LIMIT + 1)
        said = describe_selection(None, selected, False)
        self.assertTrue(said.startswith("x" * SELECTION_LIMIT))
        self.assertTrue(said.endswith("Selection continues."))

    def test_ctrl_backspace_does_not_claim_one_letter(self):
        self.rt.echo.note_typed("hello")
        self.assertIsNone(self.rt.echo.on_nav(VK_BACK, ctrl=True).speak)
        self.assertIsNone(self.rt.echo.on_nav(VK_BACK).speak)

    def test_select_all_stays_native_and_requests_real_selection(self):
        tracker = ChordTracker(lambda _: False, mode=lambda: "focus")
        tracker.on_key(VK_LCONTROL, True)
        self.assertEqual(tracker.on_key(0x41, True), (False, None, "edit:select_all"))
        self.rt._handle_typing("edit:select_all", key_context=(10, 5.0))
        self.reader.read_selection.return_value = "hello"
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10):
            self.rt._read_editing_key(self.reader, self.node, self.rt._caret_requests.pop())
        self.rt.say.assert_called_once()
        self.assertEqual(self.rt.say.call_args.args[0], "hello selected")

    def test_shift_insert_passes_when_insert_is_not_a_kasa_modifier(self):
        from kasa_sr.platform_win.keyboard_hook import VK_CAPITAL
        tracker = ChordTracker(lambda _: False, mode=lambda: "focus", kasa_vks={VK_CAPITAL})
        tracker.on_key(VK_LSHIFT, True)
        self.assertEqual(tracker.on_key(VK_INSERT, True), (False, None, "paste"))
        self.assertEqual(tracker.on_key(VK_INSERT, False), (False, None, None))
        self.assertIsNone(tracker.kasa_down)
        # When Insert is a Kasa modifier, preserve Shift+Insert command chords.
        tracker = ChordTracker(lambda _: False, mode=lambda: "focus")
        tracker.on_key(VK_LSHIFT, True)
        self.assertEqual(tracker.on_key(VK_INSERT, True), (True, None, None))

    def test_paste_resets_typed_character_history(self):
        self.rt.echo.note_typed("old")
        self.rt._handle_typing("paste")
        self.assertIsNone(self.rt.echo.on_nav(VK_BACK).speak)

    def test_caret_read_finishing_after_new_key_is_silent(self):
        def delayed(unit):
            self.rt._last_key_time = 6.0
            return "outdated"
        self.reader.read_caret.side_effect = delayed
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10):
            self.rt._read_editing_key(self.reader, self.node, ("edit", 3, 40, False, False, (10, 5.0)))
        self.rt.say.assert_not_called()

    def test_selection_read_during_focus_change_is_silent(self):
        def delayed():
            self.reader.focus_event_count += 1
            return "outdated"
        self.reader.read_selection.side_effect = delayed
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10):
            self.rt._read_editing_key(self.reader, self.node, ("edit", 3, 40, True, True, (10, 5.0)))
        self.rt.say.assert_not_called()

    def test_unknown_editor_text_is_not_announced_as_blank(self):
        self.node.value = None
        self.reader.read_caret.return_value = None
        self.rt._read_editing_key(self.reader, self.node, ("edit", 3, 40, False, False))
        self.assertEqual(self.rt.say.call_args.args[0], "Caret text unavailable.")

    def test_paste_feedback_waits_for_slow_application(self):
        self.rt._pending_paste = ("edit", "hello", 5.0)
        with patch("time.monotonic", return_value=5.8):
            self.rt._check_paste_feedback(self.node, 10, 10)
        self.rt.say.assert_not_called()
        self.node.value = "hello world"
        with patch("time.monotonic", return_value=6.0):
            self.rt._check_paste_feedback(self.node, 10, 10)
        self.assertEqual(self.rt.say.call_args.args[0], "Pasted.")

    def test_no_false_confirmation_if_provider_exposes_no_value(self):
        self.rt._pending_paste = ("edit", None, 5.0)
        self.node.value = None
        with patch("time.monotonic", return_value=7.0):
            self.rt._check_paste_feedback(self.node, 10, 10)
        self.assertIn("does not expose", self.rt.say.call_args.args[0])

    def test_clipboard_busy_is_retried(self):
        self.rt.clip_history = Mock()
        with patch("kasa_sr.platform_win.runtime.clipboard_sequence", return_value=9), \
             patch("kasa_sr.platform_win.runtime.get_clipboard_text", side_effect=[None, "copied"]):
            self.rt._watch_clipboard()
            self.rt._watch_clipboard()
        self.rt.clip_history.add.assert_called_once_with("copied")

    def test_protected_clipboard_is_not_read(self):
        self.rt._focus_state.return_value = (True, True)
        with patch("kasa_sr.platform_win.runtime.clipboard_sequence", return_value=9), \
             patch("kasa_sr.platform_win.runtime.get_clipboard_text") as read:
            self.rt._watch_clipboard()
        read.assert_not_called()
        self.assertEqual(self.rt._clip_seq, 9)

    def test_text_pattern_one_collapsed_range_is_valid_caret(self):
        reader = UIAReader.__new__(UIAReader)
        reader._active_caret_range = Mock(return_value=None)
        el = Mock(CurrentIsPassword=False)
        ranges = el.GetCurrentPattern.return_value.QueryInterface.return_value.GetSelection.return_value
        ranges.Length = 1
        rng = ranges.GetElement.return_value
        rng.CompareEndpoints.return_value = 0
        module = SimpleNamespace(IUIAutomationTextPattern=object())
        with patch.dict(sys.modules, {"comtypes.gen.UIAutomationClient": module}):
            self.assertIs(reader._editing_caret_range(el), rng.Clone.return_value)
            rng.CompareEndpoints.return_value = -1
            self.assertIsNone(reader._editing_caret_range(el))


if __name__ == "__main__":
    unittest.main()
