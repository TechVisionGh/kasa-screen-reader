"""Turn WhatsApp's accessible labels into messages, senders and live status (pure logic, unit tested).

Ported from Chat Media Access 1.0.9 (browser.py) by Tech Vision GH, the author of Kasa. The NVDA version reads
IAccessible2 objects; Kasa reads the same Chromium page through UI Automation, where the HTML class attribute is
the element's ClassName and the HTML id is its AutomationId. Only the parsing lives here.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Iterable, List, Optional, Tuple

from .chat_format import clean_sender
from .chat_tracker import Message
from . import chat_voice as voice

USAGE_HINT = re.compile(r"\bfor more options\b.*$", re.IGNORECASE)
# The names of the buttons inside a message that newer WhatsApp adds to its text: "Context menu for message from
# Ama" and "React" after the time. They were read out at the end of long messages, and kept "… Read more" from
# being recognised at the end, so the part already heard was found at the very end of the opened text and the
# rest of the message was never read (owner, 27 December, 08:08).
# Buttons WhatsApp puts after a message's time (owner's logs, 27 December): React, View channel (a message
# forwarded from a channel), Forward, Reply, Reactions. Only taken off right after the time, never from the words.
_AFTER_TIME_BUTTONS = r"(?:react|reactions?|view channel|view in channel|forward(?:ed)?|reply|view (?:status|story))"


def strip_ui_tail(text: str) -> str:
    text = text or ""
    for _ in range(4):
        new = re.sub(r"\s*\b(?:context menu|message options) for message from\b[^\n]{0,80}?(?:\s+react)?\s*$", "",
                     text, flags=re.IGNORECASE)
        new = re.sub(r"(\b[0-2]?\d:[0-5]\d(?:\s*[AP]M)?)(?:[\s,]+" + _AFTER_TIME_BUTTONS + r")+\s*$", r"\1", new,
                     flags=re.IGNORECASE)
        if new == text:
            break
        text = new
    return text


OUTGOING_LABEL = re.compile(r"^(?:you\s*[:,]|(?:message )?sent by you\b)", re.IGNORECASE)
SENT_ROW_LABEL = re.compile(
    r"^you\s+(?P<body>.+\s+\d{1,2}:[0-5]\d(?:\s*[AP]M)?)\s+(?P<status>sent|delivered|read|pending|failed)$",
    re.IGNORECASE | re.DOTALL,
)
MESSAGE_TIME = re.compile(r"\b[0-2]?\d:[0-5]\d\b")
STATUS_WORDS = {"read", "delivered", "sent", "pending", "msg-dblcheck", "msg-check", "msg-time", "msg-error"}

ACTIVITY_STATUS = re.compile(
    r"^(?:(?P<sender>[^\r\n]+?)\s+(?:(?:is|are)\s+)?)?"
    r"(?P<activity>typing(?: a message)?|recording(?: (?:audio|(?:a )?voice (?:message|note)))?)[ .…]*$",
    re.IGNORECASE,
)
MEDIA_KIND = {"sticker": "sticker", "photo": "image", "image": "image",
              "picture": "image", "video": "video", "gif": "gif"}
MEDIA_LABEL = re.compile(r"^(?:(?P<sender>.+?)\s+)?(?P<kind>sticker|photo|image|picture|video|gif)"
                         r"[ ,.:]+[0-2]?\d:[0-5]\d(?:\s*[AP]M)?$", re.IGNORECASE)
MEDIA_CONTROL = re.compile(
    r"^(?:(?:open|view|show|play)\s+(?:(?:the|a|an)\s+)?)?(?:animated\s+)?(photo|image|picture|sticker|video|gif)"
    r"(?:\s+message)?(?:\s*(?:[,.:]\s*)?[0-2]?\d:[0-5]\d(?:\s*[AP]M)?)?$",
    re.IGNORECASE,
)
PICTURE_IN_PICTURE = re.compile(r"^picture[- ]in[- ]picture(?:\b|$)", re.IGNORECASE)
NAMED_MEDIA = re.compile(
    r"^(?:animated\s+)?(?P<kind>sticker|gif)\s+(?:from|by)\s+(?P<sender>.+?)(?:\s+[0-2]?\d:[0-5]\d)?$",
    re.IGNORECASE,
)
EMOJI_SYMBOL = re.compile(r"[\U0001F1E6-\U0001F1FF\U0001F300-\U0001FAFF☀-➿⃣]")
EMOJI_ONLY = re.compile(r"^[\s#*0-9‍️⃣\U0001F1E6-\U0001F1FF\U0001F300-\U0001FAFF☀-➿]+$")
DIRECTION_MARKS = dict.fromkeys(map(ord, "‎‏‪‫‬‭‮⁦⁧⁨⁩"))
INFO_BUTTON = re.compile(r"^(?:group info|contact info|profile details|community info)[\s:,]+(?P<name>.+)$",
                         re.IGNORECASE)
UNREAD_PREFIX = re.compile(r"^(?:view status\s+)?(\d+) unread messages?\s+(.+)$", re.IGNORECASE)


def direction_from_classes(classes: str) -> Optional[bool]:
    """True incoming, False outgoing, None unknown (WhatsApp marks rows message-in / message-out)."""
    parts = (classes or "").split()
    if "message-out" in parts:
        return False
    if "message-in" in parts:
        return True
    return None


def is_marked_row(classes: str) -> bool:
    return "focusable-list-item" in (classes or "").split()


_MESSAGE_TIME = re.compile(r"\b[0-2]?\d:[0-5]\d\b")


def is_message_row(classes: str, role: str, label: str) -> bool:
    """A WhatsApp message you arrow to. WhatsApp often leaves the row's class names off (15 December: 70 of 85
    long messages had none), so a nameless-class region is a message too, unless it is the message list itself,
    whose label holds every message and so many times. A message has one time, two when it quotes a reply.
    Before, a long message without class names was taken for the list: Down said "End of messages" in the
    middle of a chat, or only its first sentence was read (owner, 20 December)."""
    if is_marked_row(classes):
        return True
    if (classes or "").strip() or (role or "").casefold() != "region":
        return False
    return len(_MESSAGE_TIME.findall(label or "")) <= 2


def exposed_media(value: str, controls: Iterable[str], text: Iterable[str]) -> Tuple[str, str]:
    match = MEDIA_LABEL.fullmatch(value) or NAMED_MEDIA.fullmatch(value)
    if match:
        kind = match["kind"].lower()
        sender = clean_sender(match["sender"] or "")
        sender = re.sub(rf"\s+{re.escape(kind)}$", "", sender, flags=re.IGNORECASE)
        return MEDIA_KIND[kind], sender
    for item in (*controls, *text):
        name = " ".join(item.split()).strip(" .")
        named = NAMED_MEDIA.fullmatch(name)
        if named:
            return MEDIA_KIND[named["kind"].lower()], clean_sender(named["sender"])
        control = MEDIA_CONTROL.fullmatch(name)
        kind = MEDIA_KIND[control[1].lower()] if control else ""
        if not kind and PICTURE_IN_PICTURE.match(name):
            kind = "image"
        if kind:
            timestamp = MESSAGE_TIME.search(value)
            sender = value[:timestamp.start()] if timestamp else ""
            return kind, clean_sender(sender)
    return "", ""


def activity_from_text(value: str) -> Optional[Tuple[str, str]]:
    """('typing'|'recording', sender) from a status such as 'Ama is typing…' or 'recording audio'."""
    candidate = " ".join((value or "").translate(DIRECTION_MARKS).split())
    match = ACTIVITY_STATUS.fullmatch(candidate)
    if not match:
        return None
    sender = clean_sender(match["sender"] or "")
    kind = "typing" if match["activity"].lower().startswith("typing") else "recording"
    return kind, sender


def title_candidate(name: str) -> bool:
    folded = (name or "").casefold()
    return bool(name) and not activity_from_text(name) and folded != "online" \
        and not folded.startswith("last seen") and folded != "click here for group info"


def header_title_and_activity(items: List[Tuple[str, str]]) -> Tuple[str, Optional[Tuple[str, str]]]:
    """items: (kind, name) for each element in the chat header; kind is 'text', 'button' or 'group'."""
    title, named, info_name = "", "", ""
    activity = None
    for kind, name in items:
        name = (name or "").strip()
        status = activity_from_text(name)
        if status and (activity is None or status[1]):
            activity = status
        if not title_candidate(name):
            continue
        if not title and kind == "text":
            title = name
        elif not info_name and kind == "button":
            m = INFO_BUTTON.match(name)
            if m and m["name"].strip():
                info_name = " ".join(m["name"].split())
        elif not named and kind == "group":
            named = name
    if info_name:
        title = info_name
    elif named and (not title or title.count(",") >= 1):
        title = named  # a comma list of participants is a group subtitle, not its name
    return title, activity


def chat_list_activity(preview: str, title: str) -> Optional[Tuple[str, str]]:
    """Typing / recording shown in the open chat's chat-list row ('Ama, typing…')."""
    preview = " ".join((preview or "").translate(DIRECTION_MARKS).split())
    title = " ".join((title or "").translate(DIRECTION_MARKS).split())
    if not title:
        return None
    preview = re.sub(r"^view status\s+", "", preview, flags=re.IGNORECASE)
    unread = UNREAD_PREFIX.fullmatch(preview)
    if unread:
        preview = unread[2]
    match = re.fullmatch(
        rf"{re.escape(title)}(?:\s*[,–-]\s*|\s+)(?:(\d{{1,2}}:[0-5]\d(?:\s*[AP]M)?|yesterday)\s+)?(.+)",
        preview, re.IGNORECASE,
    )
    if not match:
        return None
    status = match[2].strip()
    explicit = re.fullmatch(
        r".+?\s+(?:is|are)\s+(?:typing(?: a message)?|recording(?: audio| a voice message| a voice note)?)",
        status, re.IGNORECASE,
    )
    if not status.endswith(("…", "...")) and not explicit:
        return None
    return activity_from_text(status)


