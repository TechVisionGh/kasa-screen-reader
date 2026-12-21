"""Interpret speech as a small set of local assistant actions."""
import re


COMMAND_PHRASES = {
    "dictation_request": {"type", "type something", "write something", "dictate something", "type some text",
                          "type a message", "type a sentence", "type for me", "i want to type something",
                          "i want to write something", "can you type something"},
    "cancel": {"thank you", "thanks", "no thank you kasa", "that will be all", "cancel that", "never mind that", "no", "no thank you", "that is all", "nothing else", "i am done", "goodbye", "bye", "exit", "quit", "stop listening", "cancel", "never mind", "nothing", "stop", "forget it", "no thanks"},
    "help": {"help", "what can you do", "what can i ask you", "list commands", "what can i say", "how do i use this computer", "teach me how to use the computer", "help me get started"},
    "focus": {"read what is focused", "read the focused control", "where am i", "read current control"},
    "window": {"what app is open", "what app is this", "which app is this", "what program is this", "what app am i in", "which app am i in", "read the window title", "what window am i in", "what window is open", "read window title"},
    "date": {"what is today s date", "what is the date", "tell me the date", "what day is it"},
    "downloads": {"open downloads", "open my downloads", "open the downloads folder", "open my downloaded documents",
                  "open my downloaded files"},
    "form_needs": {"what does this form need", "what information is required", "what does this form ask for",
                   "what fields are on this form", "read the form", "what information does this form need",
                   "find the application form and tell me what information is required"},
    "form_problems": {"what is stopping this form", "what is preventing this form from being submitted",
                      "why will this form not submit", "why will the form not submit", "read the error message",
                      "read the error and move me to the field", "what is wrong with this form", "find the error",
                      "read the error message and move me to the affected field"},
    "find_upload": {"locate the upload button", "find the upload button", "where is the upload button",
                    "find the attach button", "where do i upload"},
    "latest_message": {"read my last message on whatsapp", "read the last whatsapp message", "read the latest whatsapp message", "read my latest message", "find the latest message", "go to the latest message", "read the latest message",
                       "find the latest message in this conversation", "last message"},
    "documents": {"open documents", "open my documents", "open the documents folder"},
    "settings": {"open settings", "settings", "open the settings", "windows settings", "open computer settings", "open windows settings", "open system settings"},
    "page_overview": {"what is on this page", "describe this page", "read this page", "scan this page"},
    "screen_ocr": {"what is on the screen", "what is on my screen", "scan the screen",
                   "read visible text", "read the screen", "check the screen"},
    "next_line": {"next line", "read the next line", "go to the next line"},
    "previous_line": {"previous line", "read the previous line", "go to the previous line"},
    "next_heading": {"next heading", "go to the next heading", "find the next heading"},
    "previous_heading": {"previous heading", "go to the previous heading"},
    "list_controls": {"list controls", "list the controls", "what controls are available"},
    "list_buttons": {"what buttons are on this page", "list buttons", "list the buttons"},
    "close_review": {"close screen review", "leave screen review", "stop screen review"},
    "activate_control": {"activate this control", "activate current control", "press this button",
                         "press the current button", "activate the current control"},
    "inspect_controls": {"inspect page controls", "find unlabeled controls", "open page controls"},
    "download_media": {"download this media", "download this video", "download this audio",
                       "save this video", "save this audio"},
    "nearby_text": {"read nearby text", "what is near this control", "inspect this control",
                    "help identify this control"},
    "time": {"what time is it", "tell me the time", "what is the time", "what is the time now", "the time"},
    "sound_recorder": {"open sound recorder", "open windows sound recorder", "open voice recorder"},
    "notepad": {"open notepad", "start notepad", "launch notepad"},
    "calculator": {"open calculator", "open the calculator", "start calculator"},
    "explorer": {"open file explorer", "open my files", "open explorer"},
    # Editing the text box you are in (run once the microphone is released; never in a password box).
    "edit_delete_letter": {"delete the last letter", "delete the last character", "backspace", "delete a letter",
                           "remove the last letter"},
    "edit_delete_word": {"delete the last word", "delete a word", "remove the last word", "delete the word",
                         "delete that word", "delete the previous word"},
    "edit_delete_line": {"delete this line", "delete the line", "clear this line", "remove this line",
                         "delete the current line"},
    "edit_delete_all": {"delete everything", "delete all the text", "clear everything", "clear the text box",
                        "delete all", "erase everything", "clear the box"},
    "edit_undo": {"undo", "undo that", "undo the last change", "take that back"},
    "edit_redo": {"redo", "redo that"},
    "edit_select_all": {"select all", "select everything", "select all the text"},
    "edit_copy": {"copy", "copy that", "copy the selection", "copy it"},
    "edit_cut": {"cut", "cut that", "cut the selection"},
    "edit_paste": {"paste", "paste it", "paste here", "paste the clipboard"},
    "edit_new_line": {"new line", "press enter", "next line please", "go to a new line"},
    "edit_new_paragraph": {"new paragraph", "start a new paragraph"},
    "edit_end": {"go to the end", "go to the end of the text", "move to the end"},
    "edit_start": {"go to the start", "go to the beginning", "go to the top of the text", "move to the start"},
    "edit_tab": {"press tab", "tab", "next control", "go to the next control", "move to the next control", "next field", "move to the next field"},
    "edit_previous_tab": {"shift tab", "press shift tab", "previous control", "go to the previous control", "move to the previous control", "previous field", "go to the previous field"},
    "edit_escape": {"press escape", "escape"},
    "edit_save": {"save", "save the file", "save this", "save my work", "save it"},
    # Everyday computer tasks: sound, music, windows, browser tabs and Windows settings.
    "pc_volume_up": {"turn it up", "increase volume", "turn up", "volume higher", "volume up a bit", "a bit louder", "little louder", "volume up", "turn up the volume", "louder", "increase the volume", "raise the volume",
                     "make it louder", "turn the volume up"},
    "pc_volume_down": {"turn it down", "decrease volume", "reduce volume", "turn down", "volume lower", "volume down a bit", "a bit softer", "little softer", "volume down", "turn down the volume", "softer", "reduce the volume", "lower the volume",
                       "make it softer", "turn the volume down", "quieter"},
    "pc_mute": {"mute", "mute the sound", "unmute", "unmute the sound", "turn off the sound", "turn on the sound",
                "mute the computer"},
    "pc_play_pause": {"pause", "play", "resume", "pause it", "play it", "pause music", "play music", "stop playing", "play the music", "pause the music", "resume the music", "stop the music", "pause the song",
                      "play the song", "pause the video", "play the video", "resume playing", "pause playing"},
    "pc_next_track": {"next song", "next track", "skip this song", "play the next song", "skip the song"},
    "pc_previous_track": {"previous song", "previous track", "play the previous song", "last song",
                          "go back a song"},
    "pc_minimize": {"minimize", "minimise", "minimize this window", "minimize the window", "minimise this window", "minimise the window",
                    "hide this window"},
    "pc_maximize": {"maximize", "maximise", "maximize this window", "maximize the window", "maximise this window", "maximise the window",
                    "make this window bigger", "make the window full screen"},
    "pc_switch_window": {"switch window", "switch windows", "switch to the next window", "next window",
                         "go to the other window", "change window"},
    "pc_show_desktop": {"show the desktop", "go to the desktop", "minimize everything", "show desktop",
                        "take me to the desktop"},
    "pc_scroll_down": {"scroll down", "page down", "scroll down a page", "move down a page"},
    "pc_scroll_up": {"scroll up", "page up", "scroll up a page", "move up a page"},
    "pc_close_window": {"close this window", "close the window", "close this app", "close this program",
                        "close this application"},
    "pc_lock": {"lock the computer", "lock my computer", "lock the screen", "lock my pc", "lock the pc"},
    "pc_screenshot": {"take a screenshot", "screenshot", "capture the screen", "take a picture of the screen",
                      "save a screenshot"},
    "pc_new_tab": {"open a new tab", "new tab", "open new tab"},
    "pc_close_tab": {"close this tab", "close the tab", "close tab"},
    "pc_next_tab": {"next tab", "go to the next tab", "switch tab", "switch to the next tab"},
    "pc_previous_tab": {"previous tab", "go to the previous tab", "last tab"},
    "pc_reload": {"refresh", "reload page", "reload the page", "refresh the page", "reload", "refresh this page", "reload this page"},
    "pc_back": {"go back", "go back a page", "previous page", "back to the last page"},
    "pc_forward": {"go forward", "go forward a page", "forward a page"},
    "pc_address_bar": {"go to the address bar", "address bar", "type an address", "type a website address"},
    "pc_wifi_settings": {"open wi fi settings", "wi fi settings", "connect to wi fi", "open wifi settings", "wifi settings", "connect to wifi", "wi-fi settings",
                         "connect to the internet"},
    "pc_bluetooth_settings": {"open bluetooth", "bluetooth", "open bluetooth settings", "bluetooth settings", "connect bluetooth",
                              "connect my headphones", "pair a bluetooth device"},
    "pc_sound_settings": {"open sound settings", "sound settings", "change my speakers", "choose my speakers"},
    "pc_display_settings": {"open display settings", "display settings", "screen settings"},
    "pc_windows_update": {"check for windows updates", "windows update", "update windows"},
    "whatsapp_voice_send": {"send whatsapp message", "send a message on whatsapp", "send message on whatsapp", "dictate whatsapp message", "dictate a message on whatsapp", "send a whatsapp message", "dictate a whatsapp message"},
    "draft": {"draft a whatsapp message", "write a whatsapp message", "reply on whatsapp",
              "help me reply on whatsapp", "help me write a whatsapp message"},
}


