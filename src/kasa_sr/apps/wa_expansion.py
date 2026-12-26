"""The WhatsApp Message Expansion Controller (senior review, Batch 2 fix 1): what Kasa knows about each long
message's Read more, so a message is never treated as opened just because its button was pressed, never opened
twice at once, and an expansion that fails is said plainly.

States, per message (by its key: runtime id, or the start of its text when WhatsApp rebuilds it):

    unknown → collapsed → requested → waiting → expanded
                                    ↘         ↘ failed (said: "Message is partially displayed. Unable to expand.")
    any → gone (the message was rebuilt or removed; Kasa finds it again by its text)

"expanded" needs proof: the text grew and no longer ends with Read more. Pure logic, tested everywhere."""
from __future__ import annotations

import time
from typing import Dict, List, Optional, Tuple

UNKNOWN, COLLAPSED, REQUESTED, WAITING, EXPANDED, FAILED, GONE = (
    "unknown", "collapsed", "requested", "waiting", "expanded", "failed", "gone")
PENDING = (REQUESTED, WAITING)
FAILED_WORDS = "Message is partially displayed. Unable to expand."
PENDING_LIMIT_S = 8.0  # a request older than this is no longer pending (WhatsApp never answered)


def _norm(text: str) -> str:
    return " ".join((text or "").split())


class ExpansionController:
    def __init__(self, clock=time.monotonic) -> None:
        self._state: Dict[str, Tuple[str, float, int]] = {}  # key -> (state, since, length seen)
        self._clock = clock
        self.history: List[Tuple[str, str]] = []  # (key, state) transitions, for the log and tests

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
        self._set(key, REQUESTED, len(_norm(text)))
        return True

    def waiting(self, key: str) -> None:
        if self.state(key) == REQUESTED:
            self._set(key, WAITING)

    def result(self, key: str, before: str, after: Optional[str], still_has_read_more: bool) -> str:
        """What the expansion achieved. Expanded only with proof: longer text that no longer offers Read more."""
        grew = after is not None and len(_norm(after)) > len(_norm(before)) + 10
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
