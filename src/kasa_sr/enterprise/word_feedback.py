"""Read-only Word command feedback. Native Word, not Kasa, performs every edit.

A snapshot is scoped to one Word window/document. Only a bounded, salted digest of
body text is retained in memory to detect edits; never the text or document path.
Missing data is unknown, not false. No COM call belongs on the hook/focus thread.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import secrets
import threading
from typing import Optional

from .office_com import _get_active, office_window_matches

SHORTCUTS = {
    "ctrl+b": "bold", "ctrl+i": "italic", "ctrl+u": "underline",
    "ctrl+shift+d": "underline", "ctrl+shift+w": "underline",
    "ctrl+l": "align", "ctrl+e": "align", "ctrl+r": "align", "ctrl+j": "align",
    "ctrl+1": "spacing", "ctrl+2": "spacing", "ctrl+5": "spacing",
    "ctrl+0": "paragraph_format", "ctrl+shift+l": "list",
    "ctrl+space": "character_format", "ctrl+q": "paragraph_format",
    "ctrl+shift+.": "font_size", "ctrl+shift+,": "font_size",
    "ctrl+]": "font_size", "ctrl+[": "font_size",
    "ctrl+shift+f": "ribbon", "ctrl+shift+p": "ribbon",
    "ctrl+alt+1": "style", "ctrl+alt+2": "style", "ctrl+alt+3": "style",
    "ctrl+shift+n": "style", "ctrl+shift+s": "ribbon",
    "ctrl+m": "paragraph_format", "ctrl+shift+m": "paragraph_format",
    "ctrl+t": "paragraph_format", "ctrl+shift+t": "paragraph_format",
    "ctrl+=": "subscript", "ctrl+shift+=": "superscript",
    "ctrl+s": "save", "ctrl+z": "undo", "ctrl+y": "redo",
    "ctrl+enter": "page_break", "shift+enter": "line_break", "ctrl+shift+enter": "column_break",
    "ctrl+shift+8": "marks", "alt+f9": "field_codes",
    "ctrl+shift+e": "tracking", "ctrl+k": "ribbon",
    "ctrl+alt+f": "ribbon", "ctrl+alt+d": "ribbon", "ctrl+alt+m": "ribbon",
    "ctrl+shift+z": "character_format", "f4": "repeat",
    "ctrl+c": "copy", "ctrl+insert": "copy", "ctrl+x": "cut",
    "shift+delete": "cut", "ctrl+v": "paste", "shift+insert": "paste",
    "delete": "delete", "ctrl+delete": "delete", "ctrl+backspace": "delete",
}
MIXED = 9999999
_SAMPLE_LIMIT = 4096
_SECRET = secrets.token_bytes(16)


def _digest(text):
    return hashlib.blake2b(text.encode("utf-8", errors="surrogatepass"),
                           key=_SECRET, digest_size=16).digest()


def _try(get, default=None):
    try:
        return get()
    except Exception:
        return default


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _toggle(value, name):
    if isinstance(value, bool):
        return ""
    return {-1: name + " on.", 0: name + " off.", MIXED: name + " mixed."}.get(value, "")


def _flag(value, name):
    # Word options/view properties are Booleans, unlike font tristates.
    if value in (True, -1):
        return name + " on."
    if value in (False, 0):
        return name + " off."
    return ""


def _underline(value):
    if value == MIXED:
        return "Underline mixed."
    if value == 0:
        return "Underline off."
    if value == 3:
        return "Double underline on."
    if value == 2:
        return "Words-only underline on."
    if isinstance(value, int) and 0 < value < 100:
        return "Underline on."
    return ""


def _size(value):
    if value == MIXED:
        return "Mixed font sizes."
    return f"Font size {value:g} points." if _number(value) and 0 < value <= 1638 else ""


def _name(value, prefix):
    return f"{prefix} {value.strip()}." if isinstance(value, str) and value.strip() and len(value) <= 128 else ""


def _alignment(value):
    return {0: "Aligned left.", 1: "Centered.", 2: "Aligned right.",
            3: "Justified.", 4: "Distributed alignment.", MIXED: "Mixed paragraph alignment."}.get(value, "")


def _spacing(value, points=None):
    result = {0: "Single line spacing.", 1: "One and a half line spacing.",
              2: "Double line spacing.", MIXED: "Mixed line spacing."}.get(value)
    if result:
        return result
    if _number(points) and 0 < points < MIXED:
        if value == 5:
            return f"Multiple line spacing {points / 12:g}."
        if value in (3, 4):
            return f"Line spacing {'at least' if value == 3 else 'exactly'} {points:g} points."
    return ""


def _color(value):
    if value == MIXED:
        return "Font color mixed."
    if value == -16777216:
        return "Font color automatic."
    if not isinstance(value, int) or not 0 <= value <= 0xFFFFFF:
        return ""
    names = {0: "black", 0xFFFFFF: "white", 255: "red", 16711680: "blue",
             65280: "bright green", 32768: "green", 65535: "yellow",
             16711935: "magenta", 16776960: "cyan", 128: "dark red",
             8388608: "dark blue", 8421504: "gray"}
    name = names.get(value)
    if not name:
        name = f"red {value & 255}, green {(value >> 8) & 255}, blue {(value >> 16) & 255}"
    return "Font color " + name + "."


def _highlight(value):
    name = {0: "off", 1: "black", 2: "blue", 3: "turquoise", 4: "bright green",
            5: "pink", 6: "red", 7: "yellow", 8: "white", 9: "dark blue",
            10: "teal", 11: "green", 12: "violet", 13: "dark red",
            14: "dark yellow", 15: "gray", 16: "light gray", MIXED: "mixed"}.get(value)
    return f"Highlight {name}." if name else ""


def _measure(value, name, units=1):
    if value == MIXED:
        return name + " mixed."
    if not _number(value) or abs(value) > 100000:
        return ""
    scale, unit = {0: (72, "inches"), 1: (72 / 2.54, "centimeters"),
                   2: (72 / 25.4, "millimeters"), 3: (1, "points"),
                   4: (12, "picas")}.get(units, (72 / 2.54, "centimeters"))
    return f"{name} {value / scale:.2f} {unit}."


def _points(value, name):
    if value == MIXED:
        return name + " mixed."
    return f"{name} {value:g} points." if _number(value) and abs(value) <= 100000 else ""


def _list(value):
    return {0: "Not in a list.", 1: "Numbered list field.", 2: "Bulleted list.",
            3: "Numbered list.", 4: "Outline numbered list.", 5: "List formatting mixed.",
            6: "Picture bulleted list."}.get(value, "")


def _paper(value):
    name = {2: "Letter", 4: "Legal", 5: "Executive", 6: "A3", 7: "A4", 8: "A4 small",
            9: "A5", 10: "B4", 11: "B5", 23: "Tabloid", 41: "Custom",
            MIXED: "mixed"}.get(value)
    return f"Paper size {name}." if name else ""


def _outline(value):
    if value == 10:
        return "Body text."
    if value == MIXED:
        return "Mixed outline levels."
    return f"Heading level {value}." if isinstance(value, int) and 1 <= value <= 9 else ""


def _enabled(app, command):
    value = _try(lambda: app.CommandBars.GetEnabledMso(command))
    return bool(value) if value in (True, False, -1, 0) else None


@dataclass(frozen=True)
class WordSnapshot:
    document: bytes
    selection: Optional[tuple] = None  # story, start, end
    section: Optional[int] = None
    length: Optional[int] = None
    sample_start: Optional[int] = None
    sample: Optional[bytes] = None
    undo: Optional[bool] = None
    redo: Optional[bool] = None
    saved: Optional[bool] = None
    tables: Optional[int] = None
    sections: Optional[int] = None
    shapes: Optional[int] = None
    facts: dict = field(default_factory=dict)
    table_anchor: Optional[tuple] = None
    complete: bool = True
    selection_type: Optional[int] = None
    extras: dict = field(default_factory=dict)

    @property
    def selected(self):
        return (self.selection_type in (2, 3, 4, 5, 6, 7, 8)
                or self.selection is not None and self.selection[1] != self.selection[2])

    @property
    def no_selection(self):
        return self.selection_type in (0, 1) and not self.selected


PAGE_FACTS = ("orientation", "paper", "width", "height", "top", "bottom", "left", "right",
              "gutter", "columns")
PARAGRAPH_FACTS = ("align", "spacing", "before", "after", "first_indent", "left_indent", "right_indent")
FONT_FACTS = ("font_name", "font_size", "bold", "italic", "underline", "color", "highlight",
              "strike", "double_strike", "superscript", "subscript", "all_caps", "small_caps")
STYLE_FACTS = ("style", "outline", "list")
TABLE_FACTS = ("table",)
GLOBAL_FACTS = ("tracking", "zoom", "marks", "field_codes", "hidden_text",
                "spellcheck", "grammar", "autobullets", "autonumbering", "smart_quotes")
VIEW_FACTS = ("zoom", "marks", "field_codes", "hidden_text", "spellcheck", "grammar",
              "autobullets", "autonumbering", "smart_quotes")
EXTRA_COUNTS = (("Hyperlinks", "Hyperlink"), ("Comments", "Comment"),
                ("Footnotes", "Footnote"), ("Endnotes", "Endnote"))
FACT_GROUPS = FONT_FACTS + PARAGRAPH_FACTS + STYLE_FACTS + PAGE_FACTS + TABLE_FACTS + GLOBAL_FACTS


def read_word_snapshot(hwnd, *, valid=lambda: True, get_app=None, before=None, only=None):
    """Each fact can independently be unavailable. All data stays local."""
    try:
        if not valid():
            return None
        app = (get_app or (lambda: _get_active("Word.Application")))()
        if not office_window_matches(app, hwnd):
            return None
        doc, sel = app.ActiveDocument, app.Selection
        doc_id = _digest(str(doc.FullName))
        facts = {}
        def fact(key, read, render):
            if (only is None or key in only) and valid():
                result = _try(lambda: render(read()), "")
                if result:
                    facts[key] = result
        selection = _try(lambda: (int(sel.StoryType), int(sel.Start), int(sel.End)))
        selection_type = _try(lambda: int(sel.Type))
        section = _try(lambda: int(sel.Information(2)))
        length = _try(lambda: int(doc.Content.End))
        sample_start = sample = None
        if selection and selection[0] == 1 and length is not None and length >= 0 and valid():
            # Same window of the same document for before/after comparisons. For large docs,
            # compare only a bounded range near the caret, not the entire document.
            sample_start = 0 if length <= _SAMPLE_LIMIT else max(0, selection[1] - _SAMPLE_LIMIT // 2)
            if before is not None and before.document == doc_id and before.sample_start is not None:
                sample_start = min(before.sample_start, length)
            sample = _try(lambda: _digest(doc.Range(sample_start, min(length, sample_start + _SAMPLE_LIMIT)).Text))
        font = _try(lambda: sel.Font) if only is None or set(only).intersection(FONT_FACTS) else None
        paragraph = _try(lambda: sel.ParagraphFormat) if only is None or set(only).intersection(PARAGRAPH_FACTS + STYLE_FACTS) else None
        page = _try(lambda: sel.PageSetup) if only is None or set(only).intersection(PAGE_FACTS) else None
        units = _try(lambda: int(app.Options.MeasurementUnit), 1) if page is not None else 1
        for key, prop, label in (("bold", "Bold", "Bold"), ("italic", "Italic", "Italic"),
                                 ("strike", "StrikeThrough", "Strikethrough"),
                                 ("double_strike", "DoubleStrikeThrough", "Double strikethrough"),
                                 ("superscript", "Superscript", "Superscript"),
                                 ("subscript", "Subscript", "Subscript"),
                                 ("all_caps", "AllCaps", "All caps"), ("small_caps", "SmallCaps", "Small caps")):
            fact(key, lambda: getattr(font, prop), lambda v: _toggle(v, label))
        fact("font_name", lambda: font.Name, lambda v: _name(v, "Font"))
        fact("font_size", lambda: font.Size, _size)
        fact("underline", lambda: font.Underline, _underline)
        fact("color", lambda: font.Color, _color)
        fact("highlight", lambda: sel.Range.HighlightColorIndex, _highlight)
        fact("align", lambda: paragraph.Alignment, _alignment)
        fact("spacing", lambda: paragraph.LineSpacingRule,
             lambda v: _spacing(v, _try(lambda: paragraph.LineSpacing) if v in (3, 4, 5) else None))
        for key, prop, label in (("before", "SpaceBefore", "Spacing before"), ("after", "SpaceAfter", "Spacing after"),
                                 ("first_indent", "FirstLineIndent", "First line indent"),
                                 ("left_indent", "LeftIndent", "Left indent"), ("right_indent", "RightIndent", "Right indent")):
            fact(key, lambda: getattr(paragraph, prop), lambda v: _points(v, label))
        fact("style", lambda: sel.Style.NameLocal, lambda v: _name(v, "Style"))
        fact("outline", lambda: paragraph.OutlineLevel, _outline)
        fact("list", lambda: sel.Range.ListFormat.ListType, _list)
        fact("orientation", lambda: page.Orientation,
             lambda v: {0: "Portrait orientation.", 1: "Landscape orientation.", MIXED: "Mixed page orientation."}.get(v, ""))
        fact("paper", lambda: page.PaperSize, _paper)
        for key, prop, label in (("width", "PageWidth", "Page width"), ("height", "PageHeight", "Page height"),
                                 ("top", "TopMargin", "Top margin"), ("bottom", "BottomMargin", "Bottom margin"),
                                 ("left", "LeftMargin", "Left margin"), ("right", "RightMargin", "Right margin"),
                                 ("gutter", "Gutter", "Gutter margin")):
            fact(key, lambda: getattr(page, prop), lambda v: _measure(v, label, units))
        fact("columns", lambda: page.TextColumns.Count, lambda v: f"{v} text columns." if 1 <= v < MIXED else "")
        table_anchor = None
        if (only is None or "table" in only) and _try(lambda: bool(sel.Information(12)), False):
            table = _try(lambda: sel.Tables(1))
            table_anchor = _try(lambda: (selection[0], int(table.Range.Start))) if selection else None
            rows = _try(lambda: int(table.Rows.Count))
            cols = _try(lambda: int(table.Columns.Count))
            if rows is not None and cols is not None:
                facts["table"] = f"Table, {rows} rows, {cols} columns."
            else:
                facts["table"] = "In a table."
        elif (only is None or "table" in only) and _try(lambda: sel.Information(12)) in (False, 0):
            facts["table"] = "Not in a table."
        fact("tracking", lambda: doc.TrackRevisions, lambda v: _flag(v, "Track changes"))
        view = _try(lambda: app.ActiveWindow.View) if only is None or set(only).intersection(VIEW_FACTS) else None
        fact("zoom", lambda: view.Zoom.Percentage, lambda v: f"Zoom {v} percent." if 0 < v <= 500 else "")
        for key, prop, label in (("marks", "ShowAll", "Formatting marks"), ("field_codes", "ShowFieldCodes", "Field codes"),
                                 ("hidden_text", "ShowHiddenText", "Hidden text display")):
            fact(key, lambda: getattr(view, prop), lambda v: _flag(v, label))
        options = _try(lambda: app.Options) if only is None or set(only).intersection(VIEW_FACTS) else None
        for key, prop, label in (("spellcheck", "CheckSpellingAsYouType", "Check spelling as you type"),
                                 ("grammar", "CheckGrammarAsYouType", "Check grammar as you type"),
                                 ("autobullets", "AutoFormatAsYouTypeApplyBulletedLists", "Automatic bulleted lists"),
                                 ("autonumbering", "AutoFormatAsYouTypeApplyNumberedLists", "Automatic numbered lists"),
                                 ("smart_quotes", "AutoFormatAsYouTypeReplaceQuotes", "Smart quotes")):
            fact(key, lambda: getattr(options, prop), lambda v: _flag(v, label))
        extras = {}
        if only is None:
            for prop, label in EXTRA_COUNTS:
                if not valid():
                    return None
                count = _try(lambda: int(getattr(doc, prop).Count))
                if count is not None:
                    extras[label] = count
        if not valid():
            return None
        snapshot = WordSnapshot(doc_id, selection, section, length, sample_start, sample,
                                _enabled(app, "Undo"), _enabled(app, "Redo"),
                                _try(lambda: bool(doc.Saved) and bool(doc.Path)),
                                _try(lambda: int(doc.Tables.Count)), _try(lambda: int(doc.Sections.Count)),
                                _try(lambda: int(doc.Shapes.Count) + int(doc.InlineShapes.Count)), facts, table_anchor,
                                only is None, selection_type, extras)
        # Focus, document and selection may have changed while COM was answering.
        if (not valid() or not office_window_matches(app, hwnd)
                or _digest(str(app.ActiveDocument.FullName)) != doc_id
                or (selection is not None and _try(lambda: (int(sel.StoryType), int(sel.Start), int(sel.End))) != selection)):
            return None
        return snapshot
    except Exception:
        return None


def _same(before, after):
    return before is not None and before.document == after.document


def _known_change(a, b):
    return a is not None and b is not None and a != b


def _changed_facts(before, after):
    if not _same(before, after):
        return []
    # Moving the caret or entering another section must not be mistaken for applying settings.
    same_selection = before.selection is not None and before.selection == after.selection
    same_section = before.section is not None and before.section == after.section
    keys = GLOBAL_FACTS + (PAGE_FACTS if same_section else ())
    if same_selection:
        keys += FONT_FACTS + PARAGRAPH_FACTS + STYLE_FACTS
    if same_selection or (before.table_anchor is not None and before.table_anchor == after.table_anchor):
        keys += TABLE_FACTS
    return [after.facts[k] for k in keys if k in before.facts and k in after.facts
            and before.facts[k] != after.facts[k]]


def edit_changed(before, after):
    """Positive evidence only, never interpret an incomplete comparison as equality."""
    if not _same(before, after):
        return False
    if any(_known_change(getattr(before, k), getattr(after, k))
           for k in ("length", "tables", "sections", "shapes")):
        return True
    if any(_known_change(before.extras.get(label), after.extras.get(label)) for _, label in EXTRA_COUNTS):
        return True
    return (before.sample_start == after.sample_start and _known_change(before.sample, after.sample))


def confirmation(operation, after, *, before=None, clipboard_before=0, clipboard_after=0):
    if after is None or operation == "baseline":
        return ""
    if not _same(before, after):
        before = None
    facts = after.facts
    changed = _changed_facts(before, after)
    edit = edit_changed(before, after)
    structure = []
    if before:
        for field_name, label in (("tables", "Table"), ("sections", "Section"), ("shapes", "Picture or object")):
            old, new = getattr(before, field_name), getattr(after, field_name)
            if _known_change(old, new):
                structure.append(label + (" inserted." if new > old else " removed."))
                if field_name == "tables" and new > old and facts.get("table", "").startswith("Table,"):
                    structure.append(facts["table"])
    if before:
        for _, label in EXTRA_COUNTS:
            old, new = before.extras.get(label), after.extras.get(label)
            if _known_change(old, new):
                structure.append(label + (" inserted." if new > old else " removed."))
    if operation in ("undo", "redo", "repeat"):
        if before:
            document_settings_changed = any(value not in [facts.get(k) for k in VIEW_FACTS] for value in changed)
            if operation == "undo":
                if edit or document_settings_changed or (before.redo is False and after.redo is True and before.undo is True):
                    return "Change undone."
                if before.undo is False and after.undo is False and before.redo == after.redo:
                    return "Nothing to undo. Nothing changed."
            elif edit or document_settings_changed or (before.redo is True and after.redo is False):
                if operation in ("redo", "repeat") and before.redo is True:
                    return "Change redone."
                return "Last action applied."
        message = f"{operation.title()} requested. Result not confirmed."
        if after.redo is True and operation == "undo":
            message += " Redo available."
        return message
    if operation == "copy":
        if clipboard_before and clipboard_after and clipboard_before != clipboard_after:
            return "Copied to clipboard." if after.selected or (before and before.selected) else "Clipboard updated."
        if before and before.no_selection and after.no_selection:
            return "Nothing selected to copy."
        return "Copy not confirmed."
    if operation == "cut":
        copied = bool(clipboard_before and clipboard_after and clipboard_before != clipboard_after)
        if edit and copied:
            return "Cut to clipboard."
        if not copied and before and before.no_selection and after.no_selection:
            return "Nothing selected to cut."
        return "Clipboard updated. Cut not confirmed." if copied else "Cut not confirmed."
    if operation == "paste":
        return "Pasted." if edit or changed else "Paste requested. Document change not confirmed."
    if operation == "delete":
        return "Deleted." if edit else "Delete requested. Document change not confirmed."
    if operation == "save":
        return "Document is saved." if after.saved is True else "Save not confirmed."
    if operation in ("page_break", "line_break", "column_break"):
        label = operation.replace("_", " ").capitalize()
        return label + " inserted." if edit else label + " insertion not confirmed."
    if operation in ("ribbon", "dialog_apply"):
        if structure or changed:
            # Do not claim that settings were applied solely from opening a menu.
            prefix = "Settings applied. " if changed and not structure else ""
            return prefix + " ".join(dict.fromkeys(structure + changed))
        if edit:
            return "Document changed."
        return "No monitored document setting change confirmed." if operation == "dialog_apply" and before else ""
    if operation == "character_format":
        keys = FONT_FACTS
    elif operation == "paragraph_format":
        keys = PARAGRAPH_FACTS
    elif operation == "style":
        keys = ("style", "outline", "list")
    else:
        keys = (operation,)
    if changed and operation in ("character_format", "paragraph_format"):
        return " ".join(v for v in changed if v in [facts.get(k) for k in keys]) or " ".join(facts[k] for k in keys if k in facts)
    return " ".join(facts[k] for k in keys if k in facts) or (
        operation.replace("_", " ").capitalize() + " state unavailable.")


class LatestWork:
    """A single worker, one replaceable queued job. Nobody waits on COM from a hook."""
    def __init__(self):
        self._lock = threading.Lock()
        self._pending = None
        self._running = False

    def offer(self, work, priority=0):
        with self._lock:
            if self._pending is not None and self._pending[0] > priority:
                return
            self._pending = (priority, work)
            if self._running:
                return
            self._running = True
            try:
                threading.Thread(target=self._run, name="kasa-word-feedback", daemon=True).start()
            except Exception:
                self._running = False
                self._pending = None

    def _run(self):
        while True:
            with self._lock:
                if self._pending is None:
                    self._running = False
                    return
                _, work = self._pending
                self._pending = None
            try:
                work()
            except Exception:
                pass
