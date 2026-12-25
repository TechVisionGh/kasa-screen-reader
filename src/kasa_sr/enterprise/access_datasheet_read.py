"""Reading an Access datasheet cell like a document.

Access exposes a datasheet through two separate accessibility events per cell, and neither alone is
useful on its own:

* a ROW event whose name is ``Row 3, Column Surname`` - it carries the column heading and the record
  number, but never the value in the cell;
* a REGION event (window class ``OKttbx``) whose name is the raw cell value - ``Mensah``, ``(New)`` or
  empty - with no hint of which column it belongs to.

Left as they are, Kasa reads the first as ``Row 3, Column Surname, row, 3 of 5, Surname row 3 column 2``
and the second as ``Mensah, region`` - verbose, and doubled up. A sighted user reading the same grid
just sees the heading and the value together. These helpers turn the two events into that: the column on
its own when you move across headings, and ``Surname, Mensah`` when the value lands, so moving through a
record reads the way moving through a Word table does.

Pure string work, no Access or COM, so it is unit-tested directly.
"""

from __future__ import annotations

import re
from typing import Optional, Tuple

# Access localises the datasheet row name, but the English build (and the one our testers run) is
# "Row <n>, Column <heading>". Match loosely: any "<word> <number>, <word> <heading>" shape, so a future
# localisation that keeps the structure still parses, and capture the heading, which is what we read.
_ROW_RE = re.compile(r"^\s*\w+\s+(\d+)\s*,\s*\w+\s+(.+?)\s*$")

# Access writes the placeholder for the not-yet-saved new record as "(New)"; say something a listener
# understands instead of spelling the punctuation.
_NEW_RECORD = "(New)"


def parse_datasheet_row(name: Optional[str]) -> Optional[Tuple[str, str]]:
    """``('Surname', '3')`` for a datasheet ROW name like ``Row 3, Column Surname``; ``None`` otherwise.

    Returns the column heading first (it is what we speak most) and the row number second.
    """
    if not name:
        return None
    m = _ROW_RE.match(name)
    if not m:
        return None
    column = m.group(2).strip()
    if not column:
        return None
    return column, m.group(1)


def datasheet_cell_reading(column: str, value: Optional[str]) -> str:
    """What to say when a datasheet cell value lands: ``Surname, Mensah``.

    An empty cell reads ``Surname, blank`` so you still hear the column and know there is nothing there -
    the user asked to know where they are before they type. The new-record placeholder reads
    ``ID, new record`` for the same reason.
    """
    value = (value or "").strip()
    column = (column or "").strip()
    if not column:
        # No column cached yet (we landed on a value before any row event). Say the value alone rather
        # than a leading comma; the next move brings the column.
        return _spoken_value(value)
    return f"{column}, {_spoken_value(value)}"


def _spoken_value(value: str) -> str:
    if value == "":
        return "blank"
    if value == _NEW_RECORD:
        return "new record"
    return value


def datasheet_row_reading(column: str, record: Optional[str]) -> str:
    """What to say for the ROW event: the column on its own, or ``column, record 3`` when the record
    changed (Access only reports the record on the move that changes it).
    """
    column = (column or "").strip()
    record = (record or "").strip()
    if record:
        return f"{column}, {record}" if column else record
    return column
