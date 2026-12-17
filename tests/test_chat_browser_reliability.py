import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from kasa_sr.__main__ import KasaScreenReader
from kasa_sr.apps.chat_tracker import Tracker
from kasa_sr.apps.whatsapp import CachedNode, WhatsAppMonitor, is_composer, is_whatsapp
from kasa_sr.core.models import AccessibleNode, Role
from kasa_sr.platform_win.runtime import WindowsRuntime
from kasa_sr.reading.browse_buffer import BrowseBuffer, BrowseItem


def n(name="", kind=50026, cls="", children=()):
    return CachedNode(None, name, kind, cls, "", list(children))


def pane(title="Ama", composer=True):
    return n(children=[n(children=[n(title, 50020)]),
                       n(children=[n("Ama: hello 10:15", 50007, "focusable-list-item")]),
                       n(children=[n("Type a message" if composer else "Search", 50004)])])


class TestMonitor(unittest.TestCase):
    def setUp(self):
        self.app, self.hwnd = "WhatsApp.Root", 10
        self.changed = Mock()
        self.monitor = WhatsAppMonitor(Mock(), Mock(), lambda: SimpleNamespace(chat_announcements=True),
                                       lambda: self.app, lambda: False, Mock(), self.changed,
                                       foreground_window=lambda: self.hwnd)
        self.monitor.pane = object()
        self.monitor.pane_key = "pane"
        self.monitor._pane_hwnd = 10
        self.monitor._last_find = time.monotonic()
        self.monitor.rows = [("old", None)]
        self.monitor.title = "Ama"
        self.monitor._snapshot = Mock(return_value=pane())

    def test_composer_is_not_search_box(self):
        self.assertTrue(is_composer("Type a message…"))
        self.assertFalse(is_composer("Search chats"))
        self.assertTrue(is_whatsapp("WhatsApp.Root.exe"))

    def test_closed_chat_drops_old_title_and_rows(self):
        self.monitor._snapshot.return_value = pane(composer=False)
        self.monitor._tick()
        self.assertEqual(self.monitor.title, "")
        self.assertEqual(self.monitor.rows, [])
        self.changed.assert_called_with("Ama", "")
        self.monitor.speak.assert_not_called()

    def test_snapshot_finishing_after_close_is_discarded(self):
        def scan(_):
            self.monitor.invalidate()
            return pane()
        self.monitor._snapshot.side_effect = scan
        self.monitor._process = Mock()
        self.monitor._tick()
        self.monitor._process.assert_not_called()

    def test_snapshot_finishing_after_window_change_is_discarded(self):
        def scan(_):
            self.hwnd = 20
            self.app = "notepad"
            return pane()
        self.monitor._snapshot.side_effect = scan
        self.monitor._process = Mock()
        self.monitor._tick()
        self.monitor._process.assert_not_called()

    def test_background_disabled_releases_old_pane(self):
        self.app = "notepad"
        self.monitor._tick()
        self.assertIsNone(self.monitor.pane)
        self.monitor._snapshot.assert_not_called()

    def test_old_review_command_does_not_act_on_another_window(self):
        self.monitor._cmd_focus_messages = Mock()
        self.monitor.request("focus_messages")
        self.hwnd = 20
        self.monitor._handle_requests()
        self.monitor._cmd_focus_messages.assert_not_called()

    def test_speech_recordings_reset_with_chat(self):
        tracker = Tracker()
        tracker.record("old message")
        tracker.reset()
        self.assertEqual(tracker.take_recorded(), [])
        self.assertFalse(tracker.pending)


