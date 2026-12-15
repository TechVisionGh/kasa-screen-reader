"""Speak emoji the way people say them: "face with tears of joy", "thumbs up, medium dark skin tone",
"Ghana flag", "family man woman girl", and "3 red heart" for a row of the same one.

The names are the Unicode CLDR short names (emoji_names.json, made by scripts/make_emoji_names.py), so whole
sequences are read as one: skin tones, families and couples joined with zero-width joiners, flags and keycaps.
Without this they came out letter by letter ("regional indicator symbol letter g ...") or as old names
("heavy black heart").
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple

_NAMES: Optional[Dict[str, str]] = None
_LONGEST = 1


def names() -> Dict[str, str]:
    global _NAMES, _LONGEST
    if _NAMES is None:
        try:
            data = json.loads((Path(__file__).with_name("emoji_names.json")).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        # Leave the few symbols every voice already says well (copyright, registered) to the voice.
        _NAMES = {k: v for k, v in data.items() if not (len(k) == 1 and ord(k) < 0x2000)}
        _LONGEST = max((len(k) for k in _NAMES), default=1)
    return _NAMES


def _could_start(ch: str, nxt: str) -> bool:
    o = ord(ch)
    return o >= 0x2000 or (ch in "#*0123456789" and nxt in ("️", "⃣"))


def tokens(text: str) -> List[Tuple[bool, str]]:
    """Split text into (is_emoji, piece); for emoji the piece is its spoken name."""
    table = names()
    out: List[Tuple[bool, str]] = []
    plain: List[str] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if _could_start(ch, text[i + 1] if i + 1 < n else ""):
            for size in range(min(_LONGEST, n - i), 0, -1):
                name = table.get(text[i:i + size])
                if name:
                    if plain:
                        out.append((False, "".join(plain)))
                        plain = []
                    out.append((True, name))
                    i += size
                    while i < n and text[i] in "️︎":  # stray presentation selectors
                        i += 1
                    break
            else:
                plain.append(ch)
                i += 1
        else:
            plain.append(ch)
            i += 1
    if plain:
        out.append((False, "".join(plain)))
    return out


_SKIN = __import__("re").compile(r",\s*(?:light|medium-light|medium|medium-dark|dark|medium light|medium dark)"
                                 r"(?:\s+skin\s+tone)?(?=,|$)", __import__("re").IGNORECASE)
MAX_KINDS_IN_A_ROW = 3  # a row of many different emoji: the first three kinds, then how many more


def _short(name: str) -> str:
    """'folded hands, medium dark skin tone' -> 'folded hands': the tone adds words, not meaning, in a message."""
    return _SKIN.sub("", name).strip(" ,")


def speak_emoji(text: str, on: bool = True) -> str:
    """Replace emoji with their names (on) or remove them (off). Text without emoji comes back unchanged.
    A row of emoji is read counted: "😊😊😊😊" is "4 smiling face with smiling eyes", "😂🤣😂🤣" is
    "2 face with tears of joy, 2 rolling on the floor laughing", and a long mixed row names its first three
    kinds and says how many more (15 December: announcements full of emoji were read one by one)."""
    if not text or all(ord(c) < 0x2000 for c in text):
        return text
    parts = tokens(text)
    if not any(is_emoji for is_emoji, _ in parts):
        return text
    out: List[str] = []
    k = 0
    while k < len(parts):
        is_emoji, piece = parts[k]
        if not is_emoji:
            out.append(piece)
            k += 1
            continue
        run: List[str] = [_short(piece)]  # emoji in a row, with or without spaces between
        j = k + 1
        while j < len(parts):
            if parts[j][0]:
                run.append(_short(parts[j][1]))
                j += 1
            elif j + 1 < len(parts) and not parts[j][1].strip() and parts[j + 1][0]:
                j += 1
            else:
                break
        if on:
            counts: Dict[str, int] = {}
            for name in run:
                counts[name] = counts.get(name, 0) + 1
            kinds = list(counts.items())
            said = [f"{n} {name}" if n > 1 else name for name, n in kinds[:MAX_KINDS_IN_A_ROW]]
            rest = sum(n for _, n in kinds[MAX_KINDS_IN_A_ROW:])
            if rest:
                said.append(f"and {rest} more emoji")
            out.append(" " + ", ".join(said) + ", ")
        k = j
    spoken = "".join(out)
    spoken = " ".join(spoken.split())
    return spoken.strip(" ,") if spoken.strip(" ,") else ""
