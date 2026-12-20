"""Regression tests for truthful, concise check-state speech in focus and browse mode."""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock

from kasa_sr.core.models import AccessibleNode, Role, State
from kasa_sr.platform_win.runtime import WindowsRuntime, state_change_words
from kasa_sr.platform_win.uia_adapter import (
    UIAReader, WindowsAccessibilityAdapter, UIA_TOGGLE_STATE, UIA_SELECTION_ITEM_IS_SELECTED,
    UIA_LEGACY_STATE, UIA_LEGACY_NAME, UIA_EXPAND_COLLAPSE_STATE, _check_flags, _state_property,
)
from kasa_sr.reading.browse_buffer import BrowseItem


def node(role, states=State.NONE, rid="1"):
    return AccessibleNode(rid, "Remember me", role, states=states)


class TestCheckStates(unittest.TestCase):
    def test_one_label_for_focus_and_state_changes(self):
        for flags, text in ((State.CHECKED, "checked"), (State.NONE, "not checked"),
                            (State.MIXED, "mixed selection"), (State.CHECK_UNKNOWN, "check state unavailable")):
            with self.subTest(flags=flags):
                n = node(Role.CHECKBOX, flags | State.SELECTED)
                self.assertEqual(n.describe_states(), [text])
                self.assertEqual(n.to_summary(), "Remember me, checkbox, " + text)
                self.assertEqual(state_change_words(n, n), "")
        self.assertEqual(state_change_words(node(Role.CHECKBOX, State.MIXED),
                                             node(Role.CHECKBOX, State.CHECKED)), "checked")

    def test_radio_does_not_say_checked_twice(self):
        before = node(Role.RADIO)
        after = node(Role.RADIO, State.CHECKED | State.SELECTED)
        self.assertEqual(after.describe_states(), ["checked"])
        self.assertEqual(state_change_words(before, after), "checked")

    def test_spurious_mixed_state_on_other_controls(self):
        for role in (Role.LIST_ITEM, Role.TREE_ITEM, Role.MENU_ITEM, Role.BUTTON, Role.TEXT):
            with self.subTest(role=role):
                self.assertEqual(node(role, State.MIXED).describe_states(), [])
                self.assertEqual(state_change_words(node(role), node(role, State.MIXED)), "")

    def test_toggle_and_legacy_precedence(self):
        self.assertEqual(_check_flags(Role.CHECKBOX, 0, True, 0x20), {"checked": False, "mixed": False})
        self.assertEqual(_check_flags(Role.CHECKBOX, 1, None, 0x20), {"checked": True, "mixed": False})
        self.assertEqual(_check_flags(Role.CHECKBOX, 2, None, 0x10), {"checked": False, "mixed": True})
        self.assertEqual(_check_flags(Role.CHECKBOX, None, None, 0x10), {"checked": True})
        self.assertEqual(_check_flags(Role.CHECKBOX, None, None, 0x20), {"mixed": True})
        self.assertEqual(_check_flags(Role.CHECKBOX, None, None, 0), {"checked": False})
        self.assertEqual(_check_flags(Role.CHECKBOX, None, None, None), {"check_unknown": True})
        self.assertEqual(_check_flags(Role.RADIO, 0, True, 0), {"checked": True})

    def test_unsupported_default_not_a_valid_state(self):
        for cached in (True, False):
            e = NS(GetCurrentPropertyValue=lambda pid: 0, GetCachedPropertyValue=lambda pid: 0,
                   GetCurrentPropertyValueEx=lambda pid, ignore: object(),
                   GetCachedPropertyValueEx=lambda pid, ignore: object())
            self.assertIsNone(_state_property(e, cached, UIA_TOGGLE_STATE, (int,)))
        e.GetCachedPropertyValueEx = lambda pid, ignore: False
        self.assertIsNone(_state_property(e, True, UIA_TOGGLE_STATE, (int,)))


