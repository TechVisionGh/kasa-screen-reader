"""Foreground-only cached UIA studio review. COM objects never leave the worker thread."""
from __future__ import annotations

import re

from ..apps.studio_review import (CONTAINERS, MAX_DEPTH, MAX_ITEMS, MAX_NODES, ROLES,
                                  ReviewItem, NumericRange, ADJUSTMENT_PROFILES, WORK_PROFILES, READ_ONLY_PROFILES, STUDIO_STATUS_PROFILES, clean, credential_label, review_profile, section_for, value_text)

# UI Automation property IDs from UIAutomationClient.
RUNTIME, PID, TYPE, NAME, FOCUSED, FOCUSABLE, ENABLED, PASSWORD, OFFSCREEN = (
    30000, 30002, 30003, 30005, 30008, 30009, 30010, 30019, 30022)
VALUE, RANGE, SELECTED, TOGGLE = 30045, 30047, 30079, 30086
AUTOMATION_ID, LABELED_BY, READ_ONLY, GRID_ROW, GRID_COLUMN = 30011, 30018, 30046, 30064, 30065
ROW_HEADERS, COLUMN_HEADERS = 30084, 30085
REQUIRED, VALID, DESCRIBED_BY = 30025, 30103, 30105
GRID_ROW_SPAN, GRID_COLUMN_SPAN, GRID_CONTAINER = 30066, 30067, 30068
BUSINESS_FIELD_ROLES = (50002, 50003, 50004, 50007, 50013, 50015, 50016, 50025, 50029)
ITEM_STATUS, EXPAND_STATE = 30026, 30070
MUSIC_PROPS = (ITEM_STATUS, EXPAND_STATE, LABELED_BY, AUTOMATION_ID)
RANGE_READ_ONLY, RANGE_MIN, RANGE_MAX, RANGE_STEP = 30048, 30049, 30050, 30052
TOGGLE_AVAILABLE = 30041
SELECTION_ITEM_AVAILABLE, SELECTION_CONTAINER = 30036, 30080
CAPCUT_PROPS = (SELECTION_ITEM_AVAILABLE, SELECTION_CONTAINER)
ADJUST_PROPS = (RANGE_READ_ONLY, RANGE_MIN, RANGE_MAX, RANGE_STEP, TOGGLE_AVAILABLE)
BUSINESS_PROPS = (AUTOMATION_ID, LABELED_BY, READ_ONLY, GRID_ROW, GRID_COLUMN, ROW_HEADERS, COLUMN_HEADERS,
                  REQUIRED, VALID, DESCRIBED_BY, ITEM_STATUS, EXPAND_STATE,
                  GRID_ROW_SPAN, GRID_COLUMN_SPAN, GRID_CONTAINER)
PROPS = (RUNTIME, PID, TYPE, NAME, FOCUSED, FOCUSABLE, ENABLED, PASSWORD, OFFSCREEN,
         VALUE, RANGE, SELECTED, TOGGLE)


def _get(el, prop, *, cached=True, explicit=False):
    """Ignore unsupported defaults for values and states; leave unknown states unknown."""
    prefix = "GetCachedPropertyValue" if cached else "GetCurrentPropertyValue"
    try:
        return getattr(el, prefix + "Ex")(prop, True) if explicit else getattr(el, prefix)(prop)
    except Exception:
        return None


def _key(value):
    return tuple(value) if isinstance(value, (tuple, list)) and value and all(type(x) is int for x in value) else ()


def _visible(el, pid):
    return (_get(el, PID) == pid and _get(el, PASSWORD, explicit=True) is False
            and _get(el, OFFSCREEN) is False)


def _credential(el):
    # Check the full name/ID before truncating it for speech.
    return any(credential_label(v) for v in (_get(el, NAME), _get(el, AUTOMATION_ID))
               if isinstance(v, str))


def _related_key(el):
    try:
        # Never obtain a name or content from the related live object itself.
        key = _key(_get(el, RUNTIME))
        return key or _key(el.GetRuntimeId())
    except Exception:
        try:
            from comtypes.gen.UIAutomationClient import IUIAutomationElement
            return _key(el.QueryInterface(IUIAutomationElement).GetRuntimeId())
        except Exception:
            return ()


