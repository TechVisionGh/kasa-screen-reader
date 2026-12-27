"""Features from the Talkative screen reader: notifications never move your place, no accidental repeats,
progress beeps, your place remembered on each page, battery news, and names you give to controls."""
import tempfile
import unittest
from pathlib import Path

from kasa_sr.core.calm import (BatteryWatcher, PlaceMemory, ProgressBeeper, RepeatGuard, is_notification_popup,
                               notification_speech, parse_percent, progress_notes)
from kasa_sr.core.input_manager import InputManager
from kasa_sr.core.models import AccessibleNode, Role
from kasa_sr.core.settings import UserSettings, load_settings, save_settings
from kasa_sr.core.status import Battery
from kasa_sr.reading.browse_buffer import BrowseBuffer, BrowseItem


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


class TestNotificationPopups(unittest.TestCase):
    def test_windows_toasts_are_recognised(self):
        self.assertTrue(is_notification_popup("FlexibleToastView", "window", "claude"))  # from Kasa's own log
        self.assertTrue(is_notification_popup("NormalToastView", "window", "whatsapp"))
        self.assertTrue(is_notification_popup("", "window", "ShellExperienceHost", "New notification"))
        self.assertFalse(is_notification_popup("tiptap ProseMirror", "edit", "claude"))
        self.assertFalse(is_notification_popup("ListViewItem", "list item", "explorer", "Downloads"))

    def test_long_notification_is_cut_at_a_sentence(self):
        long = "New message from Ama. " + "Please call me back when you can. " * 20
        said = notification_speech(long, limit=120)
        self.assertLessEqual(len(said), 120)
        self.assertTrue(said.endswith("."))
        self.assertEqual(notification_speech("  Hello\n there  "), "Hello there")


class TestRepeatGuard(unittest.TestCase):
    def test_same_words_for_same_item_said_once(self):
        clock = Clock()
        g = RepeatGuard(1.5, clock=clock)
        self.assertTrue(g.allow("Send button", "id1"))
        self.assertFalse(g.allow("send  BUTTON", "id1"))
        self.assertTrue(g.allow("Send button", "id2"))  # another item with the same words is spoken
        clock.t += 2
        self.assertTrue(g.allow("Send button", "id2"))  # after the window, spoken again


class TestProgressBeeps(unittest.TestCase):
    def test_beeps_at_most_once_a_second_and_says_done_once(self):
        clock = Clock()
        b = ProgressBeeper(clock=clock)
        self.assertEqual(b.update("bar", "12%"), ("beep", 1))
        self.assertIsNone(b.update("bar", "13%"))
        clock.t += 1.1
        self.assertEqual(b.update("bar", "57 percent"), ("beep", 5))
        self.assertEqual(b.update("bar", "100%"), ("say", "Done"))
        self.assertIsNone(b.update("bar", "100%"))
        clock.t += 30
        self.assertEqual(b.update("bar", "4%"), ("beep", 0))  # a new job later
        self.assertIsNone(b.update("bar", "loading"))

    def test_notes_rise_with_progress(self):
        self.assertLess(progress_notes(0)[0][0], progress_notes(10)[0][0])
        self.assertEqual(parse_percent("45.5%"), 45.5)
        self.assertIsNone(parse_percent("250%"))

    def test_beep_sound_files_are_made(self):
        from kasa_sr.speech.earcons import ensure_sound
        with tempfile.TemporaryDirectory() as tmp:
            path = ensure_sound(Path(tmp), "progress7")
            self.assertGreater(path.stat().st_size, 1000)
            self.assertEqual(path.read_bytes()[:4], b"RIFF")