class TestBrowseCheckStates(unittest.TestCase):
    def setUp(self):
        self.reader = UIAReader.__new__(UIAReader)
        self.reader.adapter = WindowsAccessibilityAdapter()
        self.reader._uia = NS(CreateCacheRequest=lambda: NS(AddProperty=lambda prop: None),
                              ContentViewCondition=object())

    def element(self, index, ctype, name, extra):
        props = {30003: ctype, 30005: name, **extra}
        return NS(GetRuntimeId=lambda: (index,), GetCachedPropertyValue=props.get,
                  GetCachedPropertyValueEx=lambda pid, ignore: props.get(pid),
                  GetCurrentPropertyValue=props.get,
                  GetCurrentPropertyValueEx=lambda pid, ignore: props.get(pid),
                  CurrentControlType=ctype)

    def test_browse_and_focus_match(self):
        elems = [
            self.element(1, 50002, "Enabled", {UIA_TOGGLE_STATE: 1}),
            self.element(2, 50002, "Disabled", {UIA_TOGGLE_STATE: 0, 30010: False}),
            self.element(3, 50002, "All items", {UIA_TOGGLE_STATE: 2}),
            self.element(4, 50013, "Option A", {UIA_SELECTION_ITEM_IS_SELECTED: True}),
            self.element(5, 50002, "Unknown", {}),
            self.element(6, 50002, "", {UIA_LEGACY_NAME: "Remember me", UIA_LEGACY_STATE: 0x10}),
            self.element(7, 50000, "Save", {}),
        ]
        doc = NS(FindAllBuildCache=lambda *args: NS(Length=len(elems), GetElement=elems.__getitem__),
                 GetRuntimeId=lambda: (10,), CurrentName="Settings")
        buffer = self.reader.build_browse_buffer(doc)
        self.assertEqual([it.speech() for it in buffer.items], [
            "Enabled checkbox checked", "Disabled checkbox not checked disabled", "All items checkbox mixed selection",
            "Option A radio button checked", "Unknown checkbox check state unavailable",
            "Remember me checkbox checked", "Save button",
        ])
        for element, item in zip(elems, buffer.items):
            actual = self.reader.element_to_node(element)
            if actual.role in (Role.CHECKBOX, Role.RADIO):
                self.assertIn(actual.check_state_word(), item.states)
            else:
                self.assertNotIn("collapsed", actual.describe_states())

    def test_activation_reads_provider_instead_of_inverting(self):
        runtime = WindowsRuntime.__new__(WindowsRuntime)
        runtime.say = Mock()
        item = BrowseItem("checkbox", "All items", states=["checked", "required"], handle=object())
        reader = NS(element_to_node=lambda handle: node(Role.CHECKBOX, State.MIXED))
        runtime._browse_check_state(reader, item)
        self.assertEqual(item.states, ["required", "mixed selection"])
        self.assertEqual(runtime.say.call_args.args[0], "mixed selection")
        reader.element_to_node = lambda handle: node(Role.CHECKBOX, State.MIXED)
        # Unchanged state: Kasa reads again (pages update late) and says it on the last reading (0.55.27).
        runtime._browse_check_state(reader, item, attempt=2)
        self.assertEqual(item.states, ["required", "mixed selection"])
        self.assertEqual(runtime.say.call_args.args[0], "mixed selection")

    def test_stale_focus_does_not_speak_previous_checkbox(self):
        runtime = WindowsRuntime.__new__(WindowsRuntime)
        runtime.say = Mock()
        before = node(Role.CHECKBOX)
        reader = NS(focused_element=lambda poll: object(),
                    element_to_node=lambda el: node(Role.CHECKBOX, State.CHECKED, "2"))
        runtime._state_check(reader, before)
        runtime.say.assert_not_called()

    def test_duplicate_delayed_checks_do_not_repeat(self):
        runtime = WindowsRuntime.__new__(WindowsRuntime)
        runtime.say = Mock()
        before = node(Role.CHECKBOX)
        reader = NS(focused_element=lambda poll: object(),
                    element_to_node=lambda el: node(Role.CHECKBOX, State.CHECKED))
        runtime._state_check(reader, before)
        runtime._state_check(reader, before)
        runtime.say.assert_called_once()
        self.assertEqual(runtime.say.call_args.args[0], "checked")


if __name__ == "__main__":
    unittest.main()
