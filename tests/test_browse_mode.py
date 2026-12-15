import unittest

from kasa_sr.core.input_manager import InputManager
from kasa_sr.platform_win.keyboard_hook import VK_CAPITAL, ChordTracker
from kasa_sr.reading.browse_buffer import (BUTTON, CHECKBOX, COMBO, EDIT, HEADING, LINK, TEXT, BrowseBuffer,
                                           BrowseItem, hint_for)


def page():
    return BrowseBuffer([
        BrowseItem(HEADING, "Welcome", level=1, key="h1"),
        BrowseItem(TEXT, "Sign in to continue", key="t1"),
        BrowseItem(EDIT, "Email", key="e1", states=["required"]),
        BrowseItem(EDIT, "Password", key="e2", protected=True, value="secret"),
        BrowseItem(COMBO, "Country", value="Ghana", key="c1"),
        BrowseItem(CHECKBOX, "Remember me", key="x1", states=["not checked"]),
        BrowseItem(BUTTON, "Sign in", key="b1"),
        BrowseItem(HEADING, "Help", level=2, key="h2"),
        BrowseItem(LINK, "Forgot password", key="k1"),
    ], title="Login")


class TestBrowseBuffer(unittest.TestCase):
    def test_arrows_move_without_entering_fields(self):
        b = page()
        _, text = b.move(1)
        self.assertEqual(text, "Sign in to continue")
        item, text = b.move(1)
        self.assertEqual(text, "Email edit required")
        self.assertEqual(hint_for(item), "Press Enter to type.")
        _, text = b.move(1)
        self.assertEqual(text, "Protected edit")          # password value never spoken
        item, text = b.move(1)
        self.assertEqual(text, "Country combo box Ghana")
        self.assertEqual(b.activation_kind(), "focus")     # only Enter opens/enters it

    def test_quick_navigation(self):
        b = page()
        self.assertEqual(b.quick_nav("h")[1], "Help heading level 2")
        self.assertEqual(b.quick_nav("h", backwards=True)[1], "Welcome heading level 1")
        self.assertEqual(b.quick_nav("2")[1], "Help heading level 2")
        b.top()
        self.assertEqual(b.quick_nav("e")[1], "Email edit required")
        self.assertEqual(b.quick_nav("f")[1], "Protected edit")
        self.assertEqual(b.quick_nav("b")[1], "Sign in button")
        self.assertEqual(b.quick_nav("x")[1], "No next checkbox.")
        self.assertEqual(b.quick_nav("k")[1], "Forgot password link")
        self.assertEqual(b.activation_kind(), "invoke")

    def test_top_bottom_and_sync(self):
        b = page()
        self.assertEqual(b.bottom()[1], "Forgot password link")
        self.assertEqual(b.move(1)[1], "Bottom.")
        self.assertTrue(b.sync_to_key("c1"))
        self.assertEqual(b.current.name, "Country")
        self.assertFalse(b.sync_to_key("missing"))


class TestBrowseKeys(unittest.TestCase):
    def setUp(self):
        self.mode = "browse"
        self.t = ChordTracker(InputManager().is_bound, mode=lambda: self.mode)

    def test_browse_keys_swallowed_and_tab_passes(self):
        self.assertEqual(self.t.on_key(0x28, True, now=0), (True, "browse:down", None))
        self.assertEqual(self.t.on_key(0x28, False, now=0), (True, None, None))
        self.assertEqual(self.t.on_key(0x45, True, now=0)[1], "browse:e")
        self.assertEqual(self.t.on_key(0x0D, True, now=0)[1], "browse:enter")
        self.assertFalse(self.t.on_key(0x09, True, now=0)[0])  # Tab reaches the page

    def test_focus_mode_passes_keys_and_escape_returns(self):
        self.mode = "focus"
        self.assertEqual(self.t.on_key(0x28, True, now=0), (False, None, "key:40"))
        self.assertEqual(self.t.on_key(0x1B, True, now=0), (True, "browse:escape", None))

    def test_kasa_chords_still_work_in_browse_mode(self):
        self.t.on_key(VK_CAPITAL, True, now=0)
        self.assertEqual(self.t.on_key(0x20, True, now=0)[1], "kasa+space")
        self.t.on_key(0x20, False, now=0)
        self.t.on_key(VK_CAPITAL, False, now=0)

    def test_app_mode_leaves_arrows_alone(self):
        self.mode = "app"
        self.assertFalse(self.t.on_key(0x28, True, now=0)[0])