def _related_headers(el, prop):
    """Return only explicit related-element references, never string guesses."""
    refs = _get(el, prop, explicit=True)
    if isinstance(refs, (tuple, list)):
        return tuple(refs[:8])
    if refs is None:
        return ()
    try:
        if not hasattr(refs, "GetElement"):
            from comtypes.gen.UIAutomationClient import IUIAutomationElementArray
            refs = refs.QueryInterface(IUIAutomationElementArray)
        return tuple(refs.GetElement(i) for i in range(min(refs.Length, 8)))
    except Exception:
        return ()


def _business_names(top, pid, valid):
    """Index bounded, visible nodes of this foreground snapshot by runtime ID.

    A relationship can point outside this tree, even into another window of the
    same process. Never use its text; resolve it against this index instead.
    """
    names = {}
    todo = [(top, 0)]
    count = 0
    while todo and count < MAX_NODES and valid():
        el, depth = todo.pop()
        if depth > MAX_DEPTH:
            continue
        count += 1
        if not _visible(el, pid) or _credential(el):
            continue
        key = _key(_get(el, RUNTIME))
        if key:
            # A repeated identity isn't trustworthy for cross-element references.
            names[key] = None if key in names else clean(_get(el, NAME))
        try:
            kids = el.GetCachedChildren()
            if kids:
                remaining = max(0, MAX_NODES - count - len(todo))
                for i in reversed(range(min(kids.Length, remaining))):
                    try:
                        todo.append((kids.GetElement(i), depth + 1))
                    except Exception:
                        pass
        except Exception:
            pass
    return names


def _relationships(el, names):
    """A missing/protected/foreign target is not a trustworthy field label."""
    try:
        label = el.CachedLabeledBy
    except Exception:
        label = None
    groups = ((label,) if label else (), _related_headers(el, ROW_HEADERS),
              _related_headers(el, COLUMN_HEADERS), _related_headers(el, DESCRIBED_BY))
    resolved = []
    for group in groups:
        labels = []
        for target in group:
            name = names.get(_related_key(target))
            if not name or credential_label(name):
                return None
            if name not in labels:
                labels.append(name)
        resolved.append(tuple(labels))
    return tuple(resolved)


def _timeline_ancestor(ancestors, target):
    timeline_seen = False
    matches = []
    for key, name, role in ancestors:
        label = name.casefold()
        is_timeline = label in ("timeline", "timeline clips", "timeline items")
        timeline_seen = timeline_seen or is_timeline
        is_track = bool(re.fullmatch(r"(?:main |video |audio |caption |text )?track(?: [0-9]+)?", label))
        if key == target:
            if is_timeline or (timeline_seen and is_track):
                matches.append((key, name, role))
            else:
                return None
    return matches[0] if len(matches) == 1 else None


