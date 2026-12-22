"""Foreground Access UIA grid snapshot. No Grid.GetItem, realization, focus or scrolling."""
from collections import Counter

from ..apps.datasheet_review import DatasheetCell, MAX_CELLS
from ..apps.studio_review import clean, toggle_state_text
from ..enterprise.office_com import _access_credential
from .studio_review import (_get, _key, _related_key, _related_headers, _visible, RUNTIME, PID, TYPE,
                            NAME, FOCUSED, PASSWORD, OFFSCREEN, AUTOMATION_ID, VALUE, TOGGLE,
                            GRID_ROW, GRID_COLUMN, COLUMN_HEADERS)

GRID_TYPES = (50028, 50036)
GRID_ROW_SPAN, GRID_COLUMN_SPAN, CONTAINING_GRID = 30066, 30067, 30068
GRID_AVAILABLE = 30030
BOUNDING_RECTANGLE = 30001
MAX_NODES, MAX_DEPTH = 640, 28
META = (RUNTIME, PID, TYPE, NAME, FOCUSED, PASSWORD, OFFSCREEN, AUTOMATION_ID,
        GRID_ROW, GRID_COLUMN, GRID_ROW_SPAN, GRID_COLUMN_SPAN, CONTAINING_GRID,
        COLUMN_HEADERS, BOUNDING_RECTANGLE)


def _protected(el):
    return any(_access_credential(v) for v in (_get(el, NAME), _get(el, AUTOMATION_ID))
               if isinstance(v, str))


def _focus_grid(uia, hwnd, pid, valid):
    """Find the nearest real grid ancestor of actual keyboard focus in this window."""
    root, focus = uia.ElementFromHandle(hwnd), uia.GetFocusedElement()
    if not root or not focus or root.CurrentProcessId != pid or not valid():
        return None, ()
    root_key, focus_key = _related_key(root), _related_key(focus)
    if not root_key or not focus_key:
        return None, ()
    walker, el, grid, seen = uia.ControlViewWalker, focus, None, set()
    for _ in range(MAX_DEPTH):
        if not el or not valid() or el.CurrentProcessId != pid:
            break
        key = _related_key(el)
        if not key or key in seen:
            break
        seen.add(key)
        if (_get(el, PASSWORD, cached=False, explicit=True) is not False
                or _get(el, OFFSCREEN, cached=False) is not False
                or any(_access_credential(name) for name in (
                    _get(el, NAME, cached=False), _get(el, AUTOMATION_ID, cached=False)) if isinstance(name, str))):
            return None, ()
        if grid is None and (el.CurrentControlType in GRID_TYPES
                             and _get(el, GRID_AVAILABLE, cached=False, explicit=True) is True):
            grid = el
        if key == root_key:
            return grid, focus_key
        el = walker.GetParentElement(el)
    return None, ()


def _bounds(el, *, cached=True):
    # UIA property returns a SAFEARRAY of x, y, width, height.
    value = _get(el, BOUNDING_RECTANGLE, cached=cached, explicit=True)
    if (isinstance(value, (tuple, list)) and len(value) == 4
            and all(type(n) in (int, float) for n in value)):
        import math
        if all(math.isfinite(n) for n in value) and value[2] > 0 and value[3] > 0:
            return tuple(value)
    return None


def _inside(rect, area):
    if rect is None or area is None:
        return False
    x, y, w, h = rect
    ax, ay, aw, ah = area
    return ax <= x and ay <= y and x + w <= ax + aw and y + h <= ay + ah


def _live_headers(el, pid, expected, area):
    refs = _get(el, COLUMN_HEADERS, cached=False, explicit=True)
    try:
        if isinstance(refs, (tuple, list)):
            if len(refs) > 8:
                return False
            refs = tuple(refs)
        else:
            if not hasattr(refs, "GetElement"):
                from comtypes.gen.UIAutomationClient import IUIAutomationElementArray
                refs = refs.QueryInterface(IUIAutomationElementArray)
            if not 0 < refs.Length <= 8:
                return False
            refs = tuple(refs.GetElement(i) for i in range(refs.Length))
        actual = []
        for ref in refs:
            if not hasattr(ref, "GetRuntimeId"):
                from comtypes.gen.UIAutomationClient import IUIAutomationElement
                ref = ref.QueryInterface(IUIAutomationElement)
            label = _get(ref, NAME, cached=False)
            if (ref.CurrentProcessId != pid or ref.CurrentControlType not in (50034, 50035)
                    or _get(ref, PASSWORD, cached=False, explicit=True) is not False
                    or _get(ref, OFFSCREEN, cached=False) is not False
                    or not _inside(_bounds(ref, cached=False), area)
                    or not isinstance(label, str) or _access_credential(label)):
                return False
            actual.append((_related_key(ref), clean(label)))
        return tuple(actual) == expected
    except Exception:
        return False


