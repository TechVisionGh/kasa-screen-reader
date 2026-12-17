"""Runtime and hook regression tests for compatible object and mouse workflows."""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

from kasa_sr.core.input_manager import InputManager
from kasa_sr.platform_win import mouse
from kasa_sr.platform_win.keyboard_hook import ChordTracker
from kasa_sr.platform_win.runtime import WindowsRuntime
from kasa_sr.reading.browse_buffer import BrowseBuffer, BrowseItem


class ObjectReader:
    def __init__(self):
        self.focus = "edit"
        self.last_focus_el = "stale"
        self.targets = []
        self.review_text = Mock(return_value=None)
        self.reset_review_position = Mock()
        self.set_focus_to = Mock(return_value=True)
        self.route_caret_to_review = Mock(return_value=True)

    def focused_element(self):
        return self.focus

    def runtime_key(self, element):
        return element

    def describe(self, element):
        return {"edit": "Edit field", "save": "Save button", "other": "Other window"}.get(element, element)

    def explore_move(self, element, where):
        return "save" if (element, where) == ("edit", "next") else None

    def explore_flat(self, element, forward):
        return "save" if element == "edit" and forward else None

    def rect_of(self, element):
        self.targets.append(element)
        return (10, 20, 50, 60)


def runtime(profile="navigator", layout="desktop"):
    rt = WindowsRuntime.__new__(WindowsRuntime)
    rt.sr = NS(input_manager=InputManager(), security=NS(private_mode=False))
    rt.sr.input_manager.apply_profile(profile, layout)
    rt.mode = "app"
    rt.buffer = None
    rt.say, rt.log, rt._request = Mock(), Mock(), Mock()
    return rt