def scan(reader, hwnd: int, pid: int, valid, *, limit=MAX_ITEMS, program="cubase"):
    """Return [(item, cached element)] and whether the scan was limited. Caller owns COM."""
    if not valid():
        return [], False
    uia = reader._uia
    root = uia.ElementFromHandle(hwnd)
    if not root or root.CurrentProcessId != pid:
        return [], False
    request = uia.CreateCacheRequest()
    business = program in READ_ONLY_PROFILES
    music = program in STUDIO_STATUS_PROFILES
    adjust = program in ADJUSTMENT_PROFILES
    capcut = program == "capcut"
    for prop in PROPS + (BUSINESS_PROPS if business else ()) + (MUSIC_PROPS if music else ()) + (ADJUST_PROPS if adjust else ()) + (CAPCUT_PROPS if capcut else ()):
        request.AddProperty(prop)
    request.TreeScope = 7  # element and subtree
    request.TreeFilter = uia.ControlViewCondition
    top = root.BuildUpdatedCache(request)
    if not top:
        return [], False
    # For studio labels, reuse the same bounded, foreground-only identity index.
    # A provider relationship can point to another process/window or hidden control.
    names = _business_names(top, pid, valid) if business or music else {}
    entries = []
    visited = 0
    limited = False

    def visit(el, depth, context, in_grid=False, ancestors=(), nearest_grid=(), grid_name=""):
        nonlocal visited, limited
        if not valid():
            return
        if visited >= MAX_NODES or len(entries) >= limit or depth > MAX_DEPTH:
            limited = True
            return
        visited += 1
        # Exclude foreign, hidden or protected subtrees, not just their own values.
        if not _visible(el, pid):
            return
        role, name = _get(el, TYPE), clean(_get(el, NAME))
        role = role if type(role) is int else 0
        row_headers = column_headers = ()
        position = None
        read_only = required = data_valid = None
        descriptions = ()
        grid_key = ()
        linked_label = False
        if music and not business:
            if _credential(el) or any(credential_label(part) for part in context):
                return
            if not name and role in (50000, 50002, 50003, 50004, 50013, 50015, 50016, 50025):
                try:
                    target = el.CachedLabeledBy
                except Exception:
                    target = None
                if target:
                    key = _related_key(target)
                    label = names.get(key) if key and key != _key(_get(el, RUNTIME)) else None
                    if not label or credential_label(label):
                        return  # do not expose a value whose explicit label cannot be verified
                    name, linked_label = label, True
        if business:
            # Never infer labels by adjacency or read from another window.
            if _credential(el) or any(credential_label(part) for part in context):
                return
            relations = _relationships(el, names)
            if relations is None:
                return  # linked label/header was not safely readable
            labels, row_headers, column_headers, descriptions = relations
            if not name and labels:
                name = labels[0]
            if in_grid:
                row = _get(el, GRID_ROW, explicit=True)
                column = _get(el, GRID_COLUMN, explicit=True)
                if type(row) is int and type(column) is int and row >= 0 and column >= 0:
                    position = (row + 1, column + 1)
                    # A structural ancestor alone is insufficient to establish
                    # cell identity, especially in nested grids.
                    spans = (_get(el, GRID_ROW_SPAN, explicit=True), _get(el, GRID_COLUMN_SPAN, explicit=True))
                    if (nearest_grid and names.get(nearest_grid) is not None
                            and _related_key(_get(el, GRID_CONTAINER, explicit=True)) == nearest_grid
                            and all(type(span) is int and span == 1 for span in spans)):
                        grid_key = nearest_grid
            if role in (50003, 50004, 50025, 50029):
                state = _get(el, READ_ONLY, explicit=True)
                if type(state) is bool:
                    read_only = state
            if role in BUSINESS_FIELD_ROLES:
                state = _get(el, REQUIRED, explicit=True)
                required = state if type(state) is bool else None
                state = _get(el, VALID, explicit=True)
                data_valid = state if type(state) is bool else None
        elif program in WORK_PROFILES and role in (50002, 50003, 50004, 50015, 50016, 50025):
            if credential_label(name) or any(credential_label(part) for part in context):
                return
        focusable = _get(el, FOCUSABLE) is True
        enabled = _get(el, ENABLED) is True
        raw_value = _get(el, VALUE, explicit=True)
        value = value_text(raw_value, _get(el, RANGE, explicit=True))
        explicit_blank = business and role in BUSINESS_FIELD_ROLES and isinstance(raw_value, str) and raw_value == "" and not value
        status = clean(_get(el, ITEM_STATUS, explicit=True)) if music or business else ""
        if business and credential_label(status):
            status = ""
        expand = _get(el, EXPAND_STATE, explicit=True) if music or business else None
        expand = expand if type(expand) is int and expand in (0, 1, 2) else None
        if depth and type(role) is int and role in ROLES and (name or focusable or value or position or status or required is True or data_valid is False or explicit_blank):
            # Pro Tools and Resolve may expose useful clip names or timecode only as text.
            # Include those labels in known panel contexts, not arbitrary project prose.
            panel_label = (bool(name) and (program in WORK_PROFILES or program == "capcut" or
                           (program in STUDIO_STATUS_PROFILES and
                            section_for(name, context, program, role) != review_profile(program).sections[-1])))
            if role != 50020 or focusable or value or status or panel_label:
                toggle = _get(el, TOGGLE, explicit=True)
                selected = _get(el, SELECTED, explicit=True)
                numeric = None
                if adjust and not linked_label and role == 50015 and name and enabled and focusable:
                    numeric = NumericRange.from_provider(*(_get(el, prop, explicit=True) for prop in
                        (RANGE, RANGE_MIN, RANGE_MAX, RANGE_STEP, RANGE_READ_ONLY)))
                timeline = None
                if capcut and role in (50007, 50029) and name and type(selected) is bool:
                    if _get(el, SELECTION_ITEM_AVAILABLE, explicit=True) is True:
                        target = _related_key(_get(el, SELECTION_CONTAINER, explicit=True))
                        if target:
                            timeline = _timeline_ancestor(ancestors, target)
                item = ReviewItem(_key(_get(el, RUNTIME)), role, name, context, value,
                                  toggle if type(toggle) is int and toggle in (0, 1, 2) else None,
                                  selected if type(selected) is bool else None, enabled,
                                  focusable and program not in READ_ONLY_PROFILES and not (program in WORK_PROFILES and role in (50020, 50028, 50034, 50035, 50036)),
                                  _get(el, FOCUSED) is True, program,
                                  position, row_headers, column_headers, read_only, status, expand, numeric,
                                  adjust and not linked_label and role in (50000, 50002) and _get(el, TOGGLE_AVAILABLE, explicit=True) is True, timeline,
                                  required, data_valid, descriptions, explicit_blank, grid_key, grid_name if grid_key else "", linked_label)
                entries.append((item, el))
        # Keep meaningful ancestor names to distinguish e.g. two channels' Volume controls.
        next_context = context
        if depth and name and (role in CONTAINERS or role in (50007, 50024, 50029)):
            if not context or context[-1] != name:
                next_context = (*context, name)[-2:]
        next_ancestors = ancestors
        if capcut and role in CONTAINERS:
            key = _key(_get(el, RUNTIME))
            if key and name:
                next_ancestors = (*ancestors, (key, name, role))
        next_grid, next_grid_name = nearest_grid, grid_name
        if business and role in (50028, 50036):
            next_grid, next_grid_name = _key(_get(el, RUNTIME)), name
        kids = el.GetCachedChildren()
        if kids:
            for i in range(kids.Length):
                if not valid():
                    break
                if visited >= MAX_NODES or len(entries) >= limit:
                    limited = True
                    break
                try:
                    visit(kids.GetElement(i), depth + 1, next_context, in_grid or role in (50028, 50036), next_ancestors, next_grid, next_grid_name)
                except Exception:
                    limited = True  # A stale child must not make all other controls unreadable.

    visit(top, 0, ())
    return (entries, limited) if valid() else ([], False)


