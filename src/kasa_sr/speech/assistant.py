"""Bounded, local command and confirmation logic for Kasa Assistant."""

from dataclasses import dataclass


def command_for(words: str) -> str:
    text = words.casefold().strip(" .!?")
    if text.startswith(("type", "dictate", "write")):
        return "dictate"
    if text.startswith(("chat", "send a message", "reply", "message")):
        return "message"
    if text in ("read paper", "read a document", "read document", "scan a document"):
        return "paper"
    if text in ("read the window", "read window", "read the screen", "read screen"):
        return "screen"
    if text in ("tell me the time", "what time is it", "time"):
        return "time"
    if text in ("cancel", "stop", "exit"):
        return "cancel"
    return "unknown"


def confirmed(words: str, confidence: float) -> bool:
    return confidence >= 0.80 and words.strip().casefold() == "yes"


@dataclass(frozen=True)
class EditTarget:
    hwnd: int
    control: str
    activity: int
    draft: str
    chat: str = ""

    def same_editor(self, current: "EditTarget") -> bool:
        return (self.hwnd, self.control, self.chat) == (current.hwnd, current.control, current.chat)

    def matches(self, current: "EditTarget | None") -> bool:
        return current == self
