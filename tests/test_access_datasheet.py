import threading
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

from kasa_sr.platform_win import access_datasheet as ds
from kasa_sr.platform_win import studio_review as p
from kasa_sr.apps.datasheet_review import DatasheetPick, DatasheetCell
from kasa_sr.core.input_manager import InputManager, canonical_gesture
from kasa_sr.platform_win.runtime import WindowsRuntime


class Element:
    def __init__(self, ident, role, name="", children=(), **props):
        self.props = {p.RUNTIME: (ident,), p.PID: 42, p.TYPE: role, p.NAME: name,
                      p.PASSWORD: False, p.OFFSCREEN: False, p.AUTOMATION_ID: "", ds.BOUNDING_RECTANGLE: (0, 0, 500, 500)}
        self.children = list(children)
        for c in children:
            c.parent = self
        self.parent = None
        self.BuildUpdatedCache = Mock(return_value=self)
        self.SetFocus = Mock()
        self.GetCurrentPattern = Mock()
        self.value_reads = 0

    def GetRuntimeId(self):
        return self.props[p.RUNTIME]

    def GetCachedPropertyValue(self, prop):
        return self.props.get(prop)

    def GetCachedPropertyValueEx(self, prop, ignore_default):
        return self.props.get(prop)

    def GetCurrentPropertyValue(self, prop):
        return self.props.get(prop)

    def GetCurrentPropertyValueEx(self, prop, ignore_default):
        if prop == p.VALUE:
            self.value_reads += 1
        return self.props.get(prop)

    def GetCachedChildren(self):
        return NS(Length=len(self.children), GetElement=lambda i: self.children[i])

    @property
    def CurrentProcessId(self):
        return self.props[p.PID]

    @property
    def CurrentControlType(self):
        return self.props[p.TYPE]