def recent_message_time(message: Message, now: Optional[datetime] = None) -> bool:
    stamp = re.search(r"\b(\d{1,2}:[0-5]\d)(?:\s*([AP]M))?\s*$", message.text, re.IGNORECASE)
    if stamp is None or not message.text[:stamp.start()].strip():
        return False
    now = now or datetime.now()
    fmt = "%I:%M%p" if stamp[2] else "%H:%M"
    value = stamp[1].zfill(5) + (stamp[2] or "").upper()
    return any(value == (now - timedelta(minutes=offset)).strftime(fmt) for offset in (0, 1))


def old_message_time(message: Message, now: Optional[datetime] = None) -> bool:
    """The row shows a time, and it is not this minute or the last: an older message that WhatsApp loaded
    back as you scrolled, not one that just arrived."""
    stamp = re.search(r"\b(\d{1,2}:[0-5]\d)(?:\s*([AP]M))?\s*$", message.text, re.IGNORECASE)
    if stamp is None or not message.text[:stamp.start()].strip():
        return False
    return not recent_message_time(message, now)


def recent_outgoing_text(message: Message, now: Optional[datetime] = None) -> bool:
    if message.incoming or message.voice_note or message.media_kind:
        return False
    return recent_message_time(message, now)


# Call rows WhatsApp puts in the chat: "Voice call", "Missed voice call", "Video call 1 min", "Outgoing voice call".
CALL_ROW = re.compile(r"\b(?:(missed|incoming|outgoing|declined|cancelled|canceled|no answer)\s+)?(voice|video|group)\s+call\b",
                      re.IGNORECASE)
