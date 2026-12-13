"""The speech dictionary file (speech-dictionary.txt): one "word = how to say it" per line.

Teaching Kasa a word with Kasa+Shift+D writes here, so the word sounds the same in every voice, Eloquence
included, and survives updates. A word taught again replaces its old line instead of adding a second one."""
from __future__ import annotations

from pathlib import Path
from typing import Dict

HEADER = (
    "# Kasa speech dictionary for every voice.\n"
    "# One entry per line:   word = how to say it\n"
    "# Example:              Kwabenya = Kwahbenyah\n"
    "# Kasa+Shift+D teaches a word with a few questions; you can also edit this file and save it.\n"
)


def clean(text: str) -> str:
    return " ".join((text or "").replace("=", " ").replace("#", " ").split())


def read_entries(path: Path) -> Dict[str, str]:
    entries: Dict[str, str] = {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return entries
    for line in lines:
        if line.strip().startswith("#") or "=" not in line:
            continue
        word, say = (part.strip() for part in line.split("=", 1))
        if word and say:
            entries[word] = say
    return entries


def teach(path: Path, word: str, say: str) -> bool:
    """Save one word. Returns False when either part is empty after cleaning."""
    word, say = clean(word), clean(say)
    if not word or not say:
        return False
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        lines = HEADER.rstrip("\n").splitlines()
    kept = [ln for ln in lines
            if ln.strip().startswith("#") or "=" not in ln or ln.split("=", 1)[0].strip().lower() != word.lower()]
    kept.append(f"{word} = {say}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(kept) + "\n", encoding="utf-8")
    return True
