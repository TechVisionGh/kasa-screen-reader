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


def fallback_name(help_text: str = "", legacy_name: str = "", automation_id: str = "") -> str:
    for candidate in (help_text, legacy_name):
        c = " ".join((candidate or "").split())
        if c:
            return c[:120]
    readable = humanize_id(automation_id)
    return "" if readable.casefold() in {"icon", "button", "graphic", "image", "control", "unnamed", "unlabelled",
                                         "unlabeled", "svg", "path"} else readable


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
