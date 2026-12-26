import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from kasa_sr.core.models import AccessibleNode, Role
from kasa_sr.core.settings import UserSettings, migrate
from kasa_sr.core.typing_echo import TypingEcho, speakable_char
from kasa_sr.platform_win.runtime import WindowsRuntime


def runtime(**settings):
    rt = WindowsRuntime.__new__(WindowsRuntime)
    rt.sr = SimpleNamespace(settings=UserSettings(**settings), speech=Mock(capital_pitch=4))
    return rt


class TestTypingLikeNvda(unittest.TestCase):
    def test_typed_word_is_not_repeated_by_default_and_old_settings_follow(self):
        self.assertFalse(UserSettings().echo_words)
        self.assertFalse(migrate({"version": 5, "echo_words": True})["echo_words"])
        echo = TypingEcho(echo_characters=True, echo_words=False)
        for c in "hi":
            echo.on_char(c)
        self.assertEqual(echo.on_char(" ").speak, "space")

    def test_capitals_say_cap_and_or_raise_pitch_as_chosen(self):
        rt = runtime()
        rt.say("A")
        rt.sr.speech.speak.assert_called_with("cap A", priority=rt.sr.speech.speak.call_args.kwargs["priority"],
                                              app_name="", pitch_delta=4)
        rt = runtime(say_cap_before_capitals=False)
        rt.say("A")
        self.assertEqual(rt.sr.speech.speak.call_args.args[0], "A")
        self.assertEqual(rt.sr.speech.speak.call_args.kwargs["pitch_delta"], 4)
        rt = runtime(raise_pitch_for_capitals=False)
        rt.say("A")
        self.assertEqual(rt.sr.speech.speak.call_args.kwargs["pitch_delta"], 0)
        rt.say("a")
        self.assertEqual(rt.sr.speech.speak.call_args.args[0], "a")

    def test_symbols_use_nvda_names(self):
        for char, name in {"|": "bar", "#": "number", "&": "and", "_": "line", '"': "quote", "'": "tick",
                           ",": "comma", "@": "at", "₵": "cedi"}.items():
            self.assertEqual(speakable_char(char), name)

    def test_backspace_says_the_character_kasa_saw_before_the_caret(self):
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.sr = SimpleNamespace(settings=UserSettings(), speech=Mock())
        rt.echo = TypingEcho()
        rt.say = Mock()
        rt._wake = Mock()
        rt._caret_requests = __import__("collections").deque()
        node = AccessibleNode("box", "Message", Role.EDIT)
        rt._focus_state = lambda: (False, True)
        rt._focus_node = lambda: node
        rt._char_before_caret = ("box", "k")
        rt._handle_typing("nav:8")
        rt.say.assert_called_once_with("k", rt.say.call_args.args[1], key_feedback=True)
        self.assertIsNone(rt._char_before_caret)   # until Kasa looks again
        self.assertEqual(rt._caret_requests[-1][1], None)
        rt.say.reset_mock()
        rt._handle_typing("nav:8")  # pressed again before Kasa looked: silence, never a wrong letter
        rt.say.assert_not_called()

    def test_backspace_never_reads_protected_fields(self):
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.sr = SimpleNamespace(settings=UserSettings(), speech=Mock())
        rt.echo = TypingEcho()
        rt.say = Mock()
        rt._wake = Mock()
        rt._caret_requests = __import__("collections").deque()
        rt._focus_state = lambda: (True, True)
        rt._focus_node = lambda: AccessibleNode("pin", "PIN", Role.PASSWORD_EDIT)
        rt._char_before_caret = ("pin", "7")
        rt._handle_typing("nav:8")
        self.assertNotIn("7", str(rt.say.call_args))


if __name__ == "__main__":
    unittest.main()


class TestArrowsInEmptyBox(unittest.TestCase):
    def make(self):
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.say = Mock()
        rt._focus_state = lambda: (False, True)
        rt._describe_caret_pictures = Mock()
        reader = Mock()
        reader.read_caret.return_value = None  # the program gives no text at the caret
        reader.char_before_caret.return_value = None
        return rt, reader

    def test_empty_message_box_says_blank(self):
        rt, reader = self.make()
        node = AccessibleNode("box", "Write your prompt", Role.EDIT, value="")
        rt._read_editing_key(reader, node, ("box", 3, 0x28, False, False))
        self.assertEqual(rt.say.call_args.args[0], "blank")

    def test_short_text_is_read_when_the_line_is_not_given(self):
        rt, reader = self.make()
        node = AccessibleNode("box", "Search", Role.EDIT, value="hello there")
        rt._read_editing_key(reader, node, ("box", 3, 0x28, False, False))
        self.assertEqual(rt.say.call_args.args[0], "hello there")

    def test_password_box_is_never_read(self):
        rt, reader = self.make()
        node = AccessibleNode("pin", "PIN", Role.PASSWORD_EDIT, value="1234")
        rt._focus_state = lambda: (True, True)
        rt._read_editing_key(reader, node, ("pin", 3, 0x28, False, False))
        rt.say.assert_not_called()


class TestListsCloseWhenYouLeave(unittest.TestCase):
    def make(self):
        from kasa_sr.core.histories import PickList
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.log, rt.mode = Mock(), "app"
        return rt, PickList

    def test_empty_list_does_not_take_the_keys(self):
        rt, PickList = self.make()
        said = rt._open_pick(PickList("Notifications", [], str, str))
        self.assertEqual(said, "Notifications: none yet.")
        self.assertEqual(rt.mode, "app")

    def test_same_key_again_closes(self):
        rt, PickList = self.make()
        rt._open_pick(PickList("Notifications", ["a"], str, str))
        self.assertEqual(rt.mode, "pick")
        self.assertEqual(rt._open_pick(PickList("Notifications", ["a"], str, str)), "Notifications closed.")
        self.assertEqual(rt.mode, "app")

    def test_window_switch_closes_the_list(self):
        rt, PickList = self.make()
        rt.mode = "browse"
        rt._open_pick(PickList("Notifications", ["a"], str, str))
        rt._close_transient_mode("window switch")
        self.assertEqual(rt.mode, "browse")