def _live_cell(el, pid, key, row, col, grid_key, area):
    return (_related_key(el) == key and el.CurrentProcessId == pid
            and _get(el, PASSWORD, cached=False, explicit=True) is False
            and _get(el, OFFSCREEN, cached=False) is False
            and _inside(_bounds(el, cached=False), area)
            and _get(el, GRID_ROW, cached=False, explicit=True) == row - 1
            and _get(el, GRID_COLUMN, cached=False, explicit=True) == col - 1
            and all(type(span) is int and span == 1 for span in (
                _get(el, GRID_ROW_SPAN, cached=False, explicit=True),
                _get(el, GRID_COLUMN_SPAN, cached=False, explicit=True)))
            and _related_key(_get(el, CONTAINING_GRID, cached=False, explicit=True)) == grid_key
            and not any(_access_credential(v) for v in (
                _get(el, NAME, cached=False), _get(el, AUTOMATION_ID, cached=False)) if isinstance(v, str)))


def scan_datasheet(reader, hwnd, pid, valid):
    """Return a bounded immutable list; source positions are UIA grid coordinates, not DAO record IDs."""
    if not valid():
        return [], False
    uia = reader._uia
    grid, focus_key = _focus_grid(uia, hwnd, pid, valid)
    if grid is None or not valid():
        return [], False
    grid_key = _related_key(grid)
    request = uia.CreateCacheRequest()
    for prop in META:
        request.AddProperty(prop)
    request.TreeScope = 7
    request.TreeFilter = uia.ControlViewCondition
    top = grid.BuildUpdatedCache(request)
    if not top or not _visible(top, pid) or _protected(top) or not valid():
        return [], False
    area = _bounds(top)
    if area is None:
        return [], False
    todo, headers, candidates, visited, limited = [(top, 0)], {}, [], 0, False
    while todo and valid():
        if visited >= MAX_NODES:
            limited = True
            break
        el, depth = todo.pop()
        visited += 1
        if depth > MAX_DEPTH:
            limited = True
            continue
        if not _visible(el, pid) or _protected(el):
            continue
        key = _key(_get(el, RUNTIME))
        role = _get(el, TYPE)
        if depth and key and role in GRID_TYPES:
            continue  # do not enter a different/nested grid
        if role in (50034, 50035) and key and _inside(_bounds(el), area):
            header = clean(_get(el, NAME))
            headers[key] = None if key in headers else header
        if depth and key and _inside(_bounds(el), area):
            row, col = _get(el, GRID_ROW, explicit=True), _get(el, GRID_COLUMN, explicit=True)
            spans = (_get(el, GRID_ROW_SPAN, explicit=True), _get(el, GRID_COLUMN_SPAN, explicit=True))
            containing = _related_key(_get(el, CONTAINING_GRID, explicit=True))
            if (type(row) is int and type(col) is int and 0 <= row < 2**31 and 0 <= col < 2**31
                    and all(type(v) is int and v == 1 for v in spans) and containing == grid_key
                    and role not in (50034, 50035)):
                if len(candidates) < MAX_CELLS:
                    candidates.append((el, key, row + 1, col + 1))
                else:
                    limited = True
                continue  # an actual cell, not its descendant labels
        try:
            children = el.GetCachedChildren()
            if children:
                count = children.Length
                room = max(0, MAX_NODES - visited - len(todo))
                if count > room:
                    limited = True
                for i in reversed(range(min(count, room))):
                    todo.append((children.GetElement(i), depth + 1))
        except Exception:
            limited = True
    if not valid():
        return [], False
    coordinates = Counter((row, col) for _, _, row, col in candidates)
    identities = Counter(key for _, key, _, _ in candidates)
    result = []
    for el, key, row, col in candidates:
        if not valid():
            return [], False
        if coordinates[row, col] != 1 or identities[key] != 1:
            limited = True
            continue
        refs = _related_headers(el, COLUMN_HEADERS)
        names = [headers.get(_related_key(ref)) for ref in refs]
        if not names or any(not header for header in names):
            result.append(DatasheetCell(row, col, "column label unavailable", "value withheld; header not verified", key == focus_key))
            continue
        header = ", ".join(dict.fromkeys(names))
        if _access_credential(header):
            continue
        # Do not request the value of hidden/credential or unverified-header cells.
        # Recheck live identity, position, visibility and native protection before reading.
        expected_headers = tuple((_related_key(ref), name) for ref, name in zip(refs, names))
        if (not _live_cell(el, pid, key, row, col, grid_key, area)
                or not _live_headers(el, pid, expected_headers, area) or not valid()):
            limited = True
            continue
        value = _get(el, VALUE, cached=False, explicit=True)
        toggle = _get(el, TOGGLE, cached=False, explicit=True)
        if type(value) is str:
            shown = ("displayed value: " + value[:400] + ("; truncated" if len(value) > 400 else "")
                     if value else "displayed value blank")
        elif type(toggle) is int and toggle in (0, 1, 2):
            shown = toggle_state_text(toggle)
        else:
            name = clean(_get(el, NAME, cached=False))
            shown = "accessible text: " + name if name else "displayed value unavailable"
        if (not valid() or not _live_cell(el, pid, key, row, col, grid_key, area)
                or not _live_headers(el, pid, expected_headers, area)):
            limited = True
            continue
        result.append(DatasheetCell(row, col, header, shown, key == focus_key))
    after_grid, after_focus = _focus_grid(uia, hwnd, pid, valid)
    if (not valid() or after_grid is None or _related_key(after_grid) != grid_key or after_focus != focus_key
            or _bounds(after_grid, cached=False) != area):
        return [], False
    return result, limited
