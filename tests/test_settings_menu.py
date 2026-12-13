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
        self.assertEqual(m.choose(st, "Keyboard layout: Caps Lock and Insert"), "layout")
        self.assertEqual(st.kasa_keys, "capslock,insert")
        st.kasa_keys = "insert"
        self.assertEqual(m.layout_of(st.kasa_keys), "insert")
        self.assertEqual(m.lines(st)[0], "Keyboard layout: Insert only")

    def test_insert_user_can_enable_both_keys_without_restart(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from kasa_sr.platform_win.runtime import WindowsRuntime
        from kasa_sr.platform_win.keyboard_hook import VK_CAPITAL, VK_INSERT

        runtime = WindowsRuntime.__new__(WindowsRuntime)
        runtime.sr = SimpleNamespace(settings=UserSettings(kasa_keys="insert"))
        runtime.hook = SimpleNamespace(tracker=SimpleNamespace(kasa_vks={VK_INSERT}))
        runtime._ask_user = Mock(return_value="Use Caps Lock and Insert")
        runtime._say_after_box = Mock()
        runtime._save_settings_soon = Mock()
        runtime._choose_kasa_modifier()
        self.assertEqual(runtime.hook.tracker.kasa_vks, {VK_CAPITAL, VK_INSERT})
        self.assertEqual(runtime._ask_user.call_args.kwargs["selected"], 2)

    def test_close(self):
        self.assertIsNone(m.choose(UserSettings(), m.CLOSE))


if __name__ == "__main__":
    unittest.main()
