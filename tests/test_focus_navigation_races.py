"""Regression coverage for focus ordering, recycled controls and outdated browse work."""
import threading
import time
import unittest
from queue import Queue
from unittest.mock import Mock, patch

from kasa_sr.__main__ import KasaScreenReader
from kasa_sr.core.models import AccessibleNode, Role, State
from kasa_sr.platform_win.runtime import WindowsRuntime
from kasa_sr.platform_win.uia_adapter import UIAReader
from kasa_sr.reading.browse_buffer import BrowseBuffer, BrowseItem


def node(rid, name, role=Role.BUTTON, **kw):
    return AccessibleNode(rid, name, role, app_name="notepad", window_title="Notepad",
                          framework_id="Win32", **kw)


class TestFocusEventOrdering(unittest.TestCase):
    def test_cached_event_does_not_mask_new_navigation(self):
        reader = UIAReader.__new__(UIAReader)
        previous, current = object(), object()
        reader._event_el = previous
        reader._event_hwnd = 10
        reader._event_time = time.monotonic() - 0.1
        reader.last_nav_key = time.monotonic()
        reader._uia = Mock()
        reader._uia.GetFocusedElement.return_value = current
        reader._is_host = Mock(return_value=False)
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10):
            self.assertIs(reader.focused_element(), current)
        self.assertIsNone(reader._event_el)

    def test_queued_event_before_latest_key_is_discarded(self):
        reader = UIAReader.__new__(UIAReader)
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10):
            reader._record_focus_event(object())
            reader.last_nav_key = time.monotonic() + 0.001
            self.assertIsNone(reader._take_focus_event())

    def test_queued_event_from_previous_window_is_discarded(self):
        reader = UIAReader.__new__(UIAReader)
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10):
            reader._record_focus_event(object())
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=11):
            self.assertIsNone(reader._take_focus_event())

    def test_recent_event_uses_capture_time_not_processing_time(self):
        reader = UIAReader.__new__(UIAReader)
        element = object()
        reader._is_host = Mock(return_value=False)
        reader._accept_event = Mock(return_value=True)
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10), \
             patch("time.monotonic", return_value=100.0) as clock:
            reader._record_focus_event(element)
            clock.return_value = 100.2
            self.assertIs(reader.focused_element(poll=True), element)
            self.assertEqual(reader._event_time, 100.0)


class Reader:
    focus_event_count = 0
    last_error = None
    last_focus_el = None
    deep_source = ""

    def __init__(self, *nodes):
        self.nodes = list(nodes)

    def focused_node(self):
        return self.nodes.pop(0) if self.nodes else None

    @staticmethod
    def is_silent_container(*args):
        return False

    @staticmethod
    def dialog_text():
        return ""

    @staticmethod
    def focus_containers():
        return []


