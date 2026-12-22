"""Native Office navigation and non-blocking browse speech regression tests."""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
from kasa_sr.enterprise.office_tables import office_table_command
from kasa_sr.core.models import AccessibleNode, Role
from kasa_sr.reading.browse_buffer import BrowseBuffer, BrowseItem
from test_profile_application_keys import runtime, word, excel


class OfficeTableNavigation(unittest.TestCase):
    def test_word_move_collapses_without_editing_and_read_does_not_select(self):
        app = word(2, 2)
        target = Mock()
        table = app.Selection.Tables(1)
        table.Rows, table.Columns = NS(Count=3), NS(Count=4)
        def cell(r, c):
            target.Select.side_effect = lambda: setattr(app.Selection, "Cells", selection(r, c))
            return NS(Range=NS(Text=f"R{r}C{c}\r\x07", Duplicate=target))
        def selection(r, c):
            class Cells:
                Count = 1
                def __call__(self, i):
                    return NS(RowIndex=r, ColumnIndex=c)
            return Cells()
        table.Cell = cell
        run = lambda op: office_table_command("winword", 10, op, get_app=lambda: app)
        self.assertEqual(run("read row"), "R2C1. R2C2. R2C3. R2C4")
        target.Select.assert_not_called()
        self.assertEqual(run("right"), "Row 2, column 3, R2C3")
        target.Collapse.assert_called_once_with(1)
        target.Select.assert_called_once()
        target.reset_mock()
        self.assertIn("column 4", run("last column"))
        target.Select.assert_called_once()

    def test_excel_reads_limited_used_range_and_moves_only_explicitly(self):
        app = excel(4, 3)
        sheet = app.ActiveSheet
        sheet.UsedRange = NS(Row=2, Column=2, Rows=NS(Count=100), Columns=NS(Count=3))
        select = Mock()
        def cell(r, c):
            select.side_effect = lambda: (setattr(app.ActiveCell, "Row", r), setattr(app.ActiveCell, "Column", c))
            return NS(Text=f"R{r}C{c}", Select=select)
        sheet.Cells = cell
        run = lambda op: office_table_command("excel", 10, op, get_app=lambda: app)
        self.assertIn("Reading limited to 40 cells", run("from column"))
        self.assertTrue(run("from column").startswith("R4C3"))
        select.assert_not_called()
        self.assertEqual(run("down"), "Row 5, column 3, R5C3")
        select.assert_called_once()
        self.assertEqual(run("current"), "Row 5, column 3, R5C3")
        self.assertEqual(run("first row"), "Row 2, column 3, R2C3")

    def test_wrong_window_and_guard_never_move(self):
        app = excel()
        sheet = app.ActiveSheet
        sheet.UsedRange = NS(Row=1, Column=1, Rows=NS(Count=10), Columns=NS(Count=10))
        target = Mock()
        sheet.Cells = lambda r, c: NS(Text="cell", Select=target)
        self.assertIn("unavailable", office_table_command("excel", 11, "down", get_app=lambda: app))
        calls = iter([True, True, True, False])
        self.assertEqual(office_table_command("excel", 10, "down", guard=lambda: next(calls), get_app=lambda: app), "")
        target.assert_not_called()

    def test_merged_cell_fails_without_selection(self):
        app = word(1, 1)
        table = app.Selection.Tables(1)
        table.Rows, table.Columns = NS(Count=3), NS(Count=4)
        table.Cell = Mock(side_effect=ValueError("merged"))
        self.assertIn("merged", office_table_command("winword", 10, "right", get_app=lambda: app))

    def test_only_word_intercepts_native_table_gestures(self):
        for profile in ("classic", "navigator"):
            rt = runtime(profile, AccessibleNode("doc", "Word", Role.DOCUMENT, "winword"))
            rt.mode = "app"
            self.assertEqual(rt._intercept_key(0x27, {"Ctrl", "Alt"}), "office_table:right")
            rt._focus_state.return_value = (True, True)
            self.assertIsNone(rt._intercept_key(0x27, {"Ctrl", "Alt"}))
            rt._focus_state.return_value = (False, False)
            rt._focus_node.return_value = AccessibleNode("cell", "Excel", Role.CELL, "excel")
            self.assertIsNone(rt._intercept_key(0x27, {"Ctrl", "Alt"}))

    @patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10)
    def test_repeated_office_movements_execute_but_stale_speech_is_skipped(self, fg):
        rt = runtime("classic", AccessibleNode("doc", "Word", Role.DOCUMENT, "winword", window_title="Report"))
        rt.mode = "app"
        rt._key_event_sequence, rt._office_table_epoch = 2, 3
        with patch("kasa_sr.enterprise.office_tables.office_table_command", return_value="cell") as command:
            rt._office_table_now("winword", "right", "Report", 1, 3, True, 10)
            rt.say.assert_not_called()
            rt._office_table_now("winword", "right", "Report", 2, 3, True, 10)
            self.assertEqual(command.call_count, 2)
            rt.say.assert_called_once()
            rt._office_table_epoch = 4
            rt._office_table_now("winword", "right", "Report", 2, 3, True, 10)
            self.assertEqual(command.call_count, 2)

    def test_sparse_table_read_starts_at_coordinate_not_list_offset(self):
        b = BrowseBuffer([BrowseItem("text", str(col), cell=("t", 0, col)) for col in (0, 3, 5)])
        b.index = 1
        self.assertEqual(b.row_or_column(False, True), ["3", "5"])

    def test_browse_moves_both_keys_but_speaks_latest(self):
        rt = runtime("navigator", AccessibleNode("doc", "Page", Role.DOCUMENT, "chrome"))
        rt.mode = "browse"
        rt.buffer = BrowseBuffer([BrowseItem("heading", label, key=label) for label in ("one","two","three")])
        rt.sr.settings.interrupt_on_navigation = True
        rt._key_event_sequence = 2
        rt._handle_browse("down", sequence=1)
        self.assertEqual(rt.buffer.index, 1)
        rt.say.assert_not_called()
        rt._handle_browse("down", sequence=2)
        self.assertEqual(rt.buffer.index, 2)
        self.assertIn("three", rt.say.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