# Spoken English is looser than a list of phrases: "hey Kasa, what's the time now please" should work like
# "what time is it", and a recognizer may drop or swap a short word. Matching happens in three steps:
#   1. tidy the words (contractions, greetings, "please", "for me"), then look for an exact phrase;
#   2. read-only questions (time, date, where am I, help) are also found by their key words;
#   3. otherwise the closest phrase is accepted if it is close enough. Commands that act (press a control,
#      download, draft a message) need a closer match, and nothing is matched when the request adds words like
#      delete, send or pay that the command does not have: "open Notepad and delete my files" stays unknown.
_CONTRACTIONS = {"what's": "what is", "whats": "what is", "where's": "where is", "i'm": "i am", "it's": "it is",
                 "today's": "today s", "let's": "let us", "what're": "what are", "can't": "cannot",
                 "won't": "will not", "doesn't": "does not", "isn't": "is not", "don't": "do not",
                 "didn't": "did not", "wouldn't": "would not"}
_LEADING = re.compile(r"^(?:(?:hey|hi|hello|ok|okay|yes|so|now|um|uh|please|kindly|and)\s+)*"
                      r"(?:(?:kasa|assistant)\s+)?(?:please\s+)?"
                      r"(?:(?:could|can|would|will) you\s+(?:please\s+)?)?"
                      r"(?:(?:i want you to|i want to|i would like to|i d like to|i need to|help me to|let me)\s+)?")