def focus_item(reader, hwnd, pid, selected, valid) -> bool:
    """Re-identify the same live control in the same window before SetFocus; never invoke."""
    if not selected.can_focus or not valid():
        return False
    entries, _ = scan(reader, hwnd, pid, valid, program=selected.program)
    matches = [(item, el) for item, el in entries if selected.same_control(item)]
    if len(matches) != 1 or not matches[0][0].can_focus or not valid():
        return False
    _, el = matches[0]
    try:
        if (el.CurrentProcessId != pid or el.CurrentIsPassword is not False
                or el.CurrentIsOffscreen is not False or el.CurrentIsEnabled is not True
                or el.CurrentIsKeyboardFocusable is not True or el.CurrentControlType != selected.role
                or clean(el.CurrentName) != selected.name
                or _key(el.GetRuntimeId()) != selected.key or not valid()):
            return False
        el.SetFocus()
        return valid() and el.CurrentHasKeyboardFocus is True
    except Exception:
        return False


def _range_pattern(el):
    from comtypes.gen.UIAutomationClient import IUIAutomationRangeValuePattern
    return el.GetCurrentPattern(10003).QueryInterface(IUIAutomationRangeValuePattern)


def _live_matches(el, selected, pid):
    return (el.CurrentProcessId == pid and el.CurrentIsPassword is False
            and el.CurrentIsOffscreen is False and el.CurrentIsEnabled is True
            and el.CurrentIsKeyboardFocusable is True and el.CurrentControlType == selected.role
            and clean(el.CurrentName) == selected.name and _key(el.GetRuntimeId()) == selected.key)


def _live_range(pattern):
    return NumericRange.from_provider(pattern.CurrentValue, pattern.CurrentMinimum,
                                      pattern.CurrentMaximum, pattern.CurrentSmallChange,
                                      pattern.CurrentIsReadOnly)


