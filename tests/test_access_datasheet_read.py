"""Datasheet cell reading: turning Access's two half-events into one document-style line."""

from kasa_sr.enterprise.access_datasheet_read import (
    parse_datasheet_row,
    datasheet_cell_reading,
    datasheet_row_reading,
)


class TestParseDatasheetRow:
    def test_reads_column_and_row_from_access_row_name(self):
        assert parse_datasheet_row("Row 3, Column Surname") == ("Surname", "3")

    def test_column_heading_can_contain_spaces(self):
        assert parse_datasheet_row("Row 12, Column Date of birth") == ("Date of birth", "12")

    def test_rejects_a_plain_value(self):
        assert parse_datasheet_row("Mensah") is None

    def test_rejects_empty_and_none(self):
        assert parse_datasheet_row("") is None
        assert parse_datasheet_row(None) is None

    def test_rejects_a_row_with_no_column_name(self):
        assert parse_datasheet_row("Row 3, Column ") is None


class TestDatasheetCellReading:
    def test_column_and_value(self):
        assert datasheet_cell_reading("Surname", "Mensah") == "Surname, Mensah"

    def test_empty_cell_still_says_the_column(self):
        assert datasheet_cell_reading("Surname", "") == "Surname, blank"
        assert datasheet_cell_reading("Surname", None) == "Surname, blank"

    def test_new_record_placeholder_is_spoken(self):
        assert datasheet_cell_reading("ID", "(New)") == "ID, new record"

    def test_value_alone_when_no_column_cached_yet(self):
        assert datasheet_cell_reading("", "Mensah") == "Mensah"

    def test_value_is_trimmed(self):
        assert datasheet_cell_reading("ID", "  1  ") == "ID, 1"


class TestDatasheetRowReading:
    def test_column_alone_when_record_unchanged(self):
        assert datasheet_row_reading("Surname", "") == "Surname"

    def test_adds_record_when_it_changed(self):
        assert datasheet_row_reading("ID", "record 2") == "ID, record 2"

    def test_record_alone_if_somehow_no_column(self):
        assert datasheet_row_reading("", "record 2") == "record 2"


class TestAccessCellComHelper:
    def test_reads_column_and_text(self):
        from kasa_sr.enterprise.office_com import _access_cell

        class Ctl:
            Name = "Surname"
            Text = "Mensah"
            Value = "ignored-when-text-present"

        assert _access_cell(Ctl()) == ("Surname", "Mensah")

    def test_null_value_is_empty_string_not_none(self):
        from kasa_sr.enterprise.office_com import _access_cell

        class Ctl:
            Name = "ID"
            Text = None

        assert _access_cell(Ctl()) == ("ID", "")

    def test_text_raising_falls_back_to_value(self):
        from kasa_sr.enterprise.office_com import _access_cell

        class Ctl:
            Name = "Field1"
            @property
            def Text(self):
                raise RuntimeError("no current record")
            Value = "Accra"

        assert _access_cell(Ctl()) == ("Field1", "Accra")

    def test_no_value_available_is_none(self):
        from kasa_sr.enterprise.office_com import _access_cell

        class Ctl:
            Name = "Field1"

        col, val = _access_cell(Ctl())
        assert col == "Field1" and val is None
