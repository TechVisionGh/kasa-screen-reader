"""Read-only spoken feedback after native Word shortcuts.

No document text is collected. Word owns the edit; Kasa never toggles anything.
An unavailable/mixed value is not treated as False.
"""
from __future__ import annotations

from .office_com import _get_active, office_window_matches

SHORTCUTS = {
    "ctrl+b": "bold", "ctrl+i": "italic", "ctrl+u": "underline",
    "ctrl+shift+d": "double_underline", "ctrl+shift+w": "word_underline",
    "ctrl+l": "align", "ctrl+e": "align", "ctrl+r": "align", "ctrl+j": "align",
    "ctrl+1": "spacing", "ctrl+2": "spacing", "ctrl+5": "spacing",
    "ctrl+shift+l": "list", "ctrl+space": "character_format",
    "ctrl+q": "paragraph_format", "ctrl+shift+.": "font_size",
    "ctrl+shift+,": "font_size", "ctrl+]": "font_size", "ctrl+[": "font_size",
    "ctrl+s": "save", "ctrl+z": "undo", "ctrl+y": "redo", "ctrl+shift+z": "character_format",
}

def _toggle(value, name):
    return { -1: name + " on.", 0: name + " off.",
             9999999: name + " mixed." }.get(value, "")


def _underline(value):
    if value == 9999999:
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
    return f"Font size {value:g} points." if isinstance(value, (int, float)) and 0 < value <= 1638 else ""


def _alignment(value):
    return {0: "Aligned left.", 1: "Centered.", 2: "Aligned right.",
            3: "Justified.", 9999999: "Mixed paragraph alignment."}.get(value, "")


def _spacing(value, points=None):
    result = {0: "Single line spacing.", 1: "One and a half line spacing.",
              2: "Double line spacing.", 9999999: "Mixed line spacing."}.get(value)
    if result:
        return result
    if value in (3, 4, 5) and isinstance(points, (int, float)) and 0 < points < 9999999:
        return f"Line spacing {points:g} points."
    return ""


def word_feedback(operation, hwnd, *, valid=lambda: True, get_app=None):
    """Observe the resulting state. A shortcut alone never proves it succeeded."""
    try:
        if not valid():
            return ""
        app = (get_app or (lambda: _get_active("Word.Application")))()
        if not office_window_matches(app, hwnd):
            return ""
        selection = app.Selection
        if operation in ("bold", "italic"):
            words = _toggle(getattr(selection.Font, operation.title()), operation.title())
        elif operation in ("underline", "double_underline", "word_underline"):
            words = _underline(selection.Font.Underline)
        elif operation == "align":
            words = _alignment(selection.ParagraphFormat.Alignment)
        elif operation == "spacing":
            paragraph = selection.ParagraphFormat
            rule = paragraph.LineSpacingRule
            words = _spacing(rule, paragraph.LineSpacing if rule in (3, 4, 5) else None)
        elif operation == "font_size":
            value = selection.Font.Size
            words = "Mixed font sizes." if value == 9999999 else _size(value)
        elif operation == "list":
            value = selection.Range.ListFormat.ListType
            words = {0: "Not in a list.", 1: "Numbered list field.", 2: "Bulleted list.",
                     3: "Numbered list.", 4: "Outline numbered list.", 5: "List formatting mixed.",
                     6: "Picture bulleted list."}.get(value, "")
        elif operation == "character_format":
            font = selection.Font
            words = " ".join(filter(None, (_toggle(font.Bold, "Bold"), _toggle(font.Italic, "Italic"),
                                            _underline(font.Underline), _size(font.Size))))
        elif operation == "paragraph_format":
            paragraph = selection.ParagraphFormat
            words = _alignment(paragraph.Alignment)
        elif operation == "save":
            words = "Document is saved." if app.ActiveDocument.Saved and app.ActiveDocument.Path else "Save not confirmed."
        elif operation in ("undo", "redo"):
            # The post-key undo stack alone cannot prove that this key changed the document.
            # Speak available history, not an invented successful edit or a false "nothing changed".
            opposite = "Redo" if operation == "undo" else "Undo"
            try:
                enabled = app.CommandBars.GetEnabledMso(opposite)
            except Exception:
                enabled = False
            words = f"{operation.title()} requested. Result not confirmed."
            if enabled:
                words += f" {opposite} available."
        else:
            return ""
        return words if valid() and office_window_matches(app, hwnd) else ""
    except Exception:
        return ""
