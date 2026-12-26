"""The Reading Session Manager: where Say all stopped, so Continue Reading (Kasa+Ctrl+Alt+R) goes on from what
you last heard (senior engineering review, decision 1, 26 December).

A session records the program, the document, how it was read (browse mode item by item, or a document's text
sentence by sentence), the piece that was being read when Say all stopped, the words of that piece and of the one
before it (anchors), and why it stopped. The saved place is what you actually heard: Kasa moves its reading place
on only when the voice reports a piece finished, so the piece being read when you interrupted is read again from
its start (never skipped).

Continue Reading never moves your editing caret and is separate from Say all. Before it reads, the place is
checked against the document as it is now: by the anchor words near the saved index first, then by searching for
them; if the document changed so much that the place cannot be found safely, Kasa says "Previous reading position
unavailable." instead of jumping somewhere else. Pure logic, tested everywhere."""
from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field
from typing import List, Optional, Sequence

UNAVAILABLE = "Previous reading position unavailable."
ANCHOR = 80        # letters kept of the piece being read, and of the one before it
SEARCH_SPAN = 400  # how far from the saved index to look for the anchor in a changed document


def _norm(text: str) -> str:
    return " ".join((text or "").split()).casefold()


def anchor_of(text: str) -> str:
    return _norm(text)[:ANCHOR]


def fingerprint(text: str) -> str:
    """A short fingerprint of a document's start, to tell documents apart (never stored as text)."""
    return hashlib.sha1(_norm(text)[:400].encode("utf-8")).hexdigest()[:16]


@dataclass
class ReadingSession:
    app: str                 # the program (process name)
    document: str            # the document: browse buffer key, or editor element id + window
    mode: str                # "browse" (item by item) or "document" (sentences of the text)
    index: int               # the piece that was being read (read again from its start)
    anchor: str              # its first words
    before: str = ""         # the first words of the piece before it (nearby context)
    reason: str = ""         # why reading stopped: "key", "typing", "window", "stop"
    generation: str = ""     # document fingerprint when reading started (document mode)
    saved_at: float = field(default_factory=time.monotonic)
    valid: bool = True


def _matches(piece: str, anchor: str) -> bool:
    got = anchor_of(piece)
    return bool(anchor) and (got.startswith(anchor[:40]) or (anchor.startswith(got[:40]) and len(got) >= 20))


def resolve(session: ReadingSession, pieces: Sequence[str], span: int = SEARCH_SPAN) -> Optional[int]:
    """Where to continue in ``pieces`` (the document as it is now), or None if the place cannot be found safely.

    1. The saved index still holds the anchor (the usual case: nothing changed).
    2. Otherwise the nearest piece within SEARCH_SPAN holding the anchor, preferring one whose previous piece holds
       the context too (repeated paragraphs: the right copy).
    3. Otherwise None."""
    if not session.valid or not session.anchor:
        return None
    i = session.index
    if 0 <= i < len(pieces) and _matches(pieces[i], session.anchor):
        return i
    best = None
    for j in range(max(0, i - span), min(len(pieces), i + span + 1)):
        if not _matches(pieces[j], session.anchor):
            continue
        context = bool(session.before) and j > 0 and _matches(pieces[j - 1], session.before)
        score = (0 if context else 1, abs(j - i))
        if best is None or score < best[0]:
            best = (score, j)
    return best[1] if best else None


class ReadingSessions:
    """The last interrupted Say all, one per program and document (the newest is the one Continue Reading uses)."""

    def __init__(self, keep: int = 8) -> None:
        self._sessions: List[ReadingSession] = []
        self.keep = keep

    def save(self, session: ReadingSession) -> None:
        self._sessions = [s for s in self._sessions if (s.app, s.document) != (session.app, session.document)]
        self._sessions.append(session)
        del self._sessions[:-self.keep]

    def latest(self, app: str = "", document: str = "") -> Optional[ReadingSession]:
        for s in reversed(self._sessions):
            if (not app or s.app == app) and (not document or s.document == document):
                return s
        return None

    def forget(self, session: ReadingSession) -> None:
        self._sessions = [s for s in self._sessions if s is not session]


class Tracker:
    """Follows one Say all: ``reading(i, pieces)`` before each piece is spoken, ``heard(i)`` once the voice says it
    finished. ``stopped(reason)`` turns it into a session (or None when it read to the end)."""

    def __init__(self, app: str, document: str, mode: str, generation: str = "") -> None:
        self.app, self.document, self.mode, self.generation = app, document, mode, generation
        self.index: Optional[int] = None
        self.text = ""
        self.previous = ""
        self.finished = False

    def reading(self, index: int, text: str, previous: str = "") -> None:
        self.index, self.text, self.previous = index, text, previous

    def heard(self, index: int) -> None:
        if index == self.index:
            self.previous = self.text

    def done(self) -> None:
        self.finished = True

    def stopped(self, reason: str) -> Optional[ReadingSession]:
        if self.finished or self.index is None or not self.text.strip():
            return None
        return ReadingSession(self.app, self.document, self.mode, self.index, anchor_of(self.text),
                              anchor_of(self.previous), reason, self.generation)
