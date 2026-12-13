import unittest

from kasa_sr.core.models import AccessibleNode, Role
from kasa_sr.core.office_roles import fix_role, is_noise


class TestOffice(unittest.TestCase):
    def test_excel_cell(self):
        n = AccessibleNode("1", "B2", Role.ROW, app_name="EXCEL")
        fix_role(n, "XLSpreadsheetCell")
        self.assertEqual(n.role, Role.CELL)

    def test_powerpoint_placeholder(self):
        n = AccessibleNode("1", "Title Placeholder 1", Role.IMAGE, app_name="POWERPNT")
        fix_role(n, "")
        self.assertIn("placeholder", n.to_summary())
        self.assertNotIn("image", n.to_summary())

    def test_noise(self):
        self.assertTrue(is_noise(AccessibleNode("1", "", Role.REGION, app_name="EXCEL", class_name="EXCEL6"), False))
        self.assertTrue(is_noise(AccessibleNode("2", "Formula", Role.EDIT, app_name="EXCEL"), True))
        self.assertFalse(is_noise(AccessibleNode("2", "Formula", Role.EDIT, app_name="EXCEL"), False))  # F2: said
        self.assertFalse(is_noise(AccessibleNode("3", "", Role.REGION, app_name="explorer"), False))


if __name__ == "__main__":
    unittest.main()
