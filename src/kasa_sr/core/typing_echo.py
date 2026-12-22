"""Typing echo and caret-reading decisions (platform independent, unit-tested).

The keyboard hook reports ``char:<c>`` for printable keystrokes and ``nav:<vk>[:ctrl][:shift]`` for
caret keys. ``TypingEcho`` decides what to say immediately and whether the runtime should
read text at the caret through UI Automation afterwards (character, word or line).
Nothing is echoed for password fields or in private mode.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from ..speech.ghana_lexicon import GhanaSpeechLexicon

UNIT_CHARACTER, UNIT_WORD, UNIT_LINE, UNIT_PARAGRAPH = 0, 2, 3, 4

VK_BACK, VK_TAB, VK_RETURN, VK_DELETE = 0x08, 0x09, 0x0D, 0x2E
VK_PRIOR, VK_NEXT, VK_END, VK_HOME = 0x21, 0x22, 0x23, 0x24
VK_LEFT, VK_UP, VK_RIGHT, VK_DOWN = 0x25, 0x26, 0x27, 0x28

_WORD_CHARS = set("'_-")


# Marks that hold a place in the text but are not letters: U+FFFC stands for an embedded object (an emoji
# picture, an image, or a blank line in a web editor such as WhatsApp or Gmail), and the rest are invisible
# joiners and direction marks. Screen readers never name them: NVDA and JAWS say nothing for them, and Orca's
# developers note that the object should be presented, not the character (19 December: Kasa said "object
# replacement character" on every Backspace in WhatsApp).
PLACEHOLDER_CHARS = frozenset("\ufffc\u00ad\u200b\u200c\u200d\u200e\u200f\u2060\ufeff\ufe0e\ufe0f"
                              "\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")


def strip_placeholders(text: str) -> str:
    return "".join(ch for ch in text if ch not in PLACEHOLDER_CHARS)


def speakable_char(c: str) -> str:
    """How one character is spoken: 'space', 'comma', 'cap A' stays plain 'A'. Placeholders say nothing."""
    if c and all(ch in PLACEHOLDER_CHARS for ch in c):
        return ""
    if c == " ":
        return "space"
    if c in ("\r", "\n", "\r\n", ""):
        return "blank"
    if c == "\t":
        return "tab"
    name = GhanaSpeechLexicon.SYMBOL_NAMES.get(c)
    return name if name else c


def speakable_text(text: Optional[str]) -> Optional[str]:
    if text is None:
        return None
    if text and all(ch in PLACEHOLDER_CHARS or ch in "\r\n" for ch in text):
        return "blank"  # an embedded object or blank line in a web editor: what NVDA says on an empty line
    text = strip_placeholders(text)
    if len(text) <= 2 and text.strip("\r\n") == "":
        return "blank"
    if len(text.strip("\r\n")) == 1:
        return speakable_char(text.strip("\r\n"))
    stripped = text.rstrip("\r\n")
    return stripped if stripped.strip() else "blank"


@dataclass
class EchoResult:
    speak: Optional[str] = None
    caret_unit: Optional[int] = None  # ask the runtime to read this unit at the caret
    secret: bool = False  # a password letter: speak it, record it nowhere


class TypingEcho:
    def __init__(self, echo_characters: bool = True, echo_words: bool = True) -> None:
        self.echo_characters = echo_characters
        self.echo_words = echo_words
        self.password_letters = False  # say the letters typed in password boxes instead of "star" (a setting)
        self._word: List[str] = []
        self._typed: List[str] = []  # characters typed since the caret last moved, for Backspace

    def reset(self) -> None:
        self._word.clear()
        self._typed.clear()
        self._secret_len = 0  # hidden fields: how many characters, and where the caret is (never what)
        self._secret_pos = 0

    def _secret(self) -> None:
        if not hasattr(self, "_secret_len"):
            self._secret_len = self._secret_pos = 0

    def note_typed(self, text: str) -> None:
        """Text typed for you (Kasa Assistant): Backspace then says what it deletes, as for your own typing."""
        for c in text:
            if c in "\r\n":
                self._typed.clear()
            else:
                self._typed.append(c)
        if len(self._typed) > 256:
            del self._typed[:-256]

    def on_char(self, c: str, protected: bool = False) -> EchoResult:
        if protected:  # like NVDA: "star" for each character, never the character
            self._secret()
            self._secret_len += 1
            self._secret_pos += 1
            if self.password_letters and self.echo_characters:
                # The letter itself, once, for the person typing: the screen still shows dots, and the letter is
                # kept nowhere (not here, not in speech history, braille, the viewer or remote help).
                return EchoResult(speakable_char(c), secret=True)
            return EchoResult("star")
        self._typed.append(c)
        if len(self._typed) > 256:
            del self._typed[:128]
        if c.isalnum() or c in _WORD_CHARS:
            self._word.append(c)
            return EchoResult(speakable_char(c) if self.echo_characters else None)
        word = "".join(self._word)
        self._word.clear()
        if self.echo_words and word:
            # Word first; a following 'space' adds nothing, other symbols are named after it.
            if c == " " or not self.echo_characters:
                return EchoResult(word)
            return EchoResult(f"{word} {speakable_char(c)}")
        return EchoResult(speakable_char(c) if self.echo_characters else None)

    def on_nav(self, vk: int, ctrl: bool = False, protected: bool = False, editable: bool = True,
               shift: bool = False) -> EchoResult:
        if protected:
            return self._secret_nav(vk, ctrl)
        if vk == VK_BACK:
            if not self.echo_characters:
                # You chose not to hear typed characters: deletions stay quiet too, as with NVDA and JAWS.
                if self._typed:
                    self._typed.pop()
                if self._word:
                    self._word.pop()
                return EchoResult()
            if ctrl or shift:
                # The app can delete a word or a selection, not just the last typed character.
                self._typed.clear()
                self._word.clear()
                return EchoResult()
            if self._typed:
                gone = self._typed.pop()
                if self._word:
                    self._word.pop()
                return EchoResult(speakable_char(gone))
            return EchoResult()  # deleted text that was not typed in this session is unknown
        word = "".join(self._word)
        self._word.clear()
        self._typed.clear()
        if vk == VK_RETURN:
            return EchoResult(word if (self.echo_words and word and not ctrl and not shift) else None)
        if vk == VK_TAB or protected or not editable:
            return EchoResult()
        if vk in (VK_LEFT, VK_RIGHT):
            return EchoResult(caret_unit=UNIT_WORD if ctrl else UNIT_CHARACTER)
        if vk in (VK_HOME, VK_END):
            return EchoResult(caret_unit=UNIT_CHARACTER)
        if vk in (VK_UP, VK_DOWN):
            return EchoResult(caret_unit=UNIT_PARAGRAPH if ctrl else UNIT_LINE)
        if vk in (VK_PRIOR, VK_NEXT):
            return EchoResult(caret_unit=UNIT_LINE)
        if vk == VK_DELETE:
            return EchoResult(caret_unit=UNIT_CHARACTER)
        return EchoResult()

    def secret_state(self, length: int, pos: int) -> None:
        """Kasa's own hidden boxes report their length and caret (after a paste, for example)."""
        self._secret_len, self._secret_pos = max(0, length), max(0, min(pos, length))

    def _secret_nav(self, vk: int, ctrl: bool = False) -> EchoResult:
        """Hidden fields: say where you are without saying what is there."""
        self._secret()
        n, pos = self._secret_len, self._secret_pos
        if vk == VK_BACK:
            if pos == 0:
                return EchoResult("Start" if n else "Blank")
            self._secret_len, self._secret_pos = n - 1, pos - 1
            return EchoResult("star deleted")
        if vk == VK_DELETE:
            if pos >= n:
                return EchoResult("End" if n else "Blank")
            self._secret_len = n - 1
            return EchoResult("star deleted")
        if vk in (VK_LEFT, VK_RIGHT):
            step = -1 if vk == VK_LEFT else 1
            new = pos + step if not ctrl else (0 if step < 0 else n)
            if new < 0 or new > n:
                return EchoResult("Start" if step < 0 else "End")
            self._secret_pos = new
            return EchoResult("star")
        if vk in (VK_HOME, VK_END):
            self._secret_pos = 0 if vk == VK_HOME else n
            return EchoResult("Start" if vk == VK_HOME else "End")
        if vk in (VK_UP, VK_DOWN, VK_PRIOR, VK_NEXT):
            if n:
                return EchoResult(f"Hidden text, {n} characters typed")
            return EchoResult("Hidden text, blank")
        if vk == VK_RETURN:
            self._secret_len = self._secret_pos = 0
        return EchoResult()


