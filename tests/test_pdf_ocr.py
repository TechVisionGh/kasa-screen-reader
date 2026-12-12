"""Scanned PDFs: reading order, two columns, and finding the file that is open."""
import os
import tempfile
import unittest
from pathlib import Path

from kasa_sr.vision_comm.pdf_ocr import (PageLine, find_by_name, order_lines, pdf_name_from_title,
                                         pdf_path_from_address)


class TestOrder(unittest.TestCase):
    def test_one_column_top_to_bottom(self):
        lines = [PageLine(50, 300, "third"), PageLine(50, 100, "first"), PageLine(50, 200, "second")]
        self.assertEqual(order_lines(lines, 1000), ["first", "second", "third"])

    def test_same_row_left_to_right(self):
        lines = [PageLine(600, 100, "Amount"), PageLine(50, 102, "Name")]
        self.assertEqual(order_lines(lines, 1000), ["Name", "Amount"])

    def test_two_columns_left_first_title_kept_on_top(self):
        lines = [PageLine(100, 20, "TITLE ACROSS THE PAGE")]
        lines += [PageLine(50, 100 + 30 * i, f"L{i}") for i in range(5)]
        lines += [PageLine(520, 100 + 30 * i, f"R{i}") for i in range(5)]
        self.assertEqual(order_lines(lines, 1000),
                         ["TITLE ACROSS THE PAGE"] + [f"L{i}" for i in range(5)] + [f"R{i}" for i in range(5)])

    def test_empty(self):
        self.assertEqual(order_lines([], 1000), [])


class TestFinding(unittest.TestCase):
    def test_address_bar(self):
        self.assertEqual(pdf_path_from_address("file:///C:/Users/tech%20vission/Downloads/a%20b.pdf"),
                         "C:\\Users\\tech vission\\Downloads\\a b.pdf")
        self.assertEqual(pdf_path_from_address("C:/Docs/scan.pdf#page=3"), "C:\\Docs\\scan.pdf")
        self.assertIsNone(pdf_path_from_address("https://example.com/a.pdf"))
        self.assertIsNone(pdf_path_from_address("C:/Docs/notes.txt"))

    def test_title(self):
        self.assertEqual(pdf_name_from_title("Report 2026.pdf - Adobe Acrobat Reader (64-bit)"), "Report 2026.pdf")
        self.assertIsNone(pdf_name_from_title("Inbox - Gmail"))

    def test_find_newest_by_name(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "a").mkdir()
            old, new = root / "scan.pdf", root / "a" / "Scan.PDF"
            old.write_bytes(b"%PDF")
            new.write_bytes(b"%PDF")
            os.utime(old, (1, 1))
            self.assertEqual(find_by_name("scan.pdf", [root]), str(new))
            self.assertIsNone(find_by_name("missing.pdf", [root]))


if __name__ == "__main__":
    unittest.main()
