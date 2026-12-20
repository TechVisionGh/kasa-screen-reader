"""Browse mode W (spelling errors), Z (divisions) and semicolon (mouse over elements), read from the page (0.55.33)."""
import unittest

from kasa_sr.reading.browse_buffer import PROFILE_QUICK_NAV
from test_profile_web_navigation import build


class WebExtras(unittest.TestCase):
    def setUp(self):
        previous = dict(PROFILE_QUICK_NAV)
        self.addCleanup(lambda: (PROFILE_QUICK_NAV.clear(), PROFILE_QUICK_NAV.update(previous)))
        PROFILE_QUICK_NAV.clear()

    def page(self):
        b, _ = build([
            {30003: 50020, 30005: "Start"},
            {30003: 50026, 30005: ""},                                        # a div
            {30003: 50020, 30005: "Inside the division"},
            {30003: 50005, 30005: "Products", 30102: "haspopup=menu"},        # opens a menu
            {30003: 50020, 30005: "recieve", 30102: "invalid=spelling"},      # spelling error
            {30003: 50020, 30005: "they is", 30102: "invalid=grammar"},
        ])
        return b

    def test_spelling_errors(self):
        b = self.page()
        item, words = b.quick_nav("w")
        self.assertEqual(words, "Spelling error. recieve")
        item, words = b.quick_nav("w")
        self.assertEqual(words, "Grammar error. they is")
        self.assertEqual(b.quick_nav("w")[1], "No next spelling error.")

    def test_division_and_mouse_over(self):
        b = self.page()
        item, words = b.quick_nav("z")
        self.assertIn("Inside the division", words)
        item, words = b.quick_nav(";")
        self.assertTrue(words.startswith("Mouse over element. Products"))

    def test_profile_keys(self):
        from kasa_sr.core.keyboard_profiles import QUICK_NAV_CHANGES
        self.assertEqual(QUICK_NAV_CHANGES["navigator"]["w"], ("spelling error", None))
        self.assertEqual(QUICK_NAV_CHANGES["classic"]["z"], ("division", None))
        self.assertEqual(QUICK_NAV_CHANGES["classic"][";"], ("mouse over", None))


if __name__ == "__main__":
    unittest.main()