_TRAILING = re.compile(r"(?:\s+(?:please|for me|now|thanks|thank you|kasa|assistant|right now))+$")
_RISKY = {"delete", "remove", "erase", "format", "send", "pay", "buy", "uninstall", "wipe", "transfer", "post",
          "submit", "and", "then"}
# Commands that act at once need a closer match. Drafting is not one: it only prepares words that you hear and
# confirm ("copy draft") before anything is used.
_ACTING = {"activate_control", "download_media", "edit_delete_all", "edit_delete_line", "pc_close_window", "pc_lock",
           "pc_mute", "edit_paste", "edit_cut", "edit_copy", "edit_undo", "edit_redo", "edit_select_all",
           "edit_delete_letter", "edit_delete_word", "edit_save"}
_KEYWORD_RULES = (
    ("time", re.compile(r"^(?:what|tell me|say)\b.*\btime\b|^time$")),
    ("date", re.compile(r"\b(?:date|what day)\b")),
    ("focus", re.compile(r"^where am i\b|\bwhat is focused\b|\bwhat is selected\b")),
    ("help", re.compile(r"^(?:help|what (?:can|do) you do|what can i (?:ask|say))\b")),
    # Reading moves only read, so their key words are enough even if a word around them is misheard
    # ("we're the next line" for "read the next line").
    ("next_line", re.compile(r"\bnext line\b")), ("previous_line", re.compile(r"\bprevious line\b")),
    ("next_heading", re.compile(r"\bnext heading\b")), ("previous_heading", re.compile(r"\bprevious heading\b")),
)


