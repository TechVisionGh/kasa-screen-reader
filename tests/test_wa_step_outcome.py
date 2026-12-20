import unittest
from types import SimpleNamespace as N

from kasa_sr.apps.wa_actions import step_outcome
from kasa_sr.core.models import Role


def node(role, name="", dialog_title=""):
    return N(role=role, name=name, dialog_title=dialog_title)


class StepOutcomeTests(unittest.TestCase):
    def setUp(self):
        self.msg = node(Role.REGION if hasattr(Role, "REGION") else Role.LIST_ITEM, "Kofi: hello")

    def test_still_on_message_waits(self):
        self.assertEqual(step_outcome(self.msg, self.msg), "wait")
        self.assertEqual(step_outcome(None, self.msg), "wait")

    def test_menu_is_open(self):
        self.assertEqual(step_outcome(node(Role.MENU_ITEM, "Reply"), self.msg), "open")

    def test_dialog_stops_everything(self):
        # 20 December: a send dialog opened and Kasa kept pressing keys inside it
        self.assertEqual(step_outcome(node(Role.DIALOG, "Send to"), self.msg), "elsewhere")
        self.assertEqual(step_outcome(node(Role.DOCUMENT, "WhatsApp"), self.msg), "elsewhere")
        self.assertEqual(step_outcome(node(Role.BUTTON, "Send"), self.msg, walking=True), "elsewhere")
        self.assertEqual(step_outcome(node(Role.BUTTON, "Cancel"), self.msg), "elsewhere")

    def test_button_inside_message_while_walking(self):
        self.assertEqual(step_outcome(node(Role.BUTTON, "React"), self.msg, walking=True), "wait")

    def test_another_row_is_elsewhere(self):
        self.assertEqual(step_outcome(node(Role.LIST_ITEM, "Ama: hi"), self.msg), "elsewhere")


if __name__ == "__main__":
    unittest.main()
