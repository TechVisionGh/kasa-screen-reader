"""Foreground-only cached UIA studio review. COM objects never leave the worker thread."""
from __future__ import annotations

from ..apps.studio_review import (CONTAINERS, MAX_DEPTH, MAX_ITEMS, MAX_NODES, ROLES,
                                  ReviewItem, WORK_PROFILES, READ_ONLY_PROFILES, clean, credential_label, review_profile, section_for, value_text)

# UI Automation property IDs from UIAutomationClient.
RUNTIME, PID, TYPE, NAME, FOCUSED, FOCUSABLE, ENABLED, PASSWORD, OFFSCREEN = (
    30000, 30002, 30003, 30005, 30008, 30009, 30010, 30019, 30022)
VALUE, RANGE, SELECTED, TOGGLE = 30045, 30047, 30079, 30086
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


def scan(reader, hwnd: int, pid: int, valid, *, limit=MAX_ITEMS, program="cubase"):
    """Return [(item, cached element)] and whether the scan was limited. Caller owns COM."""
    if not valid():
        return [], False
    uia = reader._uia
    root = uia.ElementFromHandle(hwnd)
    if not root or root.CurrentProcessId != pid:
        return [], False
    request = uia.CreateCacheRequest()
    for prop in PROPS:
        request.AddProperty(prop)
    request.TreeScope = 7  # element and subtree
    request.TreeFilter = uia.ControlViewCondition
    top = root.BuildUpdatedCache(request)
    if not top:
        return [], False
    entries = []
    visited = 0
    limited = False

    def visit(el, depth, context):
        nonlocal visited, limited
        if not valid():
            return
        if visited >= MAX_NODES or len(entries) >= limit or depth > MAX_DEPTH:
            limited = True
            return
        visited += 1
        # Exclude foreign, hidden or protected subtrees, not just their own values.
        if (_get(el, PID) != pid or _get(el, PASSWORD, explicit=True) is not False
                or _get(el, OFFSCREEN) is not False):
            return
        role, name = _get(el, TYPE), clean(_get(el, NAME))
        role = role if type(role) is int else 0
        if program in READ_ONLY_PROFILES:
            # Also omit labelled credential containers/static text, not merely edits.
            if credential_label(name) or any(credential_label(part) for part in context):
                return
        elif program in WORK_PROFILES and role in (50002, 50003, 50004, 50015, 50016, 50025):
            if credential_label(name) or any(credential_label(part) for part in context):
                return
        focusable = _get(el, FOCUSABLE) is True
        enabled = _get(el, ENABLED) is True
        value = value_text(_get(el, VALUE, explicit=True), _get(el, RANGE, explicit=True))
        if depth and type(role) is int and role in ROLES and (name or focusable or value):
            # Pro Tools and Resolve may expose useful clip names or timecode only as text.
            # Include those labels in known panel contexts, not arbitrary project prose.
            panel_label = (bool(name) and (program in WORK_PROFILES or program == "capcut" or
                           (program in ("protools", "resolve", "ableton", "fl", "studioone", "reaper", "live_music") and
                            section_for(name, context, program, role) != review_profile(program).sections[-1])))
            if role != 50020 or focusable or value or panel_label:
                toggle = _get(el, TOGGLE, explicit=True)
                selected = _get(el, SELECTED, explicit=True)
                item = ReviewItem(_key(_get(el, RUNTIME)), role, name, context, value,
                                  toggle if type(toggle) is int and toggle in (0, 1, 2) else None,
                                  selected if type(selected) is bool else None, enabled,
                                  focusable and program not in READ_ONLY_PROFILES and not (program in WORK_PROFILES and role in (50020, 50028, 50034, 50035, 50036)),
                                  _get(el, FOCUSED) is True, program)
                entries.append((item, el))
        # Keep meaningful ancestor names to distinguish e.g. two channels' Volume controls.
        next_context = context
        if depth and name and (role in CONTAINERS or role in (50007, 50024, 50029)):
            if not context or context[-1] != name:
                next_context = (*context, name)[-2:]
        kids = el.GetCachedChildren()
        if kids:
            for i in range(kids.Length):
                if not valid():
                    break
                if visited >= MAX_NODES or len(entries) >= limit:
                    limited = True
                    break
                try:
                    visit(kids.GetElement(i), depth + 1, next_context)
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
