"""Built-in lessons: Kasa teaches its own keys, one step at a time, while you really use the computer.

Each step asks for a key, waits, and says well done when you press it. Keys still do their normal job, so
practice is real. A step names the key as it is in *your* keyboard profile, because it checks the command
(read window title), not the physical key. Two wrong keys in a row and the step is said again.

Tokens a step can accept:
  "nav:9", "nav:9:shift" ...    an ordinary key Windows handles (Tab, Shift+Tab, arrows)
  "browse:h" ...                 a browse mode quick key on a web page
  "cmd:read_window_title" ...    a Kasa command, whatever key your profile gives it
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Iterable, List, Optional, Sequence, Tuple


@dataclass(frozen=True)
class Step:
    say: str                       # the instruction; {key} becomes the key for ``command`` in your profile
    expect: Tuple[str, ...]
    command: Optional[str] = None  # the Kasa command this step teaches, to name its key
    done: str = "Well done."


@dataclass(frozen=True)
class Lesson:
    title: str
    intro: str
    steps: Tuple[Step, ...]
    outro: str


LESSONS: Tuple[Lesson, ...] = (
    Lesson(
        "Moving with the keyboard",
        "Lesson one: moving with the keyboard. Each key still works as normal while you practise.",
        (
            Step("Press Tab to move to the next control.", ("nav:9",)),
            Step("Press Shift and Tab together to move back.", ("nav:9:shift",)),
            Step("Press Down arrow to move down in a list or to the next line.", ("nav:40", "browse:down")),
            Step("Press Up arrow to move up.", ("nav:38", "browse:up")),
            Step("Press Home to go to the start of the line or list.", ("nav:36", "browse:home")),
            Step("Press End to go to the end.", ("nav:35", "browse:end")),
        ),
        "Lesson one is done. Tab and Shift Tab move between controls; the arrows move inside them.",
    ),
    Lesson(
        "Kasa's reading keys",
        "Lesson two: Kasa's own reading keys. They only read; nothing on the screen changes.",
        (
            Step("Press {key} to hear the focused control again.", ("cmd:say_focus",), "say_focus"),
            Step("Press {key} to hear the title of the window in front.", ("cmd:read_window_title",),
                 "read_window_title"),
            Step("Press {key} to hear where you are: program, window and item.", ("cmd:where_am_i",),
                 "where_am_i"),
            Step("Press Control to stop speech at any time.", ("stop_speech", "cmd:stop_speech")),
        ),
        "Lesson two is done. Whenever you are lost, {where} tells you where you are.",
    ),
    Lesson(
        "Reading web pages",
        "Lesson three: reading web pages. Open a web page in your browser first, then start this lesson.",
        (
            Step("Press Down arrow to read the page line by line.", ("browse:down",)),
            Step("Press H to jump to the next heading.", ("browse:h",)),
            Step("Press Shift and H to go back to the heading before.", ("browse:shift+h",)),
            Step("Press K to jump to the next link.", ("browse:k",)),
            Step("Press F to jump to the next form field, such as a search box.", ("browse:f",)),
            Step("Press {key} to switch between reading and typing.", ("cmd:toggle_browse_focus",),
                 "toggle_browse_focus"),
        ),
        "Lesson three is done. H for headings, K for links, F for fields, and Down arrow to read.",
    ),
)


def spoken_key(gesture: str) -> str:
    """"Kasa+Shift+T" -> "Kasa, Shift and T"."""
    parts = [p.strip() for p in (gesture or "").split("+") if p.strip()]
    if len(parts) <= 1:
        return parts[0] if parts else ""
    return ", ".join(parts[:-1]) + " and " + parts[-1]


class LessonRun:
    """One lesson in progress. ``key_for(command)`` gives the gesture for a command in your profile."""

    def __init__(self, lesson: Lesson, key_for: Callable[[str], Optional[str]]) -> None:
        self.lesson, self.key_for = lesson, key_for
        self.index, self.misses, self.finished = 0, 0, False

    def _text(self, text: str, command: Optional[str] = None) -> str:
        key = spoken_key(self.key_for(command) or "") if command else ""
        where = spoken_key(self.key_for("where_am_i") or "Kasa+Tab")
        return text.replace("{key}", key or "its key").replace("{where}", where)

    def step(self) -> Optional[Step]:
        return None if self.finished else self.lesson.steps[self.index]

    def start(self) -> str:
        return f"{self.lesson.intro} {self.instruction()}"

    def instruction(self) -> str:
        step = self.step()
        return self._text(step.say, step.command) if step else ""

    def feed(self, tokens: Iterable[str]) -> Optional[str]:
        """What to say after a key, or None to stay quiet (a key that is neither right nor counted)."""
        step = self.step()
        if step is None:
            return None
        tokens = {t for t in tokens if t}
        if not tokens:
            return None
        if tokens & set(step.expect):
            self.index += 1
            self.misses = 0
            if self.index >= len(self.lesson.steps):
                self.finished = True
                return f"{step.done} {self._text(self.lesson.outro)}"
            return f"{step.done} Next: {self.instruction()}"
        self.misses += 1
        if self.misses >= 2:
            self.misses = 0
            return f"Not that key. {self.instruction()}"
        return None


def titles() -> List[str]:
    return [lesson.title for lesson in LESSONS]


def by_title(title: str) -> Optional[Lesson]:
    return next((lesson for lesson in LESSONS if lesson.title == title), None)


def key_tokens(gesture: Optional[str], action, command: Optional[str]) -> Sequence[str]:
    """The tokens one key press gives a lesson. Typed characters are never kept."""
    out = []
    if isinstance(action, str) and not action.startswith("char:"):
        out.append(action)
    if isinstance(gesture, str) and gesture:
        out.append(gesture.lower())
    if command:
        out.append(f"cmd:{command}")
    return out
