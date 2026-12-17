"""Application compatibility and read-only Office header behavior."""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

from kasa_sr.core.input_manager import InputManager
from kasa_sr.core.models import AccessibleNode, Role
from kasa_sr.core.browser_tabs import classify
from kasa_sr.enterprise.office_headers import OfficeHeaders, CellContext
from kasa_sr.enterprise.office_com import excel_info, excel_formula, office_cell_context
from kasa_sr.platform_win.keyboard_hook import ChordTracker, VK_CONTROL, VK_SHIFT, VK_MENU
from kasa_sr.platform_win.runtime import WindowsRuntime
from kasa_sr.reading.browse_buffer import BrowseBuffer, BrowseItem


def excel(row=4, col=3, hwnd=10):
    return NS(ActiveWindow=NS(Hwnd=hwnd), ActiveWorkbook=NS(FullName="test.xlsx"),
              ActiveSheet=NS(CodeName="Sheet1", Cells=lambda r, c: NS(Text=f"R{r}C{c}")),
              ActiveCell=NS(Row=row, Column=col, Address=lambda *_: "C4", Text="value",
                            HasFormula=True, Formula="=1+1", Comment=None))


def word(row=4, col=3):
    def cell(r, c):
        return NS(Range=NS(Text=f"R{r}C{c}\r\x07"))
    table = NS(Range=NS(Start=20), Cell=cell)
    class Cells:
        Count = 1
        def __call__(self, i):
            return NS(RowIndex=row, ColumnIndex=col)
    return NS(ActiveWindow=NS(Hwnd=10), ActiveDocument=NS(FullName="test.docx"),
              Selection=NS(Information=lambda _: True, Cells=Cells(), Tables=lambda _: table))


def runtime(profile, node):
    from kasa_sr.__main__ import KasaScreenReader
    rt = WindowsRuntime(KasaScreenReader())
    rt.sr.input_manager.apply_profile(profile, "desktop")
    rt._focus_node = Mock(return_value=node)
    rt._focus_state = Mock(return_value=(False, False))
    rt._keyboard_focus_is_current = Mock(return_value=True)
    rt._focused_hwnd = 10
    rt._request, rt.say = Mock(), Mock()
    return rt


class OfficeCompatibility(unittest.TestCase):
    def test_excel_anchor_position_clear_and_sheet_scope(self):
        store = OfficeHeaders()
        c = office_cell_context("excel", 10, lambda: excel(2, 2))
        store.configure(c, "column")
        store.configure(c, "row")
        info = excel_info(lambda: excel(), headers=store, expected_hwnd=10)
        self.assertEqual(info.replace_name, "R2C3 R4C2 value C4 has formula")
        store.configure(c, "column", clear=True)
        self.assertEqual(excel_info(lambda: excel(), headers=store).replace_name, "R4C2 value C4 has formula")
        other = excel()
        other.ActiveSheet.CodeName = "Sheet2"
        self.assertEqual(excel_info(lambda: other, headers=store).replace_name, "R1C3 value C4 has formula")
        self.assertIsNone(excel_info(lambda: excel(hwnd=11), headers=store, expected_hwnd=10))
        self.assertNotIn("=1+1", excel_formula(lambda: excel(hwnd=11), expected_hwnd=10))

    def test_word_header_scope_and_merged_cells(self):
        store = OfficeHeaders()
        anchor = office_cell_context("winword", 10, lambda: word(2, 2))
        store.configure(anchor, "column")
        store.configure(anchor, "row")
        c = office_cell_context("winword", 10, word)
        self.assertEqual(store.labels(c), ["R2C3", "R4C2"])
        self.assertEqual(store.labels(CellContext(c.key, 4, 3, lambda r,c: (_ for _ in ()).throw(IndexError()))), [])
        other = word()
        other.ActiveDocument.FullName = "other.docx"
        self.assertEqual(store.labels(office_cell_context("winword", 10, lambda: other)), [])
        outside = word()
        outside.Selection.Information = lambda _: False
        self.assertIsNone(office_cell_context("winword", 10, lambda: outside))

    def test_header_bindings_and_double_press_clear(self):
        node = AccessibleNode("cell", "A1", Role.CELL, "excel")
        rt = runtime("navigator", node)
        for layout in ("desktop", "laptop"):
            im = rt.sr.input_manager
            im.apply_profile("navigator", layout)
            self.assertEqual(im.bindings["kasa+shift+c"].command, "office_column_headers")
            self.assertEqual(im.bindings["kasa+shift+r"].command, "office_row_headers")
        rt._office_header_request("column")
        self.assertFalse(rt._request.call_args.args[3])
        rt._office_header_request("column")
        self.assertTrue(rt._request.call_args.args[3])
        rt._focus_state.return_value = (True, True)
        self.assertIn("Move to", rt._office_header_request("column"))

    @patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10)
    def test_formula_and_header_reject_stale_or_unrelated_focus(self, fg):
        rt = runtime("navigator", AccessibleNode("cell", "A1", Role.CELL, "excel"))
        rt._key_event_sequence = 2
        with patch("kasa_sr.enterprise.office_com.excel_formula", return_value="formula") as formula:
            rt._office_formula_now("cell", 1, 10)
            formula.assert_not_called()
            rt._office_formula_now("cell", 2, 10)
            formula.assert_called_once_with(expected_hwnd=10)
        with patch("kasa_sr.enterprise.office_com.office_cell_context",
                   return_value=office_cell_context("excel", 10, excel)) as context:
            rt._office_header_now("excel", "row", False, "cell", 2, 10)
            self.assertIn("Row headers set", rt.say.call_args.args[0])
            fg.return_value = 20
            context.reset_mock()
            rt._office_header_now("excel", "row", True, "cell", 2, 10)
            context.assert_not_called()
        rt._focus_node.return_value = AccessibleNode("search", "Search", Role.EDIT, "chrome")
        self.assertEqual(rt._excel_formula(), "Move to an Excel cell first.")
        rt._focus_node.return_value = AccessibleNode("formula", "Formula bar", Role.EDIT, "excel")
        self.assertEqual(rt._excel_formula(), "Move to an Excel cell first.")


