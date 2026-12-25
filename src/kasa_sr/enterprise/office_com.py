"""Excel and Microsoft Access helpers through each program's own object model (COM).

UI Automation in Excel and Access gives cell positions and values, but misses things a worker needs:
the cell address and whether it holds a formula in Excel; and in Access, a control's real field
name, its data source and the record number — essential on employer-built forms where controls
have no labels (Microsoft notes legacy and heavily customised Access forms don't fully expose UIA).
All calls are read-only and fail quietly: Kasa falls back to UI Automation.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Optional


@dataclass
class OfficeInfo:
    prefix: str = ""   # spoken before the normal announcement
    suffix: str = ""   # spoken after it
    replace_name: Optional[str] = None  # better name for an unlabelled control
    cell_column: str = ""   # datasheet: the focused cell's column heading, from COM
    cell_value: Optional[str] = None   # datasheet: the focused cell's value, from COM (None = COM gave nothing)


def _get_active(progid: str) -> Any:  # pragma: no cover - Windows only
    import win32com.client  # type: ignore
    return win32com.client.GetActiveObject(progid)


def office_window_matches(app: Any, expected_hwnd: Optional[int]) -> bool:
    """GetActiveObject can return another instance. Refuse to read it if the active window differs."""
    if expected_hwnd is None:
        return True
    if not expected_hwnd:
        return False
    try:
        hwnd = int(app.ActiveWindow.Hwnd)
    except Exception:
        try:
            hwnd = int(app.Hwnd)
        except Exception:
            return False
    return hwnd == expected_hwnd


def excel_cell_context(app: Any):
    from .office_headers import CellContext
    cell, sheet = app.ActiveCell, app.ActiveSheet
    try:
        key = ("excel", int(app.ActiveWindow.Hwnd), str(app.ActiveWorkbook.FullName), str(sheet.CodeName))
    except Exception:
        return None
    return CellContext(key, int(cell.Row), int(cell.Column),
                       lambda r, c: str(sheet.Cells(r, c).Text or ""))


def word_cell_context(app: Any):
    from .office_headers import CellContext
    sel = app.Selection
    if not sel.Information(12):  # wdWithInTable
        return None
    if sel.Cells.Count != 1:
        return None  # multiple selections must not silently choose an arbitrary cell
    cell, table = sel.Cells(1), sel.Tables(1)
    key = ("winword", int(app.ActiveWindow.Hwnd), str(app.ActiveDocument.FullName), int(table.Range.Start))
    return CellContext(key, int(cell.RowIndex), int(cell.ColumnIndex),
                       lambda r, c: str(table.Cell(r, c).Range.Text or ""))


def office_cell_context(app_name: str, expected_hwnd: int, get_app=None):
    if app_name not in ("excel", "winword"):
        return None
    try:
        app = (get_app or (lambda: _get_active("Excel.Application" if app_name == "excel" else "Word.Application")))()
        if not office_window_matches(app, expected_hwnd):
            return None
        return excel_cell_context(app) if app_name == "excel" else word_cell_context(app)
    except Exception:
        return None


def excel_info(get_app: Callable[[], Any] = lambda: _get_active("Excel.Application"),
               header_row: Optional[int] = 1, *, headers=None, expected_hwnd=None) -> Optional[OfficeInfo]:
    try:
        app = get_app()
        if not office_window_matches(app, expected_hwnd):
            return None
        cell = app.ActiveCell
        if cell is None:
            return None
        address = str(cell.Address(False, False))
        text = str(cell.Text or "")
        info = OfficeInfo()
        parts = []
        ctx = excel_cell_context(app) if headers is not None else None
        if ctx is not None:
            parts.extend(headers.labels(ctx, header_row))
        elif header_row and cell.Row > header_row:
            try:
                header = str(app.ActiveSheet.Cells(header_row, cell.Column).Text or "").strip()
                if header:
                    parts.append(header)
            except Exception:
                pass
        parts.append(text if text else "blank")
        parts.append(address)
        if cell.HasFormula:
            parts.append("has formula")
        try:
            if cell.Comment is not None:
                parts.append("has note")
        except Exception:
            pass
        info.replace_name = " ".join(parts)
        return info
    except Exception:
        return None


def excel_formula(get_app: Callable[[], Any] = lambda: _get_active("Excel.Application"), *, expected_hwnd=None) -> str:
    try:
        app = get_app()
        if not office_window_matches(app, expected_hwnd):
            return "The foreground Excel workbook is unavailable."
        cell = app.ActiveCell
        return f"{cell.Address(False, False)} formula {cell.Formula}" if cell.HasFormula else "No formula."
    except Exception:
        return "Excel did not answer."


def access_window_matches(app: Any, expected_hwnd: Optional[int]) -> bool:
    if expected_hwnd is None:
        return True
    try:
        hwnd = app.hWndAccessApp
        return bool(expected_hwnd and int(hwnd() if callable(hwnd) else hwnd) == expected_hwnd)
    except Exception:
        return False


def _access_attr(obj, name, default=None):
    try:
        return getattr(obj, name)
    except Exception:
        return default


def _access_view(screen):
    """Use the active form or datasheet, never open another database object."""
    form = _access_attr(screen, "ActiveForm")
    mode = _access_attr(form, "CurrentView")
    if form is not None and mode == 1:
        return form, "form"
    sheet = _access_attr(screen, "ActiveDatasheet")
    if sheet is not None:
        return sheet, "datasheet"
    if form is not None and mode in (None, 2):
        return form, "datasheet" if mode == 2 else "form"
    return None, ""


def _positive_record(view):
    value = _access_attr(view, "CurrentRecord")
    return value if type(value) is int and value > 0 else None


def _access_field_labels(control):
    from ..apps.studio_review import clean
    label = ""
    try:
        label = clean(control.Controls(0).Caption)
    except Exception:
        pass
    name = clean(_access_attr(control, "Name"))
    source = clean(_access_attr(control, "ControlSource"))
    # Expressions are definitions, not on-screen labels. Don't read their contents.
    field = source if source and not source.startswith("=") else ""
    return label, name, field


def _access_cell(ctl):
    """A datasheet cell's (column heading, value) from the focused control, or ("", None) if COM gives nothing.

    ActiveControl.Name is the column's field name; .Text is what the cell currently shows (preferred, since it
    reflects an in-progress edit), falling back to .Value. .Text raises when there is no current record, so it
    is guarded; a None value means COM supplied nothing, distinct from an empty cell ("").
    """
    column = ""
    name = _access_attr(ctl, "Name")
    if isinstance(name, str):
        column = name.strip()
    value = None
    for attr in ("Text", "Value"):
        try:
            raw = getattr(ctl, attr)
        except Exception:
            continue
        if raw is None:
            value = ""   # Access returns Null for an empty or new-record cell
            break
        value = str(raw)
        break
    return column, value


def _access_credential(*names):
    import re
    from ..apps.studio_review import credential_label
    # Include common compact/camel-case field identifiers (PasswordBox, txtPIN).
    for name in names:
        words = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name).replace("_", " ")
        if credential_label(words) or re.search(
                r"password|passcode|securitycode|verificationcode|authenticationcode|secretkey|"
                r"(?:^|txt|ctl|field|box)(?:pin|otp|cvv|cvc)(?:$|box|code|field|number)", name.casefold()):
            return True
    return False


class AccessTracker:
    """Announce the actual record number, without opening or counting a DAO recordset."""

    def __init__(self, get_app: Callable[[], Any] = lambda: _get_active("Access.Application")) -> None:
        self.get_app = get_app
        self._last_record = None

    def info(self, current_name: str = "", *, expected_hwnd=None) -> Optional[OfficeInfo]:
        try:
            app = self.get_app()
            if not access_window_matches(app, expected_hwnd):
                return None
            screen = app.Screen
        except Exception:
            return None
        out = OfficeInfo()
        ctl = _access_attr(screen, "ActiveControl")
        if ctl is not None and not current_name.strip():
            label, name, source = _access_field_labels(ctl)
            best = label or source or name
            if best:
                out.replace_name = best + (f" (field {source})" if source and source != best else "")
        view, kind = _access_view(screen)
        if kind == "datasheet" and ctl is not None:
            out.cell_column, out.cell_value = _access_cell(ctl)
        record = _positive_record(view)
        new = _access_attr(view, "NewRecord") is True
        key = (expected_hwnd, _access_attr(view, "Name"), kind, record, new)
        if (record is not None or new) and key != self._last_record:
            self._last_record = key
            out.suffix = "new record" if new else f"record {record}"
            # DAO RecordCount is partial before enumeration, and enumerating may block.
            # Never move a recordset or infer the total from an incomplete count.
        elif view is None:
            self._last_record = None
        if not access_window_matches(app, expected_hwnd):
            return None
        return out if (out.replace_name or out.suffix or out.cell_column or out.cell_value is not None) else None


def _access_position(view, kind):
    """Report only the selection/position actually supplied by Access."""
    record = _positive_record(view)
    parts = []
    if record is not None:
        parts.append(f"Record {record}.")
    if kind == "datasheet":
        top = _access_attr(view, "SelTop")
        left = _access_attr(view, "SelLeft")
        width = _access_attr(view, "SelWidth")
        height = _access_attr(view, "SelHeight")
        if type(top) is int and top > 0 and type(left) is int and left >= 2:
            # Access uses two leading selector columns; its first data column is 2.
            if type(width) is int and width == 0 and (height is None or height == 0):
                if top != record:
                    parts.append(f"Focused row {top}.")
                parts.append(f"Data column {left - 1}.")
            elif type(width) is int and width > 0:
                parts.append(f"Selection starts at row {top}, data column {left - 1}.")
    if _access_attr(view, "NewRecord") is True:
        parts.append("New record.")
    if _access_attr(view, "Dirty") is True:
        parts.append("Unsaved record changes.")
    if _access_attr(view, "FilterOn") is True:
        parts.append("Filter active.")
    return parts


def _access_signature(screen):
    control = _access_attr(screen, "ActiveControl")
    view, kind = _access_view(screen)
    # Native focus may change without a fresh UIA event. Recheck actual field and row too.
    return (control, view, kind, (_access_attr(control, "Name"), _access_attr(control, "ControlType"),
                                  _access_attr(view, "Name"), kind, _positive_record(view),
                                  _access_attr(view, "SelTop") if kind == "datasheet" else None,
                                  _access_attr(view, "SelLeft") if kind == "datasheet" else None,
                                  _access_attr(view, "SelWidth") if kind == "datasheet" else None,
                                  _access_attr(view, "SelHeight") if kind == "datasheet" else None))


def access_focused_context(app, expected_hwnd=None, valid=lambda: True) -> str:
    """Read the focused native Access control's display, not fields in its recordset.

    Text is the current focused Text property (including uncommitted typed text).
    Never fall back to Value for text boxes/combos, which can differ from the display.
    Do not read protected, masked, hidden, unknown, non-native or multi-selected controls.
    """
    unavailable = "The active Access field has changed or is unavailable."
    if not valid() or not access_window_matches(app, expected_hwnd):
        return unavailable
    try:
        screen = app.Screen
        control, view, kind, signature = _access_signature(screen)
        if control is None or view is None or not signature[0] or not valid():
            return unavailable
        label, name, field = _access_field_labels(control)
        role = signature[1]
        identity = label or field or name
        parts = [str(_access_attr(view, "Name") or "Access")]
        if identity:
            parts.append(f"Field {identity}" if field or label else f"Control {identity}")
        if field and field != identity:
            parts.append(f"Bound field {field}")
        words = ". ".join(parts) + ". " + " ".join(_access_position(view, kind))
        display = "Displayed value unavailable."
        if _access_credential(label, name, field):
            display = "Protected or credential field; value not read."
        elif (role in (109, 110, 105, 106, 122) and
              _access_attr(control, "Visible") is True and
              _access_attr(control, "Enabled") is True and
              _access_attr(control, "ColumnHidden") is not True and
              (kind != "datasheet" or (_access_attr(view, "SelWidth") == 0 and
                                      _access_attr(view, "SelHeight") == 0))):
            if not valid() or not access_window_matches(app, expected_hwnd) or _access_signature(screen)[3] != signature:
                return unavailable
            if role in (109, 110):  # TextBox, ComboBox
                mask = _access_attr(control, "InputMask")
                if not isinstance(mask, str) or "password" in mask.casefold():
                    display = "Protected or unknown input mask; value not read."
                else:
                    value = _access_attr(control, "Text")
                    if isinstance(value, str):
                        display = ("Displayed text: " + value[:1000] + (". Text truncated." if len(value) > 1000 else "")
                                   if value else "Displayed text is blank.")
            else:  # checkbox, radio or toggle; actual native state only
                unknown = object()
                state = _access_attr(control, "Value", unknown)
                if state is None:
                    display = "State: indeterminate (Null)."
                elif state is True or (type(state) is int and state == -1):
                    display = "State: checked."
                elif state is False or (type(state) is int and state == 0):
                    display = "State: not checked."
                else:
                    display = "Check state unavailable."
        if not valid() or not access_window_matches(app, expected_hwnd) or _access_signature(screen)[3] != signature:
            return unavailable
        return (words.strip() + " " + display).strip()
    except Exception:
        return unavailable


def word_document_path(get_app: Callable[[], Any] = lambda: _get_active("Word.Application")) -> str:
    """The file open in Word's front window (a scanned PDF Word opened, for Kasa+Alt+P). OneDrive files come
    back as web addresses: those are turned into the local OneDrive copy when one exists."""
    try:
        full = str(get_app().ActiveDocument.FullName or "")
    except Exception:
        return ""
    return local_path_for(full)


def local_path_for(full: str, env=None) -> str:
    import os
    import re
    env = os.environ if env is None else env
    if not re.match(r"(?i)https?://", full or ""):
        return full or ""
    m = re.match(r"(?i)https?://d\.docs\.live\.net/[0-9a-f]+/(.+)$", full)  # personal OneDrive
    tail = m.group(1) if m else ""
    if not tail:
        m = re.search(r"(?i)/Documents/(.+)$", full)  # OneDrive for work or school
        tail = m.group(1) if m else ""
    if not tail:
        return ""
    from urllib.parse import unquote
    tail = unquote(tail).replace("/", os.sep)
    for var in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        root = env.get(var)
        if root:
            candidate = os.path.join(root, tail)
            if os.path.exists(candidate):
                return candidate
    return ""


def word_pictures_here(get_app: Callable[[], Any] = lambda: _get_active("Word.Application")) -> list:
    """Pictures in the paragraph at Word's cursor: inline ones and ones floating over the text, as
    (alternative text or the words of a text box, "graphic" or "text box")."""
    try:
        app = get_app()
        para = app.Selection.Paragraphs(1).Range
    except Exception:
        return []
    out = []
    shapes = []
    try:
        shapes += [para.InlineShapes(i) for i in range(1, min(para.InlineShapes.Count, 8) + 1)]
    except Exception:
        pass
    try:
        shapes += [para.ShapeRange(i) for i in range(1, min(para.ShapeRange.Count, 8) + 1)]
    except Exception:
        pass
    for shape in shapes:
        name = ""
        try:
            name = (shape.AlternativeText or "").strip() or (getattr(shape, "Title", "") or "").strip()
        except Exception:
            pass
        kind = "graphic"
        try:  # text boxes and shapes with words in them: read the words
            if shape.TextFrame.HasText:
                words = " ".join(shape.TextFrame.TextRange.Text.split())
                if words:
                    name, kind = (f"{name}. {words}" if name else words), "text box"
        except Exception:
            pass
        out.append((name, kind))
    return out


def word_proofing_context(word, expected_hwnd=None, valid=lambda: True) -> str:
    """Read revision and proofing counts in just the current selection; never edit the document."""
    unavailable = "The active Word selection changed or is unavailable."
    def signature():
        selection = word.Selection
        return (str(word.ActiveDocument.FullName), int(selection.Start), int(selection.End))
    try:
        if not valid() or not office_window_matches(word, expected_hwnd):
            return unavailable
        before = signature()
        selection = word.Selection
        reading = selection.Range.Duplicate
        if (int(reading.Start), int(reading.End)) != before[1:]:
            return unavailable
        if not valid() or signature() != before:
            return unavailable
        parts = []
        for prop, label in (("Revisions", "tracked changes"), ("SpellingErrors", "spelling errors"),
                            ("GrammaticalErrors", "grammar errors")):
            if not valid():
                return unavailable
            try:
                count = int(getattr(reading, prop).Count)
                if count >= 0:
                    parts.append(f"{label}: {count}")
            except Exception:
                parts.append(f"{label}: unavailable")
        if not valid() or not office_window_matches(word, expected_hwnd) or signature() != before:
            return unavailable
        scope = "At the caret" if before[1] == before[2] else "In the selected text"
        return f"{scope}. " + ". ".join(parts) + "."
    except Exception:
        return unavailable


def office_context(app: str, get_app=None, *, expected_hwnd=None, include_display=False, valid=lambda: True) -> str:
    """Read the active object's address or field identity on request."""
    try:
        if app == "winword":
            word = (get_app or (lambda: _get_active("Word.Application")))()
            return word_proofing_context(word, expected_hwnd, valid)
        if app == "excel":
            excel = (get_app or (lambda: _get_active("Excel.Application")))()
            if not office_window_matches(excel, expected_hwnd):
                return "The foreground Excel workbook is unavailable."
            cell = excel.ActiveCell
            address = cell.Address(False, False)
            return f"{excel.ActiveSheet.Name}. Cell {address}. Row {cell.Row}, column {cell.Column}."
        access = (get_app or (lambda: _get_active("Access.Application")))()
        if not access_window_matches(access, expected_hwnd):
            return "The foreground Access database is unavailable."
        if include_display:
            return access_focused_context(access, expected_hwnd, valid)
        screen = access.Screen
        control = screen.ActiveControl
        source = str(getattr(control, "ControlSource", "") or "").strip()
        name = str(getattr(control, "Name", "") or "").strip()
        field = f"Field {source}" if source and not source.startswith("=") else f"Control {name}"
        view, _ = _access_view(screen)
        if view is None:
            return f"{field}."
        return f"{view.Name}. {field}. Record {view.CurrentRecord}."
    except Exception:
        return "The active Office cell or field did not expose its context."


