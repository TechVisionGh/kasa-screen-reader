"""A short, spoken summary of what changed, said once after Kasa updates itself. Keep each entry to one or two
plain sentences: it is heard, not read."""

WHATS_NEW = {
    "0.45.2": "Updates are quieter now, and Kasa tells you when it has been updated. Press Kasa A to talk to Kasa "
              "Assistant; the first time, Kasa offers its accurate speech recognizer, which understands you much "
              "better.",
    "0.45.1": "Kasa Assistant can open apps, files and websites by name, type for you, and run Kasa commands.",
    "0.45.0": "Kasa is much smaller, no longer freezes when WhatsApp is busy, and offers natural voices in Kasa "
              "settings.",
}


def summary(version: str) -> str:
    return WHATS_NEW.get(version, "")