class NativeCompatibility(unittest.TestCase):
    def test_firefox_and_chrome_shortcuts(self):
        self.assertEqual(classify(0x50, {"Ctrl","Shift"}, "firefox"), ("new private window", True))
        self.assertEqual(classify(0x4E, {"Ctrl","Shift"}, "firefox"), ("window reopened", False))
        self.assertEqual(classify(0x4E, {"Ctrl","Shift"}, "chrome"), ("new private window", True))
        self.assertIsNone(classify(0x4E, {"Ctrl","Shift","Win"}, "chrome"))
        for vk, mods in ((0x74, set()), (0x52, {"Ctrl"}), (0x52, {"Ctrl","Shift"})):
            self.assertEqual(classify(vk, mods, "chrome"), ("reload", False))
        self.assertEqual(classify(0x25, {"Alt"}, "chrome"), ("history", False))

    @patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10)
    def test_reload_drops_stale_browse_buffer(self, fg):
        node = AccessibleNode("doc", "Page", Role.DOCUMENT, "chrome", window_title="Page - Google Chrome")
        for profile in ("classic", "navigator"):
            rt = runtime(profile, node)
            rt.mode = "browse"
            rt.buffer = BrowseBuffer([BrowseItem("button", "old")], doc_key="old")
            rt._buffer_cache = {"old": (rt.buffer,)}
            tracker = ChordTracker(rt.sr.input_manager.is_bound, mode=rt._keyboard_mode, intercept=rt._intercept_key)
            self.assertFalse(tracker.on_key(0x74, True)[0])
            self.assertIsNone(rt.buffer)
            self.assertNotIn("old", rt._buffer_cache)
            self.assertEqual(rt._keyboard_mode(), "app")

    def test_explorer_webview_keeps_native_keys(self):
        node = AccessibleNode("file", "Report.docx", Role.LIST_ITEM, "explorer.exe", framework_id="WebView")
        for profile in ("classic", "navigator"):
            rt = runtime(profile, node)
            reader = Mock()
            rt._update_document(reader, node)
            self.assertEqual(rt.mode, "app")
            reader.web_document_for_focus.assert_not_called()
            tracker = ChordTracker(rt.sr.input_manager.is_bound, mode=lambda: rt.mode, intercept=rt._intercept_key)
            for vk in (0x71, 0x2E, 0x74):  # rename, delete, refresh
                self.assertFalse(tracker.on_key(vk, True)[0])
                tracker.on_key(vk, False)
            tracker.on_key(VK_CONTROL, True)
            for vk in (0x4C, 0x46, 0x43):  # address, find, copy
                self.assertFalse(tracker.on_key(vk, True)[0])
                tracker.on_key(vk, False)
            tracker.on_key(VK_SHIFT, True)
            self.assertFalse(tracker.on_key(0x4E, True)[0])  # new folder

    def test_whatsapp_search_and_menu_keep_native_escape_and_close(self):
        rt = runtime("classic", AccessibleNode("search", "Search chats", Role.EDIT, "WhatsApp"))
        rt.mode = "app"
        rt._wa_active = True
        rt.chat = NS(title="A chat")
        for node in (AccessibleNode("search", "Search chats", Role.EDIT, "WhatsApp"),
                     AccessibleNode("menu", "Reply", Role.MENU_ITEM, "WhatsApp"),
                     AccessibleNode("dialog", "Delete?", Role.DIALOG, "WhatsApp")):
            rt._focus_node.return_value = node
            self.assertIsNone(rt._intercept_key(0x57, {"Ctrl"}))
            self.assertIsNone(rt._intercept_key(0x1B, set()))
        rt._focus_node.return_value = AccessibleNode("compose", "Type a message", Role.EDIT, "WhatsApp")
        rt._wa_composer = True
        rt.mode = "focus"
        self.assertEqual(rt._intercept_key(0x57, {"Ctrl"}), "wa:close:10")
        self.assertEqual(rt._intercept_key(0x1B, set()), "wa:close:10")


if __name__ == "__main__":
    unittest.main()


