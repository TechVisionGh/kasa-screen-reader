import sys
import unittest

from kasa_sr.core.settings import UserSettings
from kasa_sr.core.settings_menu import CATEGORIES, SWITCHES


def sample_data():
    s = UserSettings()
    return {"drivers": [{"id": "sapi5", "label": "Windows voices", "voices": [], "selected": ""}],
            "synth": "Windows voices", "rate": 100, "volume": 80,
            "layouts": ["Desktop", "Laptop", "Insert"], "layout": "Desktop",
            "categories": [{"name": n, "items": [{"label": l, "key": k, "checked": bool(getattr(s, k))}
                                                 for k, l in pairs]} for n, pairs in CATEGORIES],
            "punctuation_levels": ["none", "some", "most", "all"], "punctuation": "some",
            "line_length": 100, "category": "General", "selftest": True}


class TestCategories(unittest.TestCase):
    def test_nvda_like_categories_in_order(self):
        names = [n for n, _ in CATEGORIES]
        self.assertEqual(names[:6], ["General", "Speech", "Keyboard", "Mouse", "Browse mode", "Object presentation"])

    def test_every_setting_exists_once(self):
        keys = [k for k, _ in SWITCHES]
        self.assertEqual(len(keys), len(set(keys)))
        s = UserSettings()
        for k in keys:
            self.assertTrue(hasattr(s, k), k)


@unittest.skipUnless(sys.platform == "win32", "the settings window is Windows Forms")
class TestSettingsWindow(unittest.TestCase):
    def test_every_category_shows_its_check_boxes_with_their_state(self):
        from kasa_sr.platform_win.settings_dialog import open_settings
        snapshots = list(open_settings(sample_data()))
        report = snapshots[0]["selftest"]
        self.assertEqual([r["category"] for r in report], [n for n, _ in CATEGORIES])
        expected = {n: [(l, bool(getattr(UserSettings(), k))) for k, l in pairs] for n, pairs in CATEGORIES}
        for page in report:
            self.assertTrue(page["visible"], page["category"])
            self.assertEqual(page["group"], page["category"])
            got = [(c["text"], c["checked"]) for c in (page["checks"] or [])]
            self.assertEqual(got, expected[page["category"]], page["category"])
            for c in page["checks"] or []:
                self.assertEqual(c["name"], c["text"])  # every check box has its label as its name
