"""WhatsApp actions Kasa does for you: copy a whole message, reply, answer and end calls, voice notes.

WhatsApp gives these as buttons and menu items, not keys. Kasa finds them by their words and presses them.
The words here are pure logic, tested without Windows; the searching and pressing is in the runtime."""
from __future__ import annotations

import re
from typing import Optional, Sequence

from .chat_rows import USAGE_HINT, tidy_row_for_speech, without_read_more

# Most specific words first: "Accept" before "Join", "End call" before "Decline".
# Only ever searched in call windows and call notifications (never the chat window, where "Leave group" or an
# invitation's "Accept" live), and never a bare "leave", "join" or "end".
ANSWER = ("accept call", "answer call", "accept", "answer", "join call")
END = ("end call", "hang up", "leave call", "decline call", "decline", "reject")
# In the main window only these exact call words are trusted.
ANSWER_MAIN = ("accept call", "answer call", "join call")
END_MAIN = ("end call", "hang up", "leave call", "decline call")
PLAY = ("play voice message", "pause voice message", "play audio", "pause audio", "play", "pause")
RECORD = ("voice message", "record voice message", "record audio", "record", "microphone")
SEND = ("send voice message", "send", "send message")
STOP = ("stop recording", "stop", "pause recording")
REPLY = ("reply",)


def best_match(names: Sequence[str], wanted: Sequence[str]) -> Optional[int]:
    """Index of the control whose words best fit ``wanted`` (earlier words win), or None.

    A whole-name match beats a name that starts with the words, which beats a name containing them as words.
    """
    clean = [" ".join((n or "").lower().replace("…", " ").split()) for n in names]
    for word in wanted:
        for i, n in enumerate(clean):
            if n == word:
                return i
        for i, n in enumerate(clean):
            if n.startswith(word + " ") or n.startswith(word + ","):
                return i
        pat = re.compile(r"\b" + re.escape(word) + r"\b")
        for i, n in enumerate(clean):
            if pat.search(n) and len(n) <= 60:  # short control labels only, never a whole message
                return i
    return None


def message_text(label: str) -> str:
    """A message's full words for the clipboard: no "For more options press Enter", no "Read more"."""
    text = without_read_more(tidy_row_for_speech(label or ""))
    return USAGE_HINT.sub("", text).strip(" ,.;")


def is_message_label(label: str) -> bool:
    """WhatsApp says "For more options press Enter" (or similar) on every message row."""
    return bool(USAGE_HINT.search(label or ""))