# How recognizers tend to write Kasa's own words.
# "What app is this" is a question, not WhatsApp: a question word after "what app" keeps the words as they are.
_SPELLINGS = ((re.compile(r"\b(?:what'?s|whats|watts?|wats|what|awards?) ?app\b(?!\s+(?:is|am|are|was|do|does|did|"
                          r"should|can|could|would|will|has|have|opens?|plays?|this|that|i|am)\b)"
                          r"|\bwhat sap\b|\bwatsapp\b"), "whatsapp"),
              (re.compile(r"\b(?:casa|kassa|kaza|kasah|kasser)\b"), "kasa"))


def normalize_request(text: str) -> str:
    lowered = text.casefold().replace("\u2019", "'")
    for pattern, word in _SPELLINGS:
        lowered = pattern.sub(word, lowered)
    for short, full in _CONTRACTIONS.items():
        lowered = re.sub(rf"\b{re.escape(short)}\b", full, lowered)
    words = " ".join(re.findall(r"[a-z]+", lowered))
    for _ in range(2):
        words = _TRAILING.sub("", _LEADING.sub("", words)).strip()
    return words


_FILLER = {"what", "is", "the", "a", "an", "my", "this", "that", "to", "of", "on", "in", "it", "me", "you", "i",
           "am", "are", "can", "do", "for", "with", "at", "s", "now", "please", "go", "tell"}


_SOFT = {"open", "read", "find", "go", "show", "start", "launch", "take", "tell", "get", "check", "write", "help",
         "say", "give", "draft", "please", "list", "make"}


def _similar(a: str, b: str) -> bool:
    from difflib import SequenceMatcher
    return a == b or (min(len(a), len(b)) >= 4 and SequenceMatcher(None, a, b).ratio() >= 0.75)


def _key_words_match(said: set, alias: str, *, similar=_similar) -> bool:
    """The words that make a command what it is (date, calculator, documents) must be there, allowing a small
    recognition slip ("lines" for "line"). "What is the weather" is not "what is the date". A longer command
    may miss one ("graph a whatsapp message" is still a draft), and at most one unknown word may be added."""
    keys = [w for w in alias.split() if w not in _FILLER]
    content = [w for w in said if w not in _FILLER]
    if not keys:
        return True
    found = sum(1 for k in keys if any(similar(k, w) for w in content))
    unknown = sum(1 for w in content if not any(similar(k, w) for k in keys))
    missing = [k for k in keys if not any(similar(k, w) for w in content)]
    # Only a general verb may be missing ("graph a whatsapp message" is still a draft), never the word that tells
    # two commands apart: "open settings" once became "open wifi settings" by missing "wifi".
    allowed = 1 if len(keys) >= 3 and all(k in _SOFT for k in missing) else 0
    return len(missing) <= allowed and found >= len(keys) - allowed and unknown <= 1


def _request_similarity():
    from functools import lru_cache
    return lru_cache(maxsize=512)(_similar)


def is_negative_command(text: str) -> bool:
    """Do not accidentally turn a spoken prohibition into an action.

    Only check the command prefix: text such as "type do not enter" is literal dictation,
    and "search for never give up" is a search, not a prohibition.
    """
    words = normalize_request(text)
    return bool(re.match(r"^(?:(?:i|you) )?(?:do not|does not|did not|can not|cannot|will not|would not|"
                         r"should not|must not|never|not|don t|won t|no need to|no|avoid)\b", words))


def interpret_request(text: str) -> str | None:
    words = normalize_request(text)
    if not words:
        return None
    exact = next((action for action, aliases in COMMAND_PHRASES.items() if words in aliases), None)
    if exact:
        return exact
    if is_negative_command(text):
        return None
    said = set(words.split())
    for action, rule in _KEYWORD_RULES:
        if rule.search(words) and not (said & _RISKY) and len(said) <= 8:
            return action
    from difflib import SequenceMatcher
    best, best_score = None, 0.0
    tied = False
    similar = _request_similarity()
    for action, aliases in COMMAND_PHRASES.items():
        if action == "whatsapp_voice_send":
            continue  # Sending starts only from an exact supported request.
        for alias in sorted(aliases):
            extra = said - set(alias.split())
            if extra & _RISKY:
                continue
            matcher = SequenceMatcher(None, words, alias)
            # Both are upper bounds on the actual score; eliminate impossible candidates cheaply.
            if matcher.real_quick_ratio() < max(.8, best_score) or matcher.quick_ratio() < max(.8, best_score):
                continue
            if not _key_words_match(said, alias, similar=similar):
                continue
            score = matcher.ratio()
            if score > best_score:
                best, best_score, tied = action, score, False
            elif score == best_score and action != best:
                tied = True
    if best is None or tied:
        return None
    needed = 0.9 if best in _ACTING or best == "cancel" else 0.8
    return best if best_score >= needed else None


