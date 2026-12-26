"""Kasa's own words in Twi, for the Africa-TTS voices (owner's choice, 26 December: "Kasa's words in Twi; screen
text stays as written").

Kasa speaks a control as pieces joined by commas: "Save, button, Alt S", "Read notifications, check box,
checked", "Documents, list item, 3 of 12". Only a piece that is wholly one of Kasa's words is changed, so a file
name or a message that happens to contain "button" or "list" is read exactly as written.

The Twi here is a FIRST DRAFT by Kasa's developers, not checked by a native speaker yet. Where Twi has no settled
word, the English loan is written with Twi letters ("bɔtɔn"), the way people say it in Ghana. Every entry can be
corrected by ear in Kasa menu, Twi pronunciation review, "Kasa's words in Twi"; an approved correction always wins
over this table (stored as "ui:<english>" in twi_pronunciations.json, so it never changes screen text).
"""
from __future__ import annotations

import re
from typing import Dict, Iterable, List, Optional

#: English piece (lower case) -> Twi. Draft, to be approved by a native speaker.
TWI_UI: Dict[str, str] = {
    # what a control is
    "button": "bɔtɔn",
    "toggle button": "bɔtɔn a wobue na woto mu",
    "menu button": "mɛnu bɔtɔn",
    "split button": "bɔtɔn a ɛwɔ mmienu",
    "link": "linki",
    "visited link": "linki a woakɔ so dada",
    "heading": "asɛmti",
    "edit": "baabi a wokyerɛw",
    "edit box": "baabi a wokyerɛw",
    "text box": "baabi a wokyerɛw",
    "editable text": "baabi a wokyerɛw",
    "multi line": "nkyerɛwee pii",
    "password edit": "baabi a wokyerɛw ahintasɛm",
    "check box": "adaka a wopaw",
    "checkbox": "adaka a wopaw",
    "radio button": "bɔtɔn a wopaw baako",
    "combo box": "nneɛma a wopaw mu baako",
    "list": "nhyehyɛe",
    "list item": "nhyehyɛe mu adeɛ",
    "menu": "mɛnu",
    "menu bar": "mɛnu dua",
    "menu item": "mɛnu mu adeɛ",
    "sub menu": "mɛnu ketewa",
    "submenu": "mɛnu ketewa",
    "tab control": "tabs",
    "window": "mfɛnsere",
    "dialog": "asɛmmisa adaka",
    "dialogue": "asɛmmisa adaka",
    "document": "krataa",
    "table": "pon",
    "row": "nnidisoɔ",
    "column": "dua",
    "cell": "ahinanan",
    "graphic": "mfoni",
    "image": "mfoni",
    "picture": "mfoni",
    "tree view": "nnua nhyehyɛe",
    "tree view item": "nnua nhyehyɛe mu adeɛ",
    "slider": "adeɛ a woka no kɔ ne ba",
    "progress bar": "dwumadie nkɔsoɔ",
    "status bar": "tebea dua",
    "tool bar": "nnwinnade dua",
    "toolbar": "nnwinnade dua",
    "group": "kuo",
    "region": "mantam",
    "landmark": "agyiraeɛ",
    "navigation": "akwankyerɛ",
    "main": "titire",
    "banner": "atifi",
    "alert": "kɔkɔbɔ",
    "notification": "amanneɛbɔ",
    "terminal": "tɛminal",
    "spin button": "nɔma bɔtɔn",
    # states
    "checked": "wɔapaw",
    "not checked": "wɔmpawee",
    "half checked": "wɔapaw fa",
    "selected": "wɔapaw",
    "not selected": "wɔmpawee",
    "pressed": "wɔamia",
    "not pressed": "wɔnmiaa",
    "expanded": "abue",
    "collapsed": "ato mu",
    "unavailable": "ɛnyɛ adwuma seesei",
    "dimmed": "ɛnyɛ adwuma seesei",
    "read only": "wokenkan nko ara",
    "required": "ɛho hia",
    "invalid entry": "ɛnteɛ",
    "busy": "ɛreyɛ adwuma",
    "has pop up": "ɛwɔ deɛ ɛbɛbue",
    "clickable": "wobɛtumi aklik",
    "blank": "hwee nni hɔ",
    "current page": "krataafa a ɛwɔ hɔ seesei",
    # Kasa's own short sayings
    "kasa ready": "Kasa ayɛ krado",
    "top": "soro koraa",
    "bottom": "ase koraa",
    "top of page": "krataafa no soro koraa",
    "bottom of page": "krataafa no ase koraa",
    "browse mode": "kenkan tebea",
    "focus mode": "kyerɛw tebea",
    "new message": "nkra foforɔ",
    "settings applied": "wɔde nsakraeɛ no ayɛ adwuma",
    "canceled": "wɔagyae",
    "cancelled": "wɔagyae",
    "copied": "wɔafa ho mfonini",
    "pasted": "wɔde ato hɔ",
    "deleted": "wɔapopa",
    "saved": "wɔakora so",
    "loading": "ɛreba",
    "star": "nsoromma",
}

_N = r"(\d+)"
#: Pieces with numbers: "3 of 12", "12 items", "heading level 2", "level 2".
_PATTERNS = (
    (re.compile(rf"^{_N} of {_N}$"), lambda m: f"{m.group(1)} wɔ {m.group(2)} mu"),
    (re.compile(rf"^{_N} items?$"), lambda m: f"nneɛma {m.group(1)}"),
    (re.compile(rf"^heading level {_N}$"), lambda m: f"asɛmti, gyinabea {m.group(1)}"),
    (re.compile(rf"^level {_N}$"), lambda m: f"gyinabea {m.group(1)}"),
    (re.compile(rf"^list with {_N} items?$"), lambda m: f"nhyehyɛe a nneɛma {m.group(1)} wɔ mu"),
    (re.compile(rf"^row {_N}$"), lambda m: f"nnidisoɔ {m.group(1)}"),
    (re.compile(rf"^column {_N}$"), lambda m: f"dua {m.group(1)}"),
)

_PIECE = re.compile(r"(,\s*|\.\s+|\n+)")


def ui_key(english: str) -> str:
    return "ui:" + " ".join(english.casefold().split())


def twi_for(piece: str, fixes: Optional[Dict[str, str]] = None) -> Optional[str]:
    """The Twi for one whole piece of an announcement, or None to leave it as written."""
    low = " ".join(piece.casefold().split()).rstrip(".!")
    if not low:
        return None
    if fixes:
        fix = fixes.get(ui_key(low))
        if fix:
            return fix
    if low in TWI_UI:
        return TWI_UI[low]
    for pattern, make in _PATTERNS:
        m = pattern.match(low)
        if m:
            return make(m)
    return None


def translate(text: str, fixes: Optional[Dict[str, str]] = None) -> str:
    """Kasa's own words in ``text`` to Twi, piece by piece; everything else unchanged."""
    if not text:
        return text
    parts = _PIECE.split(text)
    out: List[str] = []
    for i, part in enumerate(parts):
        if i % 2 == 1:  # a separator
            out.append(part)
            continue
        lead = len(part) - len(part.lstrip())
        core = part.strip()
        twi = twi_for(core, fixes)
        if twi is not None:
            end = core[-1] if core[-1:] in ".!" else ""
            out.append(part[:lead] + twi + end)
        else:
            out.append(part)
    return "".join(out)


def twi_words(table: Iterable[str] = ()) -> set:
    """Every Twi word this table can produce, so KTPE always reads them as Twi."""
    words = set()
    for value in list(TWI_UI.values()) + list(table):
        words.update(w.casefold() for w in re.findall(r"[^\W\d_]+", value))
    return words
