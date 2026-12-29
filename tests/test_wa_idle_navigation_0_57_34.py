import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
from kasa_sr.apps.wa_idle_navigation import observe, recover
from kasa_sr.platform_win import uia_helper


def node(rid, role, name, cls=""):
    return NS(runtime_id=rid, role=NS(value=role), name=name, class_name=cls, is_protected=False)


def is_row(cls, role, name):
    return cls == "row" or (role == "region" and not cls)


def same(a, b):
    return a == b


class IdleNavigation(unittest.TestCase):
    def setUp(self):
        self.row = node("1", "region", "Long text " * 100, "row")
        self.anchor = self.observe(None, self.row, 1)

    def observe(self, anchor, n, keys, hwnd=42, chat=7):
        return observe(anchor, n, hwnd, chat, keys, whatsapp=True, is_row=is_row, same_wrapper=same)

    def test_long_idle_labelled_wrapper(self):
        wrapper = node("2", "list", self.row.name, "wrapper")
        anchor = self.observe(self.anchor, wrapper, 1)
        anchor = self.observe(anchor, wrapper, 1000)
        self.assertIs(recover(anchor, wrapper, 42, 7, same_wrapper=same), self.row)

    def test_blank_wrapper_is_not_a_message_and_requires_passive_transition(self):
        wrapper = node("2", "region", "")
        self.assertIsNone(self.observe(self.anchor, wrapper, 2))
        anchor = self.observe(self.anchor, wrapper, 1)
        self.assertIs(recover(anchor, wrapper, 42, 7, same_wrapper=same), self.row)
        self.assertIsNone(self.observe(anchor, node("3", "region", ""), 2))

    def test_never_recover_in_other_chat_window_or_editor(self):
        wrapper = node("2", "list", self.row.name)
        anchor = self.observe(self.anchor, wrapper, 1)
        for hwnd, chat in [(43, 7), (42, 8)]:
            self.assertIsNone(recover(anchor, wrapper, hwnd, chat, same_wrapper=same))
        editor = node("2", "edit", "")
        self.assertIsNone(recover(anchor, editor, 42, 7, same_wrapper=same))
        self.assertIsNone(self.observe(anchor, editor, 1))
        self.assertIsNone(self.observe(anchor, node("5", "list", "other messages"), 1))

    def test_native_down_already_on_adjacent_row_not_moved_twice(self):
        focus = Mock()
        focus.GetRuntimeId.return_value = [2]
        focus.CurrentClassName = "row"
        focus.CurrentName = "Next message"
        prev = Mock()
        prev.GetRuntimeId.return_value = [1]
        prev.CurrentName = self.row.name
        uia = Mock()
        uia.GetFocusedElement.return_value = focus
        with patch.object(uia_helper, "sibling_find", return_value={"found": True, "_el": prev}) as find:
            result = uia_helper.wa_find(uia, False, "1", self.row.name, [], float("inf"),
                                         lambda: False, is_row, verify_up=True)
            self.assertIs(result["_el"], focus)
            self.assertTrue(find.call_args.args[2])  # reverse neighbour: up

    def test_focus_failure_fails_closed(self):
        uia, target = Mock(), Mock()
        uia.GetFocusedElement.side_effect = RuntimeError("stale")
        self.assertFalse(uia_helper.apply_focus(uia, target, "1")["moved"])
        target.SetFocus.assert_not_called()