def control_target(text: str, *, activate: bool = False) -> tuple[str, str] | None:
    """Recognize a request to locate a named element without activating it."""
    words = " ".join(re.findall(r"[a-z0-9]+", text.casefold()))
    verb = r"(?:press|activate|click)" if activate else r"(?:find|locate|go to)"
    match = re.fullmatch(rf"(?:please )?{verb} (?:the )?(.+?) "
                         r"(button|link|heading|checkbox)(?: please)?", words)
    return (match[1], match[2]) if match else None


def matching_controls(items, name: str, kind: str) -> list[int]:
    return [index for index, item in enumerate(items)
            if item.kind == kind and not item.protected
            and " ".join(re.findall(r"[a-z0-9]+", (item.name or "").casefold())) == name]


_SECTION = re.compile(r"^(?:find|go to|take me to|where is|locate|show me)\s+(?:the\s+)?"
                      r"(registration|register|sign up|sign in|login|log in|contact|payment|checkout|search|application|"
                      r"download|downloads)\s*(?:section|page|form|link|button|area|part)?(?:\s+on this (?:page|website|site))?$")


def section_topic(text: str) -> str | None:
    """"Find the registration section on this website" -> "registration"."""
    match = _SECTION.match(normalize_request(text))
    return match[1] if match else None


def web_search_query(text: str) -> str | None:
    match = re.fullmatch(
        r"(?:please\s+)?(?:(?:could|can|would) you\s+)?(?:please\s+)?"
        r"(?:search(?: the (?:web|internet|google))?(?: for)?|google|look up|find out)\s+(.+)",
        text.strip(), re.IGNORECASE,
    )
    if not match:
        return None
    rest = " ".join(re.findall(r"[a-z0-9]+", match[1].casefold()))
    # "search this page" is Kasa's own find; "google" alone opens the site.
    if re.fullmatch(r"(?:(?:on |in )?(?:this|the) (?:page|document|website|site|window|box)|it|that|again)", rest):
        return None
    return " ".join(match[1].split()).rstrip("?.!")[:300] or None


_QUESTION = re.compile(r"^(?:what|who|whom|whose|where|when|why|how|which|is|are|was|were|can|could|does|do|did|"
                       r"will|would|should|tell me)\b")


def is_question(text: str) -> bool:
    """A question Kasa has no built-in answer for ("what is the weather"): the reply can point to web search."""
    return bool(_QUESTION.match(normalize_request(text)))


def without_prompt_echo(heard: str, prompt: str) -> str:
    """Drop Kasa's own prompt from the start of what the microphone heard. Through speakers the end of "Yes. How
    may I help you?" reaches the microphone before the user speaks (15 December: 8 words heard for "What time is
    it?", and nothing matched). The recording may have started partway through the prompt, so the heard start is
    compared with the prompt's ending."""
    import re as _re
    from difflib import SequenceMatcher
    words = (heard or "").split()
    said = _re.findall(r"[a-z']+", (prompt or "").casefold())
    if not words or len(said) < 2:
        return heard
    plain = [_re.sub(r"[^a-z']", "", w.casefold()) for w in words]
    if len(plain) >= 2 and plain == said[-len(plain):]:
        return ""  # only the assistant's own prompt was picked up, not a request
    best_k, best = 0, 0.0
    for k in range(2, min(len(plain) - 1, len(said)) + 1):  # always leave at least one word of the request
        score = SequenceMatcher(None, " ".join(plain[:k]), " ".join(said[-k:])).ratio()
        if k == 2 and score < 1.0:
            continue  # two words only when exactly the prompt's last two ("help you", "i'm listening")
        if score > best or (score == best and k > best_k):
            best_k, best = k, score
    return " ".join(words[best_k:]) if best >= 0.8 else heard