CALL_LENGTH = re.compile(r"\b(\d+)\s*(?:(h|hr|hrs|hours?)|(m|min|mins|minutes?)|(s|sec|secs|seconds?))\b", re.IGNORECASE)


def call_words(value: str, texts: Iterable[str] = (), controls: Iterable[str] = ()) -> Optional[Tuple[str, Optional[bool]]]:
    """A WhatsApp call row as words to speak ("Missed voice call at 10:42", "Outgoing voice call, 1 minute") and
    whether it was incoming (None when WhatsApp does not say). None when the row is not a call."""
    pieces = [p for p in [value or ""] + list(texts) + list(controls) if p]
    # A call row starts with the call words and is short; "join the video call at 10:42" is a message.
    if not any(len(p) <= 60 and CALL_ROW.match(p.strip()) for p in pieces):
        return None
    whole = " ".join(pieces)
    m = CALL_ROW.search(whole)
    if not m:
        return None
    how = (m.group(1) or "").lower()
    kind = m.group(2).lower()
    if how == "missed":
        words, incoming = f"Missed {kind} call", True
    elif how == "incoming":
        words, incoming = f"Incoming {kind} call", True
    elif how == "outgoing":
        words, incoming = f"Outgoing {kind} call", False
    elif how in ("declined", "cancelled", "canceled", "no answer"):
        words, incoming = f"{kind.capitalize()} call, {'no answer' if how == 'no answer' else how}", None
    else:
        words, incoming = f"{kind.capitalize()} call", None
    if re.search(r"\bno answer\b", whole, re.IGNORECASE) and "no answer" not in words:
        words += ", no answer"
    length = CALL_LENGTH.search(whole[m.end():] if CALL_LENGTH.search(whole[m.end():]) else whole)
    if length:
        n = int(length.group(1))
        unit = "hour" if length.group(2) else "minute" if length.group(3) else "second"
        words += f", {n} {unit}{'' if n == 1 else 's'}"
    when = re.search(r"\b[0-2]?\d:[0-5]\d(?:\s*[AP]M)?", whole, re.IGNORECASE)
    if when:
        words += f", at {when.group(0)}"
    return words, incoming