class TestRuntimeNavigationOrdering(unittest.TestCase):
    def setUp(self):
        self.rt = WindowsRuntime(KasaScreenReader())
        self.rt.sr.settings.debug_log = False
        self.rt._loop_state = {"last_id": None, "last_value": None, "last_node": None, "next_terminal": 0.0}
        self.rt._java_focus = lambda: None
        self.rt._notifications_in_front = lambda: False
        self.rt.say = Mock()
        self.rt.sr.speech.speak = Mock()
        self.rt._announce_input_mode = Mock()

    def step(self, reader):
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10):
            self.rt._focus_iteration(reader, self.rt.sr.event_pipeline)

    def spoken(self):
        return [call.args[0] for call in self.rt.say.call_args_list]

    def test_usage_hint_is_idle_only_and_discarded_on_recycled_focus_or_key(self):
        for change in ("none", "recycled", "key", "window", "disabled"):
            with self.subTest(change=change):
                focused = node("same", "First")
                self.rt.sr.settings.usage_hints = True
                self.rt._loop_state["last_node"] = focused
                self.rt._key_event_sequence = 1
                self.rt.sr.speech.current_utterance = None
                self.rt.sr.speech.speak_if_idle = Mock()
                hwnd = [10]
                def wait(delay):
                    if delay == 0.5:
                        if change == "recycled":
                            self.rt._loop_state["last_node"] = node("same", "Second")
                        elif change == "key":
                            self.rt._key_event_sequence += 1
                        elif change == "window":
                            hwnd[0] = 20
                        elif change == "disabled":
                            self.rt.sr.settings.usage_hints = False
                    return False
                with patch.object(self.rt._stop, "wait", side_effect=wait), \
                     patch("kasa_sr.platform_win.winevents.foreground_window", side_effect=lambda: hwnd[0]), \
                     patch("kasa_sr.platform_win.runtime.threading.Thread",
                           side_effect=lambda target, **kw: Mock(start=target)):
                    self.rt._usage_hint_later(focused)
                if change == "none":
                    self.rt.sr.speech.speak_if_idle.assert_called_once_with(
                        "Press Enter or Space to activate.", app_name="notepad")
                else:
                    self.rt.sr.speech.speak_if_idle.assert_not_called()

    def test_virtualized_control_reusing_runtime_id_is_read(self):
        reader = Reader(node("same", "First", Role.LIST_ITEM, position_in_set=1, set_size=3),
                        node("same", "Second", Role.LIST_ITEM, position_in_set=2, set_size=3))
        self.step(reader)
        self.step(reader)
        self.assertTrue(any("First" in text for text in self.spoken()), self.spoken())
        self.assertTrue(any("Second" in text for text in self.spoken()), self.spoken())

    def test_distinct_unlabelled_controls_have_different_signatures(self):
        a = node("a", "", automation_id="one", position_in_set=1)
        b = node("b", "", automation_id="two", position_in_set=2)
        self.assertNotEqual(self.rt._focus_signature(a), self.rt._focus_signature(b))

    def test_editing_and_checkbox_state_do_not_create_false_focus_moves(self):
        a, b = node("a", "Edit", Role.EDIT, value="old"), node("a", "Edit", Role.EDIT, value="new")
        self.assertEqual(self.rt._focus_identity(a), self.rt._focus_identity(b))
        a, b = node("c", "Check", Role.CHECKBOX), node("c", "Check", Role.CHECKBOX, states=State.CHECKED)
        self.assertEqual(self.rt._focus_identity(a), self.rt._focus_identity(b))

    def test_focus_query_completed_after_new_navigation_is_not_announced(self):
        old, new = node("old", "Outdated"), node("new", "Current")
        class SlowReader(Reader):
            def focused_node(inner):
                n = super().focused_node()
                if n is old:
                    self.rt._last_nav_key = time.monotonic()
                return n
        reader = SlowReader(old, new)
        self.step(reader)
        self.assertEqual(self.spoken(), [])
        self.step(reader)
        self.assertTrue(any("Current" in text for text in self.spoken()))

    def test_retired_focus_query_cannot_speak_even_after_returning_to_old_window(self):
        entered, release = threading.Event(), threading.Event()
        old = node("old", "Old window item")
        new = node("new", "New window item")
        class SlowReader(Reader):
            def focused_node(inner):
                entered.set()
                release.wait(2)
                return old
        rt = self.rt
        hwnd = [10]
        with patch("kasa_sr.platform_win.winevents.foreground_window", side_effect=lambda: hwnd[0]):
            thread = threading.Thread(target=rt._focus_iteration, args=(SlowReader(), rt.sr.event_pipeline))
            thread.start()
            try:
                self.assertTrue(entered.wait(1))
                old_query = rt._focus_query_context
                hwnd[0] = 20
                rt._focus_gen = 1  # fast monitor retired the old reader
                rt._loop_state = {"last_id": None, "last_value": None, "last_node": None, "next_terminal": 0.0}
                rt._focus_iteration(Reader(new), rt.sr.event_pipeline, gen=1)
                self.assertTrue(any("New window item" in text for text in self.spoken()))
                # The user returns before the obsolete provider responds.
                hwnd[0] = 10
            finally:
                release.set()
                thread.join(2)
        self.assertFalse(any("Old window item" in text for text in self.spoken()))
        self.assertIs(rt._loop_state["last_node"], new)
        self.assertIsNot(rt._focus_query_context, old_query)

    def test_slow_enrichment_does_not_announce_old_focus(self):
        old, new = node("old", "Outdated"), node("new", "Current")
        def enrich(reader, n):
            if n is old:
                reader.focus_event_count += 1
        self.rt._enrich = enrich
        reader = Reader(old, new)
        self.step(reader)
        self.assertEqual(self.spoken(), [])
        self.assertIsNone(self.rt._loop_state["last_id"])
        self.step(reader)
        self.assertTrue(any("Current" in text for text in self.spoken()))

    def test_stale_same_window_page_operations_are_discarded(self):
        self.rt._focused_hwnd = 10
        self.rt.buffer = BrowseBuffer([BrowseItem("button", "Old")], doc_key="old")
        self.rt._rebuilding = True
        self.rt._activate = Mock()
        self.rt._start_background_rebuild = Mock()
        reader = Mock()
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10):
            self.rt._request("activate", self.rt.buffer.current)
            self.rt._request("scroll", self.rt.buffer.current)
            self.rt._request("refresh_bg")
            self.rt.buffer = BrowseBuffer([BrowseItem("button", "New")], doc_key="new")
            self.rt._process_uia_requests(reader)
        self.rt._activate.assert_not_called()
        reader.scroll_into_view.assert_not_called()
        self.rt._start_background_rebuild.assert_not_called()
        self.assertFalse(self.rt._rebuilding)

    def test_old_browse_build_cannot_replace_new_build_for_same_key(self):
        self.rt._building_key = "page"
        old_token = self.rt._building_token = object()
        reader = Mock()
        def build(doc):
            self.rt._building_token = object()  # a newer request for the same page
            return BrowseBuffer([BrowseItem("text", "Old content")])
        reader.build_browse_buffer.side_effect = build
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10):
            self.rt._build_buffer_async(reader, object(), "page", "", "Page", "chrome", False,
                                        token=old_token, hwnd=10)
        self.assertIsNone(self.rt.buffer)
        self.assertEqual(self.rt._building_key, "page")

    def test_old_browse_build_does_not_publish_after_switching_window(self):
        self.rt._building_key = "page"
        token = self.rt._building_token = object()
        hwnd = [10]
        reader = Mock()
        def build(doc):
            hwnd[0] = 11
            return BrowseBuffer([BrowseItem("text", "Old content")])
        reader.build_browse_buffer.side_effect = build
        with patch("kasa_sr.platform_win.winevents.foreground_window", side_effect=lambda: hwnd[0]):
            self.rt._build_buffer_async(reader, object(), "page", "", "Page", "chrome", False,
                                        token=token, hwnd=10)
        self.assertIsNone(self.rt.buffer)
        self.assertIsNone(self.rt._building_key)

    def test_rebuild_does_not_replace_old_buffer_with_different_document(self):
        old = BrowseBuffer([BrowseItem("text", "Old content")], doc_key="old")
        self.rt.buffer = old
        reader = Mock()
        reader.web_document_for_focus.return_value = (object(), None)
        reader.build_browse_buffer.return_value = BrowseBuffer([BrowseItem("text", "New content")], doc_key="new")
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10):
            self.rt._rebuild(reader, keep_position=True)
        self.assertIs(self.rt.buffer, old)

    def test_stale_browse_gesture_does_not_act_in_new_window(self):
        self.rt.mode = "browse"
        self.rt.buffer = BrowseBuffer([BrowseItem("button", "Old")], doc_key="old")
        self.rt._handle_browse = Mock()
        hwnd = [10]
        with patch("kasa_sr.platform_win.winevents.foreground_window", side_effect=lambda: hwnd[0]):
            self.rt._on_key_event("browse:enter", None)
            hwnd[0] = 11
            thread = threading.Thread(target=self.rt._dispatcher)
            thread.start()
            deadline = time.monotonic() + 1
            while not self.rt._commands.empty() and time.monotonic() < deadline:
                time.sleep(0.01)
            self.rt._stop.set()
            thread.join(1)
        self.rt._handle_browse.assert_not_called()


if __name__ == "__main__":
    unittest.main()
