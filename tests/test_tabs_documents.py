"""Browser tab keys, and pictures inside document lines (Word and other editors)."""
import unittest

from kasa_sr.core.browser_tabs import classify, is_browser, tab_names, tab_title
from kasa_sr.reading.embedded import has_objects, merge


class TestBrowserTabs(unittest.TestCase):
    def test_keys(self):
        self.assertEqual(classify(0x54, {"Ctrl"}), ("new tab", True))
        self.assertEqual(classify(0x54, {"Ctrl", "Shift"}), ("tab reopened", False))
        self.assertEqual(classify(0x44, {"Alt"}), ("address", True))
        self.assertEqual(classify(0x33, {"Ctrl"}), ("tab", False))
        self.assertIsNone(classify(0x54, set()))  # plain T is still a browse mode key

    def test_browsers_and_titles(self):
        self.assertTrue(is_browser("chrome"))
        self.assertTrue(is_browser("msedge.exe"))
        self.assertFalse(is_browser("WhatsApp.Root"))
        self.assertEqual(tab_title("Inbox (3) - Gmail - Google Chrome"), "Inbox (3) - Gmail")
        self.assertEqual(tab_title("New Tab - Google Chrome - Benjamin"), "New Tab")
        self.assertEqual(tab_title("BBC - Microsoft Edge"), "BBC")
        self.assertEqual(tab_names(["YouTube - Audio playing", "", "Gmail"]), ["YouTube", "Gmail"])


class TestDocumentPictures(unittest.TestCase):
    def test_picture_line_is_not_blank(self):
        self.assertEqual(merge("￼\r", [("A dog on a beach", "graphic")]), "graphic, A dog on a beach\r")
        self.assertEqual(merge("\x01\r", []), "graphic\r")  # Word's picture character, no label

    def test_text_boxes_and_floating_pictures(self):
        self.assertEqual(merge("Title\r", [("Logo", "graphic")]), "Title, graphic, Logo\r")
        self.assertEqual(merge("\r", [("Total sales 2026", "text box")]), "text box, Total sales 2026\r")

    def test_plain_text_unchanged(self):
        self.assertFalse(has_objects("plain words"))
        self.assertEqual(merge("plain\r", []), "plain\r")


if __name__ == "__main__":
    unittest.main()


class TestNotificationHosts(unittest.TestCase):
    def test_windows_notification_programs(self):
        from kasa_sr.core.calm import TOAST_HOSTS
        self.assertIn("shellexperiencehost", TOAST_HOSTS)
        self.assertNotIn("chrome", TOAST_HOSTS)


