"""WhatsApp actions Kasa does for you: copy a whole message, reply, answer and end calls, voice notes.

WhatsApp gives these as buttons and menu items, not keys. Kasa finds them by their words and presses them.
The words here are pure logic, tested without Windows; the searching and pressing is in the runtime."""
from __future__ import annotations

import re
import time
from typing import Optional, Sequence
from urllib.parse import urlsplit

from .chat_rows import READ_MORE_TAIL, SENT_ROW_LABEL, USAGE_HINT, strip_ui_tail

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

# Explicit semantic identifiers only. Unknown icons stay unknown: a guessed
# call action is particularly risky when the user is navigating a chat.
_CALL_LABELS = {
    "voicecall": "Voice call", "voicecallbutton": "Voice call", "startvoicecall": "Voice call",
    "startvoicecallbutton": "Voice call", "audiocall": "Voice call", "audiocallbutton": "Voice call",
    "startaudiocall": "Voice call", "startaudiocallbutton": "Voice call",
    "videocall": "Video call", "videocallbutton": "Video call", "startvideocall": "Video call",
    "startvideocallbutton": "Video call",
    "groupcall": "Group call", "groupcallbutton": "Group call", "startgroupcall": "Group call",
    "startgroupcallbutton": "Group call",
    "groupvoicecall": "Group voice call", "groupvoicecallbutton": "Group voice call",
    "startgroupvoicecall": "Group voice call", "startgroupvoicecallbutton": "Group voice call",
    "groupaudiocall": "Group voice call", "groupaudiocallbutton": "Group voice call",
    "startgroupaudiocall": "Group voice call", "startgroupaudiocallbutton": "Group voice call",
    "groupvideocall": "Group video call", "groupvideocallbutton": "Group video call",
    "startgroupvideocall": "Group video call", "startgroupvideocallbutton": "Group video call",
    "call": "Call", "callbutton": "Call", "startcall": "Call",
    "calloptions": "Call options", "calloptionsbutton": "Call options",
    "callmenu": "Call options", "callmenubutton": "Call options",
}