def fixture():
    h1, h2 = Element(1, 50035, "Account"), Element(2, 50035, "Amount")
    cells = [Element(i + 3, 50029, f"cell{i}") for i in range(4)]
    grid = Element(8, 50028, "Orders", children=[h1, h2, *cells])
    grid.props[ds.GRID_AVAILABLE] = True
    root = Element(9, 50032, "Access", children=[grid])
    for i, (cell, value) in enumerate(zip(cells, ("A001", "0", "A002", ""))):
        cell.props.update({p.GRID_ROW: i // 2, p.GRID_COLUMN: i % 2, ds.GRID_ROW_SPAN: 1,
                           ds.GRID_COLUMN_SPAN: 1, ds.CONTAINING_GRID: grid,
                           p.COLUMN_HEADERS: [h1 if i % 2 == 0 else h2], p.VALUE: value,
                           ds.BOUNDING_RECTANGLE: ((i % 2) * 90, 50 + (i // 2) * 20, 80, 20)})
    uia = NS(ElementFromHandle=Mock(return_value=root), GetFocusedElement=Mock(return_value=cells[1]),
             ControlViewWalker=NS(GetParentElement=lambda e: e.parent),
             CreateCacheRequest=Mock(return_value=NS(AddProperty=Mock())), ControlViewCondition=object())
    return NS(_uia=uia), grid, cells, (h1, h2)


class DatasheetTests(unittest.TestCase):
    def test_exposed_cells_headers_zero_blank_focus_no_action(self):
        reader, grid, cells, headers = fixture()
        entries, limited = ds.scan_datasheet(reader, 100, 42, lambda: True)
        self.assertFalse(limited)
        self.assertEqual(len(entries), 4)
        self.assertIn("Amount: displayed value: 0", entries[1].speech())
        self.assertIn("displayed value blank", entries[3].speech())
        self.assertTrue(entries[1].focused)
        self.assertNotIn("A001", repr(entries))
        for cell in cells:
            cell.SetFocus.assert_not_called()
            cell.GetCurrentPattern.assert_not_called()

    def test_password_hidden_offscreen_foreign_unknown_header_no_value(self):
        reader, grid, cells, headers = fixture()
        cells[0].props[p.PASSWORD] = True
        cells[2].props[p.OFFSCREEN] = True
        cells[3].props[p.COLUMN_HEADERS] = [Element(99, 50035, "Unknown")]
        entries, _ = ds.scan_datasheet(reader, 100, 42, lambda: True)
        self.assertEqual([(c.row, c.column) for c in entries], [(1, 2), (2, 2)])
        self.assertIn("withheld", entries[-1].speech())
        self.assertEqual([c.value_reads for c in cells], [0, 1, 0, 0])

    def test_credential_header_and_clipped_cell_never_read(self):
        reader, grid, cells, (h1, h2) = fixture()
        h1.props[p.NAME] = "PasswordHash"
        cells[3].props[ds.BOUNDING_RECTANGLE] = (490, 100, 80, 20)
        entries, _ = ds.scan_datasheet(reader, 100, 42, lambda: True)
        self.assertEqual([c.value_reads for c in cells], [0, 1, 0, 0])
        self.assertNotIn("A001", str([e.speech() for e in entries]))

    def test_live_header_change_after_value_discards_snapshot_cell(self):
        reader, grid, cells, headers = fixture()
        cell = cells[0]
        original = cell.GetCurrentPropertyValueEx
        def changed(prop, ignore_default):
            value = original(prop, ignore_default)
            if prop == p.VALUE:
                headers[0].props[p.NAME] = "Password"
            return value
        cell.GetCurrentPropertyValueEx = changed
        entries, limited = ds.scan_datasheet(reader, 100, 42, lambda: True)
        self.assertTrue(limited)
        self.assertNotIn("A001", str([e.speech() for e in entries]))
        self.assertEqual(cells[2].value_reads, 0)

    def test_duplicate_and_foreign_grid_not_read(self):
        reader, grid, cells, headers = fixture()
        cells[2].props.update({p.GRID_ROW: 0, p.GRID_COLUMN: 0})
        cells[3].props[ds.CONTAINING_GRID] = Element(99, 50028)
        entries, limited = ds.scan_datasheet(reader, 100, 42, lambda: True)
        self.assertTrue(limited)
        self.assertEqual([c.value_reads for c in cells], [0, 1, 0, 0])
        self.assertEqual(len(entries), 1)

    def test_stale_focus_scope_and_grid(self):
        reader, grid, cells, headers = fixture()
        reader._uia.GetFocusedElement.side_effect = [cells[1], cells[0]]
        self.assertEqual(ds.scan_datasheet(reader, 100, 42, lambda: True)[0], [])
        self.assertEqual(ds.scan_datasheet(reader, 100, 42, lambda: False)[0], [])
        reader, grid, cells, headers = fixture()
        grid.props[ds.GRID_AVAILABLE] = False
        self.assertEqual(ds.scan_datasheet(reader, 100, 42, lambda: True)[0], [])
        self.assertEqual(sum(c.value_reads for c in cells), 0)

    def test_review_cursor_row_column_not_gap_or_native_scroll(self):
        entries = [DatasheetCell(1, 1, "Account", "A"), DatasheetCell(1, 2, "Amount", "2", True),
                   DatasheetCell(2, 2, "Amount", "3"), DatasheetCell(4, 2, "Amount", "4")]
        pick = DatasheetPick(entries)
        self.assertIn("Amount: 2", pick.current())
        self.assertIn("Amount: 3", pick.key("down")[0])
        self.assertIn("not exposed", pick.key("down")[0])
        self.assertIn("Amount: 2", pick.key("up")[0])
        self.assertIn("Account: A", pick.key("left")[0])
        self.assertIn("Amount: 2", pick.key("r")[0])
        self.assertIn("Amount: 2", pick.key("f")[0])
        self.assertIn("Amount: 4", pick.key("c")[0])
        self.assertFalse(pick.key("enter")[1])
        self.assertTrue(pick.key("escape")[1])

    def test_key_all_profiles(self):
        for profile in ("standard", "classic", "navigator"):
            for layout in ("desktop", "laptop"):
                m = InputManager()
                m.apply_profile(profile, layout)
                self.assertEqual(m.bindings[canonical_gesture("Kasa+Alt+Shift+U")].command, "access_datasheet_review")


class DatasheetRuntimeTests(unittest.TestCase):
    def runtime(self):
        r = WindowsRuntime.__new__(WindowsRuntime)
        r._stop = threading.Event()
        r.sr = NS(speech=NS(asleep=False))
        r.mode = "app"
        r._focus_state = Mock(return_value=(False, False))
        r._key_event_sequence = 1
        r._keyboard_profile_epoch = 0
        r.say, r.log = Mock(), Mock()
        return r

    def test_access_only_and_transcript_guard(self):
        r = self.runtime()
        r._studio_review_start = Mock(return_value="")
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=100), \
             patch("kasa_sr.platform_win.uia_adapter.foreground_process_id", return_value=42), \
             patch("kasa_sr.platform_win.uia_adapter.process_name", return_value="msaccess.exe") as proc:
            self.assertEqual(r._studio_review_request("access_datasheet"), "")
            r._studio_review_start.assert_called_once_with(100, 42, "Access datasheet review", program="access_datasheet")
            r._studio_review_start.reset_mock()
            self.assertEqual(r._studio_review_request("capcut_visual"), "")
            r._studio_review_start.assert_called_once_with(100, 42, "Microsoft Access visible text control review", program="access_visual")
            r._studio_review_start.reset_mock()
            r.sr.speech._viewer_path = "transcript"
            self.assertIn("transcript", r._studio_review_request("access_datasheet"))
            self.assertIn("transcript", r._studio_review_request("capcut_visual"))
            r._studio_review_start.assert_not_called()
            r.sr.speech._viewer_path = None
            proc.return_value = "excel.exe"
            self.assertIn("Access datasheet", r._studio_review_request("access_datasheet"))

    def test_access_ocr_review_closes_without_pointer_move(self):
        r = self.runtime()
        line = NS(text="Monthly totals GHS 20", x=10, y=10, width=100, height=20, center=(60, 20))
        r._get_ocr = Mock(return_value=NS(recognize=Mock(return_value=[line])))
        def inline(*args, target, **kwargs):
            return NS(start=target)
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=100), \
             patch("kasa_sr.platform_win.uia_adapter.foreground_process_id", return_value=42), \
             patch("kasa_sr.platform_win.runtime.threading.Thread", side_effect=inline), \
             patch("kasa_sr.vision_comm.windows_ocr.foreground_window_rect", return_value=(100, 0, 0, 500, 500)), \
             patch("kasa_sr.vision_comm.windows_ocr.virtual_screen_rect", return_value=(0, 0, 800, 600)), \
             patch("kasa_sr.platform_win.mouse.move") as move:
            r._studio_review_start(100, 42, "Microsoft Access visible text control review", program="access_visual")
            self.assertIn("Monthly totals", r._pick.current())
            said, closed = r._pick.key("enter")
            self.assertTrue(closed)
            self.assertIn("No action sent", said)
            move.assert_not_called()
            self.assertNotIn("Monthly totals", str(r.log.call_args_list))

    def test_snapshot_worker_and_private_log(self):
        r = self.runtime()
        def inline(*args, target, **kwargs):
            return NS(start=target)
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=100), \
             patch("kasa_sr.platform_win.uia_adapter.foreground_process_id", return_value=42), \
             patch("kasa_sr.platform_win.uia_adapter.UIAReader", return_value=object()), \
             patch("kasa_sr.platform_win.runtime.threading.Thread", side_effect=inline), \
             patch("kasa_sr.platform_win.access_datasheet.scan_datasheet", return_value=([DatasheetCell(1, 1, "Name", "Private customer")], False)):
            r._studio_review_start(100, 42, "Access datasheet review", program="access_datasheet")
            self.assertIn("Private customer", r._pick.current())
            self.assertNotIn("Private customer", str(r.log.call_args_list))
            self.assertTrue(r._pick.review_scope())
            r.sr.speech._viewer_path = "transcript"
            self.assertFalse(r._pick.review_scope())
            self.assertFalse(r._studio_review_lock.locked())


if __name__ == "__main__":
    unittest.main()
