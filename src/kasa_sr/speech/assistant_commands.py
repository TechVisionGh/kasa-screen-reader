"""Interpret speech as a small set of local assistant actions."""
import re


def interpret_request(text: str) -> str | None:
    words = " ".join(re.findall(r"[a-z]+", text.casefold()))
    words = re.sub(r"^(?:please )?(?:(?:could|can|would) you )?(?:please )?", "", words)
    words = re.sub(r" please$", "", words)
    phrases = {
        "cancel": {"cancel", "never mind", "nothing"},
        "help": {"help", "what can you do", "what can i ask you", "list commands"},
        "focus": {"read what is focused", "read the focused control", "where am i", "read current control"},
        "window": {"read the window title", "what window am i in", "what window is open", "read window title"},
        "date": {"what is today s date", "what is the date", "tell me the date", "what day is it"},
        "downloads": {"open downloads", "open my downloads", "open the downloads folder"},
        "documents": {"open documents", "open my documents", "open the documents folder"},
        "settings": {"open windows settings", "open system settings"},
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
        "time": {"what time is it", "tell me the time", "what is the time"},
        "sound_recorder": {"open sound recorder", "open windows sound recorder", "open voice recorder"},
        "notepad": {"open notepad", "start notepad", "launch notepad"},
        "calculator": {"open calculator", "open the calculator", "start calculator"},
        "explorer": {"open file explorer", "open my files", "open explorer"},
        "draft": {"draft a whatsapp message", "write a whatsapp message", "reply on whatsapp",
                  "help me reply on whatsapp", "help me write a whatsapp message"},
    }
    return next((action for action, aliases in phrases.items() if words in aliases), None)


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


def web_search_query(text: str) -> str | None:
    match = re.fullmatch(
        r"(?:please\s+)?(?:(?:could|can|would) you\s+)?(?:please\s+)?"
        r"(?:search(?: the (?:web|internet))? for|look up)\s+(.+)",
        text.strip(), re.IGNORECASE,
    )
    if not match:
        return None
    return " ".join(match[1].split()).rstrip("?.!")[:300] or None