def is_whatsapp_web_url(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        url = urlsplit(value)
        return (url.scheme == "https" and url.hostname == "web.whatsapp.com"
                and url.username is None and url.password is None and url.port in (None, 443))
    except ValueError:
        return False


def call_control_label(name: str, automation_id: str = "", help_text: str = "",
                       legacy_name: str = "") -> str:
    """Give an icon-only call control a name without guessing from its position.

    Preserve useful provider names (including localized ones) and do not
    confuse voice messages, call history, or answer/end controls with new calls.
    """
    from ..core.names import generic_control_name

    current = (name or "").strip()
    key = lambda value: re.sub(r"[\s_.-]+", "", (value or "").casefold())
    current_key = key(current)
    explicit = _CALL_LABELS.get(current_key)
    compact_id = not any(c.isspace() for c in current) and explicit
    if not generic_control_name(current) and not compact_id and explicit != "Call":
        return current
    if explicit and explicit != "Call":
        return explicit
    # A real answer/end label from the provider must win over an identifier
    # left over from a different state of the same control.
    for value in (help_text, legacy_name):
        if " ".join((value or "").lower().split()) in ANSWER_MAIN + END_MAIN:
            return value.strip()
    fallback = explicit or current
    specific = set()
    for value in (help_text, legacy_name, automation_id, current):
        token = key(value)
        for prefix in ("btn", "button"):
            if token.startswith(prefix):
                token = token[len(prefix):]
                break
        label = _CALL_LABELS.get(token)
        if label == "Call":
            fallback = label
        elif label:
            specific.add(label)
    # Do not announce a voice/video action when the providers disagree.
    # Group-specific labels refine matching non-group labels, not conflicts.
    for label in ("Voice call", "Video call"):
        if "Group " + label.lower() in specific:
            specific.discard(label)
    if len(specific) == 1:
        return specific.pop()
    return "Call" if specific else fallback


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


# "For more options, press Enter" and, in newer WhatsApp, "For more options, press left or right arrow key to
# access context menu": either way, the rest of the label is the hint.
COPY_HINT = re.compile(r"[\s,;.]*\bfor more options\b.*$", re.IGNORECASE | re.DOTALL)
# In groups, someone not in your contacts: "Maybe Kofi +233 24 448 1034 message ..." (WhatsApp's "~ Kofi").
UNSAVED_SENDER = re.compile(r"^(?:maybe[ \t]+|~[ \t]*)?[^\r\n+:]{1,60}?[ \t]+\+\d{1,3}(?:[ -]?\d){6,14}[ \t]+")
COPY_TIME = re.compile(r"(?:\r?\n|[ \t]+|,\s*)[0-2]?\d:[0-5]\d(?:[ \t]*[AP]M)?\s*$", re.IGNORECASE)
COPY_SENDER = re.compile(r"^(?:~[ \t]*)?(?P<name>[^:\r\n]{1,80}):[ \t]+")
EXPLICIT_SENDER = re.compile(r"^(?:message )?(?:sent by|from)[ \t]+[^:\r\n]{1,80}:[ \t]+", re.IGNORECASE)


# A reply names the message it answers after its own text: "https://www.vmix.com/ to quoted message from
# @TechVissionGh: drop that link please" (15 December). Copying a reply keeps only the reply.
QUOTED_REPLY = re.compile(r"[\s,;.]*\b(?:reply )?to quoted message from\b.*$", re.IGNORECASE | re.DOTALL)


SENDER_CONTROL = re.compile(r"(?:context menu|message options) for message from[ \t]+(?P<sender>[^\r\n]+)", re.I)


def message_text(label: str, *, sender_control: str = "") -> str:
    """Copy the body from a WhatsApp accessibility label, preserving line breaks and punctuation."""
    text = (label or "").strip()
    hint = COPY_HINT.search(text)
    if hint:
        text = text[:hint.start()].rstrip()
    # The menu button exposes the sender independently of the combined row, even when the
    # name has no colon separator. Never guess a name from the first words of the message.
    named = SENDER_CONTROL.fullmatch(sender_control.strip())
    if not named:
        named = re.search(r"\b(?:context menu|message options) for message from[ \t]+"
                          r"(?P<sender>[^\r\n]{1,80}?)(?:[ \t]+react)?\s*$", text, re.I)
    text = strip_ui_tail(text)
    sent = SENT_ROW_LABEL.fullmatch(text)
    if sent:
        text = sent["body"]
    stamp = COPY_TIME.search(text)
    explicit = EXPLICIT_SENDER.match(text)
    sender = (COPY_SENDER.match(text) or UNSAVED_SENDER.match(text)) if hint else None
    verified = None
    if named and (hint or stamp):
        # Accept the exact independently exposed sender only, not arbitrary leading text.
        verified = re.match(r"^" + re.escape(named["sender"].strip()) + r"(?:[ \t]*[:,][ \t]*|\r?\n|[ \t]+)",
                            text, re.I)
    if explicit or sender or sent or hint or verified:
        if stamp:
            text = text[:stamp.start()].rstrip()
        prefix = verified or explicit or sender
        if prefix:
            text = text[prefix.end():]
        text = READ_MORE_TAIL.sub("", text)
    quoted = QUOTED_REPLY.search(text)
    if quoted and text[:quoted.start()].strip():
        text = text[:quoted.start()]
    return text.strip()


def is_message_label(label: str) -> bool:
    """WhatsApp says "For more options press Enter" (or similar) on every message row."""
    return bool(USAGE_HINT.search(label or ""))


def close_chat(still_here, modifiers_down, escape, in_message, in_chat, wait) -> None:
    """Send WhatsApp's native close key without waiting for the chat monitor's UIA scan."""
    deadline = time.monotonic() + 1.5
    while modifiers_down():
        if not still_here() or time.monotonic() >= deadline or wait(0.01):
            return
    if not still_here():
        return
    started_in_message = in_message()
    escape()
    # WhatsApp can dismiss a message's controls before leaving the conversation.
    if started_in_message and not wait(0.16) and still_here() and not modifiers_down() and in_chat():
        escape()


_MENU_WORDS = ("context menu", "message options", "more options", "menu", "options", "more")
_NOT_MENU = ("react", "emoji", "forward", "reaction")


def is_message_menu_button(name: str) -> bool:
    """The button inside a WhatsApp message that opens its menu (Reply, Copy, Forward...): named Context menu,
    Menu or Message options in the versions seen; not the reaction or forward buttons beside it."""
    n = " ".join((name or "").lower().split())
    if not n or any(w in n for w in _NOT_MENU):
        return False
    return any(w in n for w in _MENU_WORDS)


_DIALOG_BUTTONS = ("send", "cancel", "recent messages", "close")


def step_outcome(node, original, walking: bool = False) -> str:
    """Where focus is while Kasa opens a message's options: "open" (a menu or its items), "wait" (still on the
    message, or on a button inside it while Kasa walks there with Right Arrow), or "elsewhere" (a dialog, the page,
    another message or chat). On "elsewhere" Kasa stops at once: 20 December, it went on pressing keys and
    right-clicking inside a send dialog, and WhatsApp was left where no key moved anything."""
    if node is None or node is original:
        return "wait"
    role = getattr(getattr(node, "role", None), "value", "") or ""
    name = " ".join((getattr(node, "name", "") or "").lower().split())
    if role in ("menu", "menu item"):
        return "open"
    if role in ("dialog", "document") or getattr(node, "dialog_title", ""):
        return "elsewhere"
    if role == "button":
        if name in _DIALOG_BUTTONS:
            return "elsewhere"  # Cancel and Send belong to a dialog, never to a message
        return "wait" if walking else "open"  # some versions show the options as a row of buttons
    return "elsewhere"


_POPUP_WORDS = ("react", "emoji", "menu", "more", "option", "context", "attach", "sticker", "gif")
_NO_POPUP_WORDS = ("play", "pause", "download", "close", "cancel", "send", "voice", "audio", "record", "mute",
                   "unmute", "speed", "seek", "back")


def opens_popup(name: str) -> bool:
    """A WhatsApp button whose Enter or Space opens a menu or panel without moving focus into it (React, the
    message menu, More options). Play, Pause, Download and Close never do: looking for a popup after them took
    over 5 s in a busy chat and Kasa read nothing meanwhile (owner, 20 December)."""
    n = " ".join((name or "").lower().split())
    if not n or any(w in n for w in _NO_POPUP_WORDS):
        return False
    return any(w in n for w in _POPUP_WORDS)