REACTION_WORD = re.compile(r"\breact(?:ion|ions|ed)?\b", re.IGNORECASE)
EMOJI_COUNT = re.compile(r"^[^\w\s]{1,12}(?:\s*\d{1,4})?$")  # "❤️ 2", "👍😂 5": emoji with a count, nothing else


# Things people do in a chat that WhatsApp shows as a notice with no message time: deleting, adding, leaving,
# pinning, changing the group. Kasa says them as they happen ("Kofi added Ama", "This message was deleted").
SYSTEM_EVENT = re.compile(
    r"(?i)\b(deleted this message|this message was deleted|you deleted this message|added|removed|left|joined"
    r"|changed (?:the|this) group|changed (?:the|this) subject|changed this group's|created (?:the )?group"
    r"|pinned a message|unpinned|changed their phone number|is now an admin|turned on|turned off"
    r"|disappearing messages)\b")


def reactions_of(controls: Iterable[str] = (), texts: Iterable[str] = ()) -> str:
    """The reactions shown under a message ("❤️ 2"), from its buttons and labels; "" when there are none.

    Only buttons can be a bare "❤️ 2": a message that is only an emoji is text, never a reaction."""
    found = []
    for item in list(controls) + list(texts):
        name = " ".join((item or "").split())
        if not name or len(name) > 80:
            continue
        if REACTION_WORD.search(name) and any(not ch.isascii() for ch in name):
            words = REACTION_WORD.sub("", name)
            words = re.sub(r"(?i)\b(view|see|tap to view|in total|by|with|s|,|:)\b", " ", words)
            found.append(" ".join(words.replace(",", " ").split()).strip(" :;.-"))
    if not found:
        for item in controls:
            name = " ".join((item or "").split())
            if name and EMOJI_COUNT.match(name):
                found.append(name)
    return ", ".join(dict.fromkeys(f for f in found if f))


