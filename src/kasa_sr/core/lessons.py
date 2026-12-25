"""Built-in lessons: Kasa teaches its own keys, one step at a time, while you really use the computer.

Each step asks for a key, waits, and says well done when you press it. Keys still do their normal job, so
practice is real. A lesson opens its own practice place (a Kasa window, or a practice web page for the web
lesson) and only listens while that place is in front: switch to WhatsApp and the lesson waits silently
instead of calling every key there wrong. A step names the key as it is in *your* keyboard profile, because it checks the command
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
    place: str = "window"          # "window": Kasa's practice window; "web": a practice page in the browser;
    #                                "anywhere": steps done in Windows itself (Start menu, File Explorer), checked
    #                                by the keys or by which kind of window comes to the front


PRACTICE_TITLE = "Kasa lessons practice"   # both the window and the web page carry it in their title


def listens(front_title: str) -> bool:
    """A lesson hears keys only while its practice window or page is the window in front."""
    return PRACTICE_TITLE.lower() in (front_title or "").lower()


PRACTICE_PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Kasa lessons practice page</title></head>
<body>
<h1>Kasa lessons practice page</h1>
<p>This page is for practising. Nothing here goes anywhere.</p>
<h2>Fruits of Ghana</h2>
<p>Mangoes are sweetest in the dry season.</p>
<p><a href="#pawpaw">Read about pawpaw</a></p>
<h2>Pawpaw</h2>
<p id="pawpaw">Pawpaw is soft and orange inside.</p>
<p><a href="#search">Go to the search box</a></p>
<h2>Search</h2>
<form onsubmit="return false"><label for="search">Search fruits</label>
<input id="search" type="search"> <button type="button">Search</button></form>
<nav aria-label="Practice menu"><ul><li><a href="#fruits">Fruits</a></li><li><a href="#prices">Prices</a></li></ul></nav>
<main>
<h2 id="prices">Market prices</h2>
<table><caption>Prices at the market</caption>
<tr><th>Fruit</th><th>Price</th></tr>
<tr><td>Mango</td><td>5 cedis</td></tr>
<tr><td>Pineapple</td><td>12 cedis</td></tr></table>
<h2>Shopping list</h2>
<ul><li>Bread</li><li>Eggs</li><li>Oranges</li></ul>
<p><label><input type="checkbox"> I have read this page</label></p>
<p><button type="button">Practice button</button></p>
</main>
<h2>The end</h2>
<p>Well done for reaching the end of the page.</p>
</body></html>
"""


LESSONS: Tuple[Lesson, ...] = (
    Lesson(
        "Moving with the keyboard",
        "Lesson one: moving with the keyboard, in the practice window. Each key still works as normal.",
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
        "Lesson two: Kasa's own reading keys, in the practice window. They only read; nothing changes.",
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
        "Lesson three: reading web pages, on a practice page in your browser.",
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
        place="web",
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

    def resume(self) -> str:
        """Said when you come back to the practice window or page after using something else."""
        self.misses = 0
        return f"Back to the lesson. {self.instruction()}"

    def instruction(self) -> str:
        step = self.step()
        return self._text(step.say, step.command) if step else ""

    def feed(self, tokens: Iterable[str]) -> Optional[str]:
        """What to say after a key, or None to stay quiet (a key that is neither right nor counted)."""
        step = self.step()
        if step is None:
            return None
        tokens = {t for t in tokens if t}
        # A step checked by the window in front ("front:notepad") ignores keys, and a key step ignores windows:
        # typing Notepad into the Start menu, or Enter there, is never a wrong key.
        by_window = all(e.startswith("front:") for e in step.expect)
        tokens = {t for t in tokens if t.startswith("front:") == by_window}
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
