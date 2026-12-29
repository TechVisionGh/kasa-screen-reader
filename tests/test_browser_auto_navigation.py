"""Live browser/chat focus stability regressions."""
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from kasa_sr.reading.browse_buffer import BrowseBuffer, BrowseItem
from kasa_sr.reading.browse_position import restore_position, same_document_root
from kasa_sr.platform_win.runtime import WindowsRuntime
from kasa_sr.core.models import AccessibleNode, Role


def page(items, key="root|Chat"):
    return BrowseBuffer([BrowseItem("text", label, key=rid) for rid, label in items], doc_key=key)


class AnchoredRefresh(unittest.TestCase):
    def test_title_changes_are_not_new_root(self):
        self.assertTrue(same_document_root("1.2|Chat (1)", "1.2|Chat (2)"))
        self.assertFalse(same_document_root("1.2|Chat", "1.3|Chat"))
        self.assertFalse(same_document_root("|Chat", "|Chat"))

    def test_recreated_ids_and_inserted_messages_keep_current(self):
        old = page([("a", "Previous"), ("b", "Reading this message"), ("c", "Latest")])
        old.index = 1
        new = page([("x", "New"), ("y", "Previous"), ("z", "Reading this message"), ("w", "Latest")])
        self.assertTrue(restore_position(old, new))
        self.assertEqual(new.index, 2)

    def test_recycled_id_does_not_select_other_message(self):
        old = page([("a", "Reading this message"), ("b", "Next")])
        new = page([("a", "New unrelated message"), ("c", "Reading this message"), ("b", "Next")])
        self.assertTrue(restore_position(old, new))
        self.assertEqual(new.index, 1)

    def test_duplicates_use_context_not_first_match(self):
        old = page([("1", "Same"), ("2", "Unique preceding"), ("3", "Same")])
        old.index = 2
        new = page([("x", "Same"), ("y", "Inserted"), ("z", "Unique preceding"), ("r", "Same")])
        self.assertTrue(restore_position(old, new))
        self.assertEqual(new.index, 3)

    def test_new_document_without_anchor_does_not_inherit_old_index(self):
        old = page([("a", "old one"), ("b", "old two")])
        old.index = 1
        new = page([("x", "new one"), ("y", "new two")], "root|New page")
        self.assertFalse(restore_position(old, new, allow_index_fallback=False))
        self.assertEqual(new.index, 0)


class RuntimeFocus(unittest.TestCase):
    def make(self):
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.buffer = page([("a", "message"), ("b", "next"), ("c", "footer")])
        rt.buffer.index = 1
        rt.mode = "browse"
        rt.sr = SimpleNamespace(settings=SimpleNamespace(per_app_mode={}, browse_mode_off_apps=[],
                                 focus_mode_on_focus=True, auto_browse_when_leaving_field=True,
                                 debug_log=False), speech=Mock())
        rt._set_live_document = Mock()
        rt._request = Mock()
        rt.log = Mock()
        rt.say = Mock()
        rt._browser_transition_active = lambda: False
        rt._last_key_time = 0
        rt.AFTER_PRESS_CHECKS = (0,)
        return rt

    def reader(self):
        reader = Mock()
        reader.web_document_for_focus.return_value = (SimpleNamespace(CurrentName="Chat"), None)
        reader.runtime_key.return_value = "root"
        reader.last_application_role = False
        return reader

    def node(self):
        return AccessibleNode("c", "footer", Role.BUTTON, "KasaBrowser",
                              framework_id="Chrome", window_title="Chat - Kasa Browser")

    def test_background_focus_does_not_relocate_virtual_cursor(self):
        rt = self.make()
        rt._update_document(self.reader(), self.node())
        self.assertEqual(rt.buffer.index, 1)

    def test_intentional_tab_follows_focus(self):
        rt = self.make()
        rt._last_field_tab = time.monotonic()
        rt._update_document(self.reader(), self.node())
        self.assertEqual(rt.buffer.index, 2)

    def test_unread_count_title_is_rebuilt_not_reopened(self):
        rt = self.make()
        reader = self.reader()
        reader.web_document_for_focus.return_value = (SimpleNamespace(CurrentName="Chat (2)"), None)
        rt._update_document(reader, self.node())
        self.assertEqual(rt.buffer.index, 1)
        rt._request.assert_called_with("refresh_bg")

    def test_post_press_news_does_not_replace_or_move_buffer(self):
        rt = self.make()
        before = rt.buffer
        reader = self.reader()
        reader.build_browse_buffer.return_value = page([("a", "message"), ("b", "next"),
                                                        ("d", "new reply"), ("c", "footer")])
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10):
            rt._report_what_appeared(reader, before)
        self.assertIs(rt.buffer, before)
        self.assertEqual(rt.buffer.index, 1)
        rt.sr.speech.speak.assert_called_once()

    def test_delayed_activation_cannot_cross_documents(self):
        rt = self.make()
        old = rt.buffer
        rt.buffer = page([("b", "next")], key="another|Chat")
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10):
            rt._activate_again(old.current, 10, old)
        rt._request.assert_not_called()


if __name__ == "__main__":
    unittest.main()
