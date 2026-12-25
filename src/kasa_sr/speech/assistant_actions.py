"""What Kasa Assistant can do beyond its fixed answers: run Kasa's own commands by voice, open anything by
name (folders, apps, websites, files) and type for you.

Everything here only reads the request; the runtime does the work. Kept free of Windows calls so it is tested
everywhere.
"""

from __future__ import annotations

import re
from typing import Iterable, List, Optional, Sequence, Tuple

from .assistant_commands import _key_words_match, _RISKY, normalize_request, is_negative_command, _request_similarity

# Kasa commands the assistant can run, by the name they are registered under (core/input_manager.py), with
# ways people say them. The same command as its keyboard shortcut runs, so nothing is built twice.
KASA_COMMANDS = {
    # The real mouse, for controls that only answer a click. Phrases name the mouse so "click Send" still goes to
    # activate_control (which finds the control by name) and is never taken as a blind click.
    "mouse_left_click": {"left click", "click the mouse", "mouse click", "click here with the mouse"},
    "mouse_right_click": {"right click", "right click here", "click the right mouse button", "open the context menu"},
    "mouse_to_focus": {"move the mouse here", "bring the mouse here", "put the mouse here", "move the mouse to this"},
    "say_all": {"read from here", "read all", "read everything", "say all", "read continuously",
                "read the whole page", "read the whole document", "keep reading", "continue reading"},
    "read_edit_selection": {"read the selection", "read what is selected", "read selected text", "read my selection"},
    "read_line": {"read this line", "read the current line", "repeat this line"},
    "read_word": {"read this word", "read the current word"},
    "read_char": {"read this letter", "read the current character", "what letter is this"},
    "ocr_focused": {"read this with ocr", "read the text in this picture", "read text in this image",
                    "recognize text here", "ocr this"},
    "translate_twi": {"translate this to twi", "translate this into twi", "read this in twi", "translate the document to twi",
                      "read the document in twi", "translate to twi"},
    "transcribe_all_voice": {"transcribe all voice notes", "transcribe all voice messages", "read my voice notes",
                             "read all voice notes", "read my voice messages", "transcribe every voice note",
                             "write out all the voice notes"},
    "transcribe_audio": {"transcribe this voice message", "transcribe the voice message", "transcribe this voice note",
                         "what does this voice note say", "what does this voice message say", "transcribe this audio",
                         "transcribe the audio", "write out this voice message", "read this voice note",
                         "transcribe what is playing"},
    "ai_describe": {"describe this", "describe this picture", "describe this image", "what is in this picture",
                    "describe the chart", "describe this chart", "describe the chart on this dashboard",
                    "what is in this image", "what is this picture", "describe the photo"},
    "ai_recognize": {"describe my screen", "describe the screen", "what does the screen look like"},
    "describe_scene": {"describe this video", "what is happening in this video", "describe the video"},
    "read_paper": {"read a document", "open the document reader", "read a paper", "read handwriting",
                   "scan a page", "read a letter", "read a printed page"},
    "read_pdf": {"read a pdf", "open a pdf", "read a pdf file"},
    "notification_history": {"read my notifications", "notification history", "what notifications did i miss",
                             "read notifications"},
    "clipboard_history": {"clipboard history", "what did i copy", "read my clipboard", "read the clipboard"},
    "find_text": {"find on this page", "search this page", "find text", "find a word"},
    "elements_list": {"show the elements list", "list links", "list the links", "list headings", "list the headings"},
    "speech_viewer": {"toggle speech viewer", "speech viewer"},
    "open_speech_history": {"speech history", "what did you say", "repeat what you said", "say that again"},
    "check_update": {"check for updates", "update kasa", "is there an update"},
    "whats_new_history": {"what's new", "whats new", "what is new in kasa", "show what's new", "kasa updates history"},
    "open_getting_started": {"open kasa academy", "kasa academy", "open the academy", "teach me kasa", "start a lesson"},
    "open_settings": {"open kasa settings", "kasa settings", "change kasa settings"},
    "vdj_install_bridge": {"install virtual dj bridge", "install virtualdj bridge", "install kasa bridge",
                           "install the virtual dj plugin", "fix virtual dj"},
    "chat_latest": {"read the latest message", "read the last message", "read the newest message", "latest message"},
    "review_chat_messages": {"read my whatsapp messages", "read my messages", "review my messages"},
    "sound_recorder": {"start recording", "record my voice", "record audio", "make a recording", "record a voice note",
                       "test my microphone"},
    "restart_speech": {"restart speech", "fix speech", "speech is not working", "reset speech"},
    "read_window_title": {"read the title", "what is the title", "what window is this", "which window am i in"},
    "where_am_i": {"where am i", "where is my cursor", "what am i on", "what is focused"},
    "time_and_battery": {"how much battery do i have", "how much battery is left", "what is the battery", "battery level", "how much battery", "what is my battery", "battery percentage",
                         "how much charge is left", "is my laptop charging"},
    "speech_rate_up": {"speak faster", "talk faster", "read faster", "increase the speech rate", "faster please"},
    "speech_rate_down": {"speak slower", "talk slower", "read slower", "slow down", "reduce the speech rate"},
    "repeat_last_spoken": {"repeat that", "repeat the last thing", "what was that", "say it again"},
    "open_help_search": {"keyboard help", "what keys can i use", "list kasa keys", "kasa commands"},
    "tab_list": {"list my tabs", "what tabs are open", "show my tabs", "which tabs are open"},
    "report_formatting": {"what font is this", "read the formatting", "is this bold", "what is the font size"},
    "ai_ask": {"ask about the screen", "ask a question about the screen", "i have a question about the screen"},
    "explore_objects": {"explore the screen", "explore this window", "let me explore the screen"},
    "chat_toggle": {"stop reading whatsapp messages", "start reading whatsapp messages",
                    "turn whatsapp announcements on", "turn whatsapp announcements off"},
}

