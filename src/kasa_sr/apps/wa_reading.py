"""WhatsApp message reading sessions, message identity and boundary states (second senior review, 26 December).

Pure logic, tested everywhere; the Windows runtime feeds it.

**Message identity.** WhatsApp rebuilds a message when Read more opens it, and its UI Automation runtime id then
changes, so the runtime id is only a temporary hint. A message is recognised by several things together: the
conversation (title and Kasa's chat generation), the sender and time WhatsApp puts in the label, whether it is
incoming, a fingerprint of how it starts, its first and last words, and its neighbours. Kasa never takes the first
of several matches: when two candidates match equally well the position is unavailable and Kasa says so.

**Reading session.** For a long message Kasa records which sentence you last heard (Eloquence reports a sentence as
heard only once the sound card has played it). After Read more the place is mapped into the full text by the
sentences heard, checked by their words. Continue Reading (Kasa+Ctrl+Alt+R) reads on from the last heard sentence
without moving focus or the caret.

**Boundaries.** A boundary is said only when it is verified. A collapsed message is never complete; a missing
neighbour, an expired request or a part that could not be read never proves a boundary; Kasa never says
"Beginning of conversation" without evidence that nothing older exists."""
from __future__ import annotations

import hashlib
import re
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional, Sequence, Tuple

from .chat_rows import MESSAGE_TIME, USAGE_HINT

UNAVAILABLE = "Previous reading position unavailable."
AMBIGUOUS = "Message position unavailable."
_EDGE = 60  # letters kept of a message's start and end


def _norm(text: str) -> str:
    return " ".join((text or "").replace("\u2026", " ").split()).casefold()


def _body(label: str) -> str:
    """The message words without WhatsApp's 'Read more' and time/status tail."""
    text = _norm(USAGE_HINT.sub("", label or ""))
    text = re.sub(r"\bread more\b", " ", text)
    text = re.sub(r"\s*\b[0-2]?\d:[0-5]\d\s*$", "", text)  # WhatsApp's time at the end of the label
    return " ".join(text.split())


_LEAD = re.compile(r"^(?:(?:[0-2]?\d:[0-5]\d|[^:,.!?]{1,40})[:,]\s+){1,3}")


def _core(text: str) -> str:
    """A sentence without the "Ama, 10:42," Kasa or WhatsApp puts before the first one."""
    return _LEAD.sub("", text)


def fingerprint(text: str) -> str:
    """A short hash of how a message starts: the start never changes when Read more opens the rest."""
    core = _core(_body(text))
    return hashlib.sha1(core[:80].encode("utf-8")).hexdigest()[:12] if core else ""


@dataclass(frozen=True)
class MessageIdentity:
    conversation: str = ""     # chat title
    generation: int = 0        # Kasa's chat generation (changes when you open another chat)
    runtime_id: str = ""       # temporary: WhatsApp rebuilds messages
    sender: str = ""
    timestamp: str = ""
    incoming: Optional[bool] = None
    fingerprint: str = ""
    prefix: str = ""
    suffix: str = ""
    before: str = ""           # fingerprint of the message above
    after: str = ""            # fingerprint of the message below
    collapsed: bool = False    # still shows Read more (never a complete message)


def _sender_and_time(label: str) -> Tuple[str, str]:
    """WhatsApp labels end with the time (and often start with the sender). Sender is the words before a colon."""
    times = MESSAGE_TIME.findall(label or "")
    timestamp = times[-1] if times else ""
    head = (label or "").split(":", 1)[0] if ":" in (label or "")[:40] and not MESSAGE_TIME.match(label or "") else ""
    sender = head.strip() if head and len(head) <= 40 and not MESSAGE_TIME.search(head) else ""
    return sender, timestamp


def identity_of(label: str, conversation: str = "", generation: int = 0, runtime_id: str = "",
                incoming: Optional[bool] = None, before_label: str = "", after_label: str = "") -> MessageIdentity:
    body = _body(label)
    sender, timestamp = _sender_and_time(label)
    collapsed = "read more" in _norm(label) or (label or "").rstrip().endswith("\u2026")
    return MessageIdentity(conversation, generation, runtime_id, sender.casefold(), timestamp, incoming,
                           fingerprint(label), body[:_EDGE], "" if collapsed else body[-_EDGE:],
                           fingerprint(before_label), fingerprint(after_label), collapsed)


def score(saved: MessageIdentity, candidate: MessageIdentity) -> int:
    """How well ``candidate`` matches ``saved``; -1 means it cannot be the same message."""
    if saved.conversation and candidate.conversation and saved.conversation != candidate.conversation:
        return -1
    if saved.generation and candidate.generation and saved.generation != candidate.generation:
        return -1
    if saved.fingerprint != candidate.fingerprint or not saved.fingerprint:
        return -1  # the start of a message never changes, also when Read more opens it
    if saved.timestamp and candidate.timestamp and saved.timestamp != candidate.timestamp:
        return -1
    if saved.sender and candidate.sender and saved.sender != candidate.sender:
        return -1
    if saved.incoming is not None and candidate.incoming is not None and saved.incoming != candidate.incoming:
        return -1
    points = 4  # fingerprint
    points += 1 if saved.timestamp and saved.timestamp == candidate.timestamp else 0
    points += 1 if saved.sender and saved.sender == candidate.sender else 0
    points += 2 if saved.before and saved.before == candidate.before else 0
    points += 2 if saved.after and saved.after == candidate.after else 0
    points += 1 if saved.suffix and candidate.suffix and saved.suffix == candidate.suffix else 0
    points += 1 if saved.runtime_id and saved.runtime_id == candidate.runtime_id else 0
    return points


