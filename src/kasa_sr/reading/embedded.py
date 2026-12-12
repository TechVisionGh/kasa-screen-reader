"""Pictures, charts and other objects inside document text (Word, WordPad, Outlook, Google Docs, rich editors).

A document line that holds only a picture comes back from the program as an "object" character (U+FFFC, or
character 1 in Word), which used to be read as "blank". Kasa puts the object back in words: "graphic, A dog on
a beach" from the picture's alternative text, or "graphic" and then a description when it has none.
"""
from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

OBJECT_CHARS = "￼\x01"
KINDS = {50006: "graphic", 50041: "chart", 50025: "object", 50033: "object"}  # Image, Chart, Custom, Pane


def has_objects(text: Optional[str]) -> bool:
    return bool(text) and any(c in OBJECT_CHARS for c in text)


def phrase(name: str, kind: str = "graphic") -> str:
    name = " ".join((name or "").split())
    return f"{kind}, {name}" if name else kind


def merge(text: Optional[str], objects: Sequence[Tuple[str, str]]) -> Optional[str]:
    """Put each object (name, kind) in place of its object character, in order. Objects with no character in
    the text (pictures floating over the page) are added at the end of the line."""
    if text is None:
        return None
    out: List[str] = []
    k = 0
    for ch in text:
        if ch in OBJECT_CHARS:
            if k < len(objects):
                out.append(f" {phrase(*objects[k])}, ")
                k += 1
            else:
                out.append(" graphic, ")
        else:
            out.append(ch)
    rest = [phrase(*o) for o in objects[k:]]
    line = "".join(out)
    if rest:
        tail = line.rstrip("\r\n")
        line = (tail + (", " if tail.strip() else "") + ", ".join(rest)) + line[len(tail):]
    cleaned = " ".join(line.replace(" ,", ",").split())
    return cleaned.strip(" ,") + ("\r" if text.endswith(("\r", "\n")) else "") if cleaned.strip(" ,") else line
