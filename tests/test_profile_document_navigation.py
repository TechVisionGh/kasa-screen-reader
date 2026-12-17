"""Behavior tests for keyboard profiles' text reading, review and selection."""
import sys
import unittest
from types import SimpleNamespace, ModuleType
from unittest.mock import Mock, patch

from kasa_sr.core.input_manager import InputManager
from kasa_sr.platform_win.keyboard_hook import ChordTracker, VK_INSERT, VK_CAPITAL
from kasa_sr.platform_win.runtime import WindowsRuntime
from kasa_sr.platform_win.uia_adapter import UIAReader
from kasa_sr.reading.browse_buffer import BrowseBuffer, BrowseItem
from kasa_sr.reading.reading_tools import sentence_spans


def runtime(lines):
    rt = WindowsRuntime.__new__(WindowsRuntime)
    rt.mode = "browse"
    rt.buffer = BrowseBuffer(lines)
    rt._focus_state = Mock(return_value=(False, False))
    rt._request = Mock()
    rt.say = Mock()
    rt._char_pos = 0
    rt.sr = SimpleNamespace(input_manager=InputManager())
    return rt


class DocumentNavigation(unittest.TestCase):
    def test_grouped_lines_select_and_read_whole_line(self):
        rt = runtime([BrowseItem("text", "Hello", line=0), BrowseItem("text", "world", line=0),
                      BrowseItem("text", "Next", line=1)])
        self.assertEqual(rt._read_unit_request("line"), "Hello world")
        rt._handle_browse("shift+down")
        self.assertEqual(rt.buffer.index, 2)
        self.assertEqual(rt._browse_caret(rt.buffer).selected_text(), "Hello world\n")
        self.assertIn("Hello world", rt._edit_selection_request())
        rt._request.assert_called_with("scroll", rt.buffer.current)

    def test_home_end_move_actual_caret_and_select_last_character(self):
        rt = runtime([BrowseItem("text", "One", line=0), BrowseItem("text", "Two", line=0)])
        rt._handle_browse("end")
        self.assertEqual(rt._browse_caret(rt.buffer).pos, (1, 3))
        rt._handle_browse("home")
        self.assertEqual(rt._browse_caret(rt.buffer).pos, (0, 0))
        c = rt._browse_caret(rt.buffer)
        c.place(1, 2)
        rt.buffer.index = 1
        rt._handle_browse("shift+right")
        self.assertEqual(c.selected_text(), "o")

    def test_ctrl_a_selects_virtual_document_but_not_editor(self):
        t = ChordTracker(lambda _: False, mode=lambda: "browse")
        t.on_key(0x11, True)
        self.assertEqual(t.on_key(0x41, True), (True, "browse:select_all", None))
        t = ChordTracker(lambda _: False, mode=lambda: "focus")
        t.on_key(0x11, True)
        self.assertEqual(t.on_key(0x41, True), (False, None, "edit:select_all"))
        rt = runtime([BrowseItem("text", "One"), BrowseItem("text", "Two")])
        rt._handle_browse("select_all")
        self.assertEqual(rt._browse_caret(rt.buffer).selected_text(), "One\nTwo")
        with patch("kasa_sr.platform_win.runtime.set_clipboard_text", return_value=True) as write:
            rt._handle_browse("copy")
        write.assert_called_once_with("One\nTwo")

    def test_navigator_mark_select_copy_and_move_without_losing_selection(self):
        rt = runtime([BrowseItem("text", "First"), BrowseItem("text", "Second")])
        self.assertEqual(rt._navigator_review_range("mark"), "Start marked.")
        rt._handle_browse("down")
        rt._handle_browse("right")
        with patch("kasa_sr.platform_win.runtime.set_clipboard_text", return_value=True) as write:
            self.assertIn("Press again to copy", rt._navigator_review_range("select_copy"))
            write.assert_not_called()
            self.assertEqual(rt._navigator_review_range("select_copy"), "")
            write.assert_called_once_with("First\nSe")
        self.assertEqual(rt._navigator_review_range("selection_start"), "F")
        self.assertEqual(rt._browse_caret(rt.buffer).selected_text(), "First\nSe")
        self.assertEqual(rt._navigator_review_range("selection_end"), "e")
        self.assertEqual(rt._browse_caret(rt.buffer).selected_text(), "First\nSe")
        self.assertEqual(rt._navigator_review_range("marked_start"), "F")
        rt.buffer = BrowseBuffer([BrowseItem("text", "Different page")])
        self.assertIn("No start marked", rt._navigator_review_range("select_copy"))

    def test_protected_selection_reports_no_text(self):
        rt = runtime([BrowseItem("text", "Sensitive")])
        rt._browse_caret(rt.buffer).select_all()
        rt._focus_state.return_value = (True, True)
        self.assertEqual(rt._edit_selection_request(), "Protected input.")
        self.assertEqual(rt._navigator_review_range("select_copy"), "Protected input.")

    def test_classic_sentences_move_review_position_and_read_current(self):
        rt = runtime([BrowseItem("text", "First sentence. Second sentence!"),
                      BrowseItem("text", "Third sentence.")])
        self.assertEqual(rt._classic_sentence(0), "First sentence.")
        self.assertEqual(rt._classic_sentence(1), "Second sentence!")
        self.assertEqual(rt._classic_sentence(0), "Second sentence!")
        self.assertEqual(rt._classic_sentence(1), "Third sentence.")
        self.assertEqual(rt._classic_sentence(1), "Bottom.")
        self.assertEqual(rt._classic_sentence(-1), "Second sentence!")
        self.assertEqual(rt._classic_sentence(-1), "First sentence.")
        self.assertEqual(rt._classic_sentence(-1), "Top.")
        self.assertEqual(sentence_spans(" One.  Two! "), [(1, 5), (7, 11)])

    def test_shortcuts_reach_the_right_handlers(self):
        for layout, modifier in (("desktop", VK_INSERT), ("laptop", VK_CAPITAL)):
            im = InputManager()
            im.apply_profile("navigator", layout)
            for key, cmd in (("kasa+f9", "navigator_mark"), ("kasa+f10", "navigator_select_copy"),
                             ("kasa+shift+f9", "navigator_mark_start"), ("kasa+alt+end", "navigator_selection_end")):
                self.assertEqual(im.bindings[key].command, cmd)
            im.apply_profile("classic", layout)
            t = ChordTracker(im.is_bound, kasa_vks={modifier})
            if layout == "desktop":
                t.on_key(0x12, True)
                self.assertEqual(t.on_key(0x0C, True, extended=False)[1], "alt+numpad5")
                self.assertTrue(t.mask_menu)
                self.assertEqual(im.bindings["alt+numpad5"].command, "classic_sentence_current")
            else:
                t.on_key(modifier, True)
                self.assertEqual(t.on_key(0x48, True)[1], "kasa+h")
                self.assertEqual(im.bindings["kasa+h"].command, "classic_sentence_current")

    def test_failed_or_disabled_form_field_does_not_enter_focus_mode(self):
        item = BrowseItem("edit", "Name")
        rt = runtime([item])
        reader = Mock()
        reader.activate.return_value = "failed"
        rt._announce_input_mode = Mock()
        rt._activate(reader, item)
        self.assertEqual(rt.mode, "browse")
        self.assertIn("Still in browse mode", rt.say.call_args.args[0])
        item.states = ["disabled"]
        reader.activate.reset_mock()
        rt._activate(reader, item)
        reader.activate.assert_not_called()
        self.assertEqual(rt.mode, "browse")
        item.states = []
        reader.activate.return_value = "focused"
        rt._activate(reader, item)
        self.assertEqual(rt.mode, "focus")

    def test_form_jump_leaves_focus_mode_and_resets_cursor(self):
        rt = runtime([BrowseItem("edit", "Name"), BrowseItem("checkbox", "Agree")])
        rt.mode = "focus"
        rt._announce_input_mode = Mock()
        self.assertIn("Agree", rt._browse_jump("form field", True))
        self.assertEqual(rt.mode, "browse")
        self.assertEqual(rt._browse_caret(rt.buffer).pos, (1, 0))

    def test_read_to_and_from_cursor_use_browse_position(self):
        rt = runtime([BrowseItem("text", "Hello world")])
        rt._handle_browse("ctrl+right")
        self.assertEqual(rt._reader_info("to"), "Hello")
        self.assertEqual(rt._reader_info("from"), "world")
        self.assertEqual(rt._reader_info("paragraph"), "Hello world")
        rt._request.assert_not_called()

    def test_paragraph_report_includes_wrapped_lines_but_stops_at_next_paragraph(self):
        rt = runtime([BrowseItem("text", "Part one", key="p", starts=["paragraph"]),
                      BrowseItem("text", "part two.", key="p#1"),
                      BrowseItem("text", "New paragraph.", key="p#2", starts=["paragraph"])])
        rt.buffer.index = 1
        self.assertEqual(rt._reader_info("paragraph"), "Part one part two.")
        rt.buffer.index = 2
        self.assertEqual(rt._reader_info("paragraph"), "New paragraph.")

    def test_navigator_third_line_press_works_in_native_editor_too(self):
        rt = runtime([BrowseItem("text", "AB")])
        self.assertEqual(rt._read_line_nvda(), "AB")
        self.assertEqual(rt._read_line_nvda(), "cap A, cap B")
        self.assertEqual(rt._read_line_nvda(), "cap A, alpha, cap B, bravo")
        rt.mode = "app"
        rt._line_presses = (0, 0)
        rt._read_line_nvda()
        rt._read_line_nvda()
        rt._read_line_nvda()
        rt._request.assert_called_with("read_unit", "line", 3)