def find_message(saved: MessageIdentity, candidates: Sequence[MessageIdentity]) -> Optional[int]:
    """The one candidate that is the saved message, or None when none or several match equally well."""
    scored = [(score(saved, c), i) for i, c in enumerate(candidates)]
    scored = [s for s in scored if s[0] >= 0]
    if not scored:
        return None
    scored.sort(reverse=True)
    if len(scored) > 1 and scored[0][0] == scored[1][0]:
        return None  # two equally good matches: never guess the first
    return scored[0][1]


@dataclass
class MessageSession:
    """Where you were in one long WhatsApp message."""
    identity: MessageIdentity
    sentences: List[str]           # what was being read (kept in memory only, never logged)
    heard: int = 0                 # sentences confirmed heard
    expanded: bool = False         # read from the full text (after Read more)
    reason: str = ""
    saved_at: float = field(default_factory=time.monotonic)

    @property
    def anchor(self) -> str:
        return _norm(self.sentences[self.heard])[:60] if 0 <= self.heard < len(self.sentences) else ""


def _same_sentence(old: str, new: str, cut: bool) -> bool:
    a, b = _body(old), _body(new)
    if not a or not b:
        return False
    if a == b:
        return True
    if len(_core(b)) >= 15 and _core(a) == _core(b):
        return True  # Kasa said who wrote it and when before the first sentence
    return cut and len(a) >= 12 and b.startswith(a.rstrip(". ")[:40])  # the sentence Read more cut off goes on


def map_position(session: MessageSession, sentences_now: Sequence[str]) -> Optional[int]:
    """Where to continue in the message as it is now (perhaps opened by Read more since): the sentence after the
    last one you heard, found by its words. None when it cannot be found, or is found more than once (a message
    that repeats a sentence: never guess) or there is nothing after it."""
    heard = session.heard
    if heard <= 0:
        return 0 if sentences_now else None
    if heard > len(session.sentences):
        return None
    last = session.sentences[heard - 1]
    cut = heard == len(session.sentences) and session.identity.collapsed
    places = [j for j, piece in enumerate(sentences_now) if _same_sentence(last, piece, cut)]
    if len(places) != 1:
        return None
    nxt = places[0] + 1
    return nxt if nxt < len(sentences_now) else None


class Boundary(str, Enum):
    MESSAGE_BEGIN = "message begin"
    MESSAGE_END = "message end"
    PARAGRAPH_BEGIN = "paragraph begin"
    PARAGRAPH_END = "paragraph end"
    VISIBLE_END = "end of visible content"
    LOADED_END = "end of loaded messages"
    LOADED_TOP = "top of loaded messages"
    CONVERSATION_BEGIN = "conversation begin"
    CONVERSATION_END = "conversation end"
    UNKNOWN = "unknown"


#: Why a move found nothing. Only "edge" (the helper saw the last/first row with nothing past it) is evidence.
NOT_EVIDENCE = frozenset({"expired", "timeout", "too slow", "missing", "unreadable", "busy", "error", "cancelled",
                          "lost", "collapsed", ""})


def boundary_for(up: bool, reason: str, *, collapsed: bool = False, nothing_older: bool = False,
                 within_message: bool = False) -> Boundary:
    """The boundary to report after a move found nothing, or UNKNOWN when there is no evidence for one.

    - within_message: moving by sentence/line inside a message; a collapsed message never has a verified end.
    - reason "edge": the helper saw the first/last message row with nothing past it.
    - nothing_older: WhatsApp showed that no older messages exist (its 'beginning of chat' notice); only then is
      it the beginning of the conversation."""
    if within_message:
        if reason != "edge":
            return Boundary.UNKNOWN
        if not up and collapsed:
            return Boundary.UNKNOWN  # the rest is behind Read more: not the end
        return Boundary.MESSAGE_BEGIN if up else Boundary.MESSAGE_END
    if reason != "edge":
        return Boundary.UNKNOWN
    if up:
        return Boundary.CONVERSATION_BEGIN if nothing_older else Boundary.LOADED_TOP
    return Boundary.LOADED_END


WORDS = {
    Boundary.MESSAGE_BEGIN: "Top of message",
    Boundary.MESSAGE_END: "End of message",
    Boundary.LOADED_END: "End of messages",
    Boundary.LOADED_TOP: "Top of loaded messages",
    Boundary.CONVERSATION_BEGIN: "Beginning of conversation",
    Boundary.CONVERSATION_END: "End of conversation",
    Boundary.VISIBLE_END: "End of visible messages",
    Boundary.PARAGRAPH_BEGIN: "",
    Boundary.PARAGRAPH_END: "",
    Boundary.UNKNOWN: "",
}


def boundary_words(boundary: Boundary) -> str:
    """What Kasa says for a boundary: nothing for UNKNOWN (it never claims a boundary it has not verified)."""
    return WORDS.get(boundary, "")