def row_message(key: str, label: str, classes: str = "", parent_classes: Iterable[str] = (),
                controls: Iterable[str] = (), texts: Iterable[str] = (), *, grid: bool = False) -> Optional[Message]:
    """One chat row -> Message, or None when the row is a date divider or notice.

    label: the row's accessible name; classes / parent_classes: HTML classes of the row and up to 3 wrappers;
    controls: names of buttons inside; texts: names of text/graphic leaves inside (oldest first).
    """
    controls, texts = list(controls), list(texts)
    msg = _row_message(key, label, classes, parent_classes, controls, texts, grid=grid)
    if msg is None:
        return None
    from dataclasses import replace
    status = ""
    if not msg.incoming:
        raw = USAGE_HINT.sub("", label or "").strip(" ,.;")
        match = SENT_ROW_LABEL.fullmatch(raw) or re.search(
            r"\b\d{1,2}:[0-5]\d(?:\s*[AP]M)?[ ,]+(?P<status>sent|delivered|read|pending|failed)$",
            raw, re.IGNORECASE)
        if match:
            status = match["status"].casefold()
        icon_status = {"msg-time": "pending", "msg-check": "sent", "msg-dblcheck": "delivered",
                       "msg-error": "failed"}
        for item in controls:
            marker = icon_status.get((item or "").strip().casefold())
            if marker:
                status = marker
    return replace(msg, reactions=reactions_of(controls, texts), delivery_status=status)


def _row_message(key: str, label: str, classes: str, parent_classes: Iterable[str],
                 controls: list, texts: list, *, grid: bool) -> Optional[Message]:
    direction = direction_from_classes(classes)
    for pc in parent_classes:
        if direction is not None:
            break
        direction = direction_from_classes(pc)
    if direction is None and any((t or "").casefold() in STATUS_WORDS for t in texts + controls):
        direction = False  # only messages you sent show a delivery tick
    value = USAGE_HINT.sub("", label or (" ".join(texts) if grid else "")).strip(" ,.;")
    if not value and not texts:
        return None
    sent_label = SENT_ROW_LABEL.fullmatch(value)
    if sent_label and direction is not True:
        direction = False
        value = "You: " + sent_label["body"]
    elif direction is False or OUTGOING_LABEL.match(value):
        value = re.sub(r"(\b\d{1,2}:[0-5]\d(?:\s*[AP]M)?)[ ,]+(?:sent|delivered|read|pending|failed)$",
                       r"\1", value, flags=re.IGNORECASE)
    call = call_words(value, texts, controls)
    if call is not None:  # calls show in the chat as a row with no message text: say what happened
        words, call_in = call
        incoming = call_in if call_in is not None else (direction if direction is not None else True)
        return Message(str(key), words, bool(incoming))
    note = voice.details(value, controls, texts)
    media_kind, sender = exposed_media(value, controls, texts)
    emoji_only = bool(EMOJI_SYMBOL.search(value) and EMOJI_ONLY.fullmatch(value))
    if not (note or media_kind or MESSAGE_TIME.search(value) or emoji_only or (grid and value)):
        if value and len(value) <= 200 and SYSTEM_EVENT.search(value):
            return Message(str(key), value, True)  # a notice of what someone did in the chat
        return None
    incoming = direction if direction is not None else not OUTGOING_LABEL.match(value)
    if note is not None:
        n_sender, seconds = note
        return Message(str(key), incoming=bool(incoming), voice_note=True, sender=n_sender,
                       duration_seconds=seconds)
    if media_kind:
        return Message(str(key), value[:6000], bool(incoming), sender=sender, media_kind=media_kind)
    return Message(str(key), value[:6000], bool(incoming))