class TestRuntime(unittest.TestCase):
    def setUp(self):
        self.rt = WindowsRuntime(KasaScreenReader())
        self.rt.say, self.rt.log = Mock(), Mock()
        self.rt.sr.settings.debug_log = False
        self.rt.chat = Mock()

    def test_ctrl_w_does_not_wait_for_general_dispatcher(self):
        with patch("kasa_sr.platform_win.runtime.threading.Thread") as thread:
            self.rt._on_key_event("wa:close:10", None)
        self.assertEqual(thread.call_args.kwargs["target"], self.rt._wa_close_chat)
        self.assertTrue(self.rt._commands.empty())
        thread.return_value.start.assert_called_once()

    def test_repeated_escape_requires_fresh_observation(self):
        self.rt.hook = Mock()
        self.rt.hook.u32.GetAsyncKeyState.return_value = 0
        self.rt._focus_node = Mock(return_value=AccessibleNode("msg", "hi", Role.LIST_ITEM,
                                         "WhatsApp", class_name="focusable-list-item"))
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10):
            self.rt._wa_close_chat(10)
        self.rt.hook.send_key.assert_called_once_with(0x1B)
        self.rt.chat.invalidate.assert_called_once()

    def test_end_call_is_not_end_of_message_list(self):
        reader = Mock()
        self.rt.sr_reader = Mock(return_value=reader)
        self.rt._wa_windows = Mock(return_value=[Mock(CurrentName="Voice call")])
        self.rt._wa_press = Mock(return_value=True)
        self.rt._wa_edge_row = Mock()
        self.rt._wa_action("end")
        self.rt._wa_edge_row.assert_not_called()
        self.assertEqual(self.rt.say.call_args.args[0], "Call ended.")

    def test_delayed_copy_does_not_copy_different_message(self):
        old = AccessibleNode("old", "old message", Role.LIST_ITEM, "WhatsApp")
        self.rt._focus_node = Mock(return_value=AccessibleNode("new", "new message", Role.LIST_ITEM, "WhatsApp"))
        self.rt._copy_text = Mock()
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10):
            self.rt._wa_action("copy", (10, old, 1.0))
        self.rt._copy_text.assert_not_called()

    def test_native_whatsapp_does_not_walk_web_ancestors_on_every_row(self):
        node = AccessibleNode("msg", "hi", Role.LIST_ITEM, "WhatsApp.Root", framework_id="Chrome")
        reader = Mock()
        self.rt._update_document(reader, node)
        reader.web_document_for_focus.assert_not_called()
        self.assertEqual(self.rt.mode, "app")
        self.assertTrue(self.rt._suppressed_doc)

    def test_browser_switch_releases_keys_and_invalidates_old_build(self):
        self.rt.mode = "browse"
        self.rt.buffer = BrowseBuffer([BrowseItem("button", "old")], doc_key="old")
        self.rt._focused_hwnd = 10
        self.rt._building_token = token = object()
        self.rt._focus_node = Mock(return_value=AccessibleNode("old", "Old", Role.DOCUMENT,
                                          "chrome", window_title="Old - Google Chrome"))
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10):
            self.rt._browser_key(0x09, {"Ctrl"})
            self.assertEqual(self.rt._keyboard_mode(), "app")
            self.assertIsNot(self.rt._building_token, token)
            self.rt._request("activate", self.rt.buffer.current)
            self.rt._activate = Mock()
            self.rt._process_uia_requests(Mock())
        self.rt._activate.assert_not_called()

    def test_title_feedback_cannot_announce_another_application(self):
        request = ("tab closed", "Old tab", "old", 10)
        self.rt._tab_request = request
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=20):
            self.rt._after_tab_key(request)
        self.rt.say.assert_not_called()

    def test_read_more_finished_after_navigation_does_not_speak_or_focus(self):
        reader, row = Mock(), Mock()
        self.rt._last_key_time = 5.0
        def expand(*a, **kw):
            self.rt._last_key_time = 6.0
            return "New expanded text"
        reader.expand_read_more.side_effect = expand
        self.rt.sr.speech.speak = Mock()
        self.rt._expand_and_read(reader, row, "short", True, True,
                                  guard=lambda: self.rt._last_key_time == 5.0)
        row.SetFocus.assert_not_called()
        self.rt.sr.speech.speak.assert_not_called()


if __name__ == "__main__":
    unittest.main()
