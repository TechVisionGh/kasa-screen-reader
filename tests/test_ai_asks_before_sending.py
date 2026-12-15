import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from kasa_sr.platform_win.runtime import WindowsRuntime


class TestAskBeforeSendingScreen(unittest.TestCase):
    def make(self, answer, protected=False, private=False, key=True):
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.log, rt._save_settings_soon = Mock(), Mock()
        rt.sr = SimpleNamespace(settings=SimpleNamespace(ai_cloud_apps=[]),
                                security=SimpleNamespace(private_mode=private))
        rt._ai_provider = lambda picture=False: (None, "Setup")
        rt._focus_node = lambda: SimpleNamespace(is_protected=protected)
        own = object() if key else None
        rt._router = lambda: SimpleNamespace(cloud=lambda: own, cloud_provider="gemini")
        rt._ask_user = Mock(return_value=answer)
        return rt, own

    def test_yes_this_time_sends_once(self):
        rt, own = self.make("Yes, this time")
        self.assertIs(rt._ai_provider_asking()[0], own)
        self.assertEqual(rt.sr.settings.ai_cloud_apps, [])

    def test_always_remembers_the_app(self):
        rt, own = self.make("Yes, always for Setup")
        self.assertIs(rt._ai_provider_asking()[0], own)
        self.assertEqual(rt.sr.settings.ai_cloud_apps, ["Setup"])

    def test_no_sends_nothing(self):
        rt, _ = self.make("No")
        self.assertIsNone(rt._ai_provider_asking()[0])

    def test_password_box_and_private_mode_never_ask(self):
        for kwargs in ({"protected": True}, {"private": True}):
            rt, _ = self.make("Yes, this time", **kwargs)
            self.assertIsNone(rt._ai_provider_asking()[0])
            rt._ask_user.assert_not_called()

    def test_without_a_key_nothing_is_asked(self):
        rt, _ = self.make("Yes, this time", key=False)
        self.assertIsNone(rt._ai_provider_asking()[0])
        rt._ask_user.assert_not_called()
