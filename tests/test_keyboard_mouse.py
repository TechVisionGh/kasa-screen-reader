import unittest
from unittest.mock import Mock, patch

from kasa_sr.core.input_manager import InputManager
from kasa_sr.platform_win import mouse
from kasa_sr.platform_win.runtime import WindowsRuntime


class TestCentre(unittest.TestCase):
    def test_middle_of_rectangle(self):
        self.assertEqual(mouse.centre((10, 20, 110, 60)), (60, 40))

    def test_hidden_object_has_no_point(self):
        self.assertIsNone(mouse.centre((5, 5, 5, 30)))
        self.assertIsNone(mouse.centre(None))


class TestBindings(unittest.TestCase):
    def test_keys_are_bound(self):
        names = {b.command for b in InputManager().bindings.values()}
        for action in ("mouse_left_click", "mouse_right_click", "mouse_to_focus"):
            self.assertIn(action, names)


class TestExplorerClicks(unittest.TestCase):
    def make(self):
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.say, rt.log = Mock(), Mock()
        rt.mode, rt._explore_el = "explore", object()
        reader = Mock()
        reader.rect_of.return_value = (0, 0, 100, 40)
        return rt, reader

    def test_c_clicks_the_middle(self):
        rt, reader = self.make()
        with patch.object(mouse, "on_screen", return_value=True), patch.object(mouse, "click") as click:
            rt._explore_key(reader, "c")
        click.assert_called_once_with(50, 20, button="left", count=1)
        self.assertEqual(rt.say.call_args.args[0], "Clicked.")

    def test_r_right_clicks_and_d_double_clicks(self):
        rt, reader = self.make()
        with patch.object(mouse, "on_screen", return_value=True), patch.object(mouse, "click") as click:
            rt._explore_key(reader, "r")
            rt._explore_key(reader, "d")
        self.assertEqual(click.call_args_list[0].kwargs, {"button": "right", "count": 1})
        self.assertEqual(click.call_args_list[1].kwargs, {"button": "left", "count": 2})

    def test_enter_falls_back_to_a_click_when_activate_fails(self):
        rt, reader = self.make()
        reader.activate.return_value = "failed"
        rt._safe_activation_click = Mock(return_value="clicked")
        rt._explore_key(reader, "enter")
        rt._safe_activation_click.assert_called_once()
        self.assertIs(rt._safe_activation_click.call_args.args[1], rt._explore_el)
        self.assertEqual(rt.say.call_args.args[0], "Clicked.")

    def test_uncertain_dispatch_does_not_click_or_refocus(self):
        rt, reader = self.make()
        reader.activate.return_value = "unconfirmed"
        rt._safe_activation_click = Mock()
        rt._explore_key(reader, "enter")
        rt._safe_activation_click.assert_not_called()
        reader.activate.assert_called_once()

    def test_off_screen_object_is_not_clicked(self):
        rt, reader = self.make()
        with patch.object(mouse, "on_screen", return_value=False), patch.object(mouse, "click") as click:
            rt._explore_key(reader, "c")
        click.assert_not_called()
        self.assertIn("not on screen", rt.say.call_args.args[0])

    def test_m_moves_without_clicking(self):
        rt, reader = self.make()
        with patch.object(mouse, "on_screen", return_value=True), patch.object(mouse, "move") as move, \
                patch.object(mouse, "click") as click:
            rt._explore_key(reader, "m")
        move.assert_called_once_with(50, 20)
        click.assert_not_called()