# Group messages from people not in your contacts start "Maybe Ama +233 24 448 1034 ..." (WhatsApp's
# "~ Ama"). Hearing the number before every message is tiring (15 December, from the Kasa community): Kasa says
# "Ama" alone, unless you turn numbers back on (Kasa+Shift+U). A number with no name is kept: it is all there is.
HIDE_SENDER_NUMBERS = True
# WhatsApp writes these labels several ways, and every one has to lose the number:
#   "Maybe Ama +233 24 448 1034 Meeting at 5"   (sender, then number: the desktop app)
#   "~ Ama +233 24 448 1034: Meeting at 5"       (chat list preview)
#   "+233 24 448 1034 ~Ama Meeting at 5"         (number first, as newer versions show it)
#   "Group, Maybe Kofi Mensah 🎹 +233 ...: hi"   (after the group name, names of up to five words, emoji)
# WhatsApp also puts no-break spaces and direction marks inside the number, which a plain space does not match.
_ODD_SPACE = re.compile("[\u00a0\u2007\u2009\u202f]")
_MARKS = "[\u200e\u200f\u202a-\u202e\u2066-\u2069]*"
_PHONE = _MARKS + r"\+\d(?:[ \-()\u200e\u200f\u202a-\u202e\u2066-\u2069]*\d){6,14}(?!\d|:\d)" + _MARKS
_NAME = r"[^\r\n+:\d\s~,][^\r\n+:\s~,]*(?:[ \t][^\r\n+:\s~,]+){0,9}?"
_START = r"(?:^|(?<=, ))"  # the start of the label, or of a part after the group or chat name
_SENDER_NUMBER = re.compile(
    _START + r"(?P<lead>maybe[ \t]+|~[ \t]*)(?P<name>" + _NAME + r")[ \t,]*" + _PHONE + r"(?P<sep>[ \t,:]*)",
    re.IGNORECASE)
_NUMBER_THEN_NAME = re.compile(_START + _PHONE + r"[ \t,]*(?:maybe[ \t]+|~[ \t]*)(?=[^\s\d+])", re.IGNORECASE)
# The message a reply quotes: "... to quoted message from Maybe Ama +233 24 448 1034, Meeting at 5" or "from
# +233 24 448 1034". With numbers off, the quoted sender loses the number too (owner, 20 December); a quoted
# sender with no name becomes "an unsaved number".
_QUOTED_SENDER = re.compile(
    r"(?P<lead>\b(?:quoted message from|replying to|reply to)[ \t]+)(?:maybe[ \t]+|~[ \t]*)?"
    r"(?:(?P<name>" + _NAME + r")[ \t,]*)?" + _PHONE + r"(?:[ \t,]*(?:maybe[ \t]+|~[ \t]*)(?P<after>" + _NAME + r"))?",
    re.IGNORECASE)


# Unmarked sender metadata is recognised when a parenthesised phone
# number is followed by an explicit sender boundary.
_PAREN_SENDER = re.compile(
    _START + r"(?P<name>" + _NAME + r")[ \t]+\(" + _PHONE + r"\)[ \t]*(?P<sep>:|$)",
    re.IGNORECASE)
_SENDER_ONLY = re.compile(r"^(?:maybe[ \t]+|~[ \t]*)?(?P<name>" + _NAME
                          + r")[ \t,]+\(?" + _PHONE + r"\)?$", re.IGNORECASE)


def clean_sender_identity(name: str, hide: Optional[bool] = None) -> str:
    """A provider's sender-name field, not a message body."""
    if not (HIDE_SENDER_NUMBERS if hide is None else hide) or not name:
        return name
    text = _ODD_SPACE.sub(" ", name).translate(DIRECTION_MARKS).strip()
    match = _SENDER_ONLY.fullmatch(text)
    if match:
        return match["name"].strip()
    return hide_sender_number(name, hide=hide)


