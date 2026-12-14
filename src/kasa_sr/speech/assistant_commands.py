"""Interpret speech as a small set of local assistant actions."""
import re


def interpret_request(text: str) -> str | None:
    words = " ".join(re.findall(r"[a-z]+", text.casefold()))
    words = re.sub(r"^(?:please )?(?:(?:could|can|would) you )?(?:please )?", "", words)
    words = re.sub(r" please$", "", words)
    phrases = {
        "cancel": {"cancel", "never mind", "nothing"},
        "time": {"what time is it", "tell me the time", "what is the time"},
        "notepad": {"open notepad", "start notepad", "launch notepad"},
        "calculator": {"open calculator", "open the calculator", "start calculator"},
        "explorer": {"open file explorer", "open my files", "open explorer"},
        "draft": {"draft a whatsapp message", "write a whatsapp message", "reply on whatsapp",
                  "help me reply on whatsapp", "help me write a whatsapp message"},
    }
    return next((action for action, aliases in phrases.items() if words in aliases), None)
