"""0.55.27: chat list rows, Enter and Space, and the browser welcome (owner, 20 December)."""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

from kasa_sr.ai.media_focus import may_hide_picture
from kasa_sr.core.models import AccessibleNode, Role, State
from kasa_sr.platform_win import runtime as rtmod
from kasa_sr.platform_win.runtime import WindowsRuntime, state_change_words
from kasa_sr.reading.browse_buffer import BUTTON, BrowseItem


def node(role, states=State.NONE):
    return AccessibleNode(runtime_id=("t",), name="Remember me", role=role, app_name="chrome", window_title="w",
                          states=states)


class ChatListRowsAreNotStickers(unittest.TestCase):
    def test_a_chat_list_row_mentioning_a_sticker(self):
        self.assertFalse(may_hide_picture("Sticker", (97, 287, 554, 109)))  # the row from the owner's log

    def test_a_sticker_message(self):
        self.assertTrue(may_hide_picture("Sticker", (97, 300, 554, 200)))
        self.assertFalse(may_hide_picture("", (97, 300, 554, 200)))


class NoUnreadableStates(unittest.TestCase):
    def test_unread_state_is_not_a_change(self):
        self.assertEqual(state_change_words(node(Role.CHECKBOX), node(Role.CHECKBOX, State.CHECK_UNKNOWN)), "")
        self.assertEqual(state_change_words(node(Role.CHECKBOX), node(Role.CHECKBOX, State.CHECKED)), "checked")

    def test_browse_check_box_never_says_unavailable(self):
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.say = Mock()
        item = BrowseItem("checkbox", "Remember me", states=["not checked"], handle=object())
        reader = NS(element_to_node=lambda handle: node(Role.CHECKBOX, State.CHECK_UNKNOWN))
        rt._browse_check_state(reader, item, attempt=2)
        rt.say.assert_not_called()


class NoSecondPressAfterFocusMoves(unittest.TestCase):
    def test_a_press_that_opened_a_menu_is_not_repeated(self):
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.say, rt.log, rt.buffer = Mock(), Mock(), None
        before = ("Options", None, 0)
        rt._button_state = lambda el: before  # the old element still says collapsed
        rt._try_expand_pattern, rt._click_element = Mock(), Mock()
        keys = iter(["button", "menu item", "menu item", "menu item"])
        rt._focus_key = lambda: next(keys)
        with patch.object(rtmod.time, "sleep"):
            rt._say_button_change(object(), before, BrowseItem(BUTTON, "Options", states=["collapsed"]))
        rt._try_expand_pattern.assert_not_called()
        rt._click_element.assert_not_called()


if __name__ == "__main__":
    unittest.main()


class ReplyNotFoundOnlyInOptions(unittest.TestCase):
    def test_only_when_the_options_are_open(self):
        from kasa_sr.platform_win.runtime import wa_options_open
        self.assertTrue(wa_options_open(node(Role.MENU_ITEM)))
        self.assertTrue(wa_options_open(node(Role.BUTTON)))  # some versions show the options as buttons
        self.assertFalse(wa_options_open(node(Role.EDIT)))      # the group opened: you are in its message box
        self.assertFalse(wa_options_open(node(Role.REGION)))
        self.assertFalse(wa_options_open(None))


class AfterPressStaysNearby(unittest.TestCase):
    def test_new_content_near_the_press(self):
        from kasa_sr.reading.page_news import near_press
        self.assertTrue(near_press([12], 10))   # a message right after the button
        self.assertTrue(near_press([3], 10))    # a key shown above it
        self.assertFalse(near_press([84], 10))  # the end of the page changed: stay on Download