# Folders people ask for by name, opened through Windows' own names (they follow OneDrive and moved folders).
FOLDERS = {
    "desktop": ("shell:Desktop", "Desktop"), "documents": ("shell:Personal", "Documents"),
    "downloads": ("shell:Downloads", "Downloads"), "music": ("shell:My Music", "Music"),
    "pictures": ("shell:My Pictures", "Pictures"), "photos": ("shell:My Pictures", "Pictures"),
    "videos": ("shell:My Video", "Videos"), "this pc": ("shell:MyComputerFolder", "This PC"),
    "my computer": ("shell:MyComputerFolder", "This PC"), "recycle bin": ("shell:RecycleBinFolder", "Recycle Bin"),
    "home": ("shell:Profile", "your home folder"), "onedrive": ("shell:OneDrive", "OneDrive"),
    "recent files": ("shell:Recent", "Recent files"), "startup folder": ("shell:Startup", "Startup"),
}

# Websites people name without saying ".com". Anything that looks like an address also works.
WEBSITES = {
    "youtube": "https://www.youtube.com", "google": "https://www.google.com", "gmail": "https://mail.google.com",
    "facebook": "https://www.facebook.com", "wikipedia": "https://www.wikipedia.org", "twitter": "https://x.com",
    "x": "https://x.com", "instagram": "https://www.instagram.com", "linkedin": "https://www.linkedin.com",
    "whatsapp web": "https://web.whatsapp.com", "chat gpt": "https://chatgpt.com", "chatgpt": "https://chatgpt.com",
    "claude": "https://claude.ai", "github": "https://github.com", "jumia": "https://www.jumia.com.gh",
    "bbc news": "https://www.bbc.com/news", "myjoyonline": "https://www.myjoyonline.com",
    "netwave store": "https://store.netwavesolution.net", "filipika": "https://filipika.org",
}

# Files Kasa Assistant will not start: opening them runs a program. You can still open them yourself.
PROGRAM_EXTENSIONS = {".exe", ".msi", ".bat", ".cmd", ".com", ".ps1", ".vbs", ".vbe", ".js", ".jse", ".wsf",
                      ".scr", ".pif", ".hta", ".cpl", ".msc", ".reg", ".jar", ".lnk", ".url", ".appref-ms"}

_OPEN = re.compile(r"^(?:open|launch|start|run|show me|show|bring up|take me to|go to|visit|browse to|navigate to)"
                   r"\s+(?:up\s+)?(.+)$")
_TYPE = re.compile(r"^(?:type|write|enter|input|dictate|key in|put)[\s,:;.-]+(.+)$", re.S)
# Polite and filler words people say before the command ("hello assistant, can you please type ...").
_TYPE_LEAD = re.compile(
    r"^(?:(?:hey|hi|hello|ok|okay|please|kindly|just|now|so|kasa|assistant|"
    r"could you|can you|would you|will you|i want you to|i want to|i would like to|i need to|i would like you to|i'd like you to|i need you to|"
    r"help me|go ahead and|let's)[\s,.:;!]+)+", re.IGNORECASE)
# Words between the command and the message ("type for me the following: ...").
_TYPE_GAP = re.compile(
    r"^(?:(?:for me|out|in|it|this|these|the following|following|the words?|the text|the message|the sentence|"
    r"a message saying|a message that says|saying|that says|this message|these words|exactly)[\s,.:;-]+)+",
    re.IGNORECASE)
# Words after the message that belong to the request, not to the message ("... for me please").
_TYPE_TAIL = re.compile(r"(?:[\s,]+(?:for me|please|thank you|thanks))+[\s.!]*$", re.IGNORECASE)
_ADDRESS = re.compile(r"^[a-z0-9-]+(?:\.[a-z0-9-]+)+(?:/\S*)?$")


