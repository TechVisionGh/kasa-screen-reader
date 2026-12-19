import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from kasa_sr.core.settings import migrate
from kasa_sr.platform_win.runtime import WindowsRuntime
from kasa_sr.reading.browse_buffer import TEXT, BrowseBuffer, BrowseItem


def page(n=50, key="doc|Claude"):
    b = BrowseBuffer([BrowseItem(TEXT, f"line {i}", key=str(i)) for i in range(n)], title="Claude", doc_key=key)
    return b


class TestBackToAPage(unittest.TestCase):
    def make(self):
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.places = Mock()
        rt.mode, rt._buffer_page, rt._buffer_focus_key = "browse", "claude|Claude", "f1"
        return rt

    def test_leaving_keeps_the_page_and_coming_back_restores_the_place(self):
        rt = self.make()
        rt.buffer = page()
        rt.buffer.index = 37
        rt._remember_place()
        hit = rt._cached_buffer("doc|Claude")
        self.assertIsNotNone(hit)
        self.assertEqual(hit[0].index, 37)
        self.assertEqual(hit[1], "browse")
        self.assertIsNone(rt._cached_buffer("doc|Claude"))  # taken once

    def test_only_recent_pages_are_kept(self):
        rt = self.make()
        for i in range(12):
            rt.buffer = page(key=f"doc{i}")
            rt._remember_place()
        self.assertLessEqual(len(rt._buffer_cache), rt.BUFFER_CACHE_SIZE)
        self.assertIsNone(rt._cached_buffer("doc0"))
        self.assertIsNotNone(rt._cached_buffer("doc11"))


class TestSpeaksOnlyWhenAsked(unittest.TestCase):
    def test_hints_and_label_guesses_are_off_after_update(self):
        data = migrate({"version": 6, "usage_hints": True, "ai_auto_labels": True})
        self.assertFalse(data["usage_hints"])
        self.assertFalse(data["ai_auto_labels"])
        from kasa_sr.core.settings import SETTINGS_VERSION
        self.assertEqual(data["version"], SETTINGS_VERSION)
