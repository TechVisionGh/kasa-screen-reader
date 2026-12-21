import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

from kasa_sr.apps.sound_recorder import recorder_label, REVIEW_TYPES
from kasa_sr.core.models import AccessibleNode, Role
from kasa_sr.core.names import fallback_name
from kasa_sr.platform_win.uia_adapter import (
    UIAReader, WindowsAccessibilityAdapter, UIA_IS_DIALOG, UIA_RANGE_VALUE,
    UIA_RANGE_MINIMUM, UIA_RANGE_MAXIMUM, range_value_text,
)


def collection(items):
    return NS(Length=len(items), GetElement=items.__getitem__)


def element(index, ctype, name, props=None):
    values = {30003: ctype, 30005: name, 30002: 123, **(props or {})}
    return NS(GetRuntimeId=lambda: (index,), GetCurrentPropertyValue=values.get,
              GetCurrentPropertyValueEx=lambda pid, ignore: values.get(pid),
              CurrentName=name, CurrentControlType=ctype, CurrentClassName="",
              CurrentIsEnabled=True, CurrentIsOffscreen=False, CurrentIsKeyboardFocusable=True,
              CurrentIsPassword=False)


class WindowsApplicationTests(unittest.TestCase):
    def setUp(self):
        self.reader = UIAReader.__new__(UIAReader)
        self.reader.adapter = WindowsAccessibilityAdapter()
        self.reader._uia = Mock()

    def test_recorder_label_preserves_live_action(self):
        self.assertEqual(recorder_label("Resume recording", "PauseRecordingButton"), "Resume recording")
        self.assertEqual(recorder_label("unlabelled button", "PlayPauseButton"), "Play or pause recording")
        self.assertEqual(recorder_label("Slider", "PlaybackSlider"), "Playback position")
        self.assertEqual(recorder_label("", "MagicControl"), "")

    def test_generic_tooltip_does_not_hide_legacy_name(self):
        self.assertEqual(fallback_name("button", "Choose microphone", "Mystery"), "Choose microphone")
        self.assertEqual(fallback_name("unlabelled button", "", "btn_send_message"), "Send message")
        self.assertEqual(fallback_name("icon", "graphic", "Image"), "")
        self.assertEqual(fallback_name("Edit", "", ""), "Edit")
        self.assertEqual(self.reader.element_to_node(element(9, 50011, "Edit")).name, "Edit")

    @patch("kasa_sr.platform_win.uia_adapter.foreground_process_id", return_value=123)
    @patch("kasa_sr.platform_win.uia_adapter.process_name", return_value="SoundRecorder")
    def test_recorder_labels_before_generic_id_fallback(self, process, pid):
        node = self.reader.element_to_node(element(1, 50015, "", {30011: "SeekSlider", UIA_RANGE_VALUE: 12.5}))
        self.assertEqual(node.name, "Playback position")
        self.assertEqual(node.value, "12.5")
        self.assertIn("12.5", node.to_summary())

    @patch("kasa_sr.platform_win.uia_adapter.foreground_process_id", return_value=123)
    @patch("kasa_sr.platform_win.uia_adapter.process_name", return_value="WhatsApp.Root")
    def test_whatsapp_call_controls_are_labeled_before_generic_fallback(self, process, pid):
        for ctype, aid, wanted in ((50000, "VoiceCallButton", "Voice call"),
                                    (50031, "VideoCallButton", "Video call"),
                                    (50011, "CallOptionsButton", "Call options")):
            node = self.reader.element_to_node(element(1, ctype, "", {30011: aid}))
            self.assertEqual(node.name, wanted)
            self.assertIn(wanted, node.to_summary())
        row = self.reader.element_to_node(element(2, 50007, "Missed voice call", {30011: "VoiceCallButton"}))
        self.assertEqual(row.name, "Missed voice call")

    @patch("kasa_sr.platform_win.uia_adapter.foreground_process_id", return_value=123)
    @patch("kasa_sr.platform_win.uia_adapter.process_name", return_value="chrome")
    def test_whatsapp_web_focus_and_browse_preserve_call_control_state(self, process, pid):
        control = element(3, 50000, "Call", {30011: "GroupVideoCallButton", 30024: "Chrome", 30010: False})
        control.GetCachedPropertyValue = control.GetCurrentPropertyValue
        document = element(4, 50030, "WhatsApp", {30045: "https://web.whatsapp.com/"})
        document.FindAllBuildCache = Mock(return_value=collection([control]))
        self.reader._uia.ControlViewWalker.GetParentElement.return_value = document

        focused = self.reader.element_to_node(control)
        self.assertEqual(focused.name, "Group video call")
        item = self.reader.build_browse_buffer(document).items[0]
        self.assertEqual(item.name, "Group video call")
        self.assertIn("disabled", item.states)
        self.assertIs(item.handle, control)

        document.GetCurrentPropertyValue = lambda _: "https://web.whatsapp.com.example.org/"
        self.assertEqual(self.reader.element_to_node(control).name, "Call")
        self.assertEqual(self.reader.build_browse_buffer(document).items[0].name, "Call")

    def test_range_value_not_fabricated(self):
        self.assertEqual(range_value_text(0, None, None), "0")
        self.assertEqual(range_value_text(15, 10, 30, progress=True), "25%")
        for value in [None, True, float("nan"), float("inf")]:
            self.assertIsNone(range_value_text(value, 0, 100, progress=True))
        self.assertIsNone(range_value_text(5, 5, 5, progress=True))
        self.assertIsNone(range_value_text(101, 0, 100, progress=True))

    def test_adapter_progress_reads_percentage_and_protects_password(self):
        extra = {UIA_RANGE_VALUE: 4, UIA_RANGE_MINIMUM: 0, UIA_RANGE_MAXIMUM: 8}
        self.assertEqual(self.reader.element_to_node(element(1, 50012, "Progress", extra)).value, "50%")
        self.assertIsNone(self.reader.element_to_node(element(2, 50015, "Secret", {**extra, 30019: True})).value)
        self.assertEqual(self.reader.element_to_node(element(3, 50015, "Position", {**extra, 30045: "2 seconds"})).value,
                         "2 seconds")

    def test_grid_defaults_do_not_announce_coordinates_on_ordinary_controls(self):
        from kasa_sr.platform_win.uia_adapter import (
            UIA_IS_GRID_ITEM_PATTERN_AVAILABLE, UIA_GRID_ITEM_ROW, UIA_GRID_ITEM_COLUMN)
        for kind, name in ((50007, "Music"), (50000, "Send"), (50020, "WhatsApp message"),
                           (50029, "Conversation"), (50006, "Desktop icon"), (50004, "Search")):
            # Simulate a provider which gives the default integer zero even when
            # the coordinates are not supported. Real first cells also start at zero.
            el = element(2, kind, name, {UIA_GRID_ITEM_ROW: 0, UIA_GRID_ITEM_COLUMN: 0})
            self.assertIsNone(self.reader.element_to_node(el).table_cell)
            self.assertNotIn("row 1 column 1", self.reader.element_to_node(el).to_summary())
            el = element(2, kind, name, {UIA_IS_GRID_ITEM_PATTERN_AVAILABLE: True,
                                         UIA_GRID_ITEM_ROW: 0, UIA_GRID_ITEM_COLUMN: 0})
            with patch.object(self.reader, "_in_data_grid", return_value=False):
                self.assertIsNone(self.reader.element_to_node(el).table_cell)

    def test_real_first_table_cell_retains_coordinates_and_header(self):
        from kasa_sr.core import models
        from kasa_sr.platform_win.uia_adapter import (
            UIA_IS_GRID_ITEM_PATTERN_AVAILABLE, UIA_GRID_ITEM_ROW, UIA_GRID_ITEM_COLUMN)
        el = element(1, 50029, "42", {UIA_IS_GRID_ITEM_PATTERN_AVAILABLE: True,
                                      UIA_GRID_ITEM_ROW: 0, UIA_GRID_ITEM_COLUMN: 0})
        with patch.object(self.reader, "_in_data_grid", return_value=True), \
             patch.object(self.reader, "_table_headers", return_value={"column_header": "Balance"}):
            node = self.reader.element_to_node(el)
        self.assertEqual((node.table_cell.row, node.table_cell.column), (1, 1))
        self.assertIn("Balance row 1 column 1", node.to_summary())
        with patch.object(models, "REPORT_TABLE_COORDINATES", False):
            self.assertNotIn("row 1 column 1", node.to_summary())
            self.assertEqual(node.table_cell.row, 1)

    def test_recorder_control_review_handles_stale_hidden_and_unknown(self):
        visible = element(1, 50015, "Playback position")
        hidden = element(2, 50000, "Hidden")
        hidden.CurrentIsOffscreen = True
        disabled = element(3, 50000, "Disabled")
        disabled.CurrentIsEnabled = False
        unknown = element(4, 50000, "")
        nonfocus = element(5, 50000, "No focus")
        nonfocus.CurrentIsKeyboardFocusable = False
        broken = object()
        root = NS(FindAll=lambda *args: collection([visible, hidden, disabled, broken, unknown, nonfocus]))
        controls = self.reader.recorder_controls(root, REVIEW_TYPES)
        self.assertEqual(list(controls.values()), [visible, unknown])
        self.assertIn("Playback position", list(controls)[0])
        self.assertIn("Unnamed button", list(controls)[1])
        self.assertIn(50015, REVIEW_TYPES)
        self.assertIn(50003, REVIEW_TYPES)

    def test_dialog_pane_reads_visible_message_once_and_again_on_reentry(self):
        focus = element(1, 50000, "OK")
        dialog = element(2, 50033, "Warning", {UIA_IS_DIALOG: True})
        msg = element(3, 50020, "Recording could not be saved.")
        hidden = element(4, 50020, "Hidden")
        hidden.CurrentIsOffscreen = True
        secret = element(5, 50020, "Sensitive")
        secret.CurrentIsPassword = True
        dialog.FindAll = Mock(return_value=collection([msg, hidden, secret, msg]))
        self.reader._uia.ControlViewWalker.GetParentElement.side_effect = lambda el: dialog if el is focus else None
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=88):
            key, words = self.reader.dialog_snapshot(focused=focus)
            self.assertEqual(words, msg.CurrentName)
            self.assertEqual(self.reader.dialog_snapshot(key, focused=focus), (key, ""))
            dialog.FindAll.assert_called_once()
            outside = element(9, 50000, "Play")
            self.assertEqual(self.reader.dialog_snapshot(key, focused=outside), (None, ""))
            self.assertEqual(self.reader.dialog_snapshot(None, focused=focus)[1], msg.CurrentName)

    def test_dialog_walk_uses_cached_parent_properties(self):
        focus = element(1, 50000, "OK")
        dialog = element(2, 50033, "Warning", {UIA_IS_DIALOG: True})
        focus.BuildUpdatedCache = Mock(return_value=focus)
        for e in (focus, dialog):
            e.CachedClassName = e.CurrentClassName
            e.GetCachedPropertyValue = e.GetCurrentPropertyValue
            e.GetCachedPropertyValueEx = e.GetCurrentPropertyValueEx
        dialog.FindAll = Mock(return_value=collection([element(3, 50020, "Try again")]))
        walker = self.reader._uia.ControlViewWalker
        walker.GetParentElementBuildCache.return_value = dialog
        key, words = self.reader.dialog_snapshot(focused=focus)
        self.assertEqual(words, "Try again")
        walker.GetParentElementBuildCache.assert_called_once()
        walker.GetParentElement.assert_not_called()
        self.assertTrue(key[1])

    def test_dialog_unsupported_property_is_not_true(self):
        focus = element(1, 50000, "OK", {UIA_IS_DIALOG: object()})
        self.reader._uia.ControlViewWalker.GetParentElement.return_value = None
        self.assertEqual(self.reader.dialog_snapshot(focused=focus), (None, ""))

    def test_classic_dialog_does_not_need_isdialog_property(self):
        focus = element(1, 50000, "OK")
        dialog = element(2, 50032, "Warning")
        dialog.CurrentClassName = "#32770"
        dialog.FindAll = Mock(return_value=collection([element(3, 50020, "Save first?")]))
        self.reader._uia.ControlViewWalker.GetParentElement.return_value = dialog
        self.assertEqual(self.reader.dialog_snapshot(focused=focus)[1], "Save first?")

    def test_recorder_native_focus_recovery_has_no_webview_scan(self):
        host, control = object(), object()
        self.reader.runtime_key = Mock(return_value="host")
        self.reader._take_focus_event = Mock(return_value=None)
        self.reader._find_keyboard_focus = Mock(side_effect=[None, control])
        self.reader._wake_webview = Mock()
        with patch("kasa_sr.platform_win.uia_adapter.process_name", return_value="SoundRecorder"), \
                patch("kasa_sr.platform_win.winevents.foreground_window", return_value=1), \
                patch("time.monotonic", return_value=100.0) as clock:
            self.assertIsNone(self.reader._deep_focus(host, True))
            clock.return_value = 100.3
            self.assertIs(self.reader._deep_focus(host, True), control)
        self.reader._wake_webview.assert_not_called()
        self.assertEqual(self.reader._find_keyboard_focus.call_count, 2)

    def test_framehost_accepts_recorder_child_but_not_unrelated_app(self):
        with patch("kasa_sr.platform_win.uia_adapter.foreground_process_id", return_value=10), \
                patch("kasa_sr.platform_win.uia_adapter.foreground_window_title", return_value="Sound Recorder"), \
                patch("kasa_sr.platform_win.uia_adapter.process_name",
                      side_effect=lambda p: {10: "ApplicationFrameHost", 11: "SoundRecorder", 12: "Notepad"}[p]):
            self.assertTrue(self.reader._accept_event(NS(CurrentProcessId=11)))
            self.assertTrue(self.reader._event_belongs_to_foreground(NS(CurrentProcessId=11)))
            self.assertFalse(self.reader._accept_event(NS(CurrentProcessId=12)))

    def test_same_title_dialog_message_reaches_speech(self):
        from kasa_sr.__main__ import KasaScreenReader
        from kasa_sr.platform_win.runtime import WindowsRuntime
        from kasa_sr.platform_win.runtime import AccessibilityEvent, EventType
        rt = WindowsRuntime(KasaScreenReader())
        rt._last_window = "Sound Recorder"
        rt.sr.settings.usage_hints = False
        rt._first_announce = False
        rt.say = Mock()
        node = AccessibleNode("1", "OK", Role.BUTTON, app_name="SoundRecorder", window_title="Sound Recorder")
        reader = NS(dialog_snapshot=Mock(return_value=(("hwnd", "dialog"), "Cannot save recording.")))
        rt._enrich(reader, node)
        rt._handle_event(AccessibilityEvent(EventType.FOCUS_CHANGED, node))
        self.assertIn("Cannot save recording.", rt.say.call_args.args[0])
        self.assertEqual(rt._dialog_text, "")


if __name__ == "__main__":
    unittest.main()