class TestEditingKeys(unittest.TestCase):
    def test_control_shift_arrows_pass_to_app_and_keep_both_modifiers(self):
        from kasa_sr.platform_win.keyboard_hook import Win32KeyboardHook, VK_LCONTROL, VK_SHIFT

        for mode in ("app", "focus"):
            tracker = ChordTracker(InputManager().is_bound, mode=lambda: mode)
            tracker.on_key(VK_LCONTROL, True)
            tracker.on_key(VK_SHIFT, True)
            for key in (0x25, 0x26, 0x27, 0x28):
                self.assertEqual(tracker.on_key(key, True), (False, None, f"key:{key}:ctrl:shift"))
                self.assertEqual(Win32KeyboardHook._translate(None, key, 0, f"key:{key}:ctrl:shift"),
                                 f"nav:{key}:ctrl:shift")

    def test_editing_movement_uses_character_word_line_and_paragraph(self):
        from kasa_sr.core.typing_echo import UNIT_CHARACTER, UNIT_LINE, UNIT_PARAGRAPH, UNIT_WORD, TypingEcho
        echo = TypingEcho()
        self.assertEqual(echo.on_nav(0x25).caret_unit, UNIT_CHARACTER)
        self.assertEqual(echo.on_nav(0x27, ctrl=True).caret_unit, UNIT_WORD)
        self.assertEqual(echo.on_nav(0x28).caret_unit, UNIT_LINE)
        self.assertEqual(echo.on_nav(0x26, ctrl=True).caret_unit, UNIT_PARAGRAPH)

    def test_selection_announces_growth_and_shrink_on_either_side(self):
        from kasa_sr.core.typing_echo import describe_selection
        self.assertEqual(describe_selection("one", "one two", False), "two selected")
        self.assertEqual(describe_selection("one two", "one", True), "two unselected")
        self.assertEqual(describe_selection("two", "one two", True), "one selected")
        self.assertEqual(describe_selection("one two", "two", False), "one unselected")
        self.assertEqual(describe_selection("one", "", True), "one unselected")

    def test_selection_request_does_not_read_another_or_protected_control(self):
        from unittest.mock import Mock
        from kasa_sr.core.models import AccessibleNode, Role
        from kasa_sr.platform_win.runtime import WindowsRuntime
        runtime = WindowsRuntime.__new__(WindowsRuntime)
        runtime.say = Mock()
        runtime._focus_state = Mock(return_value=(False, True))
        reader = Mock()
        reader.read_selection.return_value = "word"
        request = ("composer", 2, 0x27, True, True)
        runtime._read_editing_key(reader, AccessibleNode("other", "", Role.EDIT), request)
        self.assertFalse(reader.read_selection.called)
        node = AccessibleNode("composer", "", Role.EDIT)
        runtime._read_editing_key(reader, node, request)
        self.assertEqual(runtime.say.call_args.args[0], "word selected")
        reader.read_selection.reset_mock()
        runtime._focus_state.return_value = (True, True)
        runtime._read_editing_key(reader, node, request)
        self.assertFalse(reader.read_selection.called)

    def test_mode_tones_are_distinct_and_only_play_on_transitions(self):
        from types import SimpleNamespace
        from unittest.mock import patch, call
        from kasa_sr.platform_win.runtime import WindowsRuntime

        runtime = WindowsRuntime.__new__(WindowsRuntime)
        runtime.sr = SimpleNamespace(settings=SimpleNamespace(focus_mode_sounds=True))
        with patch("kasa_sr.speech.earcons.play", return_value=True) as sound:
            runtime._announce_input_mode(True)
            runtime._announce_input_mode(True)
            runtime._announce_input_mode(False)
            self.assertEqual(sound.call_args_list, [call("focus-mode"), call("browse-mode")])


if __name__ == "__main__":
    unittest.main()


class TestLineLength(unittest.TestCase):
    def test_long_paragraphs_become_nvda_length_lines(self):
        from kasa_sr.reading.browse_buffer import wrap_line
        text = ("Kasa is a free screen reader made in Ghana for blind and low vision people at home and at work, "
                "and it reads the web, WhatsApp and documents.")
        lines = wrap_line(text, 100)
        self.assertEqual(len(lines), 2)
        self.assertTrue(all(len(line) <= 100 for line in lines))
        self.assertEqual(" ".join(lines), text)
        self.assertEqual(wrap_line("short line"), ["short line"])
        self.assertEqual(wrap_line(text, 0), [text])
        self.assertEqual(wrap_line("x" * 150, 100), ["x" * 150])  # one very long word stays whole