def kasa_command(text: str) -> Optional[str]:
    """The Kasa command a request asks for, or None. Same tidying and safety rules as the fixed answers."""
    words = normalize_request(text)
    if not words or is_negative_command(text):
        return None
    for command, phrases in KASA_COMMANDS.items():
        if words in phrases:
            return command
    said = set(words.split())
    if said & _RISKY:
        return None
    from difflib import SequenceMatcher
    best, score = None, 0.0
    tied = False
    similar = _request_similarity()
    for command, phrases in KASA_COMMANDS.items():
        if command in ("mouse_left_click", "mouse_right_click"):
            continue
        for phrase in sorted(phrases):
            matcher = SequenceMatcher(None, words, phrase)
            if matcher.real_quick_ratio() < max(.82, score) or matcher.quick_ratio() < max(.82, score):
                continue
            if not _key_words_match(said, phrase, similar=similar):
                continue
            ratio = matcher.ratio()
            if ratio > score:
                best, score, tied = command, ratio, False
            elif ratio == score and command != best:
                tied = True
    return best if score >= .82 and not tied else None


def open_target(text: str) -> Optional[Tuple[str, str]]:
    """("kasa_browser", ""), ("folder", key), ("website", url) or ("name", what was named) for an open request."""
    raw = text.strip().rstrip("?.!")
    lowered = raw.casefold().replace("’", "'")
    lowered = re.sub(r"\s+dot\s+", ".", lowered)  # "google dot com"
    lowered = re.sub(r"^(?:(?:hey|ok|okay|please|kasa|assistant|could you|can you|would you)[ ,]+)+", "", lowered)
    from .assistant_commands import _SPELLINGS
    for pattern, word in _SPELLINGS:
        lowered = pattern.sub(word, lowered)  # "open whats app" is WhatsApp, not a program called "whats"
    match = _OPEN.match(lowered)
    if not match:
        return None
    going = lowered.split()[0] in ("go", "visit", "browse", "navigate", "take")
    what = re.sub(r"(?:\s+(?:please|for me|now|in kasa browser|in the browser|website|web site|site))+$", "",
                  match[1]).strip()
    what = re.sub(r"^(?:the|my|a|an)\s+", "", what).strip()
    if not what or set(what.split()) & (_RISKY - {"and"}):
        return None
    if what in ("kasa browser", "the kasa browser", "browser", "web browser", "kasa web browser"):
        return ("kasa_browser", "")
    if what.startswith(("http://", "https://")) or _ADDRESS.match(what.replace(" ", "")):
        address = what.replace(" ", "")
        return ("website", address if address.startswith("http") else "https://" + address)
    folder = re.sub(r"\s+folder$", "", what)
    if folder in FOLDERS:
        return ("folder", folder)
    if what in WEBSITES:
        return ("website", WEBSITES[what])
    if going:
        return ("website", WEBSITES.get(what, "https://www.bing.com/search?q=" + re.sub(r"\s+", "+", what)))
    return ("name", re.sub(r"\s+(?:file|document|app|application|program)$", "", what).strip())


_SPOKEN_PUNCTUATION = (
    (r"\s*\b(?:new paragraph)\b\s*", "\n\n"), (r"\s*\b(?:new line|next line)\b\s*", "\n"),
    (r"\s*\b(?:full stop|period)\b", "."), (r"\s*\bcomma\b", ","), (r"\s*\bquestion mark\b", "?"),
    (r"\s*\bexclamation (?:mark|point)\b", "!"), (r"\s*\bcolon\b", ":"), (r"\s*\bsemicolon\b", ";"),
    (r"\bopen bracket\s*", "("), (r"\s*\bclose bracket\b", ")"), (r"\s*\bat sign\b\s*", "@"),
    (r"\bdash\b", "-"), (r"\bhyphen\b", "-"),
)


def split_and(text: str) -> Tuple[str, str]:
    """"open notepad and type hello" -> ("open notepad", "type hello"). One request at a time: Kasa does the first
    part and says what is left, so nothing unexpected runs (a second step may land in the wrong window)."""
    match = re.match(r"^(.+?)\s*(?:,\s*)?\b(?:and then|and|then)\b\s+(.+)$", text.strip(), re.IGNORECASE)
    if not match or not _OPEN.match(match[1].casefold().strip()):
        return text, ""
    return match[1].strip(" ,"), match[2].strip()


_CLOSE = re.compile(r"^(?:close|quit|exit|shut)\s+(?:the\s+|my\s+)?(.+?)(?:\s+(?:app|application|program|window))?$")


def close_target(text: str) -> Optional[str]:
    """"close WhatsApp" -> "whatsapp". This window / the window are the plain close command."""
    from .assistant_commands import normalize_request
    match = _CLOSE.match(normalize_request(text))
    if not match or match[1] in ("this", "it", "that", "window", "this window", "the window", "tab", "this tab"):
        return None
    return match[1]


