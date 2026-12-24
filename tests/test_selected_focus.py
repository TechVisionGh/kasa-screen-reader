import unittest

from kasa_sr.core.models import AccessibleNode, Role, State


def node(name, role, states=State.NONE):
    return AccessibleNode(runtime_id="", name=name, role=role, states=states)


class TestSelectedOnFocus(unittest.TestCase):
    def test_list_item_not_called_selected_on_focus(self):
        # Desktop icons and Explorer items are list items; landing on one must not say "selected" (JAWS/NVDA).
        n = node("PowerISO", Role.LIST_ITEM, State.SELECTED)
        self.assertNotIn("selected", n.to_summary(focus=True).lower())
        self.assertNotIn("selected", n.describe_states(focus=True))

    def test_list_item_selected_still_available_off_focus(self):
        # A real selection change (focus False) still reports "selected".
        n = node("PowerISO", Role.LIST_ITEM, State.SELECTED)
        self.assertIn("selected", n.describe_states(focus=False))

    def test_tab_still_says_selected_on_focus(self):
        # A selected tab is not implied by focus, so it keeps "selected".
        n = node("Home", Role.TAB, State.SELECTED)
        self.assertIn("selected", n.describe_states(focus=True))

    def test_checkbox_state_unaffected(self):
        self.assertIn("checked", node("Agree", Role.CHECKBOX, State.CHECKED).describe_states(focus=True))


if __name__ == "__main__":
    unittest.main()
