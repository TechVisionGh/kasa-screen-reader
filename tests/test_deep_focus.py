"""Focus hidden inside host windows (WhatsApp Desktop: WinUI 3 + WebView2)."""
import unittest
from unittest.mock import Mock, patch

from kasa_sr.platform_win.uia_adapter import UIAReader
from kasa_sr.platform_win.winevents import FocusEventStore, OBJID_CARET


def test_whatsapp_bridge_is_host():
    assert UIAReader.is_host_like("Microsoft.UI.Content.DesktopChildSiteBridge", 50033, "")


def test_named_or_real_controls_are_not_hosts():
    assert not UIAReader.is_host_like("Chrome_WidgetWin_1", 50032, "Google Chrome")
    assert not UIAReader.is_host_like("Microsoft.UI.Content.DesktopChildSiteBridge", 50000, "")  # a button
    assert not UIAReader.is_host_like("Button", 50033, "")


def test_store_keeps_newest_and_consumes():
    t = [100.0]
    store = FocusEventStore(clock=lambda: t[0])
    store.record(1, -4, 5)
    store.record(2, -4, 6)
    assert store.take()[:3] == (2, -4, 6)
    assert store.take() is None


def test_store_ignores_caret_and_stale_events():
    t = [100.0]
    store = FocusEventStore(max_age=3.0, clock=lambda: t[0])
    assert not store.record(1, OBJID_CARET, 0)
    store.record(1, -4, 0)
    t[0] = 104.0
    assert store.take() is None


def test_webview2_control_and_desktop_root_are_hosts():
    assert UIAReader.is_host_like("Microsoft.UI.Xaml.Controls.WebView2", 50033, "")
    assert UIAReader.is_host_like("#32769", 50033, "Desktop 1")


def test_transient_containers_are_not_announced():
    assert UIAReader.is_silent_container("Windows.UI.Input.InputSite.WindowClass", "region", "")
    assert UIAReader.is_silent_container("#32769", "region", "Desktop 1")
    assert UIAReader.is_silent_container("EXCEL6", "region", "")  # Excel's in-cell editor while typing =
    assert not UIAReader.is_silent_container("EXCEL6", "region", "Formula Bar")
    assert not UIAReader.is_silent_container("Microsoft.UI.Content.DesktopChildSiteBridge", "region", "Chats")
    assert not UIAReader.is_silent_container("", "list item", "")


def test_windows_key_combos_pass_through_untouched():
    from kasa_sr.platform_win.keyboard_hook import ChordTracker, VK_LWIN
    t = ChordTracker(lambda g: False)
    assert t.on_key(VK_LWIN, True) == (False, None, None)
    assert t.on_key(0x44, True) == (False, None, None)   # D while Windows key held: no echo, no work
    assert t.on_key(VK_LWIN, False) == (False, None, None)
    assert t.on_key(0x44, True)[2] == "key:68"           # plain D afterwards is normal typing again


