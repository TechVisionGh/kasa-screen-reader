import unittest

from kasa_sr.core import settings_menu as m
from kasa_sr.core.settings import UserSettings


class TestSettingsMenu(unittest.TestCase):
    def test_lines_and_switch(self):
        st = UserSettings()
        ls = m.lines(st)
        self.assertTrue(ls[0].startswith("Keyboard layout: "))
        self.assertEqual(ls[-1], m.CLOSE)
        line = next(x for x in ls if x.startswith("Usage hints"))
        before = st.usage_hints
        self.assertEqual(m.choose(st, line), "usage_hints")
        self.assertEqual(st.usage_hints, not before)
        self.assertTrue(m.lines(st)[m.index_of(m.lines(st), "usage_hints")].startswith("Usage hints"))

    def test_layout(self):
        st = UserSettings()
        st.kasa_keys = "capslock,insert"
        self.assertEqual(m.layout_of(st.kasa_keys), "desktop")
        m.choose(st, "Keyboard layout: desktop")
        self.assertEqual(st.kasa_keys, "capslock")
        self.assertEqual(m.layout_of(st.kasa_keys), "laptop")

    def test_close(self):
        self.assertIsNone(m.choose(UserSettings(), m.CLOSE))


if __name__ == "__main__":
    unittest.main()
