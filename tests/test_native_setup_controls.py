"""Native setup wizard speech: provider names, real roles and check states."""
import unittest
from types import SimpleNamespace as NS

from kasa_sr.core.models import Role, SemanticOrigin, State
from kasa_sr.platform_win.uia_adapter import UIAReader, WindowsAccessibilityAdapter


# Real UIA properties (including LegacyIAccessible role and state).
NAME, TYPE, CLASS, FRAMEWORK, FOCUSED = 30005, 30003, 30012, 30024, 30008
LEGACY_NAME, LEGACY_ROLE, LEGACY_STATE, TOGGLE = 30092, 30095, 30096, 30086


class NativeSetupControls(unittest.TestCase):
    def setUp(self):
        self.reader = UIAReader.__new__(UIAReader)
        self.reader.adapter = WindowsAccessibilityAdapter()

    def node(self, ctype, name, *, legacy_role=None, legacy_state=None,
             legacy_name=None, toggle=None, cls="Button", framework="Win32"):
        props = {TYPE: ctype, NAME: name, CLASS: cls, FRAMEWORK: framework,
                 FOCUSED: True, LEGACY_NAME: legacy_name, LEGACY_ROLE: legacy_role,
                 LEGACY_STATE: legacy_state, TOGGLE: toggle}
        el = NS(GetCurrentPropertyValue=props.get, GetRuntimeId=lambda: (123, 5),
                GetCurrentPropertyValueEx=lambda pid, ignore: props.get(pid))
        return self.reader.element_to_node(el)

    def test_launch_checkbox_recovers_role_and_checked_state(self):
        node = self.node(50025, "&Launch Eastward Farms", legacy_role=0x2C, legacy_state=0x10)
        self.assertEqual(node.to_summary(focus=True), "Launch Eastward Farms, checkbox, checked")
        self.assertEqual(node.get_property_origin("role"), SemanticOrigin.MSAA)

    def test_button_reported_checkbox_uses_legacy_role(self):
        node = self.node(50000, "&Launch Eastward Farms", legacy_role=0x2C, legacy_state=0)
        self.assertEqual(node.to_summary(focus=True), "Launch Eastward Farms, checkbox, not checked")

    def test_back_next_finish_button_labels_remove_mnemonics(self):
        for name, expected in (("&Back", "Back"), ("&Next >", "Next >"), ("&Finish", "Finish")):
            with self.subTest(name=name):
                node = self.node(50000, name, legacy_role=0x2B)
                self.assertEqual(node.to_summary(focus=True), expected + ", button")

    def test_native_text_proxy_recovers_button_role(self):
        node = self.node(50020, "button", legacy_role=0x2B, legacy_name="&Finish")
        self.assertEqual(node.to_summary(focus=True), "Finish, button")

    def test_real_uia_check_state_beats_legacy_and_unknown_is_not_guessed(self):
        node = self.node(50002, "&Launch", legacy_role=0x2B, legacy_state=0x10, toggle=0)
        self.assertEqual(node.to_summary(focus=True), "Launch, checkbox, not checked")
        node = self.node(50025, "&Launch", legacy_role=0x2C)
        self.assertEqual(node.to_summary(focus=True), "Launch, checkbox, check state unavailable")

    def test_disabled_and_mixed_native_checkbox(self):
        node = self.node(50025, "&Install", legacy_role=0x2C, legacy_state=0x21)
        self.assertEqual(node.role, Role.CHECKBOX)
        self.assertTrue(node.states & State.DISABLED)
        self.assertTrue(node.states & State.MIXED)

    def test_non_native_buttons_and_literal_ampersands_are_preserved(self):
        node = self.node(50000, "R&D", legacy_role=0x2C, legacy_state=0x10, framework="Chrome")
        self.assertEqual(node.role, Role.BUTTON)
        self.assertEqual(node.name, "R&D")
        for label, expected in (("Save && Close", "Save & Close"),
                                ("Research & Development", "Research & Development"),
                                ("R&D", "R&D"),
                                ("A && B &Continue", "A & B Continue"),
                                ("Trailing &", "Trailing &")):
            with self.subTest(label=label):
                self.assertEqual(self.node(50000, label).name, expected)

    def test_unavailable_role_does_not_guess_from_label(self):
        node = self.node(50025, "Launch this program", legacy_role=0)
        self.assertEqual(node.role, Role.UNKNOWN)
        self.assertNotIn("checked", node.to_summary(focus=True))

    def test_native_inno_control_without_framework(self):
        node = self.node(50025, "&Run program", legacy_role=0x2C, legacy_state=0,
                         cls="TNewCheckBox", framework="")
        self.assertEqual(node.to_summary(focus=True), "Run program, checkbox, not checked")

    def test_cached_provider_recovers_legacy_role_and_name(self):
        props = {TYPE: 50025, NAME: "control", CLASS: "Button", FRAMEWORK: "Win32",
                 LEGACY_ROLE: 0x2C, LEGACY_STATE: 0x10, LEGACY_NAME: "&Launch"}
        requested = []
        self.reader._uia = NS(CreateCacheRequest=lambda: NS(AddProperty=requested.append))
        el = NS(GetRuntimeId=lambda: (123, 6), GetCachedPropertyValue=props.get,
                GetCachedPropertyValueEx=lambda pid, ignore: props.get(pid))
        el.BuildUpdatedCache = lambda request: el
        actual = self.reader.element_to_node(el)
        self.assertIn(LEGACY_ROLE, requested)
        self.assertEqual(actual.to_summary(focus=True), "Launch, checkbox, checked")
        self.assertEqual(actual.get_property_origin("name"), SemanticOrigin.MSAA)

    def test_internal_mnemonic_requires_matching_access_key(self):
        from kasa_sr.core.names import native_mnemonic_label
        self.assertEqual(native_mnemonic_label("E&xit", "Alt+X"), "Exit")
        self.assertEqual(native_mnemonic_label("R&D", "Alt+R"), "R&D")


if __name__ == "__main__":
    unittest.main()
