"""Foreground-only Access object catalog and conservative Navigation Pane selection.

Only saved object metadata is inspected. Never open a table/form/report, execute a
query or macro, inspect SQL, alter visibility, or read records. Even selection is
restricted to a complete catalog with no loaded tables, queries, forms or reports
and a verifiably selected closed object; Access may still run its own UI events.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from .office_com import _access_attr, _access_credential, _get_active, access_window_matches
from ..apps.studio_review import clean

KINDS = ((0, "table", "CurrentData", "AllTables"),
         (1, "query", "CurrentData", "AllQueries"),
         (2, "form", "CurrentProject", "AllForms"),
         (3, "report", "CurrentProject", "AllReports"))
LABELS = {kind: name for kind, name, _, _ in KINDS}
MAX_OBJECTS = 240


@dataclass(frozen=True)
class CatalogObject:
    kind: int
    name: str
    loaded: bool
    current: bool

    def speech(self):
        return (f"{LABELS[self.kind]} {clean(self.name)}, "
                + ("open" if self.loaded else "closed")
                + (", current object" if self.current else ""))


@dataclass(frozen=True)
class Catalog:
    path: str = field(repr=False)
    current: tuple[int, str] | None
    objects: tuple[CatalogObject, ...] = field(repr=False)
    partial: bool
    any_loaded: bool

    @property
    def can_select(self):
        return (not self.partial and not self.any_loaded and self.current is not None
                and sum((obj.kind, obj.name) == self.current for obj in self.objects) == 1)


def _path(app):
    path = _access_attr(_access_attr(app, "CurrentProject"), "FullName")
    if isinstance(path, str) and path and len(path) <= 32768 and path.casefold().endswith(
            (".accdb", ".mdb", ".accde", ".mde")):
        return path
    return None


def _current(app):
    name, kind = _access_attr(app, "CurrentObjectName"), _access_attr(app, "CurrentObjectType")
    if type(kind) is int and kind in LABELS and isinstance(name, str) and name:
        return kind, name
    return None


def _live(app, hwnd, valid, path):
    return valid() and access_window_matches(app, hwnd) and _path(app) == path and valid()


def _scan(app, hwnd, valid):
    if not valid() or not access_window_matches(app, hwnd):
        return None
    path, current = _path(app), _current(app)
    if path is None or not valid():
        return None
    objects, seen = [], set()
    partial, any_loaded, inspected = False, False, 0
    for kind, _, owner, collection in KINDS:
        if not valid():
            return None
        try:
            items = getattr(getattr(app, owner), collection)
            count = items.Count
        except Exception:
            partial = True
            continue
        if type(count) is not int or count < 0:
            partial = True
            continue
        # Bound work across all four collections, including hidden and system objects.
        budget = min(count, MAX_OBJECTS - inspected)
        partial |= budget < count
        for i in range(budget):
            if not valid():
                return None
            inspected += 1
            try:
                obj = items(i)
                name, native_type, loaded = obj.Name, obj.Type, obj.IsLoaded
                if (type(native_type) is not int or native_type != kind or type(loaded) is not bool
                        or not isinstance(name, str) or not clean(name) or len(name) > 256):
                    partial = True
                    continue
                any_loaded |= loaded
                key = (kind, name.casefold())
                if key in seen:
                    partial = True
                    continue
                seen.add(key)
                if name.casefold().startswith(("msys", "usys", "~")) or _access_credential(name):
                    continue
                # Do not expose objects Access marks hidden, or guess when visibility is unknown.
                hidden = app.GetHiddenAttribute(kind, name)
                if type(hidden) is not bool:
                    partial = True
                    continue
                if hidden:
                    continue
                objects.append(CatalogObject(kind, name, loaded, (kind, name) == current))
            except Exception:
                partial = True
    if not _live(app, hwnd, valid, path) or _current(app) != current or not valid():
        return None
    objects.sort(key=lambda obj: (obj.kind, obj.name.casefold(), obj.name))
    return Catalog(path, current, tuple(objects), partial, any_loaded)


def review_access_objects(hwnd, valid, get_app=None):
    app = (get_app or (lambda: _get_active("Access.Application")))()
    return _scan(app, hwnd, valid)


def select_access_object(hwnd, snapshot, selected, valid, get_app=None):
    """Select only in Navigation Pane; never open or execute. Verify without retry."""
    attempted = False
    try:
        if not valid() or not isinstance(snapshot, Catalog) or not snapshot.can_select or selected not in snapshot.objects:
            return "stale"
        app = (get_app or (lambda: _get_active("Access.Application")))()
        fresh = _scan(app, hwnd, valid)
        # Exact comparison catches path, current selection, load, visibility and catalog changes.
        if fresh != snapshot or not fresh.can_select or not valid():
            return "stale"
        if selected.current:
            return "already"
        if not _live(app, hwnd, valid, snapshot.path) or _current(app) != snapshot.current or not valid():
            return "stale"
        attempted = True
        app.DoCmd.SelectObject(selected.kind, selected.name, True)
        if not _live(app, hwnd, valid, snapshot.path):
            return "unconfirmed"
        after = _scan(app, hwnd, valid)
        if (after is None or not after.can_select or after.path != snapshot.path
                or after.current != (selected.kind, selected.name) or not valid()):
            return "unconfirmed"
        return "selected"
    except Exception:
        return "unconfirmed" if attempted else "stale"