class NavigatorFocusMode(unittest.TestCase):
    def test_only_automatic_focus_mode_consumes_escape(self):
        rt = runtime("navigator", AccessibleNode("edit", "Search", Role.EDIT, "Chrome"))
        rt.mode = "browse"
        rt.buffer = BrowseBuffer([BrowseItem("edit", "Search", "edit")])
        reader = Mock()
        reader.activate.return_value = "focused"
        reader.web_document_for_focus.return_value = (None, None)
        tracker = ChordTracker(lambda _: False, mode=rt._hook_keyboard_mode)
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10):
            rt._uia_requests.put((10, ("toggle_mode",), rt.buffer))
            rt._process_uia_requests(reader)
            self.assertEqual(rt.mode, "focus")
            self.assertFalse(tracker.on_key(0x1B, True)[0])
            tracker.on_key(0x1B, False)

            rt._uia_requests.put((10, ("toggle_mode",), rt.buffer))
            rt._process_uia_requests(reader)
            self.assertEqual(rt.mode, "browse")

            rt.mode = "focus"  # Entered automatically by focusing a field.
            self.assertEqual(tracker.on_key(0x1B, True)[:2], (True, "browse:escape"))


class ClassicFormsMode(unittest.TestCase):
    def test_virtual_cursor_toggle_does_not_enter_the_browse_item(self):
        rt = runtime("classic", AccessibleNode("edit", "Search", Role.EDIT, "Chrome"))
        rt.mode = "browse"
        rt.buffer = BrowseBuffer([BrowseItem("edit", "Search", "edit")])
        reader = Mock()
        tracker = ChordTracker(lambda _: False, mode=rt._hook_keyboard_mode, intercept=rt._intercept_key)
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10):
            rt._uia_requests.put((10, ("toggle_mode",), rt.buffer))
            rt._process_uia_requests(reader)
            reader.activate.assert_not_called()
            self.assertTrue(rt._manual_focus_mode())
            self.assertFalse(tracker.on_key(0x1B, True)[0])
            self.assertEqual(tracker.on_key(0x6B, True)[:2], (True, "numpadplus"))
            rt._pc_cursor()
            self.assertEqual(rt.mode, "browse")
            self.assertFalse(rt._manual_focus_mode())

    def test_classic_desktop_escape_is_native_in_automatic_forms_mode(self):
        rt = runtime("classic", AccessibleNode("edit", "Search", Role.EDIT, "Chrome"))
        rt.buffer = BrowseBuffer()
        rt.mode = "focus"
        tracker = ChordTracker(lambda _: False, mode=rt._hook_keyboard_mode)
        self.assertFalse(tracker.on_key(0x1B, True)[0])


class ProfileSwitchState(unittest.TestCase):
    def test_switch_resets_manual_modes_and_keeps_document_position(self):
        import time

        rt = runtime("navigator", AccessibleNode("link", "Example", Role.LINK, "Chrome"))
        rt.sr.settings.keyboard_profile = "navigator"
        rt._apply_keyboard_profile()
        rt.buffer = BrowseBuffer([BrowseItem("link", "One", "one"), BrowseItem("link", "Two", "two")])
        rt.buffer.index = 1
        rt.buffer.manual_focus_profile = "navigator"
        rt.buffer.single_letter_navigation = False
        rt.mode = "focus"
        cached = BrowseBuffer([BrowseItem("link", "Cached", "cached")])
        cached.manual_focus_profile = "navigator"
        rt._buffer_cache = {"cached": (cached, "focus", time.monotonic(), "Cached", "")}
        rt._line_presses = (2, time.monotonic())

        rt.sr.settings.keyboard_profile = "classic"
        rt._apply_keyboard_profile()

        self.assertEqual(rt.mode, "browse")
        self.assertEqual(rt.buffer.index, 1)
        self.assertIsNone(rt.buffer.manual_focus_profile)
        self.assertTrue(rt.buffer.single_letter_navigation)
        self.assertIsNone(cached.manual_focus_profile)
        self.assertEqual(rt._buffer_cache["cached"][1], "browse")
        self.assertEqual(rt._line_presses, (0, 0.0))

    def test_switch_discards_delayed_mode_toggle_and_shortcut(self):
        rt = runtime("navigator", AccessibleNode("link", "Example", Role.LINK, "Chrome"))
        rt.sr.settings.keyboard_profile = "navigator"
        rt._apply_keyboard_profile()
        rt.mode = "browse"
        rt.buffer = BrowseBuffer([BrowseItem("link", "Example", "link")])
        rt._commands.put(("kasa+space", None, 0))
        rt._uia_requests.put((10, ("toggle_mode", 0), rt.buffer))

        rt.sr.settings.keyboard_profile = "classic"
        rt._apply_keyboard_profile()
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10):
            rt._process_uia_requests(Mock())
        self.assertEqual(rt.mode, "browse")

        with patch.object(rt.sr.input_manager, "process_gesture") as process:
            rt._stop = Mock()
            rt._stop.is_set.side_effect = [False, True]
            rt._dispatcher()
        process.assert_not_called()
