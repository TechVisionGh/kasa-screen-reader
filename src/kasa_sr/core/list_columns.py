"""Columns of a list view row, as JAWS's Ctrl+Insert+1 to 0 read them ("Date modified: 12/12/2026")."""
from __future__ import annotations

from typing import List, Sequence, Tuple


def pair_columns(cells: Sequence[Tuple[str, str]], header_names: Sequence[str], row_name: str) -> List[Tuple[str, str]]:
    """Each column's header and text. With no cells at all, the row's own name is column 1."""
    out = []
    for i, (header, text) in enumerate(cells):
        if not header and i < len(header_names):
            header = header_names[i]
        out.append(((header or "").strip(), (text or "").strip()))
    if not out and row_name:
        out.append(("", row_name))
    return out


def column_words(columns: Sequence[Tuple[str, str]], n: int) -> str:
    if not columns:
        return "Not in a list with columns."
    if n > len(columns):
        return f"No column {n}. This list has {len(columns)} column{'s' if len(columns) != 1 else ''}."
    header, text = columns[n - 1]
    text = text or "blank"
    return f"{header}: {text}" if header else text
