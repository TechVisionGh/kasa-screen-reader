"""Pictures that are text: scanned pages, photos of documents, screenshots of messages.

For these, the words themselves are read (all of them, in order), not a short description, as NVDA's and
JAWS's OCR do. A picture counts as text when recognition finds a few real lines of words."""
from __future__ import annotations

import re
from typing import List

WORD = re.compile(r"[A-Za-z\u00C0-\u024F]{2,}")


def is_text_picture(lines: List[str]) -> bool:
    words = sum(len(WORD.findall(ln or "")) for ln in lines)
    real_lines = sum(1 for ln in lines if len(WORD.findall(ln or "")) >= 2)
    return words >= 8 and real_lines >= 2


def page_text(lines: List[str], limit: int = 4000) -> str:
    """The recognised lines as one passage, keeping each line's end as a short pause."""
    kept = [" ".join(ln.split()) for ln in lines if ln and ln.strip()]
    text = ". ".join(k.rstrip(".") for k in kept)
    return ("Text in picture: " + text)[:limit]