class ObjectNavigation(unittest.TestCase):
    def test_navigator_mouse_routes_to_object_not_focus_and_does_not_click(self):
        rt, reader = runtime(), ObjectReader()
        rt._navigator_key(reader, "right")
        self.assertEqual(rt._explore_el, "save")
        self.assertEqual(rt.mode, "app")
        with patch.object(mouse, "on_screen", return_value=True), patch.object(mouse, "move", return_value=True) as move, patch.object(mouse, "click") as click:
            rt._mouse_to_navigator(reader)
        self.assertEqual(reader.targets, ["save"])
        move.assert_called_once_with(30, 40)
        click.assert_not_called()

    def test_mouse_routes_to_review_character_when_available(self):
        rt, reader = runtime(), ObjectReader()
        reader.review_point = Mock(return_value=(7, 9))
        rt._navigator_key(reader, "right")
        with patch.object(mouse, "on_screen", return_value=True), patch.object(mouse, "move", return_value=True) as move:
            rt._mouse_to_navigator(reader)
        reader.review_point.assert_called_once_with("save")
        move.assert_called_once_with(7, 9)
        self.assertEqual(reader.targets, [])

    def test_document_review_mouse_routes_to_document_item(self):
        rt, reader = runtime(), ObjectReader()
        rt.mode = "browse"
        rt.buffer = BrowseBuffer([BrowseItem("text", "Document", handle="save")])
        with patch.object(mouse, "on_screen", return_value=True), patch.object(mouse, "move", return_value=True):
            rt._mouse_to_navigator(reader)
        self.assertEqual(reader.targets, ["save"])

    def test_focus_change_discards_stale_navigator_before_mouse_route(self):
        rt, reader = runtime(), ObjectReader()
        rt._navigator_flat(reader, True)
        reader.focus = "other"
        with patch.object(mouse, "on_screen", return_value=True), patch.object(mouse, "move", return_value=True):
            rt._mouse_to_navigator(reader)
        self.assertEqual(reader.targets, ["other"])
        reader.focus = None
        rt._navigator_start(reader)
        self.assertIsNone(rt._explore_el)

    def test_navigator_review_reads_object_not_focused_control(self):
        rt, reader = runtime(), ObjectReader()
        rt._navigator_key(reader, "right")
        rt._review_now(reader, "line", 0, "")
        reader.review_text.assert_called_with(3, 0, "", element="save")
        self.assertEqual(rt.say.call_args.args[0], "Save button")
        rt._review_now(reader, "word", 1, "")
        self.assertEqual(rt.say.call_args.args[0], "button")
        rt._review_now(reader, "char", 1, "")
        self.assertEqual(rt.say.call_args.args[0], "u")
        rt._navigator_to_focus(reader)
        reader.reset_review_position.assert_called_once()
        self.assertEqual(rt._explore_el, "edit")

    def test_object_and_document_review_modes_route_to_correct_source(self):
        rt, reader = runtime(), ObjectReader()
        rt.mode = "browse"
        rt.buffer = BrowseBuffer([BrowseItem("text", "Document text")])
        self.assertTrue(rt._review_uses_buffer())
        self.assertEqual(rt._navigator_switch_review(-1), "Object review.")
        self.assertFalse(rt._review_uses_buffer())
        rt._review_current("line")
        self.assertEqual(rt._request.call_args.args[:4], ("review", "line", 0, ""))
        self.assertEqual(rt._navigator_switch_review(1), "Document review.")
        self.assertTrue(rt._review_uses_buffer())
        rt._focus_state = Mock(return_value=(True, False))
        self.assertIn("protected", rt._navigator_switch_review(1))
        self.assertEqual(rt._navigator_review_mode, "document")

    def test_focus_then_caret_on_repeat_never_clicks(self):
        rt, reader = runtime(), ObjectReader()
        rt._navigator_key(reader, "right")
        rt._navigator_focus(reader)
        reader.set_focus_to.assert_called_once_with("save")
        reader.focus = "save"
        rt._navigator_focus(reader)
        reader.route_caret_to_review.assert_called_once_with("save")
        self.assertIn("Caret moved", rt.say.call_args.args[0])

    def test_classic_routes_both_cursor_directions(self):
        rt, reader = runtime("classic"), ObjectReader()
        rt.mode = "explore"
        rt._explore_el = "save"
        rt._classic_pc_to_review(reader)
        reader.set_focus_to.assert_called_once_with("save")
        with patch.object(mouse, "on_screen", return_value=True), patch.object(mouse, "move", return_value=True) as move:
            rt._classic_review_to_pc(reader)
        self.assertEqual(rt._explore_el, "edit")
        move.assert_called_once_with(30, 40)
        self.assertEqual(rt._classic_cursor_type(), "Review cursor.")

    def test_failed_native_mouse_move_does_not_report_success(self):
        rt, reader = runtime(), ObjectReader()
        with patch.object(mouse, "on_screen", return_value=True), patch.object(mouse, "move", return_value=False):
            self.assertEqual(rt._click_object(reader, "edit", "left", 0), "Could not move the mouse.")
        with patch.object(mouse, "on_screen", return_value=True), patch.object(mouse, "click", return_value=False):
            self.assertIn("No click sent", rt._click_object(reader, "edit", "left", 1))

    def test_click_releases_a_held_button_consistently(self):
        rt = runtime()
        with patch("kasa_sr.platform_win.system_tools.mouse_button") as held, patch.object(mouse, "click") as click:
            rt._mouse_lock("left")
            rt._mouse_key(None, "left")
        self.assertEqual([c.args for c in held.call_args_list], [("left", True), ("left", False)])
        self.assertEqual(rt._mouse_held, set())
        click.assert_not_called()

    def test_navigator_click_uses_real_pointer_even_in_object_explore(self):
        rt = runtime()
        rt.mode = "explore"
        rt._mouse_request("left")
        rt._request.assert_called_once_with("mouse_key", "left")

    def test_protected_mouse_text_is_not_retrieved_or_logged(self):
        rt = runtime()
        reader = Mock()
        reader.element_at_point.return_value = NS(CurrentIsPassword=True)
        reader.runtime_key.return_value = "password"
        rt.sr.settings = NS(debug_log=True)
        rt.sr.speech = Mock()
        rt._mouse_point(reader, 10, 10)
        reader.line_at_point.assert_not_called()
        reader.describe.assert_not_called()
        self.assertEqual(rt.sr.speech.speak.call_args.args[0], "protected")

    def test_release_buttons_on_profile_reset(self):
        from kasa_sr.core.settings import UserSettings
        rt = runtime()
        rt.sr.settings = UserSettings()
        rt.hook = None
        with patch("kasa_sr.platform_win.system_tools.mouse_button") as send:
            rt._mouse_lock("left")
            rt._mouse_lock("right")
            rt._apply_keyboard_profile()
        self.assertCountEqual([c.args for c in send.call_args_list],
                              [("left", True), ("right", True), ("left", False), ("right", False)])
        self.assertFalse(rt._mouse_held)


