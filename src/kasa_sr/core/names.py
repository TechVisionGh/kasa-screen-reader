"""A name for a control that has none, from what else it carries (tooltip, older name, automation id)."""
from __future__ import annotations

import re


def humanize_id(aid: str) -> str:
    """'FileSaveAs' -> 'File save as', 'btn_send_message' -> 'Send message'. '' for ids that are not words."""
    aid = (aid or "").strip()
    if not aid or len(aid) > 40 or re.search(r"\d{3,}|[{}]|^[0-9a-f-]{16,}$", aid, re.IGNORECASE):
        return ""
    words = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", aid)
    words = re.sub(r"[_\-.]+", " ", words).strip().lower()
    words = re.sub(r"^(btn|button|cmd|ctl|lbl|txt|img|icon|id)\s+", "", words)
    if not re.fullmatch(r"[a-z ]{3,}", words) or len(words.split()) > 6:
        return ""
    return words[:1].upper() + words[1:]


def generic_control_name(name: str) -> bool:
    """Names which only repeat a control type or admit that it has no label."""
    return " ".join((name or "").casefold().split()) in {
        "", "button", "push button", "icon", "graphic", "image", "control", "unnamed",
        "unlabelled", "unlabeled", "unlabelled button", "unlabeled button",
        "unlabelled graphic", "unlabeled graphic", "svg", "path", "slider",
        "edit box", "text box", "combo box", "checkbox", "check box", "radio button",
        "menu item", "list item",
    }


def fallback_name(help_text: str = "", legacy_name: str = "", automation_id: str = "") -> str:
    for candidate in (help_text, legacy_name):
        c = " ".join((candidate or "").split())
        if not generic_control_name(c):
            return c[:120]
    readable = humanize_id(automation_id)
    return "" if generic_control_name(readable) else readable


def native_mnemonic_label(name: str, access_key: str = "") -> str:
    """Remove Win32 accelerator markers without destroying literal ampersands.

    A leading or word-leading single ampersand before a letter/digit is a
    conventional mnemonic. An embedded marker (E&xit) is removed only when
    the provider also reports the matching access key, preserving R&D.
    """
    key = re.fullmatch(r"(?:Alt\s*\+?\s*)?([\w])", (access_key or "").strip(),
                       flags=re.IGNORECASE)
    mnemonic = key.group(1).casefold() if key else ""
    parts = []
    i = 0
    while i < len(name):
        char = name[i]
        if char == "&" and i + 1 < len(name):
            following = name[i + 1]
            if following == "&":
                parts.append("&")
                i += 2
                continue
            boundary = i == 0 or not name[i - 1].isalnum()
            if following.isalnum() and (boundary or following.casefold() == mnemonic):
                i += 1
                continue
        parts.append(char)
        i += 1
    return "".join(parts)


def link_name(name: str) -> str:
    """A link whose text is its own web address reads as the site and page ("facebook.com vMixHD"), not the whole
    address; a link named only "#" (a menu or slider control on many sites, such as vmix.com) reads as nothing,
    so its role alone is said."""
    import re
    text = (name or "").strip()
    if text in ("#", "javascript:void(0)", "javascript:;"):
        return ""
    m = re.fullmatch(r"(?:https?://)?(?:www\.)?([a-z0-9.-]+\.[a-z]{2,})(/[^\s?#]*)?(?:[?#]\S*)?", text, re.IGNORECASE)
    if not m or (not text.lower().startswith(("http://", "https://", "www.")) and "/" not in text):
        return text
    parts = [p for p in (m.group(2) or "").split("/") if p]
    page = " ".join(parts[-1:]).replace("-", " ").replace("_", " ")
    return f"{m.group(1).lower()} {page}".strip()
