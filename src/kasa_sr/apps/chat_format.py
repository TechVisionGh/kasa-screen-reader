"""Spoken text for chat announcements (from Chat Media Access 1.0.9 by Tech Vision GH, the author of Kasa)."""
from __future__ import annotations

import re


def _(text):
    return text


def ngettext(singular, plural, count):
    return singular if count == 1 else plural


# A trailing delivery time adds noise to every spoken message.
TRAILING_TIME = re.compile(r"[\s,.;]*\b[0-2]?\d:[0-5]\d(?:\s*[AaPp]\.?\s?[Mm]\.?)?\s*$")
PLURAL_SENDER = re.compile(r"\band\b|^\d+\s+(?:people|participants|members)\b", re.IGNORECASE)


def clean_sender(name):
    """Tidy a WhatsApp sender label, including group senders shown as '~ Name'."""
    from .chat_rows import clean_sender_identity
    name = " ".join((name or "").split()).strip(" ,.:;–-")
    name = clean_sender_identity(name).strip(" :")
    if "~" in name:
        before, _sep, after = name.partition("~")
        name = " ".join(part.strip(" ,.:;–-") for part in (before, after) if part.strip(" ,.:;–-"))
    return name


def without_time(text):
    stripped = TRAILING_TIME.sub("", text or "").strip(" ,.;")
    return stripped or (text or "").strip()


def plural_sender(sender):
    return bool(PLURAL_SENDER.search(sender or ""))


def duration(seconds):
    minutes, seconds = divmod(seconds, 60)
    parts = []
    if minutes:
        parts.append(ngettext("{count} minute", "{count} minutes", minutes).format(count=minutes))
    if seconds or not minutes:
        parts.append(ngettext("{count} second", "{count} seconds", seconds).format(count=seconds))
    return ", ".join(parts)


def voice_announcement(message):
    sender = clean_sender(message.sender)
    if not message.incoming:
        prefix = _("Your voice message")
    elif sender:
        prefix = _("Incoming voice message from {sender}").format(sender=sender)
    else:
        prefix = _("Incoming voice message")
    if message.duration_seconds is None:
        return prefix + ". " + _("Duration unavailable.")
    return prefix + ". " + duration(message.duration_seconds) + "."


MEDIA_WORDS = re.compile(r"(?i)\b(photo|image|picture|video|sticker|gif|document|media|voice message)\b")


def caption(message):
    """Words sent with a photo or video ("Kofi photo Happy birthday 10:21" -> "Happy birthday")."""
    text = without_time(message.text or "")
    # Strip the full provider sender field from captions before using its
    # display-only name; otherwise the phone number leaks as caption text.
    raw_sender = (message.sender or "").strip()
    sender = clean_sender(message.sender)
    for prefix in (raw_sender, sender):
        if prefix and text.casefold().startswith(prefix.casefold()):
            text = text[len(prefix):]
            break
    text = re.sub(r"(?i)^you\s*[:,]?\s*", "", text.strip(" :,.-"))
    text = MEDIA_WORDS.sub(" ", text, count=1)
    text = " ".join(text.split()).strip(" :,.-")
    return text if len(text.split()) >= 2 else ""


def media_announcement(message):
    if message.voice_note:
        return voice_announcement(message)
    labels = {"sticker": _("Sticker"), "image": _("Image"),
              "video": _("Video"), "gif": _("GIF")}
    label = labels.get(message.media_kind, _("Media"))
    sender = clean_sender(message.sender)
    words = caption(message)
    tail = _(", with the words: {caption}.").format(caption=words) if words else "."
    if message.incoming and sender:
        return _("{media} from {sender}").format(media=label, sender=sender) + tail
    if message.incoming:
        return _("{media} received").format(media=label) + tail
    return label + tail


def reaction_announcement(message, reactions):
    """A reaction appeared or changed under a message: say which, and on what."""
    words = text_announcement(message.text) if not message.media_kind and not message.voice_note else ""
    words = re.sub(r"^you\s*[:,]\s*", "", words, flags=re.IGNORECASE)
    what = " ".join(words.split()[:8]) + ("…" if len(words.split()) > 8 else "")
    if not what:
        what = _("a voice message") if message.voice_note else (message.media_kind or _("a message"))
    whose = _("your message") if not message.incoming else _("the message")
    if not reactions:
        return _("Reaction removed from {whose}: {what}").format(whose=whose, what=what)
    return _("Reaction {r} on {whose}: {what}").format(r=reactions, whose=whose, what=what)


UNSAVED_MARK = re.compile(r"(^|\s)~\s*")


def text_announcement(text):
    # Group senders who are not contacts appear as "~ Name".
    from .chat_rows import hide_sender_number
    return without_time(UNSAVED_MARK.sub(r"\1", hide_sender_number(text or "")))


def confirmed_outgoing_announcement(message):
    """Speak successful sends only when WhatsApp exposes a delivery tick."""
    if message.incoming or message.delivery_status not in ("sent", "delivered", "read"):
        return ""
    return outgoing_announcement(message)


def outgoing_announcement(message):
    if message.voice_note:
        return voice_announcement(message)
    if message.media_kind:
        return _("You sent: {media}").format(media=media_announcement(message))
    text = text_announcement(message.text)
    text = re.sub(r"^you\s*[:,]\s*", "", text, flags=re.IGNORECASE)
    return _("You sent: {text}").format(text=text) if text else ""


def activity_announcement(activity):
    kind, sender = activity
    sender = clean_sender(sender)
    plural = plural_sender(sender)
    if kind == "recording":
        if not sender:
            return _("Someone is recording audio.")
        if plural:
            return _("{sender} are recording audio.").format(sender=sender)
        return _("{sender} is recording audio.").format(sender=sender)
    if not sender:
        return _("Someone is typing.")
    if plural:
        return _("{sender} are typing.").format(sender=sender)
    return _("{sender} is typing.").format(sender=sender)


def new_messages(count):
    return ngettext("{count} new message", "{count} new messages", count).format(count=count)


def history_entry(title, text):
    title = (title or "").strip()
    return _("{chat}: {text}").format(chat=title, text=text) if title else text