class TestWhatsAppActivation(unittest.TestCase):
    def test_old_provider_focus_return_does_not_start_host_recovery(self):
        reader = UIAReader.__new__(UIAReader)
        reader._uia = Mock()
        reader._is_host = Mock(return_value=True)
        hwnd = [10]
        def slow_focus():
            hwnd[0] = 20
            return object()
        reader._uia.GetFocusedElement.side_effect = slow_focus
        with patch("kasa_sr.platform_win.winevents.foreground_window", side_effect=lambda: hwnd[0]):
            self.assertIsNone(reader.focused_element(poll=True))
        reader._is_host.assert_not_called()

    def test_switch_during_webview_wake_does_not_search_new_window_using_old_host(self):
        reader = UIAReader.__new__(UIAReader)
        reader._uia = Mock()
        reader._uia.GetFocusedElement.return_value = object()
        reader._is_host = Mock(return_value=True)
        reader.runtime_key = Mock(return_value="bridge")
        hwnd = [10]
        def wake(_):
            hwnd[0] = 20
        reader._wake_webview = Mock(side_effect=wake)
        reader._find_keyboard_focus = Mock()
        with patch("kasa_sr.platform_win.winevents.foreground_window", side_effect=lambda: hwnd[0]), \
             patch("kasa_sr.platform_win.winevents.wake_web_accessibility"), \
             patch("kasa_sr.platform_win.uia_adapter.process_name", return_value="WhatsApp.Root"):
            self.assertIsNone(reader.focused_element(poll=True))
        reader._find_keyboard_focus.assert_not_called()

    def test_switch_during_near_focus_lookup_skips_full_tree_search(self):
        reader = UIAReader.__new__(UIAReader)
        reader._uia = Mock()
        hwnd = [10]
        def near(_):
            hwnd[0] = 20
            return None
        reader._search_near_last_focus = Mock(side_effect=near)
        with patch("kasa_sr.platform_win.winevents.foreground_window", side_effect=lambda: hwnd[0]):
            self.assertIsNone(reader._find_keyboard_focus())
        reader._uia.ElementFromHandle.assert_not_called()

    def test_host_recovers_focused_chat_without_a_navigation_key(self):
        reader = UIAReader.__new__(UIAReader)
        reader._uia = Mock()
        host, chat = object(), object()
        reader._uia.GetFocusedElement.return_value = host
        reader._is_host = Mock(return_value=True)
        reader.runtime_key = Mock(return_value="bridge")
        reader._wake_webview = Mock()
        reader._find_keyboard_focus = Mock(return_value=chat)
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=123), \
             patch("kasa_sr.platform_win.winevents.wake_web_accessibility"), \
             patch("kasa_sr.platform_win.uia_adapter.process_name", return_value="WhatsApp.Root"):
            self.assertIs(reader.focused_element(poll=True), chat)
            self.assertEqual(reader.deep_source, "activation search")
            self.assertIs(reader.focused_element(poll=True), chat)
        reader._find_keyboard_focus.assert_called_once_with(scoped_only=True)


    def test_whatsapp_retries_when_webview_is_not_ready_on_first_activation(self):
        reader = UIAReader.__new__(UIAReader)
        reader._uia = Mock()
        host, chat = object(), object()
        reader._uia.GetFocusedElement.return_value = host
        reader._is_host = Mock(return_value=True)
        reader.runtime_key = Mock(return_value="bridge")
        reader._wake_webview = Mock()
        reader._find_keyboard_focus = Mock(side_effect=[None, chat])
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=123), \
             patch("kasa_sr.platform_win.winevents.wake_web_accessibility"), \
             patch("kasa_sr.platform_win.uia_adapter.process_name", return_value="WhatsApp.Root"), \
             patch("time.monotonic", return_value=100.0) as clock:
            self.assertIs(reader.focused_element(poll=True), host)
            clock.return_value = 100.3
            self.assertIs(reader.focused_element(poll=True), chat)
            self.assertEqual(reader.deep_source, "activation retry")
            clock.return_value = 101
            self.assertIs(reader.focused_element(poll=True), chat)
        self.assertEqual(reader._find_keyboard_focus.call_count, 2)

    def test_scoped_focus_lookup_does_not_scan_the_top_level_window(self):
        reader = UIAReader.__new__(UIAReader)
        reader._uia = Mock()
        self.assertIsNone(reader._find_keyboard_focus(scoped_only=True))
        reader._uia.ElementFromHandle.assert_not_called()

    def test_desktop_ignores_delayed_browser_renderer_focus(self):
        reader = UIAReader.__new__(UIAReader)
        element = Mock(CurrentProcessId=32)
        with patch("kasa_sr.platform_win.uia_adapter.foreground_process_id", return_value=42), \
             patch("kasa_sr.platform_win.uia_adapter.process_name",
                   side_effect=lambda pid: {32: "chrome", 42: "explorer"}[pid]):
            self.assertFalse(reader._accept_event(element))


def test_link_focus_does_not_read_the_web_address():
    from kasa_sr.core.models import AccessibleNode, Role
    link = AccessibleNode("1", "Home", Role.LINK, value="https://www.w3.org/WAI/demos/bad/before/home.html")
    assert "https" not in link.to_summary()
    assert "Home" in link.to_summary()
    field = AccessibleNode("2", "Search", Role.EDIT, value="accessibility")
    assert "accessibility" in field.to_summary()


def test_kasa_browser_empty_frame_is_silent():
    from kasa_sr.platform_win.uia_adapter import UIAReader
    assert UIAReader.is_silent_container("ClientView", "region", "")