def hide_sender_number(text: str, hide: Optional[bool] = None) -> str:
    """'Maybe Ama +233 24 448 1034 See you at 5' -> 'Ama: See you at 5' (when numbers are hidden).

    Only a number that sits beside a sender name (WhatsApp's "Maybe" or "~") goes; a number someone typed in a
    message, or a sender with no name at all, stays.
    """
    if not (HIDE_SENDER_NUMBERS if hide is None else hide) or not text:
        return text
    plain = _ODD_SPACE.sub(" ", text)

    def name_first(m: "re.Match[str]") -> str:
        rest_follows = m.end() < len(plain)
        return f"{m['name'].strip()}: " if rest_follows else m["name"].strip()

    out = _SENDER_NUMBER.sub(name_first, plain)
    out = _PAREN_SENDER.sub(lambda m: m["name"].strip() + (":" if m["sep"] else ""), out)
    out = _NUMBER_THEN_NAME.sub("", out)

    def quoted(m: "re.Match[str]") -> str:
        who = (m["name"] or m["after"] or "").strip() or "an unsaved number"
        return f"{m['lead']}{who}"

    out = _QUOTED_SENDER.sub(quoted, out)
    return text if out == plain else out.rstrip()


def tidy_row_for_speech(label: str) -> str:
    """What Kasa says when focus lands on a message row: no 'for more options press Enter' hint."""
    text = " ".join(USAGE_HINT.sub("", strip_ui_tail(label or "")).split()).strip(" ,.;")
    text = hide_sender_number(text)
    if not text:  # the label was only the hint (rows with a photo or sticker): keep the rest of it
        text = " ".join(re.sub(r"(?i)\bfor more options[^.,]*[.,]?", "", label or "").split()).strip(" ,.;")
    return text


# ---------------------------------------------------------------------------------------------- Read more
# WhatsApp shortens long messages and ends them with a "Read more" button. Pressing it grows the message in place,
# but nothing tells a screen reader, so the rest was never heard (the Talkative screen reader expands it for you).
# "… Read more" at the end of the label, possibly followed by the message time ("… Read more 10:42 AM").
# The time, and the delivery words after it ("12:37 Read", "Delivered", "Edited"), can follow "Read more".
READ_MORE_TAIL = re.compile(r"[\s.…]*\bread more\b[\s.…]*(?=(?:[0-2]?\d:[0-5]\d(?:\s*[AP]M)?)?"
                            r"(?:[\s,]+(?:read|delivered|sent|seen|edited|pending))*[\s.…]*$)", re.IGNORECASE)


def may_be_shortened(classes: str, role: str, label: str) -> bool:
    """A focused WhatsApp item that may hide the rest of its message behind Read more. WhatsApp often reports a
    message without its class names (15 December: 70 of 85 long messages had none), so a nameless-class region
    counts too. Checking is cheap: Kasa only looks for a Read more button inside it."""
    row = is_marked_row(classes) or (not (classes or "").strip() and (role or "").casefold() == "region")
    return row and (has_read_more(label) or len(label or "") > 250)


# "Read more" as WhatsApp writes it in the languages Kasa's users run it in, and the similar "See more" and
# "Show more" of other chat and web apps.
_MORE_WORDS = (r"(?:read\s+more|see\s+more|show\s+more|lire\s+la\s+suite|voir\s+plus|leer\s+m[aá]s|ver\s+m[aá]s"
               r"|ler\s+mais|mehr\s+(?:lesen|anzeigen)|weiterlesen|leggi\s+(?:di\s+)?altro)")


def is_read_more_button(name: str) -> bool:
    """WhatsApp's Read more, also written "Read more…", "Read more..." or "Read more ›"."""
    return bool(re.fullmatch(r"\s*[.…]*\s*" + _MORE_WORDS + r"\s*[.…›>]*\s*", name or "", re.IGNORECASE))


def has_read_more(label: str, controls: Iterable[str] = ()) -> bool:
    """True when a message row is shortened (its label or one of its buttons says Read more)."""
    if READ_MORE_TAIL.search(USAGE_HINT.sub("", strip_ui_tail(label or "")).strip(" ,.;")):
        return True
    return any(is_read_more_button(c) for c in controls)


def without_read_more(text: str) -> str:
    return " ".join(READ_MORE_TAIL.sub(" ", strip_ui_tail(text or "")).split()).strip(" ,;")


_WORDS = re.compile(r"\w+", re.UNICODE)


def _clean_for_match(text: str) -> str:
    return (text or "").replace("\ufffc", " ")


