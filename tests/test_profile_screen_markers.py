"""Exercise actual screen-review and PlaceMarker runtime behavior without a Windows desktop."""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

from kasa_sr.core.input_manager import InputManager
from kasa_sr.platform_win.keyboard_hook import ChordTracker, VK_CONTROL, VK_SHIFT
from kasa_sr.platform_win.runtime import WindowsRuntime
from kasa_sr.reading.browse_buffer import BrowseBuffer, BrowseItem
from kasa_sr.reading.placemarkers import PlaceMarker
from kasa_sr.reading.screen_review import ScreenReview

TARGET = (123, 0, 0, 500, 500)
LINES = [NS(text="First line", center=(20, 20)), NS(text="Second line", center=(30, 40))]


def runtime(profile):
    rt = WindowsRuntime.__new__(WindowsRuntime)
    im = InputManager()
    im.apply_profile(profile, "desktop")
    rt.sr = NS(input_manager=im)
    rt.mode = "browse"
    rt.buffer = BrowseBuffer([BrowseItem("text", "First", key="a"), BrowseItem("text", "Second", key="b"),
                              BrowseItem("text", "Third", key="c")], doc_key="page")
    rt._focus_state = Mock(return_value=(False, False))
    rt._keyboard_focus_is_current = Mock(return_value=True)
    rt._keyboard_mode = lambda: rt.mode
    rt._request, rt.say, rt.log = Mock(), Mock(), Mock()
    rt._key_event_sequence = 1
    return rt


class Markers(unittest.TestCase):
    def test_set_select_and_move(self):
        rt = runtime("classic")
        self.assertEqual(rt._classic_marker_command("marker_set"), "Temporary PlaceMarker set.")
        rt.buffer.index = 2
        rt._browse_caret(rt.buffer).place(2, 1)
        self.assertIn("selected", rt._classic_marker_select())
        self.assertEqual(rt._browse_caret(rt.buffer).selected_text(), "First\nSecond\nTh")
        self.assertEqual(rt._classic_marker_command("shift+k"), "First")
        self.assertEqual(rt.buffer.index, 0)

    def test_number_reads_without_moving_and_shift_moves(self):
        rt = runtime("classic")
        rt.buffer.index = 1
        rt._classic_marker_command("marker_manage")
        pick = rt._pick
        pick.key("down")
        self.assertEqual(pick.key("a")[0], "Session PlaceMarker 1 set.")
        rt.mode = "browse"
        rt.buffer.index = 0
        self.assertEqual(rt._classic_marker_command("7"), "Second")
        self.assertEqual(rt.buffer.index, 0)
        self.assertEqual(rt._classic_marker_command("shift+7"), "Second")
        self.assertEqual(rt.buffer.index, 1)
        rt.buffer = BrowseBuffer([BrowseItem("text", "Second", key="b")], doc_key="another")
        self.assertIn("not set", rt._classic_marker_command("7"))

    def test_rebuild_resolves_unique_anchor_not_ambiguous_or_protected(self):
        marker = PlaceMarker.capture(BrowseItem("text", "Anchor", key="a"), 2)
        b = BrowseBuffer([BrowseItem("text", "Other"), BrowseItem("text", "Anchor", key="new")])
        self.assertEqual(marker.resolve(b), (1, 2))
        b.items.append(BrowseItem("text", "Anchor", key="newer"))
        self.assertIsNone(marker.resolve(b))
        self.assertIsNone(PlaceMarker.capture(BrowseItem("edit", "Password", protected=True), 0))

    def test_native_modifier_only_keys_are_contextual(self):
        rt = runtime("classic")
        t = ChordTracker(lambda _: False, mode=rt._keyboard_mode, intercept=rt._intercept_key)
        t.on_key(VK_CONTROL, True)
        t.on_key(0x5B, True)
        self.assertEqual(t.on_key(0x4B, True), (True, "browse:marker_set", None))
        t.on_key(0x4B, False)
        t.on_key(0x5B, False)
        t.on_key(VK_SHIFT, True)
        self.assertEqual(t.on_key(0x4B, True), (True, "browse:marker_manage", None))
        t.on_key(0x4B, False)
        rt.mode = "app"
        self.assertFalse(t.on_key(0x4B, True)[0])
        for layout in ("desktop", "laptop"):
            rt.sr.input_manager.apply_profile("classic", layout)
            rt.sr.input_manager.register_handler("classic_marker_select", lambda: "selected")
            rt.sr.input_manager.process_gesture("kasa+space")
            self.assertEqual(rt.sr.input_manager.process_gesture("m"), "selected")


