"""The WhatsApp Message Expansion Controller (senior review, Batch 2 fix 1): what Kasa knows about each long
message's Read more, so a message is never treated as opened just because its button was pressed, never opened
twice at once, and an expansion that fails is said plainly.

States, per message (by its key: runtime id, or the start of its text when WhatsApp rebuilds it):

    unknown → collapsed → requested → waiting → expanded
                                    ↘         ↘ failed (said: "Message is partially displayed. Unable to expand.")
    any → gone (the message was rebuilt or removed; Kasa finds it again by its text)

"expanded" needs proof: the text grew and no longer ends with Read more. Pure logic, tested everywhere."""
from __future__ import annotations

import re

import time
from typing import Dict, List, Optional, Tuple

UNKNOWN, COLLAPSED, REQUESTED, WAITING, EXPANDED, FAILED, GONE = (
    "unknown", "collapsed", "requested", "waiting", "expanded", "failed", "gone")
PENDING = (REQUESTED, WAITING)
FAILED_WORDS = "Message is partially displayed. Unable to expand."
PENDING_LIMIT_S = 8.0  # a request older than this is no longer pending (WhatsApp never answered)
MAX_ATTEMPTS = 3       # presses of one message's Read more within ATTEMPT_WINDOW_S: never endless attempts
ATTEMPT_WINDOW_S = 120.0


def _norm(text: str) -> str:
    return " ".join((text or "").split())


_WORD = re.compile(r"\w+", re.UNICODE)
_TIME = re.compile(r"\b[0-2]?\d:[0-5]\d(?:\s*[ap]\.?m\.?)?", re.IGNORECASE)
_STATUS = re.compile(r"\b(?:read|delivered|sent|seen|pending|edited)\s*$", re.IGNORECASE)
_SENDER = re.compile(r"^\s*(?:message from\s+)?[^:.!?\n]{1,40}:\s+", re.IGNORECASE)
_READ_MORE = re.compile(r"(?:\u2026|\.\.\.)?\s*\bread more\b", re.IGNORECASE)


def content_words(label: str) -> List[str]:
    """The message's own words, without what WhatsApp adds around them: the sender label at the start, the
    "Read more" control, the time and delivery ticks at the end. Only those exact patterns are taken off, so a
    word of the message itself is never dropped (third senior review)."""
    from .chat_rows import strip_ui_tail
    text = strip_ui_tail((label or "").replace("\ufffc", " "))
    text = _SENDER.sub("", text, count=1)
    text = _READ_MORE.sub(" ", text)
    text = text.rstrip()
    for _ in range(3):  # "10:42 PM Delivered" and the like, only at the very end
        new = _STATUS.sub("", text).rstrip(" ,.")
        new = re.sub(_TIME.pattern + r"\s*$", "", new, flags=re.IGNORECASE).rstrip(" ,.")
        if new == text:
            break
        text = new
    return [w.casefold() for w in _WORD.findall(text)]


def _find(seq: List[str], words: List[str], start: int = 0) -> int:
    k = len(seq)
    for i in range(start, len(words) - k + 1):
        if words[i:i + k] == seq:
            return i
    return -1


def verify_expansion(before: str, after: str) -> str:
    """Is ``after`` this message, opened? Ordered anchors, not word overlap (third senior review): three stretches
    of 24 letters from the start, the middle and the end of the cut message must appear in the opened text, in that
    order. Letters only, so line breaks WhatsApp leaves out of one of the two ("word" + "word" run together),
    punctuation and emoji never decide. "same": two or more anchors in order. "other": none anywhere. "unsure":
    one, or too little to judge. An unsure answer keeps the text: throwing a real expansion away loses the message
    (owner, 27 December)."""
    cut = "".join(content_words(before))
    cut = cut[:-6] if len(cut) > 60 else cut  # the last word may be cut in the middle
    opened = "".join(content_words(after))
    n = 24
    if len(cut) < 2 * n or not opened:
        return "unsure"
    mid = len(cut) // 2 - n // 2
    anchors = [cut[:n], cut[mid:mid + n], cut[-n:]]
    found, at = 0, 0
    for anchor in anchors:
        i = opened.find(anchor, at)
        if i >= 0:
            found += 1
            at = i + n
    if found >= 2:
        return "same"
    if not any(a in opened for a in anchors):
        return "other"
    return "unsure"