class NativeRanges(unittest.TestCase):
    class Range:
        def __init__(self, pattern, start, end):
            self.pattern, self.start, self.end = pattern, start, end
        def Clone(self):
            return NativeRanges.Range(self.pattern, self.start, self.end)
        def CompareEndpoints(self, endpoint, other, other_endpoint):
            return (self.start, self.end)[endpoint] - (other.start, other.end)[other_endpoint]
        def MoveEndpointByRange(self, endpoint, other, other_endpoint):
            value = (other.start, other.end)[other_endpoint]
            if endpoint == 0:
                self.start = value
                self.end = max(self.end, value)
            else:
                self.end = value
                self.start = min(self.start, value)
        def MoveEndpointByUnit(self, endpoint, unit, amount):
            if endpoint == 1:
                self.end = min(len(self.pattern.text), self.end + amount)
        def Move(self, unit, step):
            self.start = self.end = max(0, min(len(self.pattern.text), self.start + step))
            return step
        def ExpandToEnclosingUnit(self, unit):
            self.end = min(len(self.pattern.text), self.start + 1)
        def GetText(self, limit):
            return self.pattern.text[self.start:self.end][:limit]
        def Select(self):
            self.pattern.selected = self.Clone()

    def test_native_mark_first_select_second_copy_and_focus_guard(self):
        pat = SimpleNamespace(text="abcdef", selected=None)
        pat.DocumentRange = self.Range(pat, 0, 6)
        pat.QueryInterface = lambda _: pat
        pat.GetSelection = lambda: SimpleNamespace(Length=int(pat.selected is not None), GetElement=lambda _: pat.selected)
        el = SimpleNamespace(CurrentIsPassword=False, GetCurrentPattern=lambda _: pat)
        reader = UIAReader.__new__(UIAReader)
        reader.focused_element = lambda: el
        reader.runtime_key = lambda _: "editor1"
        reader._active_caret_range = lambda _: self.Range(pat, 1, 1)
        dummy = ModuleType("comtypes.gen.UIAutomationClient")
        dummy.IUIAutomationTextPattern = object
        with patch.dict(sys.modules, {"comtypes.gen.UIAutomationClient": dummy}):
            self.assertEqual(reader.navigator_review_range("mark"), ("Start marked.", None))
            reader._review_range = self.Range(pat, 3, 3)
            self.assertEqual(reader.navigator_review_range("select_copy")[1], None)
            self.assertEqual(pat.selected.GetText(100), "bcd")
            self.assertEqual(reader.navigator_review_range("select_copy"), ("", "bcd"))
            self.assertEqual(reader.navigator_review_range("selection_end")[0], "d")
            reader.runtime_key = lambda _: "editor2"
            self.assertEqual(reader.navigator_review_range("select_copy")[1], None)
            el.CurrentIsPassword = True
            self.assertEqual(reader.navigator_review_range("select_copy")[1], None)


if __name__ == "__main__":
    unittest.main()
