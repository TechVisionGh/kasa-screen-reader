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
        "time": {"what time is it", "tell me the time", "what is the time"},
        "notepad": {"open notepad", "start notepad", "launch notepad"},
        "calculator": {"open calculator", "open the calculator", "start calculator"},
        "explorer": {"open file explorer", "open my files", "open explorer"},
        "draft": {"draft a whatsapp message", "write a whatsapp message", "reply on whatsapp",
                  "help me reply on whatsapp", "help me write a whatsapp message"},
    }
    return next((action for action, aliases in phrases.items() if words in aliases), None)