class WindowsAndMouseChords(unittest.TestCase):
    def tracker(self, profile, layout):
        im = InputManager()
        im.apply_profile(profile, layout)
        return ChordTracker(im.is_bound, kasa_vks={0x14 if layout == "laptop" else 0x2D})

    def test_win_shortcut_does_not_leave_ctrl_stuck(self):
        t = self.tracker("navigator", "desktop")
        t.on_key(0x11, True)
        t.on_key(0x5B, True)
        t.on_key(0x44, True)
        t.on_key(0x11, False)
        t.on_key(0x5B, False)
        self.assertEqual(t.mods, set())
        self.assertEqual(t.on_key(0x41, True), (False, None, "key:65"))

    def test_only_classic_laptop_consumes_documented_windows_mouse_locks(self):
        for profile, layout in (("classic", "laptop"), ("classic", "desktop"), ("navigator", "laptop"), ("standard", "desktop")):
            t = self.tracker(profile, layout)
            t.on_key(0x5B, True)
            t.on_key(0x11, True)
            expected = profile == "classic" and layout == "laptop"
            self.assertEqual(t.on_key(0x38, True), (expected, "ctrl+win+8" if expected else None, None))
            if expected:
                self.assertEqual(t.on_key(0x38, True), (True, None, None))
            t.on_key(0x11, False)
            t.on_key(0x5B, False)
            self.assertEqual(t.on_key(0x38, False)[0], expected)
            self.assertEqual(t.mods, set())

    def test_desktop_mouse_lock_repeats_only_after_key_release(self):
        t = self.tracker("classic", "desktop")
        t.on_key(0x2D, True)
        self.assertEqual(t.on_key(0x6F, True)[:2], (True, "kasa+numpadslash"))
        self.assertEqual(t.on_key(0x6F, True), (True, None, None))
        t.on_key(0x6F, False)
        self.assertEqual(t.on_key(0x6F, True)[:2], (True, "kasa+numpadslash"))

    def test_left_right_modifiers_release_independently(self):
        t = self.tracker("navigator", "desktop")
        t.on_key(0xA2, True)
        t.on_key(0xA3, True)
        t.on_key(0xA2, False)
        self.assertEqual(t.mods, {"Ctrl"})
        t.on_key(0xA3, False)
        self.assertFalse(t.mods)

    def test_win_multi_key_state_retains_second_windows_key(self):
        t = self.tracker("navigator", "desktop")
        t.on_key(0x5B, True)
        t.on_key(0x5C, True)
        t.on_key(0x5B, False)
        self.assertTrue(t.win_down)
        self.assertEqual(t.on_key(0x45, True), (False, None, None))
        t.on_key(0x5C, False)
        self.assertFalse(t.win_down)

    def test_mouse_api_never_clicks_if_move_fails(self):
        u32 = Mock()
        u32.SetCursorPos.return_value = 0
        with patch.object(mouse.ctypes, "WinDLL", return_value=u32, create=True):
            self.assertFalse(mouse.click(10, 20))
        u32.mouse_event.assert_not_called()


if __name__ == "__main__":
    unittest.main()
