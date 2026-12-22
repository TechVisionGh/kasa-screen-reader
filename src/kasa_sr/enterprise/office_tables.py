"""Office table navigation and bounded row/column reading.

COM objects stay on the caller's COM apartment. Only an explicit navigation command
changes the selection; no document or spreadsheet content is edited.
"""
from .office_com import _get_active, office_window_matches, word_cell_context, excel_cell_context


MOVES = {"left": (0, -1), "right": (0, 1), "up": (-1, 0), "down": (1, 0)}
EDGES = {"first column", "last column", "first row", "last row", "first", "last"}
READ_LIMIT = 40


def _text(value):
    return " ".join(str(value or "").replace("\x07", "").split()) or "blank"


def _read_line(ctx, operation, rows, columns, guard):
    column = operation.endswith("column")
    start, end = (rows if column else columns)
    if operation.startswith("from "):
        start = max(start, ctx.row if column else ctx.column)
    parts = []
    for index in range(start, min(end, start + READ_LIMIT - 1) + 1):
        if not guard():
            return ""
        try:
            parts.append(_text(ctx.read(index, ctx.column) if column else ctx.read(ctx.row, index)))
        except Exception:
            parts.append("cell unavailable")
    if end - start + 1 > READ_LIMIT:
        parts.append(f"Reading limited to {READ_LIMIT} cells.")
    return ". ".join(parts) or "Empty."


def office_table_command(app_name, hwnd, operation, guard=lambda: True, headers=None, get_app=None):
    """Perform one command in the foreground Office window, with a recheck before selection."""
    if app_name not in ("winword", "excel") or not guard():
        return ""
    try:
        app = (get_app or (lambda: _get_active("Word.Application" if app_name == "winword" else "Excel.Application")))()
        if not office_window_matches(app, hwnd) or not guard():
            return "The foreground Office document is unavailable."
        ctx = word_cell_context(app) if app_name == "winword" else excel_cell_context(app)
        if ctx is None:
            return "Not in a table cell."
        context = word_cell_context if app_name == "winword" else excel_cell_context

        def same_context(*, expected=None):
            if not guard() or not office_window_matches(app, hwnd):
                return False
            try:
                now = context(app)
                return bool(now and now.key == ctx.key and
                            (now.row, now.column) == (expected or (ctx.row, ctx.column)))
            except Exception:
                return False

        if app_name == "winword":
            table = app.Selection.Tables(1)
            # Some merged/non-uniform tables do not expose Rows or Columns; never guess coordinates.
            rows, cols = (1, int(table.Rows.Count)), (1, int(table.Columns.Count))
        else:
            used = app.ActiveSheet.UsedRange
            rows = (int(used.Row), int(used.Row) + int(used.Rows.Count) - 1)
            cols = (int(used.Column), int(used.Column) + int(used.Columns.Count) - 1)
        if operation.startswith(("read ", "from ")):
            result = _read_line(ctx, operation, rows, cols, same_context)
            return result if same_context() else ""
        row, col = ctx.row, ctx.column
        if operation in MOVES:
            dr, dc = MOVES[operation]
            row, col = row + dr, col + dc
        elif operation in EDGES:
            if operation in ("first column", "first"):
                col = cols[0]
            if operation in ("last column", "last"):
                col = cols[1]
            if operation in ("first row", "first"):
                row = rows[0]
            if operation in ("last row", "last"):
                row = rows[1]
        elif operation != "current":
            return "Table command not available here."
        if operation != "current" and not (rows[0] <= row <= rows[1] and cols[0] <= col <= cols[1]):
            return "Edge of table."
        # Obtain the spoken cell before moving; never change selection when there is no valid target.
        if not same_context():
            return ""
        try:
            words = _text(ctx.read(row, col))
            if operation != "current" and (row, col) != (ctx.row, ctx.column):
                if app_name == "winword":
                    target = table.Cell(row, col).Range.Duplicate
                    target.Collapse(1)  # wdCollapseStart
                    if not same_context():
                        return ""
                    target.Select()
                else:
                    target = app.ActiveSheet.Cells(row, col)
                    if not same_context():
                        return ""
                    target.Select()
        except Exception:
            return "Cell unavailable or merged."
        if not same_context(expected=(row, col)):
            return "Office did not confirm the requested cell." if guard() and office_window_matches(app, hwnd) else ""
        prefix = []
        if headers is not None:
            from .office_headers import CellContext
            prefix = headers.labels(CellContext(ctx.key, row, col, ctx.read))
        if not same_context(expected=(row, col)):
            return ""
        return ", ".join([f"Row {row}, column {col}", *prefix, words])
    except Exception:
        return "Table layout unavailable. Use the application's native navigation."
