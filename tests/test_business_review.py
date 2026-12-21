"""Banking and telecom review tests with synthetic, non-customer data."""
import unittest
from unittest.mock import Mock

from kasa_sr.apps.business_review import BusinessReviewPick
from kasa_sr.apps.studio_review import ordered
from kasa_sr.platform_win import studio_review as adapter
from test_studio_review import Element, reader_for


def capture(*elements, program="banking"):
    reader, _ = reader_for(*elements)
    found, limited = adapter.scan(reader, 100, 42, lambda: True, program=program)
    assert not limited
    return ordered(item for item, _ in found)


def grid(key, name, *cells):
    table = Element(key, name, 50028, *cells)
    for cell in cells:
        cell.props.update({adapter.GRID_CONTAINER: table, adapter.GRID_ROW_SPAN: 1,
                           adapter.GRID_COLUMN_SPAN: 1})
    return table


def cell(key, name, row, col, **flags):
    return Element(key, name, 50029, grid_row=row, grid_column=col, **flags)


def picker(entries):
    return BusinessReviewPick("Read only", entries, lambda x: x.speech(),
                              lambda x: "Read only.", on_letter=lambda key, _: "Category" if key == "d" else None)


class BusinessReviewTests(unittest.TestCase):
    def test_required_invalid_blank_and_described_by_are_explicit(self):
        description = Element(1, "Enter a whole number", 50020)
        field = Element(2, "Amount", 50004, required=True, valid=False, value="",
                        described_by=(description,), item_status="Amount missing")
        unknown = Element(3, "Note", 50004, required=1, valid=0, value=None)
        good = Element(4, "Name", 50004, required=False, valid=True, value="Example")
        for program in ("banking", "telecom"):
            items = {i.key[-1]: i for i in capture(description, field, unknown, good, program=program)}
            speech = items[2].speech()
            for words in ("required", "field data reported invalid", "blank", "Enter a whole number", "Amount missing"):
                self.assertIn(words, speech)
            self.assertNotIn("required", items[3].speech())
            self.assertNotIn("invalid", items[3].speech())
            self.assertNotIn("blank", items[3].speech())
            self.assertNotIn("valid", items[4].speech())
            self.assertTrue(all(not i.can_focus for i in items.values()))
        self.assertIsNone(next(i for i in capture(field, program="cubase") if i.name == "Amount").required)

    def test_unsafe_description_does_not_read_related_text_or_field(self):
        outside = Element(1, "Other window", 50020)
        hidden = Element(2, "Hidden", 50020, offscreen=True)
        secret = Element(3, "Enter OTP", 50020)
        children = [Element(k, "Field", 50004, value="PRIVATE", described_by=(ref,))
                    for k, ref in enumerate((outside, hidden, secret), 10)]
        result = capture(hidden, secret, *children)
        self.assertNotIn("PRIVATE", " ".join(i.speech() for i in result))
        self.assertNotIn("Other window", " ".join(i.speech() for i in result))

    def test_grid_mode_isolated_and_adjacent(self):
        a = cell(1, "A1", 0, 0, focused=True)
        b = cell(2, "A2", 0, 1)
        c = cell(3, "A4", 0, 3)
        d = cell(4, "B1", 0, 0)
        e = cell(5, "B2", 1, 0)
        entries = capture(grid(10, "History", a, b, c), grid(11, "History", d, e))
        pick = picker(entries)
        self.assertIn("A1", pick.current())
        self.assertIn("Grid 1 of 2", pick.key("g")[0])
        self.assertIn("A2", pick.key("right")[0])
        self.assertIn("Adjacent cell", pick.key("right")[0])
        row, _ = pick.key("h")
        self.assertIn("A1", row)
        self.assertIn("A4", row)
        self.assertNotIn("B1", row)
        self.assertIn("Grid 2 of 2", pick.key("g")[0])
        self.assertIn("B2", pick.key("down")[0])
        self.assertIn("B1", pick.key("k")[0])
        self.assertIn("Grid mode closed", pick.key("g")[0])
        self.assertIn("A1", pick.key("f")[0])
        for el in (a, b, c, d, e):
            el.SetFocus.assert_not_called()
            el.Invoke.assert_not_called()
            el.GetCurrentPattern.assert_not_called()

    def test_ambiguous_unverified_merged_and_external_grid_cells_excluded(self):
        cells = [cell(1, "Duplicate 1", 0, 0), cell(2, "Duplicate 2", 0, 0),
                 cell(3, "Good", 0, 1), cell(4, "Merged", 0, 2),
                 cell(5, "Foreign", 0, 3), cell(6, "Unknown span", 0, 4)]
        table = grid(10, "History", *cells)
        cells[3].props[adapter.GRID_COLUMN_SPAN] = 2
        cells[4].props[adapter.GRID_CONTAINER] = Element(11, "Other", 50028)
        cells[5].props.pop(adapter.GRID_ROW_SPAN)
        pick = picker(capture(table))
        self.assertIn("Good", pick.key("g")[0])
        self.assertIn("Adjacent cell", pick.key("left")[0])
        self.assertIn("Adjacent cell", pick.key("right")[0])
        self.assertNotIn("Duplicate", pick.key("h")[0])
        self.assertNotIn("Merged", pick.key("h")[0])
        self.assertNotIn("Foreign", pick.key("h")[0])
        self.assertNotIn("Unknown span", pick.key("h")[0])

    def test_review_shortcuts_never_claim_validation_or_change(self):
        a = Element(1, "Customer ID", 50004, required=True, valid=False, focused=True)
        b = Element(2, "Amount", 50004, required=True)
        pick = picker(capture(a, b))
        self.assertIn("Amount", pick.key("m")[0])
        self.assertIn("Customer ID", pick.key("m")[0])
        self.assertIn("Customer ID", pick.key("v")[0])
        self.assertEqual(pick.key("d"), ("Category", False))
        self.assertEqual(pick.key("enter"), ("Read only.", True))
        self.assertIn("No grid", pick.key("g")[0])
        blank = picker(capture(Element(3, "Note", 50004)))
        self.assertIn("does not establish", blank.key("m")[0])
        self.assertIn("does not establish", blank.key("v")[0])
        self.assertIn("No unique", blank.key("f")[0])