# Access AcControlType constants (Microsoft VBA reference). Only native field controls;
# no ActiveX, subforms, action buttons, SQL, recordsets, expressions or field values.
_ACCESS_FIELD_ROLES = {105: 50013, 106: 50002, 109: 50004, 110: 50003,
                       111: 50003, 122: 50002}


def access_form_review(expected_hwnd, valid, get_app=None, *, limit=80):
    """Read field metadata from the active Access form when UIA misses its fields.

    The collection describes a form, not necessarily the visible portion of its current
    page. Items are labelled accordingly, and are deliberately never focusable or editable.
    All COM work stays on the caller's bounded review worker.
    """
    from ..apps.studio_review import ReviewItem, clean, credential_label
    items = []
    limited = False
    try:
        if not valid():
            return [], False
        app = (get_app or (lambda: _get_active("Access.Application")))()
        if not access_window_matches(app, expected_hwnd) or not valid():
            return [], False
        form = app.Screen.ActiveForm
        if int(form.CurrentView) != 1:  # Form view only (not layout, design or datasheet).
            return [], False
        controls = form.Controls
        count = int(controls.Count)
        # No unbounded traversal, even if there are no native field controls.
        limited = count > 250
        for i in range(min(count, 250)):
            if not valid():
                return [], False
            if len(items) >= limit:
                limited = True
                break
            try:
                ctl = controls(i)
                role = _ACCESS_FIELD_ROLES.get(int(ctl.ControlType))
                if role is None or ctl.Visible is not True:
                    continue
                # Do not read values or data sources, even for apparently unprotected controls.
                label = ""
                try:
                    label = clean(ctl.Controls(0).Caption)
                except Exception:
                    pass
                name = label or clean(ctl.Name)
                if not name or credential_label(name):
                    continue
                enabled = ctl.Enabled is True
                items.append(ReviewItem((), role, name, ("Access form definition",),
                                        enabled=enabled, program="access"))
            except Exception:
                limited = True
        if not valid() or not access_window_matches(app, expected_hwnd):
            return [], False
        # The record/form could have switched during a blocking COM call. Discard if it did.
        if int(form.CurrentView) != 1 or str(form.Name) != str(app.Screen.ActiveForm.Name):
            return [], False
        return items, limited
    except Exception:
        return [], False