def rest_after_expand(short: str, full: str) -> str:
    """What to say once the message has grown: only the part not heard yet.

    The part already heard is found by its last words, not by its exact letters: when WhatsApp opens a stage it
    can show the start differently, and pictures and emoji appear as object characters in one and not the other.
    Matching letters failed there and the whole message was read again from the start at the second Read more
    (owner, 27 December, 02:10). The whole message is read only when the heard part cannot be found at all."""
    still_cut = has_read_more(full)  # more steps to come: its time is not the end of the message
    rest = _rest_after_expand(short, full)
    if still_cut and rest:
        # The time stood after "Read more" in the middle of the message and was read before the next step went on
        # (owner's live test, 27 December 14:34: "... none of them is going through." 14:19, then the story).
        rest = re.sub(r",?\s*\b[0-2]?\d:[0-5]\d(?:\s*[AP]M)?(?:[\s,]+(?:read|delivered|sent|seen|edited|pending)\b)*"
                      r"\s*$", "", rest, flags=re.IGNORECASE).rstrip()
    return rest


def _rest_after_expand(short: str, full: str) -> str:
    short = without_read_more(tidy_row_for_speech(_clean_for_match(short)))
    full = without_read_more(tidy_row_for_speech(_clean_for_match(full)))
    if not full or full == short:
        return ""
    head = re.sub(r"\s*[0-2]?\d:[0-5]\d(?:\s*[AP]M)?\s*$", "", short, flags=re.IGNORECASE).rstrip(" .…")
    if head and full.startswith(head):
        rest = full[len(head):].lstrip(" .…,")
        if len(rest) >= 3:
            return rest
    heard = [m.group(0).casefold() for m in _WORDS.finditer(head)]
    spans = list(_WORDS.finditer(full))
    words = [m.group(0).casefold() for m in spans]
    if len(heard) >= 3 and words:
        cut = heard[:-1]  # the last word may be cut in the middle ("brin…"): it is said whole with the rest
        for k in (12, 9, 6, 4):
            if len(cut) < k:
                continue
            tail = cut[-k:]
            places = [i for i in range(len(words) - k + 1) if words[i:i + k] == tail]
            if not places:
                continue
            expected = len(cut) - k
            at = min(places, key=lambda i: abs(i - expected)) + k  # the one where the heard part should end
            if at < len(words) and words[at] == heard[-1]:
                at += 1  # the last word heard was whole: not said twice
            if at >= len(words):
                return ""
            rest = full[spans[at].start():].strip()
            return rest if len(rest) >= 3 else ""
    # Words did not line up (WhatsApp ran two lines' words together in one of the texts): line up the letters.
    letters = [(i, c) for i, c in enumerate(full.casefold()) if c.isalnum()]
    squashed = "".join(c for _, c in letters)
    heard_sq = "".join(ch for ch in head.casefold() if ch.isalnum())
    if len(heard_sq) >= 30 and squashed:
        anchor = heard_sq[-34:-4]  # the last letters may be a word cut in the middle
        expected = len(heard_sq) - 4
        places, i = [], squashed.find(anchor)
        while i >= 0:
            places.append(i)
            i = squashed.find(anchor, i + 1)
        if len(places) == 1 or (places and min(abs(p + len(anchor) - expected) for p in places) < 40):
            end = min(places, key=lambda p: abs(p + len(anchor) - expected)) + len(anchor)
            if end >= len(letters):
                return ""
            pos = letters[end][0]
            while pos > 0 and not full[pos - 1].isspace():
                pos -= 1  # start at the beginning of the word the cut fell in
            rest = full[pos:].strip()
            return rest if len(rest) >= 3 else ""
    return full


def in_conversation_pane(row_left: int, window_left: int, window_width: int) -> bool:
    """A row in WhatsApp's right pane (the open chat), not the chat list on the left: it starts past the first
    quarter of a window wide enough for two panes."""
    if window_width < 900:
        return False  # one pane at a time: cannot tell, so only marked messages count
    return row_left - window_left > window_width * 0.25
