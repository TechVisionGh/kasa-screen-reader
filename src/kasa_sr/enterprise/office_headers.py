"""Session-local header anchors for Office tables. No workbook/document content is modified."""
from dataclasses import dataclass
from threading import RLock
from typing import Callable, Optional


@dataclass(frozen=True)
class CellContext:
    key: tuple
    row: int
    column: int
    read: Callable[[int, int], str]  # valid only in the COM apartment that created it


class OfficeHeaders:
    def __init__(self):
        self._anchors = {}
        self._lock = RLock()

    def configure(self, ctx: CellContext, axis: str, clear: bool = False) -> bool:
        if axis not in ("row", "column"):
            raise ValueError(axis)
        with self._lock:
            if ctx.key not in self._anchors and len(self._anchors) >= 128:
                self._anchors.pop(next(iter(self._anchors)))
            anchors = self._anchors.setdefault(ctx.key, {})
            # An explicit clear suppresses Excel's default first-row behavior for this sheet.
            anchors[axis] = None if clear else (ctx.row, ctx.column)
        return not clear

    def has_app(self, app: str) -> bool:
        with self._lock:
            return any(key[0] == app and any(v is not None for v in anchors.values())
                       for key, anchors in self._anchors.items())

    def labels(self, ctx: CellContext, default_header_row: Optional[int] = None) -> list[str]:
        with self._lock:
            anchors = dict(self._anchors.get(ctx.key, {}))
        column = anchors.get("column", (default_header_row, 1) if default_header_row else None)
        row = anchors.get("row")
        coords = []
        if column and ctx.row > column[0] and ctx.column >= column[1]:
            coords.append((column[0], ctx.column))
        if row and ctx.column > row[1] and ctx.row >= row[0]:
            coords.append((ctx.row, row[1]))
        out = []
        for r, c in coords:
            try:
                words = " ".join(ctx.read(r, c).replace("\x07", "").split())
            except Exception:
                continue  # merged or missing cells do not make the entire announcement fail
            if words and words not in out:
                out.append(words)
        return out