class TestPlaceMemory(unittest.TestCase):
    def test_finds_the_item_again_by_its_words(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "places.json"
            m = PlaceMemory(path)
            page = m.page_key("Chrome", "News")
            m.remember(page, 40, "Story about rain")
            m.save()
            again = PlaceMemory(path)  # Kasa restarted
            texts = ["x"] * 45 + ["Story about rain"] + ["y"] * 10  # the page grew a little
            self.assertEqual(again.recall(page, texts), 45)
            self.assertEqual(again.recall(page, ["a", "b"]), 1)  # item gone: same place, within the page
            self.assertIsNone(again.recall(m.page_key("Chrome", "Other"), texts))

    def test_follows_focus_when_you_moved_it(self):
        m = PlaceMemory()
        page = m.page_key("claude", "Chat")
        m.remember(page, 7, "Hello", focus_key="edit-1")
        self.assertEqual(m.recall(page, ["a"] * 7 + ["Hello"], focus_key="edit-1"), 7)
        self.assertIsNone(m.recall(page, ["a"] * 7 + ["Hello"], focus_key="button-9"))

    def test_keeps_only_recent_pages_and_skips_untitled(self):
        m = PlaceMemory()
        for i in range(PlaceMemory.MAX_PLACES + 5):
            m.remember(m.page_key("Chrome", f"Page {i}"), 1, "x")
        self.assertIsNone(m.recall(m.page_key("Chrome", "Page 0"), ["x", "x"]))
        self.assertEqual(m.recall(m.page_key("Chrome", f"Page {PlaceMemory.MAX_PLACES + 4}"), ["x", "x"]), 1)
        m.remember(m.page_key("Chrome", ""), 3, "x")
        self.assertIsNone(m.recall(m.page_key("Chrome", ""), ["x"] * 5))


class TestBatteryNews(unittest.TestCase):
    def test_charger_low_and_full(self):
        w = BatteryWatcher()
        self.assertIsNone(w.update(Battery(50, False)))  # first reading: nothing to say
        self.assertEqual(w.update(Battery(50, True)), "Charger connected, battery 50 percent.")
        self.assertIsNone(w.update(Battery(80, True)))
        self.assertEqual(w.update(Battery(100, True)), "Battery 100 percent, unplug the charger.")
        self.assertIsNone(w.update(Battery(100, True)))
        self.assertEqual(w.update(Battery(100, False)), "Charger removed, battery 100 percent.")
        self.assertIsNone(w.update(Battery(30, False)))
        self.assertIn("Battery low, 19 percent", w.update(Battery(19, False)))
        self.assertIsNone(w.update(Battery(18, False)))  # said once per level
        self.assertIn("Battery low, 10 percent", w.update(Battery(10, False)))
        self.assertIn("very low, 4 percent", w.update(Battery(4, False)))

    def test_desktop_without_battery_says_nothing(self):
        w = BatteryWatcher()
        for _ in range(3):
            self.assertIsNone(w.update(Battery(None, True, has_battery=False)))
        self.assertIsNone(w.update(None))


class TestSettingsAndKeys(unittest.TestCase):
    def test_new_settings_are_on_and_saved(self):
        s = UserSettings()
        self.assertTrue(s.read_notifications and s.progress_beeps and s.remember_place and s.battery_alerts)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            s.battery_alerts = False
            s.custom_labels = {"chrome": {"button||Page|": "Send money"}}
            save_settings(s, path)
            back = load_settings(path)
            self.assertFalse(back.battery_alerts)
            self.assertEqual(back.custom_labels["chrome"]["button||Page|"], "Send money")

    def test_name_control_key(self):
        im = InputManager()
        self.assertTrue(im.is_bound("Kasa+Ctrl+L"))
        self.assertIn("name_control", {b.command for b in im.bindings.values()})


# ------------------------------------------------------------------ the runtime with a pretend screen
def node(rid, name, role=Role.EDIT, cls="", app="claude", title="Chat - Claude", fw="Chrome"):
    return AccessibleNode(runtime_id=rid, name=name, role=role, app_name=app, window_title=title,
                          class_name=cls, framework_id=fw)


class FakeReader:
    """Just enough of the UI Automation reader for the focus loop."""
    def __init__(self, nodes):
        self.nodes = list(nodes)
        self.last_error = None
        self.deep_source = "event"
        self.last_focus_el = None
        self.last_application_role = False

    def focused_node(self):
        return self.nodes.pop(0) if self.nodes else None

    def web_document_for_focus(self):
        return object(), None

    @staticmethod
    def runtime_key(doc):
        return "doc-1"

    def nearest_buffer_index(self, buffer, el=None):
        return None

    @staticmethod
    def is_silent_container(*a):
        return False

    def visible_text(self, *a):
        return ""


class TestRuntimeKeepsYourPlace(unittest.TestCase):
    def make_runtime(self):
        from kasa_sr.__main__ import KasaScreenReader
        from kasa_sr.platform_win.runtime import WindowsRuntime
        rt = WindowsRuntime(KasaScreenReader())
        rt.places = PlaceMemory()
        rt.sr.settings.debug_log = False
        self.spoken = []
        rt.sr.speech.speak = lambda text, **kw: self.spoken.append(text)
        rt.say = lambda text, *a, **kw: self.spoken.append(text)
        rt._notifications_in_front = lambda: False
        rt._java_focus = lambda: None  # no Java programs on the pretend screen
        rt._loop_state = {"last_id": None, "last_value": None, "last_node": None, "next_terminal": 0.0}
        return rt

    def test_first_foreground_focus_is_read_before_queued_background_work(self):
        from unittest.mock import Mock, patch

        rt = self.make_runtime()
        rt._focused_hwnd = 42
        rt._loop_state["observed_hwnd"] = 42
        rt._caret_requests.append(("old-focus", "line", 0, False, False))
        rt._process_uia_requests = Mock()
        desktop = node("desktop", "Recycle Bin", role=Role.LIST_ITEM, app="explorer", title="Desktop", fw="Win32")
        reader = FakeReader([desktop])
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=43):
            rt._focus_iteration(reader, rt.sr.event_pipeline)
        rt._process_uia_requests.assert_not_called()
        self.assertFalse(rt._caret_requests)
        self.assertTrue(any("Recycle Bin" in text for text in self.spoken))

    def test_notification_scroll_viewer_is_silent_and_keeps_focus(self):
        rt = self.make_runtime()
        edit = node("edit-1", "Message box")
        rt._loop_state.update(last_id="edit-1", last_node=edit)
        chrome = node("toast-container", "Post Center Scroll Viewer", role=Role.REGION,
                      cls="ToastCenterScrollViewer", fw="XAML")
        rt._focus_iteration(FakeReader([chrome]), rt.sr.event_pipeline)
        self.assertEqual(self.spoken, [])
        self.assertEqual(rt._loop_state["last_id"], "edit-1")
        self.assertEqual(rt.notice_history.items, [])

    def test_notification_popup_keeps_browse_mode_page_and_place(self):
        rt = self.make_runtime()
        edit = node("edit-1", "Message box")
        items = [BrowseItem("text", f"Paragraph {i}", key=f"k{i}") for i in range(30)]
        rt.buffer = BrowseBuffer(items, title="Chat - Claude", doc_key="doc-1|Chat - Claude")
        rt.buffer.index = 17  # you were reading paragraph 17
        rt.mode = "browse"
        rt._loop_state.update(last_id="edit-1", last_node=edit)
        toast = node("toast-1", "Ama: are you coming to the meeting today?", role=Role.WINDOW,
                     cls="FlexibleToastView", fw="XAML")
        reader = FakeReader([toast, edit])
        rt._focus_iteration(reader, rt.sr.event_pipeline)  # the pop-up takes focus
        self.assertEqual(self.spoken, ["Ama: are you coming to the meeting today?"])
        self.assertEqual(rt.mode, "browse")
        self.assertIsNotNone(rt.buffer)
        self.assertEqual(rt.buffer.index, 17)
        self.assertEqual(rt._loop_state["last_id"], "edit-1")
        rt._focus_iteration(reader, rt.sr.event_pipeline)  # focus comes back to the message box
        self.assertEqual(rt.mode, "browse")
        self.assertEqual(rt.buffer.index, 17)  # still on paragraph 17, not the top
        self.assertEqual(len(self.spoken), 1)  # nothing re-read
        self.assertEqual([n.text for n in rt.notice_history.items], ["Ama: are you coming to the meeting today?"])

    def test_notification_read_once_even_if_focus_lingers(self):
        rt = self.make_runtime()
        toast = node("toast-2", "Battery saver is on", role=Role.WINDOW, cls="NormalToastView", fw="XAML")
        reader = FakeReader([toast, toast, toast])
        for _ in range(3):
            rt._focus_iteration(reader, rt.sr.event_pipeline)
        self.assertEqual(self.spoken, ["Battery saver is on"])

    def test_notifications_can_be_switched_off(self):
        rt = self.make_runtime()
        rt.sr.settings.read_notifications = False
        toast = node("toast-3", "Update ready", role=Role.WINDOW, cls="FlexibleToastView", fw="XAML")
        rt._focus_iteration(FakeReader([toast]), rt.sr.event_pipeline)
        self.assertEqual(self.spoken, [])
        self.assertEqual([n.text for n in rt.notice_history.items], ["Update ready"])  # still kept, just not spoken

    def test_page_read_again_opens_where_you_were(self):
        rt = self.make_runtime()
        items = [BrowseItem("text", f"Line {i}", key=f"k{i}") for i in range(50)]
        rt.buffer = BrowseBuffer(items, title="News", doc_key="doc-1|News")
        rt.buffer.index = 33
        rt.mode = "browse"
        rt._buffer_page, rt._buffer_focus_key = rt.places.page_key("chrome", "News"), "body"
        rt._remember_place()

        class Reader(FakeReader):
            def build_browse_buffer(self, doc):
                return BrowseBuffer([BrowseItem("text", f"Line {i}", key=f"new{i}") for i in range(50)])

        rt._building_key = "doc-2|News"
        rt._build_buffer_async(Reader([]), object(), "doc-2|News", "body", "News", "chrome", False)
        self.assertEqual(rt.buffer.index, 33)
        # Your place is restored silently, as NVDA and JAWS do (0.55.27): no "Back where you were", no "Browse mode".
        self.assertNotIn("Back where you were", self.spoken[-1])
        self.assertNotIn("Browse mode", self.spoken[-1])
        self.assertIn("Line 33", self.spoken[-1])

    def test_repeated_focus_words_are_not_said_twice(self):
        from kasa_sr.core.event_pipeline import AccessibilityEvent, EventType
        rt = self.make_runtime()
        n = node("b1", "Send", role=Role.BUTTON, fw="Win32", title="")
        rt._handle_event(AccessibilityEvent(EventType.FOCUS_CHANGED, n))
        rt._handle_event(AccessibilityEvent(EventType.FOCUS_CHANGED, n))
        self.assertEqual(len(self.spoken), 1)

    def test_progress_bar_beeps_instead_of_reading_numbers(self):
        from kasa_sr.core.event_pipeline import AccessibilityEvent, EventType
        import kasa_sr.speech.earcons as earcons
        rt = self.make_runtime()
        played = []
        real = earcons.play
        earcons.play = lambda name, *a, **k: played.append(name)
        try:
            bar = node("p1", "Download", role=Role.PROGRESS, fw="Win32", title="")
            bar.value = "40%"
            rt._handle_event(AccessibilityEvent(EventType.VALUE_CHANGED, bar))
            bar.value = "100%"
            rt._handle_event(AccessibilityEvent(EventType.VALUE_CHANGED, bar))
        finally:
            earcons.play = real
        self.assertEqual(played, ["progress4", "progress10"])
        self.assertEqual(self.spoken, [])

    def test_name_you_gave_wins(self):
        rt = self.make_runtime()
        n = node("b2", "", role=Role.BUTTON, fw="Win32", title="Bank")
        rt.sr.settings.custom_labels = {"claude": {n.label_key(): "Send money"}}

        class R:
            @staticmethod
            def dialog_text():
                return ""
        rt._enrich(R(), n)
        self.assertEqual(n.name, "Send money")


if __name__ == "__main__":
    unittest.main()


import unittest as _unittest
from kasa_sr.core.calm import is_tray_container_label as _tray


class TestTrayContainerLabel(_unittest.TestCase):
    def test_notification_area_toolbars_match(self):
        self.assertTrue(_tray("User Promoted Notification Area"))
        self.assertTrue(_tray("System Promoted Notification Area"))
        self.assertTrue(_tray("Overflow Notification Area"))

    def test_real_tray_icons_do_not_match(self):
        # Real icons and the chevron and eject buttons carry their own names and must come through.
        for name in ("Speakers 96%", "Redmi 15C internet access", "System Clock",
                     "Notification Chevron", "Safely Remove Hardware and Eject Media",
                     "Bluetooth Devices", "55 min, 93% remaining", ""):
            self.assertFalse(_tray(name), name)
