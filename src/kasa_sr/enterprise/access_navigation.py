"""Explicit, foreground-only field navigation on an existing clean Access record.

No recordset/database enumeration, SQL, record movement, edit, save, or automation
of application-defined buttons. COM references stay in the worker. Focus can
trigger the database's own events, so a preview and fresh verification are required.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .office_com import (_access_attr, _access_credential, _get_active,
                         _positive_record, access_window_matches)
from ..apps.studio_review import clean

# Only native text, combo and checkbox fields, not command buttons, ActiveX,
# subforms, list controls, radio groups, or other specialised widgets.
_FIELD_ROLES = {109: "text box", 110: "combo box", 106: "check box"}
MAX_CONTROLS = 250
MAX_FIELDS = 100


@dataclass(frozen=True)
class FormRecord:
    path: str = field(repr=False)
    hwnd: int
    name: str
    record: int
    bookmark: str | bytes = field(repr=False)


@dataclass(frozen=True)
class AccessField:
    record: FormRecord
    control_name: str
    label: str
    role: int
    tab_index: int
    locked: bool
    active_name: str
    active_role: int

    @property
    def focused(self):
        return (self.control_name, self.role) == (self.active_name, self.active_role)

    def speech(self):
        return (f"{self.label}, {_FIELD_ROLES[self.role]}, tab position {self.tab_index + 1}"
                + (", read only" if self.locked else "")
                + (", focused" if self.focused else ""))


def _bookmark(value):
    # Access returns variant string or an array of bytes. Never expose it.
    if type(value) in (str, bytes) and 0 < len(value) <= 4096:
        return value
    if type(value) in (tuple, list) and 0 < len(value) <= 4096 and all(
            type(v) is int and 0 <= v <= 255 for v in value):
        return bytes(value)
    return None


def _record(app):
    form = app.Screen.ActiveForm
    view = _access_attr(form, "CurrentView")
    if (type(view) is not int or view != 1 or _access_attr(form, "Visible") is not True
            or _access_attr(form, "Dirty") is not False or _access_attr(form, "NewRecord") is not False):
        return None, None
    hwnd, name, position = _access_attr(form, "hWnd"), _access_attr(form, "Name"), _positive_record(form)
    path = _access_attr(_access_attr(app, "CurrentProject"), "FullName")
    bookmark = _bookmark(_access_attr(form, "Bookmark"))
    if (type(hwnd) is not int or hwnd <= 0 or not isinstance(name, str) or not name
            or position is None or bookmark is None or not isinstance(path, str) or not path):
        return None, None
    # A collapsed/hidden detail section is not a valid field destination.
    if _access_attr(form.Section(0), "Visible") is not True:
        return None, None
    return FormRecord(path, hwnd, name, position, bookmark), form


def _same_parent(control, record):
    parent = _access_attr(control, "Parent")
    return (_access_attr(parent, "hWnd") == record.hwnd
            and _access_attr(parent, "Name") == record.name)


def _active(app, record):
    ctl = app.Screen.ActiveControl
    name, role = _access_attr(ctl, "Name"), _access_attr(ctl, "ControlType")
    if not isinstance(name, str) or not name or type(role) is not int or not _same_parent(ctl, record):
        return None
    return name, role


def _candidate(ctl, record, active):
    name, role = _access_attr(ctl, "Name"), _access_attr(ctl, "ControlType")
    section = _access_attr(ctl, "Section")
    if (not isinstance(name, str) or not clean(name) or len(name) > 256
            or type(role) is not int or role not in _FIELD_ROLES
            or type(section) is not int or section != 0 or not _same_parent(ctl, record)
            or _access_attr(ctl, "Visible") is not True or _access_attr(ctl, "Enabled") is not True
            or _access_attr(ctl, "TabStop") is not True):
        return None
    tab, locked = _access_attr(ctl, "TabIndex"), _access_attr(ctl, "Locked")
    if type(tab) is not int or tab < 0 or type(locked) is not bool:
        return None
    label = ""
    try:
        label = clean(ctl.Controls(0).Caption)
    except Exception:
        pass
    # Source is inspected only for credential names; never speak or log it.
    source = _access_attr(ctl, "ControlSource")
    if not isinstance(source, str) or _access_credential(label, name, source):
        return None
    if role in (109, 110):
        mask = _access_attr(ctl, "InputMask")
        if not isinstance(mask, str) or "password" in mask.casefold():
            return None
    return AccessField(record, name, label or clean(name), role, tab, locked, *active)


def _scan(app, expected_hwnd, valid):
    """Return (record, current field, [(safe metadata, live control)], partial)."""
    if not valid() or not access_window_matches(app, expected_hwnd):
        return None, None, [], False
    record, form = _record(app)
    if record is None:
        return None, None, [], False
    active = _active(app, record)
    if active is None:
        return None, None, [], False
    controls = form.Controls
    count = controls.Count
    if type(count) is not int or count < 0:
        return None, None, [], False
    partial = count > MAX_CONTROLS
    rows = []
    for i in range(min(count, MAX_CONTROLS)):
        if not valid():
            return None, None, [], False
        try:
            ctl = controls(i)
            item = _candidate(ctl, record, active)
            if item is not None:
                if len(rows) >= MAX_FIELDS:
                    partial = True
                    break
                rows.append((item, ctl))
        except Exception:
            partial = True
    if not valid() or not access_window_matches(app, expected_hwnd):
        return None, None, [], False
    fresh, _ = _record(app)
    if (not valid() or not access_window_matches(app, expected_hwnd)
            or fresh != record or _active(app, record) != active):
        return None, None, [], False
    rows.sort(key=lambda row: row[0].tab_index)
    return record, active, rows, partial


def review_access_fields(expected_hwnd, valid, get_app=None):
    """No live COM objects or record values leave this function."""
    app = (get_app or (lambda: _get_active("Access.Application")))()
    record, _, rows, partial = _scan(app, expected_hwnd, valid)
    return record, [item for item, _ in rows], partial


def focus_access_field(expected_hwnd, selected, valid, get_app=None):
    """One focus request, conservatively verified before and after. Never retry."""
    attempted = False
    try:
        if not valid() or not isinstance(selected, AccessField):
            return "stale"
        app = (get_app or (lambda: _get_active("Access.Application")))()
        record, active, rows, partial = _scan(app, expected_hwnd, valid)
        matches = [(item, control) for item, control in rows if item == selected]
        if (partial or record != selected.record or active != (selected.active_name, selected.active_role)
                or len(matches) != 1 or not valid()):
            return "stale"
        if selected.focused:
            return "already"
        _, control = matches[0]
        # Recheck native eligibility and record after all potentially blocking metadata calls.
        candidate = _candidate(control, record, active)
        if not valid() or not access_window_matches(app, expected_hwnd):
            return "stale"
        fresh, _ = _record(app)
        if (fresh != record or _active(app, record) != active or candidate != selected
                or not valid() or not access_window_matches(app, expected_hwnd)):
            return "stale"
        attempted = True
        control.SetFocus()
        if not valid() or not access_window_matches(app, expected_hwnd):
            return "unconfirmed"
        after, _ = _record(app)
        if not valid() or not access_window_matches(app, expected_hwnd) or after != record:
            return "unconfirmed"
        return ("focused" if _active(app, record) == (selected.control_name, selected.role)
                else "unconfirmed")
    except Exception:
        return "unconfirmed" if attempted else "stale"
