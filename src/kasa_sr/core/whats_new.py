"""A short, spoken summary of what changed, said once after Kasa updates itself. Keep each entry to one or two
plain sentences: it is heard, not read."""

WHATS_NEW = {
    "0.45.5": "Keyboard mouse for controls that only answer a click. Kasa plus left bracket clicks, Kasa plus right bracket right clicks, and Kasa plus backslash moves the pointer to what is focused. In object navigation, C clicks, R right clicks, D double clicks and M moves the pointer, and Enter clicks when a control ignores activation. You can also ask the assistant to left click or right click.",
    "0.45.4": "Arrow keys in an empty text box say blank, like NVDA. Kasa Assistant listens more reliably; if its accurate recognizer cannot hear the microphone, Windows recognition takes over.",
    "0.45.3": "Typing sounds like NVDA: the word is not repeated after space, capitals say cap, Backspace says what "
              "it deleted, and symbols have NVDA's names. Each of these can be changed in Kasa settings.",
    "0.45.2": "Press Kasa A to talk to Kasa Assistant; the first time, Kasa offers its accurate speech recognizer. "
              "Browse mode lines are now at most 100 characters, like NVDA, and selecting text says what was "
              "selected or unselected. Updates are quieter, and Kasa tells you when it has been updated.",
    "0.45.1": "Kasa Assistant can open apps, files and websites by name, type for you, and run Kasa commands.",
    "0.45.0": "Kasa is much smaller, no longer freezes when WhatsApp is busy, and offers natural voices in Kasa "
              "settings.",
}


def summary(version: str) -> str:
    return WHATS_NEW.get(version, "")
