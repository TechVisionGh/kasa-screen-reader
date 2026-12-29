import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from kasa_sr.platform_win import runtime as rtmod
from kasa_sr.core.models import Role
from kasa_sr.platform_win.runtime import WindowsRuntime
from kasa_sr.reading.browse_buffer import BUTTON, BrowseItem


class TestCollapseFallback(unittest.TestCase):
    def make(self, states_after):
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.say, rt.log, rt.buffer = Mock(), Mock(), None
        states = iter(states_after)
        rt._button_state = lambda el: next(states)
        rt._try_expand_pattern = Mock()
        rt._click_element = Mock()
        return rt

    def test_slow_press_is_observed_without_a_second_action(self):
        before = ("Ran command", None, 0)
        rt = self.make([before, ("Ran command", None, 1)])
        item = BrowseItem(BUTTON, "Ran command", states=["collapsed"])
        with patch.object(rtmod.time, "sleep"):
            rt._say_button_change(object(), before, item)
        rt._try_expand_pattern.assert_not_called()
        rt._click_element.assert_not_called()
        rt.say.assert_called_with("expanded", rtmod.SpeechPriority.KEYBOARD_NAV)

    def test_a_button_that_works_is_not_clicked(self):
        before = ("Ran command", None, 0)
        rt = self.make([("Ran command", None, 1)])
        with patch.object(rtmod.time, "sleep"):
            rt._say_button_change(object(), before, BrowseItem(BUTTON, "Ran command", states=["collapsed"]))
        rt._click_element.assert_not_called()
        rt.say.assert_called_with("expanded", rtmod.SpeechPriority.KEYBOARD_NAV)

    def test_ordinary_buttons_are_never_clicked_again(self):
        before = ("Like", 0, None)
        rt = self.make([before, before])
        with patch.object(rtmod.time, "sleep"):
            rt._say_button_change(object(), before, BrowseItem(BUTTON, "Like"))
        rt._click_element.assert_not_called()
        rt.say.assert_not_called()

    def test_unchanged_state_does_not_prove_failure(self):
        before = ("Ran command", None, 0)
        rt = self.make([before] * 4)
        with patch.object(rtmod.time, "sleep"):
            rt._say_button_change(object(), before, BrowseItem(BUTTON, "Ran command", states=["collapsed"]))
        rt.say.assert_not_called()
        rt._try_expand_pattern.assert_not_called()
        rt._click_element.assert_not_called()


class TestWhatsAppHomeEnd(unittest.TestCase):
    def make(self, classes):
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt._keyboard_focus_is_current = lambda: True
        rt._browser_key = Mock()
        rt._wa_active, rt._wa_composer, rt.mode = True, False, "app"
        rt._focus_node = lambda: SimpleNamespace(class_name=classes, name="Ama, Are you coming?")
        return rt

    def test_home_and_end_on_a_chat_row(self):
        rt = self.make("x1 focusable-list-item x2")
        self.assertEqual(rt._intercept_key(0x24, set()), "wa:home")
        self.assertEqual(rt._intercept_key(0x23, set()), "wa:end")

    def test_home_in_the_message_box_stays_with_whatsapp(self):
        rt = self.make("x1 focusable-list-item")
        rt._wa_composer = True
        self.assertIsNone(rt._intercept_key(0x24, set()))
        self.assertIsNone(rt._intercept_key(0x24, {"Shift"}))


class TestWhatsAppMenuOpen(unittest.TestCase):
    """While a WhatsApp context menu is open, Enter/Space/Home/End/context must NOT be hijacked as message
    shortcuts, or activating Delete throws focus into the message box (owner, 23 December)."""

    def make(self):
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt._keyboard_focus_is_current = lambda: True
        rt._browser_key = Mock()
        rt._wa_active, rt._wa_composer, rt.mode = True, False, "app"
        rt._wa_in_conversation = lambda node: True
        # WhatsApp still reports the message behind the menu as focused.
        rt._focus_node = lambda: SimpleNamespace(class_name="x1 focusable-list-item", name="Ama, hello",
                                                 role=Role.REGION)
        return rt

    def test_enter_activates_the_menu_item_when_menu_open(self):
        rt = self.make()
        rt._wa_menu_open = True
        self.assertIsNone(rt._intercept_key(0x0D, set()))   # Enter -> menu item, not wa:reply
        self.assertIsNone(rt._intercept_key(0x24, set()))   # Home -> native, not wa:home
        self.assertIsNone(rt._intercept_key(0x5D, set()))   # context key -> native, not wa:menu

    def test_enter_still_replies_when_no_menu_open(self):
        rt = self.make()
        rt._wa_menu_open = False
        rt.sr = SimpleNamespace(settings=SimpleNamespace(whatsapp_enter_replies=True))
        self.assertEqual(rt._intercept_key(0x0D, set()), "wa:reply")
