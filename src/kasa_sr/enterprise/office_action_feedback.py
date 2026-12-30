"""Read-only, foreground-bound action confirmations for desktop Office.

No Office command is executed here. Native keyboard actions go through once.
Raw workbook/form/message text is never retained or spoken by this observer.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import secrets

from .office_com import (_get_active, office_window_matches, access_window_matches,
                         _access_attr as get, _access_view, _access_credential)

APPS = {
    "excel": "Excel.Application", "powerpnt": "PowerPoint.Application",
    "msaccess": "Access.Application", "outlook": "", "olk": "",
    "onenote": "OneNote.Application", "onenotem": "", "mspub": "Publisher.Application",
    "visio": "Visio.Application", "winproj": "MSProject.Application",
}
COMMON = {"ctrl+c": "copy", "ctrl+x": "cut", "ctrl+v": "paste",
          "ctrl+z": "undo", "ctrl+y": "redo", "ctrl+s": "save", "delete": "delete"}
FORMAT = {"ctrl+b": "bold", "ctrl+i": "italic", "ctrl+u": "underline"}
TEXT = {**FORMAT, "ctrl+l": "alignment", "ctrl+e": "alignment",
        "ctrl+r": "alignment", "ctrl+j": "alignment",
        "ctrl+shift+.": "font size", "ctrl+shift+,": "font size"}
SHORTCUTS = {
    "excel": {**COMMON, **FORMAT, "ctrl+2": "bold", "ctrl+3": "italic",
              "ctrl+4": "underline", "ctrl+5": "strikethrough", "ctrl+1": "ribbon",
              "ctrl+shift+l": "filter", "ctrl+shift+%": "number format",
              "ctrl+shift+5": "number format", "ctrl+shift+1": "number format",
              "ctrl+shift+4": "number format", "ctrl+shift+6": "number format",
              "ctrl+shift+3": "number format", "ctrl+shift+2": "number format",
              "ctrl+shift+~": "number format", "shift+f11": "structure",
              "ctrl+t": "ribbon", "ctrl+-": "structure", "ctrl+shift+=": "structure"},
    "powerpnt": {**COMMON, **TEXT, "ctrl+m": "structure", "ctrl+d": "structure"},
    "msaccess": {**COMMON, "shift+enter": "save record"},
    "outlook": {**COMMON, **TEXT}, "olk": {**COMMON, **TEXT},
    "onenote": {**COMMON, **TEXT}, "onenotem": {**COMMON, **TEXT},
    "mspub": {**COMMON, **TEXT}, "visio": {**COMMON, **FORMAT},
    "winproj": {**COMMON, **FORMAT},
}
_SALT = secrets.token_bytes(32)


def token(*items):
    # Never persist source identifiers or content; per-process salt prevents lookup.
    return hashlib.blake2b(repr(items).encode("utf-8", "surrogatepass"),
                           key=_SALT, digest_size=16).hexdigest()


@dataclass(frozen=True)
class Snapshot:
    app: str
    document: str
    scope: str
    target: str
    facts: dict = field(default_factory=dict)
    counts: dict = field(default_factory=dict)
    sample: str | None = None
    saved: bool | None = None
    dirty: bool | None = None
    cutcopy: int | None = None
    source: str = "native"
    undo: bool | None = None
    redo: bool | None = None


def boolean(value):
    if type(value) is bool:
        return value
    if type(value) is int and value in (0, -1, 1):
        return bool(value)
    return None


def toggle(facts, label, value, *, mixed=False):
    state = boolean(value)
    if state is not None:
        facts[label] = "on" if state else "off"
    elif mixed:
        facts[label] = "mixed"


def scalar(facts, label, value, suffix=""):
    if type(value) in (str, int, float) and str(value).strip() and len(str(value)) <= 80:
        if not isinstance(value, (int, float)) or value >= 0:
            facts[label] = str(value) + suffix


def count(counts, label, collection):
    n = get(collection, "Count")
    if type(n) is int and n >= 0:
        counts[label] = n


def color(facts, label, value):
    if type(value) is int and 0 <= value <= 0xffffff:
        facts[label] = f"#{value & 255:02X}{(value >> 8) & 255:02X}{(value >> 16) & 255:02X}"


def font_facts(facts, font, mode):
    if font is None:
        return
    for label in ("bold", "italic", "underline", "strikethrough"):
        raw = get(font, label.capitalize())
        if label == "underline" and mode == "excel" and type(raw) is int:
            # Excel's XlUnderlineStyle is not a Boolean or an ordinal.
            # In particular xlUnderlineStyleDouble is -4119, not 3.
            styles = {-4142: "none", 2: "single", -4119: "double",
                      4: "single accounting", 5: "double accounting"}
            style = styles.get(raw)
            if style is None:
                continue  # an unknown provider value is not verified underlining
            facts["underline style"] = style
            raw = raw != -4142
        toggle(facts, label, raw, mixed=(raw == -2))
    scalar(facts, "font", get(font, "Name"))
    scalar(facts, "font size", get(font, "Size"), " points")
    raw = get(font, "Color")
    color(facts, "font color", get(raw, "RGB") if mode == "powerpnt" else raw)


def bounded_sample(value):
    # Partial/truncated data cannot prove an edit; refuse it rather than guess.
    def small(v, depth=0):
        if depth > 3:
            return False
        if type(v) is str:
            return len(v) <= 1024
        if type(v) in (int, float, bool, type(None)):
            return True
        return type(v) in (tuple, list) and len(v) <= 16 and all(small(x, depth+1) for x in v)
    return token(value) if small(value) else None


def history(app, label):
    try:
        return boolean(app.CommandBars.GetEnabledMso(label))
    except Exception:
        return None


def excel(app, valid):
    book, sheet, selection = app.ActiveWorkbook, app.ActiveSheet, app.Selection
    name, sheetname = get(book, "FullName"), get(sheet, "CodeName")
    if not name or not sheetname:
        return None
    facts, counts = {}, {}
    address = get(selection, "Address")
    if callable(address):
        address = address()
    target = token(address) if isinstance(address, str) and address else ""
    sample = None
    if target and valid():
        font_facts(facts, get(selection, "Font"), "excel")
        fmt = get(selection, "NumberFormat")
        if isinstance(fmt, str):
            # Custom codes can embed arbitrary text: announce only safe categories.
            known = {"General": "general", "0": "number", "0.00": "number, two decimal places",
                     "0%": "percentage", "0.00%": "percentage, two decimal places", "@": "text"}
            if fmt in known:
                facts["number format"] = known[fmt]
            else:
                facts["number format"] = "custom or other format"
                facts["_number format"] = token(fmt)
        for label, attr in (("wrap text", "WrapText"), ("merged cells", "MergeCells")):
            toggle(facts, label, get(selection, attr))
        alignment = {1: "general", -4131: "left", -4108: "center",
                     -4152: "right", -4130: "justified"}.get(get(selection, "HorizontalAlignment"))
        scalar(facts, "alignment", alignment)
        color(facts, "fill color", get(get(selection, "Interior"), "Color"))
        n = get(selection, "CountLarge")
        areas = get(get(selection, "Areas"), "Count")
        if type(n) in (int, float) and 0 < n <= 16 and areas == 1 and valid():
            # Formula captures edits even when the calculated result stays unchanged.
            missing = object()
            formula = get(selection, "Formula", missing)
            if formula is not missing:
                sample = bounded_sample(formula)
    for label, attr in (("filter", "AutoFilterMode"), ("filtered rows", "FilterMode")):
        toggle(facts, label, get(sheet, attr))
    toggle(facts, "freeze panes", get(get(app, "ActiveWindow"), "FreezePanes"))
    page = get(sheet, "PageSetup")
    scalar(facts, "page orientation", {1:"portrait", 2:"landscape"}.get(get(page, "Orientation")))
    for side in ("Top", "Bottom", "Left", "Right"):
        scalar(facts, side.lower()+" margin", get(page, side+"Margin"), " points")
    count(counts, "worksheets", get(book, "Worksheets"))
    count(counts, "tables", get(sheet, "ListObjects"))
    count(counts, "objects", get(sheet, "Shapes"))
    cutcopy = get(app, "CutCopyMode")
    return Snapshot("excel", token(name), token(sheetname), target, facts, counts, sample,
                    boolean(get(book, "Saved")), cutcopy=int(cutcopy) if type(cutcopy) in (int, bool) else None,
                    undo=history(app, "Undo"), redo=history(app, "Redo"))


def powerpoint(app, valid):
    window = app.ActiveWindow
    doc = app.ActivePresentation
    slide = get(get(window, "View"), "Slide")
    name, sid = get(doc, "FullName"), get(slide, "SlideID")
    if not name:
        return None
    facts, counts = {}, {}
    count(counts, "slides", get(doc, "Slides"))
    count(counts, "objects", get(slide, "Shapes"))
    for label, attr in (("slide width", "SlideWidth"), ("slide height", "SlideHeight")):
        scalar(facts, label, get(get(doc, "PageSetup"), attr), " points")
    sel = get(window, "Selection")
    shapes = get(sel, "ShapeRange")
    target = ""
    sample = None
    if get(shapes, "Count") == 1 and valid():
        shape = shapes.Item(1)
        shapeid = get(shape, "Id")
        if shapeid is not None:
            target = token(sid, shapeid)
        rng = get(sel, "TextRange") if get(sel, "Type") == 3 else None
        if rng is not None:
            start, length = get(rng, "Start"), get(rng, "Length")
            # Selection anchor is part of identity, so selecting another word isn't an edit.
            target = token(target, start, length) if target and type(start) is int and type(length) is int else ""
            font_facts(facts, get(rng, "Font"), "powerpnt")
            para = get(rng, "ParagraphFormat")
            scalar(facts, "alignment", {1:"left", 2:"center", 3:"right", 4:"justified"}.get(get(para,"Alignment")))
            toggle(facts, "bullets", get(get(para, "Bullet"), "Visible"))
            if type(length) is int and 0 < length <= 1024:
                value = get(rng, "Text")
                if isinstance(value, str):
                    sample = bounded_sample(value)
        if boolean(get(shape, "HasTable")):
            table = get(shape, "Table")
            count(counts, "table rows", get(table, "Rows"))
            count(counts, "table columns", get(table, "Columns"))
    return Snapshot("powerpnt", token(name), token(sid), target, facts, counts, sample,
                    boolean(get(doc,"Saved")), undo=history(app,"Undo"), redo=history(app,"Redo"))


def access(app, valid):
    screen = app.Screen
    control = get(screen, "ActiveControl")
    labels = [str(get(control, k, "") or "") for k in ("Name", "ControlSource", "Caption")]
    if _access_credential(*labels) or str(get(control, "InputMask", "")).casefold() == "password":
        return None
    view, kind = _access_view(screen)
    if view is None or not valid():
        return None
    database = get(get(app, "CurrentProject"), "FullName")
    name = get(view, "Name")
    record = get(view, "CurrentRecord")
    if not database or not name:
        return None
    facts = {}
    for label, attr in (("filter", "FilterOn"), ("sorting", "OrderByOn"),
                        ("allow edits", "AllowEdits"), ("new record", "NewRecord")):
        toggle(facts, label, get(view, attr))
    target = token(record, labels[0]) if type(record) is int and record > 0 else ""
    return Snapshot("msaccess", token(database), token(name, kind), target, facts,
                    dirty=boolean(get(view,"Dirty")), undo=history(app,"Undo"), redo=history(app,"Redo"))


def other(appname, app, hwnd, valid):
    # Each alternative requires an actual matching native window, not title similarity.
    facts, counts = {}, {}
    if appname == "onenote":
        win = get(get(app, "Windows"), "CurrentWindow")
        if get(win,"WindowHandle") != hwnd:
            return None
        notebook, page = get(win,"CurrentNotebookId"), get(win,"CurrentPageId")
        if not notebook or not page:
            return None
        toggle(facts,"full page view",get(win,"FullPageView"))
        return Snapshot(appname, token(notebook), token(page), "", facts)
    if appname == "visio":
        win = get(app,"ActiveWindow")
        if get(win,"WindowHandle32") != hwnd and get(app,"WindowHandle32") != hwnd:
            return None
        doc, page = get(app,"ActiveDocument"), get(win,"Page")
        identity, pid = get(doc,"FullName"), get(page,"ID")
        if not identity or not valid():
            return None
        count(counts,"pages",get(doc,"Pages"))
        count(counts,"shapes",get(page,"Shapes"))
        return Snapshot(appname,token(identity),token(pid),"",facts,counts,saved=boolean(get(doc,"Saved")))
    if not office_window_matches(app, hwnd):
        return None
    if appname == "mspub":
        doc, view = get(app,"ActiveDocument"), get(app,"ActiveView")
        page = get(view,"ActivePage")
        identity, pid = get(doc,"FullName"),get(page,"PageID")
        if not identity or not valid():
            return None
        count(counts,"pages",get(doc,"Pages"))
        count(counts,"objects",get(page,"Shapes"))
    elif appname == "winproj":
        doc = get(app,"ActiveProject")
        identity, pid = get(doc,"FullName"),"project"
        if not identity or not valid():
            return None
        count(counts,"tasks",get(doc,"Tasks"))
        count(counts,"resources",get(doc,"Resources"))
    else:
        return None
    return Snapshot(appname,token(identity),token(pid),"",facts,counts,saved=boolean(get(doc,"Saved")))


def native_snapshot(appname, hwnd, valid, get_app=_get_active):
    if not hwnd or not valid() or not APPS.get(appname):
        return None
    try:
        app = get_app(APPS[appname])
        if not valid():
            return None
        if appname == "msaccess":
            result = access(app, valid) if access_window_matches(app, hwnd) else None
        elif appname in ("excel", "powerpnt"):
            result = (excel if appname == "excel" else powerpoint)(app, valid) if office_window_matches(app, hwnd) else None
        else:
            result = other(appname, app, hwnd, valid)
        return result if valid() else None
    except Exception:
        return None


def uia_snapshot(appname, hwnd, pid, valid):
    """Only exposed selected text attributes; never mail, notes, or database values."""
    if not valid() or appname == "msaccess":
        return None  # Access credentials also need the native field-level check.
    reader = None
    try:
        from ..platform_win.uia_adapter import UIAReader
        reader = UIAReader()
        from comtypes.gen.UIAutomationClient import IUIAutomationTextPattern, IUIAutomationTogglePattern
        el = reader.focused_element(poll=True)
        if not el or el.CurrentIsPassword or el.CurrentProcessId != pid or not reader.element_in_window(el, hwnd):
            return None
        if _access_credential(str(el.CurrentName or "")):
            return None
        label = str(el.CurrentName or "").strip().casefold().replace("&", "")
        known = {"bold", "italic", "underline", "strikethrough", "wrap text", "bullets",
                 "numbering", "freeze panes", "filter", "show gridlines", "show rulers"}
        if label in known and valid():
            toggle_pattern = el.GetCurrentPattern(10015)
            if toggle_pattern:
                state = toggle_pattern.QueryInterface(IUIAutomationTogglePattern).CurrentToggleState
                if state in (0, 1, 2):
                    return Snapshot(appname, token(hwnd), token(hwnd), token(el.GetRuntimeId()),
                                    {label: ("off", "on", "mixed")[state]}, source="uia_control")
        pat = el.GetCurrentPattern(reader.TEXT_PATTERN_ID)
        if not pat:
            return None
        sel = pat.QueryInterface(IUIAutomationTextPattern).GetSelection()
        if not sel or sel.Length != 1:
            return None
        rng = sel.GetElement(0)
        def attr(n):
            return rng.GetAttributeValue(n) if valid() else None
        facts = {}
        weight = attr(40007)
        if type(weight) is int and 100 <= weight <= 900:
            toggle(facts,"bold",weight >= 700)
        italic = attr(40014)
        if type(italic) is bool:
            toggle(facts,"italic",italic)
        underline = attr(40024)
        if type(underline) is int and 0 <= underline <= 18:
            toggle(facts,"underline",underline != 0)
        scalar(facts,"font",attr(40005))
        scalar(facts,"font size",attr(40006)," points")
        scalar(facts,"alignment",{0:"left",1:"center",2:"right",3:"justified"}.get(attr(40009)))
        color(facts,"font color",attr(40008))
        return Snapshot(appname,token(hwnd),token(hwnd),"",facts,source="uia") if valid() and facts else None
    except Exception:
        return None
    finally:
        if reader is not None:
            try:
                del reader
                import comtypes
                comtypes.CoUninitialize()
            except Exception:
                pass


def changed(before, after):
    if not before or not after or (before.app,before.document,before.source) != (after.app,after.document,after.source):
        return []
    if before.source != "native":
        return []  # UIA element identity alone does not prove a stable text selection.
    same_scope = before.scope == after.scope
    same_target = same_scope and bool(before.target) and before.target == after.target
    words = []
    scope_facts = {"filter","filtered rows","freeze panes","page orientation","top margin","bottom margin",
                   "left margin","right margin","slide width","slide height","sorting","allow edits","full page view"}
    for label, value in after.facts.items():
        if label.startswith("_") or label not in before.facts:
            continue
        if not (same_target or (same_scope and label in scope_facts)):
            continue
        if label == "underline style" and before.facts.get("underline") != after.facts.get("underline"):
            continue  # "Underline on/off" already reports a toggle; style matters when it stays on.
        if value != before.facts[label] or (label == "number format" and
                before.facts.get("_number format") != after.facts.get("_number format")):
            words.append(f"{label.capitalize()} {value}")
    for label,n in after.counts.items():
        old = before.counts.get(label)
        scope_ok = same_scope or label in ("worksheets","slides","pages")
        if old is not None and old != n and scope_ok and (not label.startswith("table ") or same_target):
            words.append(f"{label.capitalize()}: {n}, was {old}")
    if same_target and before.sample is not None and after.sample is not None and before.sample != after.sample:
        words.append("Selected content changed")
    return words


def confirmation(op, after, before=None, clip_before=0, clip_after=0):
    if op in ("baseline","activity"):
        return ""
    if after and after.source == "uia_control" and op == "ribbon":
        return ". ".join(f"{k.capitalize()} {v}" for k,v in after.facts.items()) + "." if after.facts else ""
    if before and after and (before.app,before.document,before.source) != (after.app,after.document,after.source):
        if after.source == "uia" and op in ("bold", "italic", "underline", "alignment", "font size"):
            before = None
        else:
            return ""
    if op in ("copy","cut") and clip_before and clip_after and clip_before != clip_after:
        if op == "copy":
            return "Copied to clipboard."
        return "Cut to clipboard; removal not confirmed."
    if after is None:
        return "" if op in ("ribbon","dialog_apply") else f"{op.capitalize()} result not confirmed."
    delta = changed(before,after)
    if op in ("ribbon","dialog_apply","structure"):
        return ("Settings applied. " if op=="dialog_apply" else "") + ". ".join(delta[:5]) + "." if delta else (
            "Change not confirmed." if op=="structure" else "")
    if op in ("copy","cut"):
        return f"{op.capitalize()} result not confirmed."
    if op == "save record":
        if before and before.scope==after.scope and before.target and before.target==after.target:
            if before.dirty is True and after.dirty is False:
                return "Record saved."
            if before.dirty is False and after.dirty is False:
                return "No pending record edits."
        return "Save record result not confirmed."
    if op == "save":
        if before and before.saved is False and after.saved is True:
            return "Changes saved."
        if after.saved is True:
            return "Document reports no unsaved changes."
        return "Save result not confirmed."
    if op in ("undo","redo"):
        flag = getattr(after,op)
        if (before and before.scope == after.scope and before.target == after.target
                and getattr(before,op) is False and flag is False and not delta):
            return f"Nothing to {op}. Nothing changed."
        if delta and before and getattr(before,op) is True:
            return f"{op.capitalize()} applied. " + ". ".join(delta[:5]) + "."
        if delta:
            return f"Change detected after {op}. " + ". ".join(delta[:5]) + "."
        return f"{op.capitalize()} result not confirmed."
    if op in ("paste","delete"):
        return f"{op.capitalize()}: " + ". ".join(delta[:5]) + "." if delta else f"{op.capitalize()} result not confirmed."
    if op in after.facts and not op.startswith("_"):
        if after.source == "native" and not after.target and op not in ("filter",):
            return f"{op.capitalize()} result not confirmed."
        if before and after.source == "native":
            # The same A1 address can identify a different worksheet, and a
            # shape/field identifier can repeat in another slide/form. A
            # worksheet-level filter also belongs to its original scope.
            if before.scope != after.scope:
                return ""
            if before.target and after.target and before.target != after.target and op != "filter":
                return ""
        return f"{op.capitalize()} {after.facts[op]}."
    return f"{op.capitalize()} result not confirmed."