def wants_dictation(text: str) -> bool:
    """A request to start dictating, not the literal instruction to put in the editor."""
    words = normalize_request(text)
    return bool(re.fullmatch(
        r"(?:type|write|enter|input|dictate|key in|put)(?: (?:something|some text|a message|a sentence|"
        r"a note|the text|the following|for me|it|it for me|this))?", words))


def typed_text(text: str) -> Optional[str]:
    """The words to type for "type ..." or "write ...", with spoken punctuation turned into marks."""
    # Only the message is typed: the command and the polite words around it are left out (19 December, Kasa
    # typed "for me hello how are you" when asked to "type for me hello how are you").
    if wants_dictation(text):
        return None
    raw = text.strip()
    lowered = _TYPE_LEAD.sub("", raw)
    match = re.match(_TYPE.pattern, lowered, re.S | re.IGNORECASE)
    if not match:
        return None
    words = lowered[match.start(1):].strip()
    # A duplicated command can be produced by the recognizer. Do not remove "type"
    # from a separate dictation turn, which deliberately preserves literal words.
    if re.match(r"^type[ ,:]+type[ ,:]+", lowered, re.IGNORECASE):
        words = re.sub(r"^type[ ,:]+", "", words, count=1, flags=re.IGNORECASE)
    words = _TYPE_GAP.sub("", words).strip()
    words = _TYPE_TAIL.sub("", words).strip() or words
    words = words.strip("\"'“”‘’").strip()  # "type, quote, hello" is often heard with the quote marks
    if not words or words.casefold().strip(" .!") in ("for me", "please", "for me please"):
        return None  # "type it for me" names nothing to type
    if re.match(r"^(?:a |an )?(?:whatsapp|what's app)\b", words, re.IGNORECASE):
        return None  # "write a WhatsApp message" is the draft helper
    for pattern, mark in _SPOKEN_PUNCTUATION:
        words = re.sub(pattern, mark, words, flags=re.IGNORECASE)
    words = re.sub(r"[ \t]+([,.?!:;)])", r"\1", words)
    words = re.sub(r"([.?!]\s+|\n)([a-z])", lambda m: m[1] + m[2].upper(), words)
    return words.strip(" ") or None


def best_matches(name: str, candidates: Iterable[Tuple[str, object]], limit: int = 8) -> List[Tuple[str, object]]:
    """Candidates (label, value) whose label best matches a spoken name: exact, then whole words, then close."""
    from difflib import SequenceMatcher
    wanted = " ".join(re.findall(r"[a-z0-9]+", name.casefold()))
    scored = []
    for label, value in candidates:
        plain = " ".join(re.findall(r"[a-z0-9]+", label.casefold()))
        if not plain:
            continue
        if plain == wanted:
            score = 3.0
        elif wanted and re.search(rf"\b{re.escape(wanted)}\b", plain):
            score = 2.0 + len(wanted) / len(plain)
        else:
            # Whole name, or the same number of words anywhere in it ("excell" against "Microsoft Excel").
            parts, size = plain.split(), max(1, len(wanted.split()))
            windows = [" ".join(parts[i:i + size]) for i in range(max(1, len(parts) - size + 1))]
            score = max([SequenceMatcher(None, wanted, plain).ratio()]
                        + [0.97 * SequenceMatcher(None, wanted, w).ratio() for w in windows])
            if score < 0.8:
                continue
        scored.append((score, label, value))
    scored.sort(key=lambda item: (-item[0], len(item[1])))
    return [(label, value) for _score, label, value in scored[:limit]]


def is_program(path_name: str) -> bool:
    lowered = path_name.casefold()
    return any(lowered.endswith(ext) for ext in PROGRAM_EXTENSIONS)


def help_text() -> str:
    return ("You can ask me the time or date; to open any folder, app, website or file by name, like open Music, "
            "open WhatsApp, go to YouTube or open my budget file; to type something, like type hello comma how are "
            "you; to read from here, read the selection, read my notifications or describe this picture; to read "
            "a document or a PDF; to start recording; to search the web; to find or press a button on a web page; "
            "to move to the next control or previous control, or ask where am I; to activate a named button after confirmation; "
            "to edit what you type, like delete the last word, undo, "
            "select all, copy, paste or save; to turn the volume up or down, pause or skip music, scroll up or down, minimise, switch "
            "or close windows, open or close tabs, take a screenshot, or open Wi-Fi and Bluetooth settings; to tell you the "
            "battery or speak faster; and to help draft a WhatsApp message.")


def all_phrases(groups: Sequence[dict]) -> List[str]:
    return sorted({phrase for group in groups for phrases in group.values() for phrase in phrases})