SELECTION_LIMIT = 2000


def describe_selection(previous: Optional[str], current: Optional[str], moving_left: bool) -> str:
    """Describe the change at the moving edge of the app's selection."""
    if current is None or previous == current:
        return ""
    if not current:
        # Like NVDA: say what was unselected when the selection collapses.
        if previous and len(previous) <= SELECTION_LIMIT:
            return f"{speakable_text(previous)} unselected"
        return "Selection cleared." if previous else "Nothing selected."
    if len(current) > SELECTION_LIMIT:
        # Read a useful excerpt even when a provider caps the returned selection.
        # Never pretend the captured prefix is the entire selection.
        return f"{speakable_text(current[:SELECTION_LIMIT])} selected. Selection continues."
    if previous and len(previous) <= SELECTION_LIMIT:
        growing = len(current) > len(previous)
        longer, shorter = (current, previous) if growing else (previous, current)
        change_at_start = moving_left == growing
        if change_at_start and longer.endswith(shorter):
            changed = longer[:-len(shorter)]
        elif not change_at_start and longer.startswith(shorter):
            changed = longer[len(shorter):]
        else:
            changed = None
        if changed:
            # NVDA's order: the words first, then whether they were selected or unselected.
            return f"{speakable_text(changed.strip() or changed)} {'selected' if growing else 'unselected'}"
    return f"{speakable_text(current)} selected"