class ScreenMode(unittest.TestCase):
    @patch("kasa_sr.vision_comm.windows_ocr.foreground_window_rect", return_value=TARGET)
    def test_independent_screen_review_and_selection(self, rect):
        rt = runtime("navigator")
        b = rt.buffer
        rt._navigator_review_mode = "screen"
        rt._screen_review = ScreenReview(TARGET, LINES)
        self.assertEqual(rt._review_current("line"), "First line")
        self.assertEqual(rt._review("line", 1), "Second line")
        self.assertEqual(rt._review("word", 1), "line")
        self.assertEqual(b.index, 0)
        self.assertEqual(rt.mode, "browse")
        self.assertEqual(rt._navigator_review_range("mark"), "Start marked.")
        rt._review("char", 1)
        self.assertIn("Press again to copy", rt._navigator_review_range("select_copy"))
        with patch("kasa_sr.platform_win.runtime.set_clipboard_text", return_value=True) as cb:
            rt._navigator_review_range("select_copy")
            cb.assert_called_once_with("li")
        self.assertIn("line 2 of 2", rt._review_location())
        self.assertEqual(rt._navigator_switch_review(-1), "Document review.")
        self.assertIsNone(rt._screen_review)
        self.assertIs(rt.buffer, b)

    @patch("kasa_sr.vision_comm.windows_ocr.foreground_window_rect", return_value=TARGET)
    def test_screen_say_all_uses_review_position_not_document(self, rect):
        rt = runtime("navigator")
        rt.sr.speech = Mock()
        rt._navigator_review_mode = "screen"
        rt._screen_review = ScreenReview(TARGET, LINES)
        rt._screen_review.caret.place(0, 6)
        rt._wait_spoken = Mock(return_value=True)
        rt._say_all_screen_review(0, rt._screen_review)
        self.assertEqual([call.args[0] for call in rt.sr.speech.speak.call_args_list], ["line", "Second line"])
        self.assertEqual(rt.buffer.index, 0)
        rt._navigator_review_mode = "object"
        rt._say_all_review_request()
        rt._request.assert_called_with("say_all_review_object", 0)

    @patch("kasa_sr.vision_comm.windows_ocr.foreground_window_rect", return_value=TARGET)
    def test_capture_and_reject_late_result(self, rect):
        rt = runtime("navigator")
        rt._navigator_review_mode = "screen"
        token = rt._screen_review_token = object()
        rt._get_ocr = Mock(return_value=NS(recognize=Mock(return_value=LINES)))
        rt._capture_screen_review(token, TARGET, 1)
        self.assertEqual(rt._screen_review.current("line"), "First line")
        self.assertIs(rt._screen_review_current(), rt._screen_review)
        rt._screen_review = None
        rt._key_event_sequence = 2
        rt._capture_screen_review(token, TARGET, 1)
        self.assertIsNone(rt._screen_review)
        rt._key_event_sequence = 1
        rt._get_ocr.return_value.recognize.side_effect = lambda *a: (setattr(rt, "_screen_review_token", object()), LINES)[1]
        rt._capture_screen_review(token, TARGET, 1)
        self.assertIsNone(rt._screen_review)

    @patch("kasa_sr.vision_comm.windows_ocr.foreground_window_rect", return_value=TARGET)
    def test_changed_window_or_protected_input_blocks_snapshot(self, rect):
        rt = runtime("navigator")
        rt._navigator_review_mode = "screen"
        rt._screen_review = ScreenReview(TARGET, LINES)
        rect.return_value = (999, 0, 0, 500, 500)
        self.assertIn("unavailable", rt._review_current("line"))
        self.assertIsNone(rt._screen_review)
        rect.return_value = TARGET
        rt._screen_review = ScreenReview(TARGET, LINES)
        rt._focus_state.return_value = (True, True)
        self.assertIn("unavailable", rt._review_current("word"))
        self.assertIsNone(rt._screen_review)

    @patch("kasa_sr.vision_comm.windows_ocr.foreground_window_rect", return_value=TARGET)
    @patch("kasa_sr.platform_win.runtime.threading.Thread")
    def test_switch_to_screen_is_nonmodal_and_nonblocking(self, thread, rect):
        rt = runtime("navigator")
        self.assertIn("recognizing", rt._navigator_switch_review(1))
        self.assertEqual(rt._navigator_review_mode, "screen")
        self.assertEqual(rt.mode, "browse")
        thread.return_value.start.assert_called_once()
        self.assertEqual(rt._navigator_switch_review(1), "No next review mode.")
        self.assertEqual(rt._navigator_switch_review(-1), "Document review.")

if __name__ == "__main__":
    unittest.main()
