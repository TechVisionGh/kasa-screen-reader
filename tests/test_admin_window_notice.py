import unittest

from kasa_sr.core.settings import UserSettings
from kasa_sr.core.settings_menu import CATEGORIES


class AdminWindowNoticeTests(unittest.TestCase):
    def test_setting_on_by_default_and_in_menu(self):
        self.assertTrue(UserSettings().announce_admin_windows)
        names = [name for _, items in CATEGORIES for name, _ in items]
        self.assertIn("announce_admin_windows", names)
