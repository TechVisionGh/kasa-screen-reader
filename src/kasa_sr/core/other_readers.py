"""When another screen reader is running, Kasa goes to sleep so two voices never talk over each other.

Kasa looks at the running programs every couple of seconds. While NVDA, JAWS or Narrator runs, Kasa says once
that it is going to sleep, stops speaking and lets every key go straight through to the other screen reader
(NVDA and JAWS use Insert and Caps Lock too). When that screen reader closes, Kasa says it is back.
It is the screen reader *running* that counts, not one that is only installed.
"""
from __future__ import annotations

from typing import Iterable, Optional

# Program file names (lower case) and the name Kasa says. Only programs that speak: a magnifier alone, such as
# ZoomText without speech, can sensibly be used together with Kasa.
READERS = (
    ("nvda.exe", "NVDA"),
    ("jfw.exe", "JAWS"),
    ("narrator.exe", "Narrator"),
)


def running_reader(process_names: Iterable[str]) -> Optional[str]:
    """The name of another screen reader among the running programs, or None."""
    names = {(n or "").lower() for n in process_names}
    for exe, spoken in READERS:
        if exe in names:
            return spoken
    return None


def sleep_message(reader: str) -> str:
    return (f"{reader} is running, so Kasa is going to sleep to keep two voices from talking at once. "
            f"Kasa will come back when {reader} is turned off.")


def wake_message(reader: str) -> str:
    return f"{reader} is off. Kasa is back. You can go ahead."


class ReaderWatch:
    """Remembers what was running last time, so each change is announced exactly once."""

    WAKE_AFTER = 2  # checks in a row without it: NVDA restarting itself must not wake Kasa for a moment

    def __init__(self) -> None:
        self.reader: Optional[str] = None
        self._gone = 0

    def update(self, process_names: Iterable[str]) -> Optional[str]:
        """Returns what to say when the state changes, else None."""
        now = running_reader(process_names)
        if now is None and self.reader is not None:
            self._gone += 1
            if self._gone < self.WAKE_AFTER:
                return None
        self._gone = 0
        if now == self.reader:
            return None
        before, self.reader = self.reader, now
        if now is not None:
            return sleep_message(now)
        return wake_message(before or "The other screen reader")