def anchor_hits(before: str, after: str) -> int:
    """How many of the three anchors are found (for the log: counts only, never text)."""
    cut = "".join(content_words(before))
    cut = cut[:-6] if len(cut) > 60 else cut
    opened = "".join(content_words(after))
    n, mid = 24, len(cut) // 2 - 12
    return sum(1 for a in (cut[:n], cut[mid:mid + n], cut[-n:]) if a and a in opened)


def _other_message(before: str, after: str) -> bool:
    return verify_expansion(before, after) == "other"


class ExpansionController:
    def __init__(self, clock=time.monotonic) -> None:
        self._state: Dict[str, Tuple[str, float, int]] = {}  # key -> (state, since, length seen)
        self._clock = clock
        self.history: List[Tuple[str, str]] = []  # (key, state) transitions, for the log and tests
        self._attempts: Dict[str, List[float]] = {}

    def _set(self, key: str, state: str, length: int = 0) -> None:
        old = self._state.get(key)
        self._state[key] = (state, self._clock(), max(length, old[2] if old else 0))
        self.history.append((key, state))
        del self.history[:-200]

    def state(self, key: str) -> str:
        entry = self._state.get(key)
        if entry is None:
            return UNKNOWN
        if entry[0] in PENDING and self._clock() - entry[1] > PENDING_LIMIT_S:
            return FAILED
        return entry[0]

    def collapsed(self, key: str, text: str) -> None:
        if self.state(key) in (UNKNOWN, GONE):
            self._set(key, COLLAPSED, len(_norm(text)))

    def begin(self, key: str, text: str) -> bool:
        """Kasa is about to press Read more. False when an expansion of this message is already pending: no second
        press for the same request. (A message shown with Read more again after being open, as WhatsApp does when it
        rebuilds a chat, may be opened again.)"""
        if self.state(key) in PENDING:
            return False
        now = self._clock()
        recent = [t for t in self._attempts.get(key, []) if now - t < ATTEMPT_WINDOW_S]
        if len(recent) >= MAX_ATTEMPTS:
            self._attempts[key] = recent
            return False  # tried enough: no endless presses (second senior review, item 4)
        self._attempts[key] = recent + [now]
        self._set(key, REQUESTED, len(_norm(text)))
        return True

    def cancel(self, key: str) -> None:
        """You pressed a key, left the window or the conversation while it was opening: the request is dropped
        (not failed, not expanded), so it may be asked again later."""
        if self.state(key) in PENDING:
            self._set(key, COLLAPSED)

    def cancel_all(self) -> None:
        """Another conversation: nothing pending belongs to it."""
        for key in [k for k in self._state if self.state(k) in PENDING]:
            self._set(key, COLLAPSED)

    def waiting(self, key: str) -> None:
        if self.state(key) == REQUESTED:
            self._set(key, WAITING)

    def result(self, key: str, before: str, after: Optional[str], still_has_read_more: bool) -> str:
        """What the expansion achieved. Expanded only with proof: longer text that no longer offers Read more."""
        grew = after is not None and len(_norm(after)) > len(_norm(before)) + 10
        if grew and _other_message(before, after):
            # Text from somewhere else (WhatsApp rebuilt the list, another message took its place): stale.
            self._set(key, GONE)
            return GONE
        if grew and not still_has_read_more:
            self._set(key, EXPANDED, len(_norm(after)))
            return EXPANDED
        if grew:  # WhatsApp opens very long messages in stages: more to come
            self._set(key, COLLAPSED, len(_norm(after)))
            return COLLAPSED
        self._set(key, FAILED, len(_norm(before)))
        return FAILED

    def gone(self, key: str) -> None:
        self._set(key, GONE)

    def is_complete(self, key: str) -> bool:
        """True only when the whole message is verified: "End of message" may be said only then."""
        return self.state(key) == EXPANDED

    def forget(self) -> None:
        self._state.clear()
        self._attempts.clear()