class TestTabFeedback(unittest.TestCase):
    def test_superseded_tab_request_cannot_announce(self):
        from threading import Event
        from unittest.mock import Mock
        from kasa_sr.platform_win.runtime import WindowsRuntime

        runtime = WindowsRuntime.__new__(WindowsRuntime)
        runtime._tab_request = ("new tab", "Tab B", "focus-b")
        runtime._stop = Event()
        runtime.say = Mock()
        runtime._after_tab_key(("tab closed", "Tab A", "focus-a"))
        runtime.say.assert_not_called()

    def test_document_review_skips_to_uncertain_lines_in_both_directions(self):
        from types import SimpleNamespace
        from kasa_sr.vision_comm.handwriting import find_uncertain_line

        items = [SimpleNamespace(name=name) for name in
                 ("first", "Uncertain line. Target", "middle", "Unreadable line.")]
        self.assertEqual(find_uncertain_line(items, 0), 1)
        self.assertEqual(find_uncertain_line(items, 1), 3)
        self.assertEqual(find_uncertain_line(items, 3, backwards=True), 1)
        self.assertIsNone(find_uncertain_line(items, 3))

    def test_selection_request_ignores_focus_change_and_protected_fields(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from kasa_sr.core.models import AccessibleNode, Role
        from kasa_sr.platform_win.runtime import WindowsRuntime

        runtime = WindowsRuntime.__new__(WindowsRuntime)
        runtime.say = Mock()
        runtime._focus_state = Mock(return_value=(False, True))
        focus = AccessibleNode("other", "", Role.EDIT)
        reader = SimpleNamespace(focused_node=lambda: focus, read_selection=Mock(return_value="Selected text"))
        runtime._read_edit_selection_now(reader, "original")
        reader.read_selection.assert_not_called()
        focus.runtime_id, focus.role = "original", Role.PASSWORD_EDIT
        runtime._read_edit_selection_now(reader, "original")
        reader.read_selection.assert_not_called()
        focus.role = Role.EDIT
        runtime._read_edit_selection_now(reader, "original")
        self.assertIn("Selected text", runtime.say.call_args.args[0])

    def test_switching_to_chatgpt_with_autofocused_composer_keeps_browse_mode(self):
        from types import SimpleNamespace
        from unittest.mock import Mock, patch
        from kasa_sr.core.models import AccessibleNode, Role
        from kasa_sr.core.settings import UserSettings
        from kasa_sr.platform_win.runtime import WindowsRuntime

        runtime = WindowsRuntime.__new__(WindowsRuntime)
        runtime.sr = SimpleNamespace(settings=UserSettings())
        runtime.mode = "focus"
        runtime.buffer = None
        runtime._typing_field = True
        runtime._remember_place = Mock()
        reader = Mock()
        reader.last_application_role = True
        reader.web_document_for_focus.return_value = (SimpleNamespace(CurrentName="ChatGPT"), None)
        reader.runtime_key.return_value = "chat"
        node = AccessibleNode("composer", "Ask anything", Role.EDIT, "Chrome",
                              window_title="ChatGPT - Google Chrome", framework_id="Chrome")
        with patch("kasa_sr.platform_win.runtime.threading.Thread") as thread:
            runtime._update_document(reader, node)
        self.assertEqual(runtime.mode, "browse")
        self.assertFalse(runtime._typing_field)
        self.assertFalse(thread.call_args.kwargs["args"][-1])

    def test_stale_browse_work_is_discarded_after_an_app_switch(self):
        from queue import Queue
        from unittest.mock import Mock, patch
        from kasa_sr.platform_win.runtime import WindowsRuntime

        runtime = WindowsRuntime.__new__(WindowsRuntime)
        runtime._uia_requests = Queue()
        runtime._wake = Mock()
        runtime._activate = Mock()
        runtime._rebuilding = True
        reader = Mock()
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=23):
            runtime._focused_hwnd = 23
            runtime._request("activate", "old control")
            runtime._request("scroll", "old paragraph")
            runtime._request("rebuild_sync")
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=24):
            runtime._process_uia_requests(reader)
        runtime._activate.assert_not_called()
        reader.scroll_into_view.assert_not_called()
        reader.web_document_for_focus.assert_not_called()
        self.assertFalse(runtime._rebuilding)

    def test_paste_is_not_swallowed_and_reports_only_a_verified_change(self):
        from unittest.mock import Mock
        from kasa_sr.core.models import AccessibleNode, Role
        from kasa_sr.platform_win.keyboard_hook import ChordTracker, VK_LCONTROL
        from kasa_sr.platform_win.runtime import WindowsRuntime

        keys = ChordTracker(lambda _: False, mode=lambda: "focus")
        keys.on_key(VK_LCONTROL, True)
        self.assertEqual(keys.on_key(0x56, True), (False, None, "paste"))

        runtime = WindowsRuntime.__new__(WindowsRuntime)
        runtime._pending_paste = ("editor", "", 0.0)
        runtime._focus_state = Mock(return_value=(False, True))
        runtime.say = Mock()
        node = AccessibleNode("editor", "Message", Role.EDIT, "WhatsApp", value="Copied message")
        runtime._check_paste_feedback(node, 23, 23)
        self.assertEqual(runtime.say.call_args.args[0], "Pasted.")
        self.assertIsNone(runtime._pending_paste)

    def test_first_keys_use_native_mode_after_foreground_window_changes(self):
        from unittest.mock import patch
        from kasa_sr.platform_win.runtime import WindowsRuntime

        runtime = WindowsRuntime.__new__(WindowsRuntime)
        runtime.mode, runtime._focused_hwnd = "browse", 123
        from types import SimpleNamespace
        runtime.buffer = SimpleNamespace(items=[1])
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=456):
            self.assertEqual(runtime._keyboard_mode(), "app")
            runtime._focused_hwnd = 456
            self.assertEqual(runtime._keyboard_mode(), "browse")

    def test_task_switcher_container_label_is_silent(self):
        from kasa_sr.core.focus_context import Container, LIST, announce
        self.assertEqual(announce([], [Container("shell", LIST, "Task Switching")]), "")


    def test_switcher_speaks_selected_window_without_running_application_label(self):
        from kasa_sr.core.focus_context import task_switcher_item_name
        from kasa_sr.core.models import AccessibleNode, Role

        node = AccessibleNode("entry", "Microsoft Word", Role.UNKNOWN,
                              window_title="Running applications", localized_role="Running application")
        self.assertEqual(task_switcher_item_name(node), "Microsoft Word")
        node.name = "WhatsApp, running application."
        self.assertEqual(task_switcher_item_name(node), "WhatsApp")
        node.name = "Running application"
        self.assertEqual(task_switcher_item_name(node), "")
        normal = AccessibleNode("editor", "Microsoft Word", Role.WINDOW, window_title="Microsoft Word")
        self.assertIsNone(task_switcher_item_name(normal))
