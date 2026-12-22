"""Round two regressions: PDF recognition, Access snapshots and native Office tables."""
import threading
import time
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock
from kasa_sr.vision_comm.pdf_ocr import PdfReader
from kasa_sr.enterprise.office_tables import office_table_command
from kasa_sr.platform_win import access_datasheet as ds
from test_access_datasheet import fixture
from test_profile_application_keys import excel


def job(image_reader=None):
    reader = PdfReader.__new__(PdfReader)
    reader.pages = reader.done = 0
    reader._stopped = False
    reader.image_reader = image_reader
    reader.on_page = Mock()
    return reader


class PdfProtocolTests(unittest.TestCase):
    def test_unexpected_eof_is_not_complete(self):
        r = job()
        error = r._read_stream([b"PAGES 2", b"PAGE 1 100", b"L\t0\t0\thello", b"DONE 1"], {})
        self.assertIsNotNone(error)
        r.on_page.assert_called_once_with(1, 2, ["hello"])

    def test_complete_and_embedded_text(self):
        r = job()
        self.assertIsNone(r._read_stream([b"PAGES 1", b"PAGE 1 0", b"DONE 1", b"FINISHED"], {1: ["text"]}))
        r.on_page.assert_called_once_with(1, 1, ["text"])

    def test_wrong_done_does_not_publish_page(self):
        r = job()
        with self.assertRaises(ValueError):
            r._read_stream([b"PAGES 2", b"PAGE 1 100", b"DONE 2"], {})
        r.on_page.assert_not_called()

    def test_stalled_helper_has_deadline(self):
        release = threading.Event()
        closed = threading.Event()
        def source():
            release.wait(2)
            yield b"PAGES 1"
        try:
            with self.assertRaises(TimeoutError):
                next(job()._timed_stream(source(), closed, timeout=0.02))
        finally:
            closed.set()
            release.set()

    def test_cancel_during_image_recognition_never_publishes(self):
        r = job()
        def recognize(*args):
            r._stopped = True
            return ["private"]
        r.image_reader = recognize
        r._read_stream([b"PAGES 1", b"PAGE 1 100", b"IMAGE YQ==", b"DONE 1", b"FINISHED"], {})
        r.on_page.assert_not_called()


class WorkplaceAndOfficeTests(unittest.TestCase):
    def test_live_merged_cell_not_read(self):
        reader, grid, cells, headers = fixture()
        original = cells[0].GetCurrentPropertyValueEx
        def changed(prop, default):
            return 2 if prop == ds.GRID_COLUMN_SPAN else original(prop, default)
        cells[0].GetCurrentPropertyValueEx = changed
        entries, limited = ds.scan_datasheet(reader, 100, 42, lambda: True)
        self.assertTrue(limited)
        self.assertEqual(cells[0].value_reads, 0)
        self.assertFalse(any(item.row == item.column == 1 for item in entries))

    def test_changed_grid_bounds_discards_snapshot(self):
        reader, grid, cells, headers = fixture()
        original = grid.GetCurrentPropertyValueEx
        grid.GetCurrentPropertyValueEx = lambda prop, default: (0, 0, 450, 500) if prop == ds.BOUNDING_RECTANGLE else original(prop, default)
        self.assertEqual(ds.scan_datasheet(reader, 100, 42, lambda: True)[0], [])

    def test_excel_sheet_change_before_select_is_canceled(self):
        app = excel(2, 2)
        sheet = app.ActiveSheet
        sheet.UsedRange = NS(Row=1, Column=1, Rows=NS(Count=4), Columns=NS(Count=4))
        select = Mock()
        def read(r, c):
            app.ActiveSheet = NS(CodeName="Sheet2", Cells=lambda *_: NS(Text="other", Select=select))
            return NS(Text="old", Select=select)
        sheet.Cells = read
        # The sheet can change during a read even if the HWND stays identical.
        self.assertEqual(office_table_command("excel", 10, "right", get_app=lambda: app), "")
        select.assert_not_called()

    def test_excel_does_not_claim_unconfirmed_selection(self):
        app = excel(2, 2)
        sheet = app.ActiveSheet
        sheet.UsedRange = NS(Row=1, Column=1, Rows=NS(Count=4), Columns=NS(Count=4))
        selection = Mock()
        sheet.Cells = lambda *_: NS(Text="cell", Select=selection)
        self.assertIn("did not confirm", office_table_command("excel", 10, "right", get_app=lambda: app))
        selection.assert_called_once()
