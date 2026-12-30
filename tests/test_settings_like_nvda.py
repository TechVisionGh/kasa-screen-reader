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
            "line_length": 100, "category": "General", "selftest": True,
            "profiles": [{"id": "standard", "layout": "desktop", "modifier": "capslock,insert",
                          "defaults": {"desktop": "capslock,insert", "laptop": "capslock,insert"}},
                         {"id": "classic", "layout": "desktop", "modifier": "insert",
                          "defaults": {"desktop": "insert", "laptop": "capslock"}},
                         {"id": "navigator", "layout": "laptop", "modifier": "capslock",
                          "defaults": {"desktop": "insert", "laptop": "capslock"}}],
            "profile": 0, "profile_labels": ["Kasa Standard", "Kasa Classic", "Kasa Navigator"],
            "layout_ids": ["desktop", "laptop"], "layout_labels": ["Desktop", "Laptop"],
            "key_ids": ["insert", "capslock", "capslock,insert"],
            "key_labels": ["Insert", "Caps Lock", "Caps Lock and Insert"], "focus": ""}


class TestCategories(unittest.TestCase):
    def test_kasa_categories_in_order(self):
        names = [n for n, _ in CATEGORIES]
        self.assertEqual(names[:8], ["General", "Speech", "Audio and headset", "Keyboard", "Notifications",
                                    "Browse mode", "Object presentation", "Documents and Office"])
        self.assertNotIn("Tools", names)
        self.assertNotIn("Help", names)
        self.assertIn("Voice tuning", names)
        self.assertIn("Privacy", names)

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
        expected = {n: [(l, bool(getattr(UserSettings(), k))) for k, l in pairs
                        if k not in ("progress_beeps", "progress_speak")] for n, pairs in CATEGORIES}
        for page in report:
            self.assertTrue(page["visible"], page["category"])
            self.assertEqual(page["group"], page["category"])
            got = [(c["text"], c["checked"]) for c in (page["checks"] or [])]
            self.assertEqual(got, expected[page["category"]], page["category"])
            if page["category"] == "Object presentation":
                self.assertEqual(page["progress_mode"], "Beep progress bar updates")
            if page["category"] == "General":
                actions = [(a["name"], a["action"], a["enabled"]) for a in page["actions"]]
                self.assertEqual(actions, [
                    ("Windows permission screens", "secure_screens", True),
                    ("NVDA automatic restart diagnosis and repair", "nvda_restart_repair", True)])
            for c in page["checks"] or []:
                self.assertEqual(c["name"], c["text"])  # every check box has its label as its name


@unittest.skipUnless(sys.platform == "win32", "the settings window is Windows Forms")
class TestTabOrder(unittest.TestCase):
    """Kasa+K window (owner, 20 December): Tab goes from the category list through every setting of the page to
    OK, Cancel and Apply; Shift+Tab goes back."""

    def stops(self, page):
        from kasa_sr.core.kasa_menu import help_buttons, tool_buttons
        from kasa_sr.platform_win.settings_dialog import open_settings
        data = sample_data()
        data["tool_buttons"] = [{"label": l, "action": a} for l, a in tool_buttons()]
        data["help_buttons"] = [{"label": l, "action": a} for l, a in help_buttons()]
        data["taborder"] = page
        return list(open_settings(data))[0]["taborder"]

    def test_speech_page(self):
        stops = self.stops("Speech")
        names = [s.split("|")[0] for s in stops]
        for name in ("Synthesizer", "Voice", "Rate, percent", "Punctuation level"):
            self.assertIn(name, names)  # the name alone: no & read aloud before it (owner, 20 December)
        self.assertFalse([n for n in names if "&" in n and not n.startswith("back:")], names)
        self.assertEqual([s.split("|")[1] for s in stops[-4:-1]], ["&OK", "&Cancel", "&Apply"])
        self.assertEqual(stops[-1], "back:&Cancel")

    def test_general_permission_actions_are_first_keyboard_stops(self):
        stops = self.stops("General")
        names = [s.split("|")[0] for s in stops]
        self.assertEqual(names[:2], ["Windows permission screens", "NVDA automatic restart diagnosis and repair"])

    def test_tools_and_help_are_native_menu_actions(self):
        from kasa_sr.core.kasa_menu import help_buttons, tool_buttons
        from kasa_sr.platform_win.settings_dialog import open_settings
        data = sample_data()
        data["tool_buttons"] = [{"label": l, "action": a} for l, a in tool_buttons()]
        data["help_buttons"] = [{"label": l, "action": a} for l, a in help_buttons()]
        result = list(open_settings(data))[0]
        actual = {item["action"] for item in result["menu"]}
        self.assertEqual(actual, {a for _, a in tool_buttons() + help_buttons()} | {"virtualdj"})
        self.assertNotIn("Tools", [p["category"] for p in result["selftest"]])
        self.assertNotIn("Help", [p["category"] for p in result["selftest"]])


class TestKeyboardPage(unittest.TestCase):
    """Kasa+Ctrl+Shift+K and the Keyboard page: one window, arrows choose, Tab moves, OK saves (like NVDA)."""

    def runtime(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from kasa_sr.platform_win.runtime import WindowsRuntime
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.sr = SimpleNamespace(settings=UserSettings(), input_manager=Mock())
        rt.log = Mock()
        rt._apply_keyboard_profile = Mock()
        return rt

    def test_page_offers_each_profile_with_its_own_layout_and_key(self):
        rt = self.runtime()
        rt.sr.settings.navigator_layout = "laptop"
        rt.sr.settings.navigator_modifier = "capslock"
        data = rt._keyboard_choices_data()
        self.assertEqual([p["id"] for p in data["profiles"]], ["standard", "classic", "navigator"])
        self.assertEqual(data["profile"], 0)
        nav = data["profiles"][2]
        self.assertEqual((nav["layout"], nav["modifier"]), ("laptop", "capslock"))
        self.assertEqual(nav["defaults"], {"desktop": "capslock,insert", "laptop": "capslock,insert"})

    def test_ok_applies_profile_layout_and_key_at_once(self):
        rt = self.runtime()
        said = rt._apply_keyboard_draft({"profile": "classic", "profile_layout": "laptop", "modifier": "capslock"})
        st = rt.sr.settings
        self.assertEqual((st.keyboard_profile, st.classic_layout, st.classic_modifier), ("classic", "laptop", "capslock"))
        rt._apply_keyboard_profile.assert_called_once()
        self.assertIn("Kasa Classic, Laptop layout", said)

    def test_nothing_changed_says_nothing_extra(self):
        rt = self.runtime()
        self.assertEqual(rt._apply_keyboard_draft({"profile": "standard", "profile_layout": "desktop",
                                                   "modifier": rt.sr.settings.kasa_keys}), "")

    def test_standard_profile_sets_kasa_keys(self):
        rt = self.runtime()
        rt._apply_keyboard_draft({"profile": "standard", "profile_layout": "desktop", "modifier": "insert"})
        self.assertEqual(rt.sr.settings.kasa_keys, "insert")