def adjust_item(reader, hwnd, pid, selected, direction, valid):
    """One confirmed native slider step. No activation, focus change, key or pointer injection."""
    if not selected.can_adjust or not valid():
        return "stale", None
    original = selected.range_info
    target = original.target(direction)
    if target is None:
        return "stale", None
    attempted = False
    try:
        entries, limited = scan(reader, hwnd, pid, valid, program=selected.program)
        matches = [(item, el) for item, el in entries if selected.same_control(item)]
        if limited or len(matches) != 1 or not valid():
            return "stale", None
        item, el = matches[0]
        if not item.can_adjust or item.range_info != original or not _live_matches(el, selected, pid):
            return "stale", None
        pattern = _range_pattern(el)
        if _live_range(pattern) != original or not valid():
            return "stale", None
        attempted = True
        pattern.SetValue(target)
        # Never retry if a provider applies, rounds, rejects or hangs on a write.
        if not valid() or not _live_matches(el, selected, pid):
            return "unconfirmed", None
        after = _live_range(pattern)
        if not valid() or after is None:
            return "unconfirmed", None
        if (after.minimum, after.maximum, after.step) != (original.minimum, original.maximum, original.step):
            return "unconfirmed", None
        return ("changed" if after.value == target else "different"), after.value
    except Exception:
        return ("unconfirmed" if attempted else "stale"), None


def _toggle_pattern(el):
    from comtypes.gen.UIAutomationClient import IUIAutomationTogglePattern
    return el.GetCurrentPattern(10015).QueryInterface(IUIAutomationTogglePattern)


def toggle_item(reader, hwnd, pid, selected, valid):
    """One confirmed native Toggle call. Never click, invoke, retry or assume the audio state."""
    if not selected.can_toggle or not valid():
        return "stale", None
    original = selected.toggle
    expected = 1 - original
    attempted = False
    try:
        entries, limited = scan(reader, hwnd, pid, valid, program=selected.program)
        matches = [(item, el) for item, el in entries if selected.same_control(item)]
        if limited or len(matches) != 1 or not valid():
            return "stale", None
        item, el = matches[0]
        if not item.can_toggle or item.toggle != original or not _live_matches(el, selected, pid):
            return "stale", None
        pattern = _toggle_pattern(el)
        before = pattern.CurrentToggleState
        if type(before) is not int or before != original or not valid():
            return "stale", None
        attempted = True
        pattern.Toggle()
        if not valid() or not _live_matches(el, selected, pid):
            return "unconfirmed", None
        after = pattern.CurrentToggleState
        if not valid() or type(after) is not int or after not in (0, 1, 2):
            return "unconfirmed", None
        # Toggle can cycle through mixed. Report actual state; never cycle again.
        return ("changed" if after == expected else "different"), after
    except Exception:
        return ("unconfirmed" if attempted else "stale"), None


def _selection_pattern(el):
    from comtypes.gen.UIAutomationClient import IUIAutomationSelectionItemPattern
    return el.GetCurrentPattern(10010).QueryInterface(IUIAutomationSelectionItemPattern)


def _live_timeline_container(pattern, identity, pid):
    container = pattern.CurrentSelectionContainer
    key, name, role = identity
    return (container is not None and container.CurrentProcessId == pid
            and container.CurrentIsPassword is False and container.CurrentIsOffscreen is False
            and container.CurrentIsEnabled is True and container.CurrentControlType == role
            and clean(container.CurrentName) == name and _key(container.GetRuntimeId()) == key)


def select_timeline_item(reader, hwnd, pid, selected, valid):
    """Select one explicitly exposed CapCut timeline item, not an OCR label or media-bin item."""
    if not selected.can_select_timeline or not valid():
        return "stale", None
    attempted = False
    try:
        entries, limited = scan(reader, hwnd, pid, valid, program="capcut")
        matches = [(item, el) for item, el in entries if selected.same_control(item)]
        if limited or len(matches) != 1 or not valid():
            return "stale", None
        item, el = matches[0]
        if (not item.can_select_timeline or item.timeline_container != selected.timeline_container
                or not _live_matches(el, selected, pid)):
            return "stale", None
        pattern = _selection_pattern(el)
        if (pattern.CurrentIsSelected is not False
                or not _live_timeline_container(pattern, selected.timeline_container, pid) or not valid()):
            return "stale", None
        attempted = True
        pattern.Select()  # replaces selection inside the provider's selection container
        if (not valid() or not _live_matches(el, selected, pid)
                or not _live_timeline_container(pattern, selected.timeline_container, pid)):
            return "unconfirmed", None
        after = pattern.CurrentIsSelected
        if not valid() or type(after) is not bool:
            return "unconfirmed", None
        return ("changed" if after else "different"), after
    except Exception:
        return ("unconfirmed" if attempted else "stale"), None
