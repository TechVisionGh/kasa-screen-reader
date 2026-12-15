"""Answers about the page you are on, for Kasa Assistant ("What does this form need?", "What is stopping this form
from submitting?", "Find the registration section", "Find the upload button", "Go to the latest message").

They read Kasa's copy of the page (the browse buffer), so they work the same in Chrome, Edge, Firefox and Kasa
Browser, and they only report what the page itself says: nothing is guessed and nothing is pressed. Each returns
the words to say and, when there is a place to go, the item to move to."""
from __future__ import annotations

import re
from typing import List, Optional, Sequence, Tuple

from .browse_buffer import BUTTON, CHECKBOX, COMBO, EDIT, HEADING, LANDMARK, LINK, LIST_ITEM, RADIO, TEXT, BrowseItem

FIELD_KINDS = (EDIT, COMBO, CHECKBOX, RADIO)
_ERROR_WORDS = re.compile(r"\b(?:error|invalid|required|must|please (?:enter|select|provide|choose)|is not valid|"
                          r"incorrect|too (?:short|long)|missing|cannot be (?:empty|blank)|enter a valid|failed)\b",
                          re.IGNORECASE)

Answer = Tuple[str, Optional[int]]


def _label(item: BrowseItem) -> str:
    name = (item.name or "").strip()
    return name or {EDIT: "an unlabelled text box", COMBO: "an unlabelled list", CHECKBOX: "an unlabelled check box",
                    RADIO: "an unlabelled choice"}.get(item.kind, "an unlabelled field")


def _empty(item: BrowseItem) -> bool:
    if item.kind == EDIT:
        return not (item.value or "").strip()
    if item.kind == CHECKBOX:
        return "checked" not in item.states
    return False


def _join(parts: Sequence[str]) -> str:
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def form_needs(items: Sequence[BrowseItem]) -> Answer:
    """The fields of the form on this page, required ones first named as required."""
    fields = [(i, it) for i, it in enumerate(items) if it.kind in FIELD_KINDS]
    if not fields:
        return "This page has no form fields.", None
    required = [(i, it) for i, it in fields if "required" in it.states]
    words = []
    for _, it in fields[:12]:
        bits = [_label(it)]
        if it.protected:
            bits.append("protected")
        if "required" in it.states:
            bits.append("required")
        if "invalid" in it.states:
            bits.append("has an error")
        words.append(" ".join(bits) if len(bits) == 1 else f"{bits[0]}, {', '.join(bits[1:])}")
    more = f" and {len(fields) - 12} more" if len(fields) > 12 else ""
    head = f"This form has {len(fields)} field{'s' if len(fields) != 1 else ''}"
    head += f", {len(required)} required. " if required else ". "
    return head + _join(words) + more + ".", fields[0][0]


def _message_near(items: Sequence[BrowseItem], index: int) -> str:
    """The error text the page shows next to a field: the closest text after it (or just before) that reads like
    an error, within a few items."""
    for j in list(range(index + 1, min(len(items), index + 5))) + list(range(index - 1, max(-1, index - 4), -1)):
        it = items[j]
        if it.kind in FIELD_KINDS or it.kind == BUTTON:
            continue
        if it.kind == TEXT and _ERROR_WORDS.search(it.name or ""):
            return (it.name or "").strip()
    return ""


def form_problems(items: Sequence[BrowseItem]) -> Answer:
    """What stops the form from being sent: fields marked invalid (with the page's own error message), then
    required fields that are still empty, then error messages shown on the page. Moves to the first problem."""
    problems: List[Tuple[int, str]] = []
    for i, it in enumerate(items):
        if it.kind not in FIELD_KINDS:
            continue
        if "invalid" in it.states:
            message = _message_near(items, i)
            problems.append((i, f"{_label(it)}: {message}" if message else f"{_label(it)} has an error"))
        elif "required" in it.states and _empty(it) and not it.protected:
            problems.append((i, f"{_label(it)} is required and empty"))
    alerts = [it.name.strip() for it in items if it.kind == TEXT and it.name
              and re.match(r"^\s*(?:error|there (?:is|was|are|were) (?:a |an )?(?:problem|error)s?)\b", it.name, re.I)]
    if not problems and not alerts:
        return ("I don't see a problem the page reports. Required fields are filled and no field is marked with an "
                "error. If it still will not send, ask me to read the page or scan the screen."), None
    words = [p[1] for p in problems[:5]]
    if len(problems) > 5:
        words.append(f"{len(problems) - 5} more")
    if not problems:
        return "The page says: " + "; ".join(alerts[:3]) + ".", None
    count = f"{len(problems)} problem{'s' if len(problems) != 1 else ''}"
    return f"{count}. {'; '.join(words)}. Moving you to the first one.", problems[0][0]


SECTIONS = {
    "registration": ("register", "registration", "sign up", "signup", "create account", "create an account", "enrol",
                     "enroll", "join"),
    "sign in": ("sign in", "signin", "log in", "login"),
    "contact": ("contact", "contact us", "get in touch", "support"),
    "search": ("search",),
    "payment": ("payment", "pay", "checkout", "billing"),
    "application": ("apply", "application", "application form"),
    "download": ("download", "downloads"),
}


def section_words(topic: str) -> Tuple[str, ...]:
    topic = topic.strip().casefold()
    for name, words in SECTIONS.items():
        if topic == name or topic in words:
            return words
    return (topic,)


def find_section(items: Sequence[BrowseItem], topic: str) -> Answer:
    """A heading, landmark, link or button about the topic, headings first."""
    words = section_words(topic)
    pattern = re.compile(r"\b(?:" + "|".join(re.escape(w) for w in words) + r")\b", re.IGNORECASE)
    for kinds in ((HEADING, LANDMARK), (LINK, BUTTON), (TEXT,)):
        for i, it in enumerate(items):
            if it.kind in kinds and pattern.search(it.name or ""):
                return f"Found it. {it.speech()}", i
    return f"I couldn't find a {topic} section on this page. It may be on another page; ask me to list the links.", None


_UPLOAD = re.compile(r"\b(?:upload|attach|choose (?:a )?file|browse|select (?:a )?file|add (?:a )?file|"
                     r"drop (?:a |your )?files?)\b", re.IGNORECASE)


def find_upload(items: Sequence[BrowseItem]) -> Answer:
    for i, it in enumerate(items):
        if it.kind in (BUTTON, LINK, EDIT) and _UPLOAD.search(it.name or ""):
            return f"Found it. {it.speech()}. Press Enter on it to choose a file.", i
    return "I couldn't find an upload button on this page.", None


def latest_message(items: Sequence[BrowseItem]) -> Answer:
    """The last message in a conversation: the last list item or article-like text before the message box."""
    end = len(items)
    for i in range(len(items) - 1, -1, -1):
        if items[i].kind == EDIT:
            end = i  # the reply box: messages are above it
            break
    for i in range(end - 1, -1, -1):
        it = items[i]
        text = (it.name or "").strip()
        if it.kind in (LIST_ITEM, TEXT) and len(text) > 1 and not it.protected:
            return f"Latest message: {it.speech()}", i
    return "I couldn't find a message here.", None
