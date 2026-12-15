import unittest

from kasa_sr.core.models import AccessibleNode, Role, State
from kasa_sr.platform_win.runtime import state_change_words


def node(role, states=State.NONE):
    n = AccessibleNode("x", "Remember me", role)
    n.states = states
    return n


class TestStateChangeWords(unittest.TestCase):
    def test_check_box(self):
        self.assertEqual(state_change_words(node(Role.CHECKBOX), node(Role.CHECKBOX, State.CHECKED)), "checked")
        self.assertEqual(state_change_words(node(Role.CHECKBOX, State.CHECKED), node(Role.CHECKBOX)), "not checked")
        self.assertEqual(state_change_words(node(Role.CHECKBOX), node(Role.CHECKBOX, State.MIXED)),
                         "partially checked")

    def test_toggle_button_says_pressed(self):
        self.assertEqual(state_change_words(node(Role.BUTTON), node(Role.BUTTON, State.CHECKED)), "pressed")
        self.assertEqual(state_change_words(node(Role.BUTTON, State.CHECKED), node(Role.BUTTON)), "not pressed")

    def test_radio_button(self):
        self.assertEqual(state_change_words(node(Role.RADIO), node(Role.RADIO, State.SELECTED)), "checked")

    def test_expand_and_collapse(self):
        self.assertEqual(state_change_words(node(Role.TREE_ITEM, State.COLLAPSED),
                                            node(Role.TREE_ITEM, State.EXPANDED)), "expanded")
        self.assertEqual(state_change_words(node(Role.BUTTON, State.EXPANDED),
                                            node(Role.BUTTON, State.COLLAPSED)), "collapsed")

    def test_nothing_changed_says_nothing(self):
        self.assertEqual(state_change_words(node(Role.BUTTON), node(Role.BUTTON)), "")
