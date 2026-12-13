"""Find the new lines between two snapshots of a screen or terminal (platform independent).

Used for:
  * classic consoles (ConHost), which only say "text changed" — Kasa compares visible text;
  * programs that expose no text at all (PuTTY, Git Bash/mintty, 3270 emulators, remote desktop),
    where Kasa compares OCR snapshots.
"""

from __future__ import annotations

import difflib
from typing import List, Optional


def _norm(lines: List[str]) -> List[str]:
    return [ln.rstrip() for ln in lines]


def new_lines(old: List[str], new: List[str], typed_line: Optional[str] = None, limit: Optional[int] = 15) -> List[str]:
    """Lines that appeared or changed in ``new``. Scrolling is handled: when the old screen's bottom
    reappears higher up, only what follows it counts as new. Blank lines and the line the user is
    typing (already echoed) are dropped."""
    old_n, new_n = _norm(old), _norm(new)
    if old_n == new_n:
        return []
    # Prefer the last matching row, nearest the input area, so identical output
    # above the caret can still be reviewed.
    typed = (typed_line or "").strip()
    active_line = next((i for i in range(len(new_n) - 1, -1, -1) if new_n[i].strip() == typed), -1) if typed else -1
    added: List[str] = []
    matcher = difflib.SequenceMatcher(a=old_n, b=new_n, autojunk=False)
    for tag, _i1, _i2, j1, j2 in matcher.get_opcodes():
        if tag in ("insert", "replace"):
            added.extend(new[index] for index in range(j1, j2) if index != active_line and new_n[index].strip())
    return preview_lines(added, limit) if limit is not None else added


def preview_lines(lines: List[str], limit: int) -> List[str]:
    """Keep live speech short while leaving all source lines available for review."""
    if len(lines) > limit:
        return [f"{len(lines)} new lines. Last lines:"] + (lines[-limit:] if limit else [])
    return lines


def _looks_like_prompt(line: str) -> bool:
    s = line.rstrip()
    return bool(s) and (s.endswith(">") or s.endswith("$") or s.endswith("#")) and len(s) < 160


def split_lines(text: Optional[str]) -> List[str]:
    if not text:
        return []
    return text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
