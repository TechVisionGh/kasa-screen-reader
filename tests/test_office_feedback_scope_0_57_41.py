"""Office state feedback is tied to the original scope and verified format."""
from dataclasses import replace
from types import SimpleNamespace as NS
import unittest

from kasa_sr.enterprise.office_action_feedback import (
    Snapshot, changed, confirmation, font_facts, native_snapshot,
)


class OfficeFeedbackScope(unittest.TestCase):
    def selection(self, **kw):
        return replace(Snapshot("excel", "workbook", "sheet-one", "A1",
                                {"bold": "off", "filter": "off"}), **kw)

    def test_same_address_in_another_worksheet_is_not_same_cell(self):
        before = self.selection()
        after = replace(before, scope="sheet-two", facts={"bold": "on", "filter": "on"})
        self.assertEqual(changed(before, after), [])
        self.assertEqual(confirmation("bold", after, before), "")
        self.assertEqual(confirmation("filter", after, before), "")

    def test_same_scope_format_and_sheet_filter_still_confirm(self):
        before = self.selection()
        after = replace(before, facts={"bold": "on", "filter": "on"})
        self.assertEqual(confirmation("bold", after, before), "Bold on.")
        self.assertEqual(confirmation("filter", replace(after, target="B2"), before), "Filter on.")
        self.assertEqual(confirmation("bold", replace(after, target="B2"), before), "")

    def test_slide_and_form_scopes_do_not_confirm_another_target_state(self):
        for app, label in (("powerpnt", "bold"), ("msaccess", "filter")):
            with self.subTest(app=app):
                before = self.selection(app=app, scope="one", target="reused")
                after = replace(before, scope="two", facts={label: "on"})
                self.assertEqual(confirmation(label, after, before), "")

    def test_no_false_nothing_to_undo_when_scope_or_target_moves(self):
        before = self.selection(undo=False, redo=False)
        for op in ("undo", "redo"):
            self.assertIn("Nothing to", confirmation(op, before, before))
            for after in (replace(before, scope="sheet-two"), replace(before, target="B2")):
                self.assertEqual(confirmation(op, after, before), f"{op.capitalize()} result not confirmed.")

    def test_workbook_save_and_structure_are_not_selection_specific(self):
        before = self.selection(saved=False, counts={"worksheets": 2})
        after = replace(before, scope="new-sheet", saved=True, counts={"worksheets": 3})
        self.assertEqual(confirmation("save", after, before), "Changes saved.")
        self.assertEqual(confirmation("structure", after, before), "Worksheets: 3, was 2.")

    def test_excel_underline_enum_values(self):
        for raw, state, style in ((-4142, "off", "none"), (2, "on", "single"),
                                  (-4119, "on", "double"), (4, "on", "single accounting"),
                                  (5, "on", "double accounting")):
            with self.subTest(raw=raw):
                facts = {}
                font_facts(facts, NS(Underline=raw), "excel")
                self.assertEqual(facts, {"underline": state, "underline style": style})
        for raw in (3, 99, None):
            facts = {}
            font_facts(facts, NS(Underline=raw), "excel")
            self.assertNotIn("underline", facts)
            self.assertNotIn("underline style", facts)

    def test_excel_ribbon_announces_changed_style_not_redundant_toggle(self):
        before = self.selection(facts={"underline": "on", "underline style": "single"})
        after = replace(before, facts={"underline": "on", "underline style": "double"})
        self.assertEqual(confirmation("dialog_apply", after, before),
                         "Settings applied. Underline style double.")
        off = replace(before, facts={"underline": "off", "underline style": "none"})
        self.assertEqual(confirmation("dialog_apply", after, off), "Settings applied. Underline on.")
        self.assertEqual(confirmation("underline", after, before), "Underline on.")

    def test_verified_double_underline_from_native_mock_snapshot(self):
        app = NS(ActiveWindow=NS(Hwnd=42, FreezePanes=False),
                 ActiveWorkbook=NS(FullName="private.xlsx", Saved=False, Worksheets=NS(Count=1)),
                 ActiveSheet=NS(CodeName="Sheet1", ListObjects=NS(Count=0), Shapes=NS(Count=0)),
                 Selection=NS(Address="$A$1", Font=NS(Underline=-4119), CountLarge=1, Areas=NS(Count=1),
                              Formula="private formula"))
        actual = native_snapshot("excel", 42, lambda: True, lambda _: app)
        self.assertEqual(confirmation("underline", actual), "Underline on.")
        self.assertEqual(actual.facts["underline style"], "double")
        self.assertNotIn("private.xlsx", repr(actual))
        self.assertNotIn("private formula", repr(actual))


if __name__ == "__main__":
    unittest.main()
