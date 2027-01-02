"""Kasa Academy: courses that teach a blind or low-vision person to use a computer, with Kasa, from the very start.

The Getting started guide only read to you. The Academy teaches the way a good trainer in a Ghanaian resource
centre does: explain one idea, have the learner do it while Kasa checks, ask a few questions, and remember how far
each learner has come.

A course is a list of units. A unit has:
  teach     paragraphs to read or listen to (the Academy window, or the Spacebar for a natural voice)
  practice  a checked hands-on lesson (``lessons.Lesson``): each step waits for the right key, or for the right
            window to come to the front ("front:notepad"), and says well done
  drill     typing practice: Kasa says a line, you type it, Kasa says what was right and what was wrong
  quiz      two or three questions with one right answer and a short reason
  recap     the one line to remember

A unit is finished when its practice, drill and quiz (whichever it has) are done; a unit with none of them is
finished once read. Progress is kept per learner in academy.json, and a course you finish gives a certificate
you can print or show a trainer.

Keys are written the way the Kasa Standard profile has them, spoken as a learner hears them ("Kasa plus T").
The tests check every "Kasa plus" key in this file against Kasa's real key list, so a lesson can never teach a key
that does nothing.
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
import time
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from . import tutorial
from .lessons import LESSONS, Lesson, Step

TITLE = "Kasa Academy"


@dataclass(frozen=True)
class Question:
    ask: str
    choices: Tuple[str, ...]
    right: int                     # index into choices
    why: str                       # said after the answer, right or wrong


@dataclass(frozen=True)
class Drill:
    lines: Tuple[str, ...]         # what to type, one at a time
    letters: bool = False          # a letter drill: Kasa spells the line instead of saying it as words


@dataclass(frozen=True)
class Unit:
    id: str
    title: str
    teach: Tuple[str, ...]
    recap: str = ""
    practice: Optional[Lesson] = None
    drill: Optional[Drill] = None
    quiz: Tuple[Question, ...] = ()

    def parts(self) -> Tuple[str, ...]:
        return tuple(p for p, has in (("practice", self.practice), ("drill", self.drill), ("quiz", self.quiz))
                     if has)

    def lines(self) -> List[str]:
        """The unit as lines to read in the window: title, blank line, paragraphs, then what to do next."""
        out = [self.title, ""]
        out.extend(self.teach)
        todo = []
        if self.practice:
            todo.append("practise it with Kasa checking each step (Alt plus R)")
        if self.drill:
            todo.append("do the typing practice (Alt plus R)")
        if self.quiz:
            todo.append(f"answer {len(self.quiz)} questions (Alt plus Q)")
        if todo:
            out.append("When you are ready, " + ", then ".join(todo) + ".")
        if self.recap:
            out.append(f"Remember. {self.recap}")
        return out

    def speech(self) -> str:
        return self.title + ".  " + "  ".join(self.lines()[2:])


@dataclass(frozen=True)
class Course:
    id: str
    title: str
    level: str
    about: str
    units: Tuple[Unit, ...]


def Q(ask: str, right: str, *wrong: str, why: str, at: int = 0) -> Question:
    """A question with its right answer placed at ``at`` among the wrong ones."""
    choices = list(wrong)
    choices.insert(min(at, len(choices)), right)
    return Question(ask, tuple(choices), min(at, len(wrong)), why)


def _lesson(title: str, intro: str, steps: Sequence[Step], outro: str, place: str = "window") -> Lesson:
    return Lesson(title, intro, tuple(steps), outro, place)


_OLD = {lesson.title: lesson for lesson in LESSONS}

# ------------------------------------------------------------------------------------------------ Getting started
# The 20 chapters of the Getting started guide, each now with a quiz, and with checked practice where Kasa can see
# the key.
_START_QUIZ: Dict[int, Tuple[Question, ...]] = {
    0: (Q("In this window, how do you listen to a lesson instead of reading it?", "Press the Spacebar",
          "Press Enter", "Press Escape", why="The Spacebar plays, pauses and carries on the reading.", at=0),
        Q("How do you move from the list of lessons into the lesson text?", "Press the Tab key",
          "Press the Down Arrow", "Press Alt plus F4", why="Tab moves between parts of a window.", at=1)),
    1: (Q("Which keys can be the Kasa key?", "Insert or Caps Lock", "Control or Alt", "The Windows key",
          why="The Kasa key is Insert or Caps Lock, held down while you press another key.", at=0),
        Q("What does Kasa plus T tell you?", "The title of the window in front", "The time",
          "The text you typed", why="T for title. The time is Kasa plus F12.", at=0),
        Q("Caps Lock is your Kasa key. How do you turn capital letters on?", "Tap Caps Lock twice quickly",
          "Hold Caps Lock for five seconds", "You cannot", why="Two quick taps still work as a normal Caps Lock.",
          at=1)),
    2: (Q("Speech has gone quiet. Which keys restart it without closing Kasa?", "Control plus Alt plus K",
          "Alt plus F4", "Control plus Alt plus Delete", why="Control plus Alt plus K starts or restarts Kasa.",
          at=2),
        Q("How do you turn Kasa off?", "Kasa plus Q, pressed twice", "Escape", "Kasa plus T",
          why="Kasa asks you to press it again so you never quit by mistake.", at=0)),
    3: (Q("You want to know what a key does without doing it. What do you turn on?", "Keyboard help, Kasa plus 1",
          "Private mode", "The magnifier", why="With keyboard help on, every key is explained instead of used.",
          at=0),
        Q("Where is the list of every Kasa command?", "Kasa plus Shift plus F1", "Kasa plus F1",
          "Kasa plus Q", why="Kasa plus F1 opens this Academy; with Shift it is the full command list.", at=0)),
    4: (Q("Kasa is talking and you want silence now. What do you press?", "The Control key on its own",
          "The Spacebar", "Escape", why="Control stops speech at once, everywhere.", at=1),
        Q("What does Kasa plus R do?", "Repeats the last thing Kasa said", "Reads the whole page",
          "Restarts the computer", why="R for repeat.", at=0),
        Q("You are lost. Which key tells you the program, window and item you are on?", "Kasa plus Tab",
          "Kasa plus H", "Shift plus Tab", why="Kasa plus Tab is Where am I.", at=2)),
    5: (Q("Which key reads from where you are to the end?", "Kasa plus Down Arrow", "Kasa plus L",
          "Kasa plus Up Arrow", why="This is Say All. Any key stops it.", at=0),
        Q("You are not sure if a letter is M or N. What helps most?", "Kasa plus Period twice quickly",
          "Kasa plus Comma", "Kasa plus F", why="Twice quickly gives the letter as a word, like mike or november.",
          at=2)),
    6: (Q("How do you move back to the button before this one?", "Shift plus Tab", "Tab", "Alt plus Tab",
          why="Tab moves forward and Shift plus Tab moves back. Alt plus Tab changes window.", at=0),
        Q("A menu is open and you do not want any of it. What do you press?", "Escape", "Enter",
          "The Spacebar", why="Escape closes a menu without choosing.", at=1)),
    7: (Q("Which key turns letter echo, hearing each letter you type, on or off?", "Kasa plus 2",
          "Kasa plus 3", "Kasa plus 1", why="Kasa plus 2 is letters, Kasa plus 3 is words.", at=1),
        Q("What does Kasa say for each character you type in a password box?", "Star", "The letter",
          "Nothing at all", why="Kasa never reads a password; you still hear that a key went in.", at=0)),
    8: (Q("The voice is too slow. What do you press?", "Kasa plus Page Up", "Kasa plus Page Down",
          "Kasa plus V", why="Page Up is faster, Page Down is slower, and V changes the voice.", at=0),),
    9: (Q("On a web page you reach a box to type in. How do you start typing in it?",
          "Press Enter on it to turn on focus mode", "Just start typing letters", "Press Kasa plus T",
          why="In browse mode letters jump around the page, so Enter switches to focus mode first.", at=0),
        Q("You are typing in a box on a page and want to go back to reading. What do you press?", "Escape",
          "Tab", "Control", why="Escape leaves focus mode and returns to browse mode.", at=1)),
    10: (Q("Which quick key jumps to the next heading?", "H", "K", "B", why="H heading, K link, B button.",
           at=0),
         Q("How do you go back to the heading before?", "Shift plus H", "Control plus H", "Alt plus H",
           why="Adding Shift to any quick key goes back.", at=1),
         Q("Which key lists all the headings, links and fields of a page together?", "Kasa plus F7",
           "Kasa plus F11", "Kasa plus F1", why="The elements list. F11 is the browser tab list.", at=2)),
    11: (Q("Which keys find words on a page?", "Kasa plus Control plus F", "Control plus C",
           "Kasa plus F", why="Then Kasa plus F3 finds the next match.", at=0),
         Q("How do you select text?", "Hold Shift and use the arrow keys", "Hold Alt and press Enter",
           "Press Kasa plus F9 twice", why="Kasa says what you selected; then Control plus C copies.", at=0)),
    12: (Q("In WhatsApp, which key reads the newest message you received?", "Kasa plus Alt plus W",
           "Kasa plus W", "Control plus W", why="Kasa plus Alt plus W, from anywhere in WhatsApp.", at=0),
         Q("You are on a message in a chat. What does Enter do?", "Starts a reply to it", "Deletes it",
           "Forwards it", why="Enter puts you in the message box to reply. Shift plus Enter has more options.",
           at=0)),
    13: (Q("A picture has words in it that Kasa does not read. Which key reads them?", "Kasa plus O",
           "Kasa plus P", "Kasa plus R", why="O for optical recognition.", at=1),),
    14: (Q("A button has no name. Which key asks the AI to describe what you are on?", "Kasa plus Shift plus I",
           "Kasa plus Shift plus M", "Kasa plus Tab", why="Kasa asks before any picture goes online.", at=0),
         Q("Does Kasa ever send your passwords to the AI?", "No, never", "Yes, if the screen shows them",
           "Only once a day", why="Password boxes and private mode are never sent or read.", at=0)),
    15: (Q("Which key starts the voice assistant?", "Kasa plus A", "Kasa plus V", "Kasa plus S",
           why="Press it, wait for the tone, then speak.", at=0),),
    16: (Q("Which key turns Windows Magnifier on or off?", "Kasa plus Alt plus O", "Kasa plus O",
           "Kasa plus M", why="Kasa plus Alt plus Equals and Minus then zoom in and out.", at=0),
         Q("What does the screen curtain do?", "Blacks out the screen while Kasa keeps reading it",
           "Turns the computer off", "Makes the text bigger", why="Kasa plus Alt plus C, for privacy.", at=1)),
    17: (Q("Which key opens the notifications you may have missed?", "Kasa plus Shift plus N",
           "Kasa plus N", "Kasa plus Alt plus V", why="Kasa plus Alt plus V is the clipboard history.", at=0),),
    18: (Q("VirtualDJ draws its own screen. What lets Kasa read it?", "The Kasa Bridge helper, Kasa plus Alt plus I",
           "Nothing can", "The magnifier", why="Install it once and reopen VirtualDJ.", at=0),),
    19: (Q("You know NVDA well. Which profile feels most familiar?", "Kasa Navigator", "Kasa Classic",
           "Kasa Standard", why="Navigator is for NVDA users, Classic for JAWS users.", at=1),
         Q("Who can help you from afar with remote help?", "Someone you trust, with the key you share",
           "Anyone, without asking", "Nobody", why="Kasa plus Alt plus Page Down, and you can end it at any time.",
           at=0)),
}

_START_PRACTICE: Dict[int, Lesson] = {
    4: _lesson("Controlling the speech",
               "Practice: controlling the speech, in the practice window.",
               (Step("Press {key} to hear where you are.", ("cmd:where_am_i",), "where_am_i"),
                Step("Press {key} to hear that again.", ("cmd:repeat_last_spoken",), "repeat_last_spoken"),
                Step("Press Control to stop speech.", ("stop_speech", "cmd:stop_speech"))),
               "Well done. Control stops, Kasa plus R repeats, Kasa plus Tab says where you are."),
    5: _lesson("Reading the screen", "Practice: reading in pieces, in the practice window. Tab to the practice box first.",
               (Step("Press Tab until you are in the practice box.", ("nav:9",)),
                Step("Press {key} to read the line.", ("cmd:read_line",), "read_line"),
                Step("Press {key} to read the word.", ("cmd:read_word",), "read_word"),
                Step("Press {key} to read the letter.", ("cmd:read_char",), "read_char")),
               "Well done. Line, word and letter: L, Comma and Period with the Kasa key."),
    6: _OLD["Moving with the keyboard"],
    9: _OLD["Reading web pages"],
}

_START = tuple(
    Unit(f"start-{i + 1:02d}", title, tuple(paragraphs), tutorial.PRACTICE[i][1],
         practice=_START_PRACTICE.get(i, _OLD["Kasa's reading keys"] if i == 3 else None),
         quiz=_START_QUIZ.get(i, ()))
    for i, (title, paragraphs) in enumerate(tutorial._TEACH)
) + (
    Unit("start-progress", "Progress bar announcements", (
        "A progress bar reports how much of a download, installation or other task is complete. Open Kasa settings "
        "with Kasa plus K, choose Object presentation, then Tab to Progress bar updates.",
        "Choose No progress bar updates for silence, Beep progress bar updates for rising tones, "
        "Speak progress bar updates for percentages, or Beep and speak progress bar updates for both. "
        "Press OK or Apply to save your choice. The completion tone or spoken completion follows the selected mode.",
    ), "Object presentation, Progress bar updates.",
        quiz=(Q("Which mode gives percentages without tones?", "Speak progress bar updates",
                "Beep progress bar updates", "No progress bar updates",
                why="Speech mode announces progress without progress tones."),)),
)

# ------------------------------------------------------------------------------------------- Keyboard and typing
_TYPING = (
    Unit("type-01", "Finding the keys", (
        "Good typing starts with knowing where your hands rest. Feel the middle row of letters. Two keys on it have "
        "a small raised bump: F and J. Put your left first finger on F and your right first finger on J. The other "
        "fingers rest on the keys beside them: A, S and D on the left, K, L and the semicolon on the right.",
        "Your thumbs rest on the Spacebar, the long key at the bottom. Enter is at the far right of the middle row, "
        "and Backspace, which rubs out the letter before the cursor, is above it at the top right.",
        "Kasa says each letter as you type it while letter echo is on, Kasa plus 2. Keep it on while you learn. In "
        "the practice below, Kasa says what to type, you type it, then press Enter. Kasa tells you what was right.",
    ), "Fingers rest on the home row: F and J have the bumps.",
        drill=Drill(("fff jjj", "fjf jfj", "ff jj fj", "jjj fff"), letters=True),
        quiz=(Q("Which two keys have a raised bump?", "F and J", "A and L", "G and H",
                why="The bumps let you find the home row without looking.", at=0),
              Q("Which key rubs out the letter before the cursor?", "Backspace", "Delete", "Escape",
                why="Delete removes the letter after the cursor.", at=0))),
    Unit("type-02", "The home row", (
        "Each finger stays on its own home key and moves only a little. Left hand: little finger A, ring finger S, "
        "middle finger D, first finger F. Right hand: first finger J, middle finger K, ring finger L, little finger "
        "the semicolon. The first fingers also reach in, to G on the left and H on the right.",
        "Go slowly. Being right matters more than being fast; speed comes by itself with practice. After each key, "
        "your finger comes back to its home key.",
    ), "A S D F G and H J K L: every finger has a home.",
        drill=Drill(("asdf jkl", "sad lad", "a lad has a flask", "dad had a salad", "ask a lass"), letters=False),
        quiz=(Q("Which finger types D?", "Left middle finger", "Left little finger", "Right first finger",
                why="A little, S ring, D middle, F first.", at=0),)),
    Unit("type-03", "The top and bottom rows", (
        "Above the home row is the top row: Q W E R T on the left, Y U I O P on the right. Reach up with the same "
        "finger that sits below, and come back home. Below is the bottom row: Z X C V B on the left, N M, the comma "
        "and the full stop on the right.",
        "Now you can type every letter. Words like the, and, water and Ghana use all three rows.",
    ), "Reach up or down with the finger below, then come home.",
        drill=Drill(("the water", "we are here", "my name is", "Ghana is my home", "bring the box"), letters=False),
        quiz=(Q("Which row is Q W E R T on?", "The top row", "The home row", "The bottom row",
                why="The home row is A S D F.", at=0),)),
    Unit("type-04", "Capitals, numbers and punctuation", (
        "Hold Shift with a letter for a capital, as at the start of a sentence or a name. The numbers are on the "
        "row above the letters. Hold Shift with a number for the sign above it: Shift and 1 is an exclamation "
        "mark, and Shift and 2 is the at sign used in email addresses.",
        "The full stop is to the right of M and the comma beside it. A question mark is Shift and the slash key, "
        "just right of the full stop.",
        "To check what you typed, use the arrows: Left and Right read letter by letter.",
    ), "Shift for capitals and the signs above the numbers.",
        drill=Drill(("Accra", "Kofi has 3 goats.", "Is it 10 or 12?", "Mary, come here!", "ama@example.com")),
        quiz=(Q("How do you type a capital A?", "Hold Shift and press A", "Press A twice", "Press Caps Lock and A twice",
                why="Shift with a letter gives one capital.", at=0),
              Q("Which sign is in an email address?", "The at sign, Shift and 2", "The hash sign",
                "The dollar sign", why="As in ama at example dot com.", at=0))),
    Unit("type-05", "Sentences and speed", (
        "Now put it together. Type each sentence the way you would write it, with capitals and full stops. Kasa "
        "tells you how many words a minute you typed and which words were wrong.",
        "A good aim for a beginner is 15 words a minute with very few mistakes. Many people reach 30 or more after "
        "a few weeks of practice. Practise a little every day rather than a lot once a week.",
    ), "A little every day: being right first, speed comes later.",
        drill=Drill(("The sun is hot in the dry season.", "I am learning to type with Kasa.",
                     "Please send me the report by Friday.", "My phone number is 024 123 4567.")),
        quiz=(Q("What matters most when you are learning?", "Typing the right keys", "Typing very fast",
                "Never using Backspace", why="Speed grows by itself once your fingers know the way.", at=1),)),
)

# ---------------------------------------------------------------------------------------- Windows essentials
_WINDOWS = (
    Unit("win-01", "The Start menu and search", (
        "Everything on the computer can be opened from the Start menu. Press the Windows key, the key with the "
        "Windows sign between Control and Alt on the left. The Start menu opens with a search box ready.",
        "Type what you want, such as Notepad, Word or Settings, wait a moment, and press Enter. Kasa reads the best "
        "match as you type. Escape closes the Start menu.",
    ), "Windows key, type the name, Enter.",
        practice=_lesson("The Start menu", "Practice: opening a program from the Start menu.",
                         (Step("Press the Windows key, type Notepad, and press Enter. Kasa will know when Notepad "
                               "is open.", ("front:notepad",)),),
                         "Well done: you opened a program by yourself. Leave Notepad open for the next unit.",
                         place="anywhere"),
        quiz=(Q("How do you open the Start menu?", "Press the Windows key", "Press Escape", "Press Alt",
                why="Then type the name of what you want.", at=0),)),
    Unit("win-02", "Switching between windows", (
        "You can have many programs open at once. Hold Alt and press Tab to switch: keep holding Alt, and each "
        "press of Tab moves to the next window while Kasa says its name. Let go of Alt to go there.",
        "Kasa plus T tells you which window is in front. To close the window in front, press Alt plus F4. If you "
        "have not saved your work, the program asks first.",
    ), "Alt plus Tab switches, Alt plus F4 closes, Kasa plus T says where you are.",
        practice=_lesson("Switching windows", "Practice: switching between windows with Alt and Tab.",
                         (Step("Hold Alt and press Tab until you reach Notepad, then let go.", ("front:notepad",)),
                          Step("Now hold Alt and press Tab to come back to Kasa Academy.", ("front:academy",))),
                         "Well done. Alt and Tab take you anywhere that is open.", place="anywhere"),
        quiz=(Q("Which keys close the window in front?", "Alt plus F4", "Alt plus Tab", "Control plus Tab",
                why="Alt plus Tab only switches.", at=1),)),
    Unit("win-03", "The desktop and File Explorer", (
        "Press the Windows key with D to go to the desktop, the screen behind all the windows. Press it again to "
        "bring your windows back.",
        "File Explorer is where your files and folders live. Press the Windows key with E to open it. Tab moves "
        "between the address, the list of places such as Documents and Downloads, and the files. In the file list, "
        "the arrows move, Enter opens, and Backspace goes back up one folder.",
    ), "Windows plus D for the desktop, Windows plus E for File Explorer.",
        practice=_lesson("Desktop and Explorer", "Practice: the desktop and File Explorer.",
                         (Step("Press the Windows key with D to go to the desktop.", ("front:desktop",)),
                          Step("Press the Windows key with E to open File Explorer.", ("front:explorer",))),
                         "Well done. Close File Explorer with Alt plus F4 when you like.", place="anywhere"),
        quiz=(Q("Which keys open File Explorer?", "Windows plus E", "Windows plus D", "Control plus E",
                why="E for Explorer, D for desktop.", at=0),)),
    Unit("win-04", "Files and folders", (
        "In File Explorer, Control plus Shift plus N makes a new folder; type its name and press Enter. F2 renames "
        "the file or folder you are on. Delete moves it to the Recycle Bin, where you can still get it back.",
        "To copy a file, press Control plus C on it, go to the folder you want, and press Control plus V. Control "
        "plus X instead of C moves it. Control plus Z undoes the last thing you did.",
        "Kasa plus Control and a number reads a column of the file you are on, such as its date or size, in the "
        "details view.",
    ), "Control plus Shift plus N new folder, F2 rename, Control C and V copy.",
        quiz=(Q("Which key renames a file?", "F2", "F5", "Alt plus R", why="F2, type the new name, Enter.", at=0),
              Q("You deleted a file by mistake. Where can you find it?", "In the Recycle Bin", "It is gone for ever",
                "In Settings", why="Delete moves files to the Recycle Bin first.", at=0))),
    Unit("win-05", "Settings and turning off safely", (
        "Windows plus I opens Settings, where you change the sound, Wi-Fi, display and more. Tab and the arrows "
        "move around it, and Kasa reads each setting.",
        "To turn the computer off, save your work first. Then press Windows plus D, then Alt plus F4, choose Shut "
        "down with the arrows, and press Enter. Never just pull out the plug: work can be lost.",
    ), "Windows plus I for Settings; save, then Alt plus F4 on the desktop to shut down.",
        practice=_lesson("Settings", "Practice: opening Settings.",
                         (Step("Press the Windows key with I to open Settings.", ("front:settings",)),),
                         "Well done. Press Alt plus F4 to close Settings.", place="anywhere"),
        quiz=(Q("What should you do before shutting down?", "Save your work", "Unplug the computer",
                "Open Settings", why="Programs that are not saved can lose what you wrote.", at=1),)),
)

# ------------------------------------------------------------------------------------------------- The web
_WEB = (
    Unit("web-01", "Your browser", (
        "A browser, such as Chrome or Edge, opens web pages. Control plus L takes you to the address bar: type an "
        "address like ghana.gov.gh or words to search for, and press Enter.",
        "Alt plus Left Arrow goes back to the page before. Control plus T opens a new tab, Control plus W closes the "
        "tab, and Control plus Tab moves between tabs. Kasa plus F11 lists the tabs you have open.",
        "For Kasa Browser-specific tools and shortcuts, take the separate Kasa Browser and accessible media course in this Academy.",
    ), "Control plus L for the address, Alt plus Left to go back.",
        quiz=(Q("Which keys take you to the address bar?", "Control plus L", "Control plus A", "Alt plus D twice",
                why="L for location.", at=0),
              Q("How do you go back to the page before?", "Alt plus Left Arrow", "Escape", "Backspace twice",
                why="Alt plus Right goes forward again.", at=1))),
    Unit("web-02", "Reading a page", tutorial._TEACH[9][1][:2], tutorial.PRACTICE[9][1],
         practice=_OLD["Reading web pages"], quiz=_START_QUIZ[9]),
    Unit("web-03", "Landmarks, lists and tables", (
        "Well made pages are divided into landmarks: navigation, main content, search, and the footer. Press D to "
        "jump between them. The main landmark is usually where the article or the results start.",
        "Press L to jump to a list and I to the items in it. Press T for a table; inside a table, Control with Alt "
        "and the arrows moves from cell to cell, and Kasa reads the column and row headings.",
        "Press B for buttons and X for check boxes. On a check box, the Spacebar ticks or unticks it.",
    ), "D landmarks, L lists, T tables, B buttons, X check boxes.",
        practice=_lesson("Landmarks, lists and tables",
                         "Practice: landmarks, lists and tables, on a practice page in your browser.",
                         (Step("Press D to jump to a landmark.", ("browse:d",)),
                          Step("Press L to jump to a list.", ("browse:l",)),
                          Step("Press T to jump to the table.", ("browse:t",)),
                          Step("Press X to jump to the check box.", ("browse:x",)),
                          Step("Press B to jump to a button.", ("browse:b",))),
                         "Well done. Each letter jumps to the next of its kind, and Shift goes back.", place="web"),
        quiz=(Q("Which quick key jumps between the main areas of a page?", "D, for landmarks", "M", "A",
                why="Landmarks such as navigation and main content.", at=0),)),
    Unit("web-04", "Filling in forms", (
        "A form is a set of boxes to fill in, such as a sign up page or a search. Press F to jump from field to "
        "field, or E for text boxes only. Kasa reads the label of each box: name, email, phone.",
        "On a text box press Enter, type, then press Tab to move to the next box; Tab keeps you in focus mode. "
        "Combo boxes open with Alt plus Down Arrow. When you are done, find the Submit or Send button with B and "
        "press Enter.",
        "Kasa never reads what you type in a password box, and it tells you when a field is required or has an "
        "error.",
    ), "F for fields, Enter to type, Tab to the next, B to the button.",
        quiz=(Q("In a form, how do you move to the next box while typing?", "Tab", "Down Arrow", "Escape",
                why="Tab moves to the next field and keeps you typing.", at=1),)),
    Unit("web-05", "Searching and finding", (
        "To search the web, go to the address bar with Control plus L, type your question, and press Enter. On the "
        "results page, press H to move from result to result: each result title is a heading.",
        "Kasa plus F7 lists all the links or headings on a page. Type a letter to jump to the ones starting with "
        "it. Kasa plus Control plus F finds any word on the page.",
    ), "On search results, H moves from result to result.",
        quiz=(Q("On a search results page, which key moves from one result to the next?", "H", "K", "Tab",
                why="Each result title is a heading.", at=0),)),
)

# ------------------------------------------------------------------------- Kasa Browser and accessible media
# Keep these unit IDs stable: adding this separate course must not invalidate the general web course or old certificates.
_BROWSER = (
    Unit("kb-01", "Opening Kasa Browser and getting around", (
        "Open Kasa Browser from the Windows Start menu or its desktop shortcut. The browser has an address box, "
        "a compact navigation toolbar, a tab list, and the web page. Press Alt or F10 for the native application menu; use Left and Right to select a menu, Up and Down to explore commands, and Enter to activate. Control plus L selects the address; type the website address "
        "or a search and press Enter. F6 and Shift plus F6 move between the browser areas.",
        "Control plus T opens a new tab, Control plus W closes it, and Control plus Tab or Control plus Shift plus "
        "Tab moves between tabs. Alt plus Left Arrow goes back; F5 reloads the page. If Restore tabs at startup "
        "is enabled, only the selected saved tab loads first. The remaining saved tabs load when you select them.",
        "Try opening two ordinary websites, switch between them, then close one and press Control plus Shift plus T "
        "to reopen it. Recently closed tabs are remembered only in the current window. Use the Reopen closed tab "
        "button if the shortcut is not received from the page."
    ), "Control plus L for the address; Control plus Shift plus T reopens a closed web tab.",
        quiz=(Q("Which shortcut reopens a recently closed tab in Kasa Browser?", "Control plus Shift plus T",
                "Control plus T", "Control plus W", why="It reopens the most recently closed web tab in this window."),
              Q("When saved tabs are restored, which ones load first?", "The selected tab", "All tabs at once",
                "Only the last closed tab", why="Unselected saved tabs load when selected.", at=1))),
    Unit("kb-02", "Finding and navigating page content", (
        "Kasa's usual browse-mode quick keys still work: H for headings, B for buttons, and D for landmarks. "
        "In Kasa Browser, F9 opens Page controls, Control plus F9 opens Form fields, and Control plus Shift plus "
        "F9 opens the searchable page outline of visible headings and landmarks.",
        "In the outline, type a heading or landmark name. Press Down Arrow to enter the matching list, choose an "
        "item, and press Enter to focus it. The outline does not click it. If the website changes while you "
        "search, reloads, or you switch tabs, wait for the page to finish loading and open the outline again. "
        "It covers the main document, not every embedded frame.",
        "For native page search, press Control plus F, enter a word, and press Find. Listen for the match count. "
        "F3 and Shift plus F3 move between matches while Find is open. The Previous and Next buttons are also "
        "available. Escape or Close ends the search. The screen reader's own find is a separate command."
    ), "Control plus Shift plus F9 for the outline; Control plus F for browser Find.",
        quiz=(Q("Does choosing a heading in the page outline activate a button?", "No, it moves focus",
                "Yes, it submits the form", "Yes, it closes the page", why="The outline is focus-only."),
              Q("Which command opens the accessible form field review?", "Control plus F9", "Control plus T",
                "Control plus Shift plus T", why="Form fields surfaces required fields and errors.", at=2))),
    Unit("kb-03", "Recovering missing labels and safe forms", (
        "Kasa Browser can recover missing control labels when the site provides a useful tooltip or image label. "
        "The Recover missing control labels checkbox turns this feature on or off. It does not invent a name "
        "when the site gives no reliable information.",
        "Open Page controls with F9 to inspect buttons and other controls. If you know the correct name for an "
        "unnamed control, use the label-editing option and save the correction for that page. Do not label "
        "unknown controls as payment or submit buttons just by guessing.",
        "Control plus F9 reviews form fields and their errors, requirements and guidance. Select a field to move "
        "focus to it, then use ordinary typing and Tab. Check the destination, price and details yourself before "
        "submitting. Never share your PIN or one-time code."
    ), "Use page controls to inspect; use form fields to review without submitting.",
        quiz=(Q("What should you do if a button has no reliable name?", "Inspect it and label it only when you know its purpose",
                "Guess that it pays", "Click it until something happens", why="A guessed label can cause a wrong action."),
              Q("Does the field review submit your form?", "No", "Yes", "Only for banking", why="The user submits intentionally.", at=1))),
    Unit("kb-04", "Bookmarks, migration and searching tabs", (
        "Control plus D saves a bookmark for the current regular website. Review its name and address. By default "
        "Kasa removes URL query strings and fragments; you can keep them if needed, but they may contain private data.",
        "Control plus Shift plus B opens the bookmark manager. Search by name or host, open a result in a new tab "
        "or remove it. Use Import HTML bookmarks to bring in a bookmark export from another browser, or Export HTML "
        "bookmarks to save a portable copy. Imports do not automatically open websites, and the saved limit is 500.",
        "Control plus Shift plus A searches all open tabs by title or host. Type a search, select a result, and "
        "press Enter to switch without loading other inactive tabs."
    ), "Control plus D saves; Control plus Shift plus B manages; Control plus Shift plus A searches tabs.",
        quiz=(Q("Which shortcut opens the bookmark manager?", "Control plus Shift plus B", "Control plus D",
                "Control plus Shift plus A", why="The bookmark manager also offers HTML import and export.", at=1),
              Q("Why can you remove query strings from a bookmark?", "They may contain private information",
                "To disable the browser", "To install extensions", why="Some addresses contain tokens or private parameters."))),
    Unit("kb-05", "Extensions and browsing safely", (
        "Control plus Shift plus X opens Kasa Browser's extension manager. For a compatible unpacked Chromium "
        "extension, browse to its folder containing manifest.json. Read the name, version, declared permissions "
        "and security warning before choosing Install trusted extension.",
        "The manager lets you enable, disable, remove and refresh installed extensions. Keep the source folder "
        "available. Extensions with broad permissions can read or change websites, including browser documents; "
        "disable them before handling sensitive information. Do not import a whole Chrome or Edge profile.",
        "Kasa supports compatible unpacked extensions, not every Chrome, Edge or Firefox extension or store feature. "
        "If one cannot install or run, remove it or use an alternative. Kasa Player uses a separate extension-free "
        "profile. Site permissions, unsafe-download warnings and certificate checks still apply."
    ), "Install only trusted extensions after reading the permissions.",
        quiz=(Q("Which extension should you install?", "A trusted compatible extension whose permissions you reviewed",
                "Every extension offered by a website", "Any folder without a manifest", why="Extensions may read sensitive web content."),
              Q("Can Kasa guarantee every Chrome or Firefox extension works?", "No", "Yes", "Only at night",
                why="Support depends on WebView2 and the extension APIs.", at=1))),
    Unit("kb-06", "Reading view and low-vision settings", (
        "Press Control plus Alt plus R or choose Reading view to open a local simplified snapshot of visible page "
        "text. Read with the arrow keys, select or copy text, and press Escape to return to the original site. "
        "The snapshot has heading labels and excludes hidden material, forms, images and frames. If it reaches "
        "its limit, it tells you to return to the original page for the rest.",
        "Choose the reading text size and system, white on black, yellow on black, or black on white contrast. "
        "In the browser, use Control plus Plus, Control plus Minus and Control plus Zero to enlarge, reduce or "
        "reset page zoom. View, Large browser controls enlarges menus, toolbar, tab and status text.",
        "Choose Website appearance to request Windows, light or dark colors for supported sites. Some sites "
        "ignore this preference. Page zoom and native Windows high contrast remain separate. The reading view "
        "does not upload page content to AI or automatically save it to a file."
    ), "Reading view is a local snapshot, not a replacement for interactive pages.",
        quiz=(Q("How do you reset browser page zoom?", "Control plus Zero", "Control plus W", "Control plus T",
                why="Zero resets the page zoom to 100 percent.", at=2),
              Q("Can you fill a form directly in reading view?", "No, return to the original page", "Yes",
                "Only if you zoom", why="Reading view is intentionally read-only."))),
    Unit("kb-07", "Downloads, documents and media", (
        "Control plus J opens Downloads. Check the download name and progress before opening files. Control plus O "
        "opens supported documents, and F9 lets you inspect accessible page controls. For your own or otherwise "
        "authorized media, the browser's download and conversion controls are available where the site allows them.",
        "Control plus Shift plus P opens Kasa Player; Control plus Shift plus M opens the converter. In File "
        "Explorer you can use Open with and select Kasa Player without changing the default player.",
        "In Kasa Player, Alt or F10 opens File, Playback, Sound, Captions, Bookmarks and Help. F6 moves between now playing, playlist, caption and transport. Control plus Shift plus E opens sound settings; Control plus Shift plus C loads an SRT or VTT caption or audio-description file. "
        "Control plus Shift plus S extracts an available embedded text subtitle track, S toggles spoken captions, "
        "and Control plus T opens the transcript. Generate speech captions uses installed Windows speech "
        "recognition locally and can make mistakes. It transcribes speech; it does not automatically describe "
        "visual scenes or interpret sign language."
    ), "Use accurate authored captions or descriptions where available; generated speech captions are approximate.",
        quiz=(Q("Which key opens the transcript in Kasa Player?", "Control plus T", "Control plus F9",
                "Control plus Shift plus B", why="The transcript lets you review timed cues.", at=1),
              Q("Do generated speech captions describe every visual scene?", "No", "Yes", "Only with headphones",
                why="Speech captions transcribe audio; audio description explains visual content."))),
    Unit("kb-08", "Browser captions and descriptions", (
        "When a website provides HTML audio or video, press Control plus Alt plus M or choose Media accessibility. "
        "Select the media item and read the provided text tracks, their kind, language and mode. Choose Show "
        "selected track to display available captions or subtitles; Turn off selected track disables only that track.",
        "Some tracks are descriptions rather than speech captions. Their text may be reviewed in the transcript; "
        "the browser does not create spoken descriptions from an unlabelled visual scene. Some sites use embedded "
        "players or custom captions that Kasa cannot reach; use the site's own controls when available.",
        "These are author-provided tracks, not automatically generated live captions. Kasa Player can separately "
        "generate approximate speech captions for suitable local media."
    ), "Use a site's own authored text track when it is available.",
        quiz=(Q("Which command opens browser Media accessibility?", "Control plus Alt plus M",
                "Control plus Shift plus M", "Control plus F9", why="Media accessibility lists available HTML media tracks."),
              Q("Does this browser feature generate live captions automatically?", "No", "Yes", "Only with dark mode",
                why="It exposes available author-provided tracks.", at=1))),
    Unit("kb-09", "Reviewing a timed transcript", (
        "In Media accessibility, select a media item and a text track, then choose Open transcript. The list contains "
        "up to the first 500 available timed cues. Arrow through the entries and read their times and text.",
        "Choose Seek to selected cue to move the media to that time. This does not automatically start playback. "
        "If the site restricts the track or only provides image captions, there may be no text transcript. "
        "Closing the transcript returns you to the original page."
    ), "Choose a transcript cue to seek, without automatically starting playback.",
        quiz=(Q("What does Seek to selected cue do?", "Moves to the cue time", "Pays for a video",
                "Starts automatic sign translation", why="Seeking changes the media position only."),)),
    Unit("kb-10", "Using a provided sign-language interpreter video", (
        "Some sites provide an actual interpreter video separately from the main video. When both are visible "
        "HTML video elements in the current page and have known durations, select the main video in Media "
        "accessibility and choose Sync a site-provided interpreter video.",
        "Select the separate interpreter video yourself. Kasa attempts to match its position, playback and rate "
        "to the main video and mutes the companion while synchronized. If playback is blocked, start the companion "
        "using the website. Stop interpreter sync ends the pairing and restores the companion audio setting and rate.",
        "The site must provide the correct interpretation. American Sign Language, Ghanaian Sign Language, British "
        "Sign Language and other languages are distinct. Kasa neither identifies nor translates sign language "
        "through this feature. A resizable independent interpreter window and automatic interpretation are future work."
    ), "Synchronize a real interpreter video; never assume sign languages are interchangeable.",
        quiz=(Q("Can this feature generate American or Ghanaian Sign Language from speech?", "No",
                "Yes, automatically", "Yes, with a dark theme", why="Only real interpreter video supplied on the page is synchronized."),
              Q("How do you end synchronized playback?", "Stop interpreter sync", "Delete your browser profile",
                "Turn off Windows", why="This restores the companion's audio setting and rate.", at=1))),

    Unit("kb-11", "Opt-in browsing history", (
        "Control plus H opens Kasa's local browsing history. Recording is off by default. Choose Enable local "
        "history only if you want successful active-tab website addresses remembered on this computer.",
        "The local list stores recent website addresses, not their page titles, query strings or fragments. "
        "A website path can still be private. Search the list, open an entry in a new tab, remove a selected "
        "entry or clear the local history.",
        "Disable and clear local history turns recording off and deletes its saved list. WebView2's browsing "
        "profile, cookies and other site data are separate; this setting is not private or incognito browsing."
    ), "Local history is optional, and does not make browsing anonymous.",
        quiz=(Q("Is Kasa's local history enabled by default?", "No", "Yes", "Only on Mondays",
                why="You explicitly decide whether to store local history."),
              Q("Does turning local history off delete website cookies?", "No", "Yes", "Only in WhatsApp",
                why="WebView2 profile data is separate.", at=1))),
    Unit("kb-12", "Choosing your search engine", (
        "Press Alt and choose Settings, Search engine. Select Bing, Google or DuckDuckGo, then Apply. "
        "This determines who receives search words entered in the address box.",
        "Control plus L still selects the address. Type an ordinary website URL to open it directly, or enter "
        "search words to send them to your chosen provider. Changing the search engine does not make you "
        "anonymous or change a website's own search function."
    ), "Select the search provider you trust; direct website addresses still open directly.",
        quiz=(Q("Where are address-bar search terms sent?", "To the search provider you selected",
                "Always to Kasa Academy", "To every provider at once", why="Only the chosen provider is used."),)),
    Unit("kb-13", "Clearing selected browsing data", (
        "Press Control plus Shift plus Delete or choose Clear browsing data. Select only what you want removed: "
        "cached resources, cookies and site data, WebView2 browsing history, or Kasa local browsing history. "
        "Read the confirmation before clearing.",
        "Cookies and site data can include login sessions and offline website content. Clearing them may sign you "
        "out. Open websites can recreate their data. Bookmarks, downloaded files and saved passwords are not "
        "selected by this dialog, and the separate Kasa Player profile is not affected.",
        "You can clear just the local history without removing cookies. If clearing fails, Kasa reports that "
        "operation rather than assuming everything was deleted."
    ), "Review the categories before clearing; keep the data you need.",
        quiz=(Q("Which category can sign you out of sites?", "Cookies and site data", "Kasa local history",
                "Bookmarks", why="Cookies often maintain your authenticated session."),
              Q("Does Clear browsing data automatically select saved passwords?", "No", "Yes", "Only if you press Enter twice",
                why="This dialog only offers specific categories.", at=2))),

    Unit("kb-14", "Making keyboard focus easier to see", (
        "Press Control plus Alt plus V or choose View, Page visual aids in the application menu. Check Highlight keyboard focus "
        "and choose Apply. A stronger outline helps low-vision users see the item reached with the keyboard.",
        "This is an optional visual change, not a replacement for spoken focus. Clear the checkbox to restore the "
        "site's normal appearance. Some pages may override or block the style."
    ), "Highlight keyboard focus only when it helps you.",
        quiz=(Q("Does focus highlighting replace Kasa speech?", "No", "Yes", "Only on dark sites",
                why="The visual outline is independent of screen-reader speech."),)),
    Unit("kb-15", "Making links easier to recognize", (
        "Open Page visual aids and check Underline page links, then Apply. Links receive a visible underline "
        "without changing their destination or activating them.",
        "You can turn this off independently of focus highlighting. Use the regular Kasa navigation keys to "
        "read links regardless of their appearance."
    ), "Underlined links are a visual cue, not a change to link behavior.",
        quiz=(Q("Does underlining open a link?", "No", "Yes", "Only on the first page",
                why="It changes appearance, not navigation."),)),
    Unit("kb-16", "Reducing page motion", (
        "In Page visual aids, check Reduce CSS animations, transitions and smooth scrolling, then Apply. "
        "This can make moving page elements less distracting.",
        "It does not pause videos, animated images or motion created by website scripts. Some sites may need "
        "their animations to work correctly. Turn the option off if a page behaves incorrectly."
    ), "Reduce motion is optional and can be switched off without changing the other aids.",
        quiz=(Q("Does reduced CSS motion pause every video?", "No", "Yes", "Only in full screen",
                why="Video playback and CSS motion are different."),)),

    Unit("kb-17", "Reviewing browser status and notifications", (
        "Press Control plus Shift plus F8 or choose Accessibility, Browser status and activity in the application menu. The current status "
        "is shown in a read-only text box, so you can review it without relying on a sound announcement.",
        "If you want to review previous browser notices, check Remember status messages in this window. "
        "Recording is off by default and keeps at most fifty messages while this window is open. Refresh the "
        "list to review the newest notices. This is not website browsing history.",
        "Some notices may mention a file name or web address. Choose Clear status history to remove the saved "
        "notices, or clear the checkbox to stop remembering and erase the list. Closing the window erases everything."
    ), "Review the current status any time; remembering notices is optional and temporary.",
        quiz=(Q("Does status history store notices after you close the browser window?", "No", "Yes", "Only downloads",
                why="It stays in memory for the open window only."),
              Q("How do you review a missed status announcement?", "Open Browser status and activity",
                "Delete your cookies", "Close the current tab", why="The activity dialog shows the current status and optional recent notices."))),

    Unit("kb-18", "Finding browser commands without memorizing keys", (
        "When the browser controls have focus, press F1 or choose Help, Browser command guide in the application menu. "
        "Type a command name or key, such as bookmark or F9, then press Down to review the matching commands.",
        "The guide is read-only: choosing a result does not run it. Press Escape to return to browsing. "
        "Browser keys are separate from the Kasa Classic, Navigator and Standard screen reader profiles. "
        "If the page or your screen reader intercepts a key, press Control plus L to focus browser controls, then use the application menu.",
        "Browser status and activity uses Control plus Shift plus F8, leaving Control plus Alt plus N available "
        "for NVDA startup when configured on Windows."
    ), "F1 opens the browser command guide; type to search, Down to review, Escape to close.",
        quiz=(Q("Does selecting a command in the guide activate it?", "No", "Yes", "Only on websites",
                why="The guide is read-only; it helps you learn the key."),
              Q("What can you use if a website intercepts a shortcut?", "The browser application menu",
                "Close Windows", "Turn off speech", why="The native application menu provides accessible commands."))),
    Unit("kb-19", "Finding fields in dynamic website forms", (
        "Press Control plus F9 or choose Accessibility, Form fields in the application menu. Type a field name or type of control, "
        "such as amount or number field. Press Down to move to the matching list, then Enter to move keyboard "
        "focus to the selected field. Kasa reports read-only fields and does not turn them into editable fields.",
        "Some modern sites put fields inside open web components. The form list can discover those and verify "
        "focus inside the component. If a field changes or is replaced, reopen the form list rather than using "
        "an old entry. Passwords, card and one-time-code fields remain excluded; use the site's normal controls.",
        "The search does not submit forms, activate payment buttons or reveal field values. Closed components "
        "and cross-origin frames may not be available through this list."
    ), "Search for the field, review its type, and move focus explicitly.",
        quiz=(Q("What should you do if the chosen field changes?", "Open the form list again", "Submit the form",
                "Disable site security", why="A fresh list avoids acting on replaced controls."),
              Q("Does form search activate a payment button?", "No", "Yes", "Only on amount fields",
                why="It only discovers controls and moves focus when requested."))),

    Unit("kb-20", "When a website changes a control label", (
        "Kasa can recover a missing name from a website's own tooltip or icon description. When an eligible "
        "control gains focus, Kasa checks its label without waiting for the next full-page scan.",
        "If a website changes a field into a password, card or one-time-code field, Kasa removes its own "
        "recovered label and leaves the site's normal security and input behavior intact. A new author label "
        "takes precedence over an automatically recovered label.",
        "Saved page labels are checked again when the page changes. If the website supplies a different label "
        "on the same control, Kasa preserves it. Reopen the control inspector if the new control needs an explicit label."
    ), "Use the site's author label and reopen the inspector when a control changes.",
        quiz=(Q("Does label recovery change the value of a form field?", "No", "Yes", "Only passwords",
                why="Label recovery changes only eligible accessible names."),
              Q("What happens when the website supplies a fresh label?", "Kasa preserves the website label",
                "Kasa submits the form", "Kasa deletes the control", why="The author label takes precedence."))),

    Unit("kb-21", "Moving between browser regions", (
        "Press F6 to move forward between the address and toolbar, the tab strip and the selected web page. "
        "Shift plus F6 goes in reverse. While a restored tab is still starting or a page is unavailable, "
        "the browser skips the unavailable region rather than waiting for it to load.",
        "Use Tab and Shift plus Tab within the toolbar. Controls now follow their displayed order. "
        "Control plus L returns directly to the address bar; Focus tabs and Focus page are in the Navigate menu.",
        "Browser region keys are separate from screen reader browse and focus modes. If a page or a screen "
        "reader intercepts F6, use the Navigate menu or Control plus L instead. Recheck your position before typing."
    ), "F6 and Shift plus F6 move among available regions; Tab explores toolbar controls.",
        quiz=(Q("Which key moves backward between browser regions?", "Shift plus F6", "Control plus F6",
                "Alt plus F6", why="Shift reverses the region cycle."),
              Q("What happens if the selected page is not ready?", "The unavailable region is skipped",
                "The browser waits indefinitely", "All saved tabs load", why="Focus navigation never starts a dormant tab."))),

)

# --------------------------------------------------------------------------------------- Writing and editing
_WRITING = (
    Unit("write-01", "Moving through your text", (
        "In any text, from Notepad to Word to a message box, the same keys move the cursor. Left and Right move one "
        "letter, Control with Left and Right one word, Up and Down one line, Home and End to the start and end of "
        "the line, and Control with Home and End to the start and end of everything.",
        "Kasa reads what the cursor moves over, so you can check your words without looking.",
    ), "Control with the arrows moves a word at a time.",
        practice=_lesson("Moving through text", "Practice: moving through text. Tab to the practice box first.",
                         (Step("Press Tab until you are in the practice box.", ("nav:9",)),
                          Step("Press Control and Right Arrow to move one word.", ("nav:39:ctrl",)),
                          Step("Press Control and Left Arrow to move back a word.", ("nav:37:ctrl",)),
                          Step("Press End to go to the end of the line.", ("nav:35",))),
                         "Well done. These keys work in every program that has text."),
        quiz=(Q("Which keys move the cursor one word to the right?", "Control plus Right Arrow",
                "Shift plus Right Arrow", "Alt plus Right Arrow", why="Shift with an arrow selects.", at=0),)),
    Unit("write-02", "Selecting, copying and undoing", (
        "Hold Shift while you move to select text: Shift and Right Arrow selects a letter, Control and Shift and "
        "Right Arrow a word, Shift and End to the end of the line. Control plus A selects everything. Kasa says "
        "what you selected.",
        "Control plus C copies what is selected, Control plus X cuts it out, and Control plus V pastes it where the "
        "cursor is. Control plus Z undoes your last change, so you never need to be afraid of a mistake.",
    ), "Shift selects, Control C copies, Control V pastes, Control Z undoes.",
        practice=_lesson("Selecting and pasting", "Practice: selecting, pasting and undoing in the practice box.",
                         (Step("Press Tab until you are in the practice box.", ("nav:9",)),
                          Step("Press Control and A to select all the text.", ("edit:select_all",)),
                          Step("Press Shift and Left Arrow to change the selection.", ("nav:37:shift",)),
                          Step("Press Control and V to paste.", ("paste",)),
                          Step("Press Control and Z to undo that.", ("edit:mutation",))),
                         "Well done. Copy and paste work the same in every program."),
        quiz=(Q("Which keys undo your last change?", "Control plus Z", "Control plus U", "Escape",
                why="Z undoes; many programs allow undoing several times.", at=0),)),
    Unit("write-03", "Writing in Word", (
        "Microsoft Word is used for letters, CVs and reports. Open it from the Start menu. Control plus N starts a "
        "new document, Control plus S saves it, and Control plus O opens one you saved.",
        "Control plus B makes the selected text bold and Control plus I italic. Kasa plus F says how the text at "
        "the cursor is formatted. F7 checks the spelling; Kasa reads each mistake and the suggestions.",
        "Word action feedback is automatic in desktop Word. Open a blank practice document and enter a short sentence. "
        "Select some text with Shift and the arrows. Control plus B, I or U announces whether bold, italic or underline "
        "is on, off or mixed. Control plus L, E, R or J announces alignment. Control plus 1, 2 or 5 announces line spacing.",
        "Control plus Shift and F opens the font selection, and Control plus Shift and P opens font size selection. "
        "Choose a font or a size and press Enter. You can also use the Home ribbon to change font color, highlight, "
        "paragraph spacing, bullets, numbering or styles. Kasa reports the new settings when Word exposes them.",
        "Control plus Alt and 1, 2 or 3 applies a heading level. Use the Insert ribbon to insert a table. "
        "Kasa can report table insertion or removal, and the number of rows and columns when Word exposes them. "
        "Use the Layout ribbon for margins, paper size, page orientation or columns. After applying a dialog, "
        "listen for the actual changed settings rather than assuming a setting was applied. Word Options and "
        "View changes such as automatic spelling and grammar, formatting marks and field codes can also be reported.",
        "Practise copying, cutting, pasting and deleting selected text with Control plus C, X, V or Delete. "
        "Control plus Z undoes a change; Control plus Y redoes or repeats a change. If a change is verified, "
        "Kasa confirms it. If Word reports no available undo, listen for Nothing to undo. If Kasa says "
        "Result not confirmed, the key was still sent to Word normally; check the document before repeating it.",
        "Use Control plus S to save and listen for Document is saved when Word confirms it. Normal typing and "
        "navigation stay quiet about unrelated formatting. Rapid typing, protected controls and unavailable "
        "Word information can suppress action feedback; the native commands still work.",
        "Save often. The first time, Word asks for a name and a folder: type the name, press Enter, and your work is "
        "in Documents.",
    ), "Control plus S saves; save often.",
        quiz=(Q("Which keys save your document?", "Control plus S", "Control plus W", "Alt plus S",
                why="Control plus W closes it.", at=0),
              Q("Which key checks the spelling in Word?", "F7", "F2", "Kasa plus F", why="F7 spelling and grammar.",
                at=1))),

    Unit("write-04", "Working in Excel", (
        "In a practice workbook type a few values. Select a cell or a small range. Control plus B, I or U reports "
        "bold, italic or underline when Excel exposes the state. Control plus 1 opens Format Cells. Try number "
        "formats, alignment, wrap text, cell merging and fill color. Use the ribbon to apply settings.",
        "Control plus Shift plus L toggles filters. Shift plus F11 inserts a worksheet. Use the Insert and View "
        "ribbons to create tables or freeze panes. Kasa compares known worksheet settings and counts.",
        "Use Control plus C, X and V to copy, cut and paste. Cut does not remove the original cells until the "
        "native Excel operation completes. Undo with Control plus Z. Save with Control plus S. A result not "
        "confirmed means check the workbook; the key still reached Excel.",
    ), "Practise formatting and undoing in a disposable workbook."),
    Unit("write-05", "Creating slides in PowerPoint", (
        "Open a blank presentation. Control plus M adds a slide. Select text inside a shape and try Control plus B, I or U. "
        "Use the Home and Design ribbons for alignment, bullets, font sizes and slide dimensions.",
        "Use Control plus D to duplicate a selected object or slide. Kasa reports verified counts and changes, "
        "not a predicted result. Save and undo using the native commands.",
    ), "Practise on a blank presentation."),
    Unit("write-06", "Using Access databases", (
        "Use a test database, never your employer's live data for practice. Open a form and edit a test field. "
        "Shift plus Enter saves the record; Kasa confirms only if the same record's pending edits clear. "
        "Control plus S is not the same as saving a record. Use the native filter and sort controls. "
        "Kasa checks available metadata without reading database record values for action confirmation.",
    ), "Use a disposable record to practise saving."),
    Unit("write-07", "Other desktop Office applications", (
        "In classic or new Outlook, and OneNote, try the native formatting commands inside an editable body or note. "
        "Kasa uses accessible formatting attributes when exposed. It never sends mail, reads mail content for "
        "action verification, or claims that a message was sent.",
        "Publisher, Visio and Project can expose formatting or document information through their native interfaces. "
        "Availability depends on the version and current view. Kasa never treats missing information as success. "
        "If a result is not confirmed, inspect the document or control before repeating the action.",
    ), "Practise locally with a blank file or draft."),

)

# ------------------------------------------------------------------------------------- Messages and email
_MESSAGES = (
    Unit("msg-01", "WhatsApp step by step", tutorial._TEACH[12][1], tutorial.PRACTICE[12][1],
         quiz=_START_QUIZ[12] + (
             Q("A voice message arrives and you cannot listen now. Which key writes it out as text?",
               "Kasa plus Shift plus X", "Kasa plus Alt plus M", "Kasa plus X",
               why="Kasa transcribes it, in English or Twi.", at=1),)),
    Unit("msg-03", "Moving through long group messages", (
        "Use Up and Down Arrow to move between group messages. You do not have to wait for a long message "
        "to finish before moving to the next one. If you want to hear a long message, stay on it while "
        "Kasa checks for Read more. Up Arrow should move to the previous message, not the newest one.",
        "If an arrow reaches the end of the chat, there may be no new speech. If navigation repeatedly stops "
        "on a long message, note whether Read more was present and report the problem with your Kasa version.",
    ), recap="Arrow keys move between messages; stay on a long message to hear it."),
    Unit("msg-02", "Email in Gmail", (
        "Open gmail.com in your browser. Gmail has its own keys once you turn on keyboard shortcuts in its "
        "settings: C writes a new email, J and K move to the next and previous email, Enter opens one, and R "
        "replies.",
        "Kasa reads Gmail in browse mode. Press H to jump between parts of the page, and Enter on an email to open "
        "it. When writing, Tab moves from To, to Subject, to the message, and Control plus Enter sends.",
        "Be careful with emails asking for passwords, codes or money. A real bank never asks for your PIN by "
        "email.",
    ), "C to write, R to reply, Control plus Enter to send.",
        quiz=(Q("In a new Gmail message, which keys send it?", "Control plus Enter", "Alt plus F4", "Escape",
                why="Check the To and Subject first.", at=0),)),
)

# ----------------------------------------------------------------------------------- Kasa AI and the assistant
_AI = (
    Unit("ai-01", "Describing what is on the screen", tutorial._TEACH[14][1], tutorial.PRACTICE[14][1],
         quiz=_START_QUIZ[14]),
    Unit("ai-02", "Kasa AI does tasks for you", (
        "Kasa AI can do a task across the screen for you, such as fill in this form with my details, summarise "
        "this WhatsApp chat, or what does this window say. Press Kasa plus Shift plus G and say or type the task.",
        "Kasa AI looks at the screen, presses buttons and types for you, and tells you what it did. It always asks "
        "you before anything that sends, pays, deletes or cannot be undone, it never touches password boxes, and "
        "it only reads WhatsApp, never sends. Press any key to stop it.",
        "Kasa AI needs an AI key, which you add in the Kasa menu under AI settings.",
    ), "Kasa plus Shift plus G, then say the task; any key stops it.",
        practice=_lesson("Kasa AI", "Practice: starting Kasa AI.",
                         (Step("Press {key} to start Kasa AI. You can press Escape when it asks for the task.",
                               ("cmd:ai_agent",), "ai_agent"),),
                         "Well done. Kasa AI always asks before anything risky.", place="anywhere"),
        quiz=(Q("Kasa AI is about to send a message for you. What does it do first?", "Asks you",
                "Sends at once", "Turns off", why="Anything that sends, pays or deletes waits for your yes.", at=0),)),
    Unit("ai-03", "Talking to Kasa", tutorial._TEACH[15][1], tutorial.PRACTICE[15][1],
         practice=_lesson("The assistant", "Practice: the voice assistant.",
                          (Step("Press {key}, wait for the tone, and say what time is it.", ("cmd:assistant_summon",),
                                "assistant_summon"),),
                          "Well done. Speak in plain words, in English or Twi.", place="anywhere"),
         quiz=_START_QUIZ[15]),
    Unit("ai-04", "Twi with Kasa", (
        "Kasa can listen to Twi as well as English. Open the Kasa menu with Kasa plus K, choose Speech recognition, "
        "and download Twi. Then the assistant, dictation and voice messages understand Twi. Download English too, "
        "and Kasa hears both and keeps the one it understands.",
        "Kasa also has a Twi voice. Choose Natural Twi in the voice settings, and Kasa reads Twi words in Twi and "
        "English words in English. Kasa plus Control plus Shift plus T translates the text you are on between "
        "Twi and English.",
    ), "Speech recognition in the Kasa menu: download Twi, and English too.",
        quiz=(Q("You want Kasa to hear both English and Twi requests. What do you download?",
                "Both English and Twi speech recognition", "Only Twi", "A new keyboard",
                why="Kasa listens with both and keeps the one it understands.", at=0),)),
)

# --------------------------------------------------------------------------------------- Staying safe online
_SAFE = (
    Unit("safe-01", "Passwords and codes", (
        "A password is the key to your account. Make it long, at least twelve letters, numbers and signs, and use "
        "a different one for your email than for anything else. A sentence you can remember, like Mango2026Rain, "
        "is stronger than a short word.",
        "A code sent by text message is only for you. Nobody from a bank, a phone company or Kasa will ever ask you "
        "for it. If someone does, it is a thief.",
        "Kasa never reads your password aloud and never sends it anywhere. Turn on private mode with Kasa plus "
        "Shift plus M when someone may be listening.",
    ), "Long passwords, never share a code, private mode when others can hear.",
        quiz=(Q("Someone phones saying they are from your bank and asks for the code just sent to you. What do you do?",
                "Refuse and hang up", "Read them the code", "Ask them to call back tomorrow",
                why="Real banks never ask for your codes or PIN.", at=0),
              Q("Which password is strongest?", "Mango2026Rain!", "1234", "password", why="Long and mixed.", at=1))),
    Unit("safe-02", "Scams and fake messages", (
        "Scam messages try to rush you: you have won a prize, your account will close today, or a relative needs "
        "money now. Slow down. Call the person or company on a number you already know.",
        "Do not open links in messages from people you do not know. Kasa plus Shift plus I can describe a page if "
        "you are not sure what it is. If a page asks for your password straight after a link, close it with "
        "Control plus W.",
    ), "Rushed and too good to be true means stop and check.",
        quiz=(Q("A message says you won a prize and must pay a small fee to collect it. What is it most likely?",
                "A scam", "A real prize", "A bank message", why="Real prizes never ask you to pay first.", at=0),)),
    Unit("safe-03", "Privacy when others are near", (
        "When you work in a shared place, others can hear your screen reader and see your screen. Use earphones. "
        "Kasa plus Alt plus C turns on the screen curtain, which blacks out the screen while Kasa keeps reading.",
        "Kasa plus Shift plus M turns on private mode, so nothing you type in protected boxes is spoken. Lock the "
        "computer with the Windows key and L when you walk away.",
    ), "Earphones, the screen curtain, and Windows plus L when you leave.",
        quiz=(Q("Which keys lock the computer when you walk away?", "Windows plus L", "Alt plus F4", "Kasa plus Q",
                why="Your password is needed to come back in.", at=0),)),
)

COURSES: Tuple[Course, ...] = (
    Course("start", "Getting started with Kasa", "Beginner",
           "Learn Kasa from the beginning: the Kasa key, speech, reading, and every main feature.", _START),
    Course("typing", "Keyboard and typing", "Beginner",
           "Find the keys and learn to type without looking, with Kasa checking each line.", _TYPING),
    Course("windows", "Windows essentials", "Beginner",
           "The Start menu, switching windows, files and folders, and Settings, with Kasa checking each step.",
           _WINDOWS),
    Course("web", "Using the web", "Intermediate",
           "Browsers, reading pages, landmarks and tables, forms and searching.", _WEB),
    Course("writing", "Writing and editing", "Intermediate",
           "Moving through text, selecting, copying, and writing letters in Word.", _WRITING),
    Course("messages", "WhatsApp and email", "Intermediate", "Messages, voice notes and email.", _MESSAGES),
    Course("ai", "Kasa AI and the assistant", "Intermediate",
           "AI descriptions, Kasa AI tasks, talking to Kasa, and Twi.", _AI),
    Course("safe", "Staying safe online", "Everyone", "Passwords, scams and privacy.", _SAFE),
    Course("kasa-browser", "Kasa Browser and accessible media", "Intermediate",
           "Kasa Browser navigation, forms, bookmarks, extensions, reading, low vision and media.", _BROWSER),
)


def all_units() -> List[Tuple[Course, Unit]]:
    return [(course, unit) for course in COURSES for unit in course.units]


def find_unit(unit_id: str) -> Optional[Tuple[int, int]]:
    for c, course in enumerate(COURSES):
        for u, unit in enumerate(course.units):
            if unit.id == unit_id:
                return c, u
    return None


# -------------------------------------------------------------------------------------------- checking things
def front_tokens(class_name: str, title: str) -> set:
    """What the window in front is, as practice tokens ("front:notepad"). Only the kind, never what it shows."""
    cls, t = (class_name or ""), (title or "").strip().lower()
    out = set()
    if cls == "Notepad" or t.endswith("notepad"):
        out.add("front:notepad")
    if cls == "CabinetWClass":
        out.add("front:explorer")
    if cls in ("Progman", "WorkerW"):
        out.add("front:desktop")
    if t == "settings" and cls in ("ApplicationFrameWindow", "Windows.UI.Core.CoreWindow", ""):
        out.add("front:settings")
    if TITLE.lower() in t:
        out.add("front:academy")
    if cls == "OpusApp":
        out.add("front:word")
    return out


@dataclass
class TypingResult:
    accuracy: float               # 0..1
    wpm: float
    wrong: List[Tuple[str, str]] = field(default_factory=list)   # (expected word, what was typed)

    @property
    def passed(self) -> bool:
        return self.accuracy >= 0.9


def score_typing(target: str, typed: str, seconds: float) -> TypingResult:
    """How close the typed line is to the target (letters), its speed, and the words that were wrong."""
    target, typed = (target or "").strip(), (typed or "").strip()
    if not target:
        return TypingResult(1.0, 0.0)
    ratio = SequenceMatcher(None, target, typed, autojunk=False).ratio()
    words_t, words_y = target.split(), typed.split()
    wrong: List[Tuple[str, str]] = []
    matcher = SequenceMatcher(None, words_t, words_y, autojunk=False)
    for op, i1, i2, j1, j2 in matcher.get_opcodes():
        if op == "equal":
            continue
        got = words_y[j1:j2]
        for k, word in enumerate(words_t[i1:i2]):
            wrong.append((word, got[k] if k < len(got) else ""))
    minutes = max(seconds, 1.0) / 60.0
    return TypingResult(round(ratio, 3), round(len(typed) / 5.0 / minutes, 1), wrong)


_SAY_SIGN = {" ": "space", ".": "full stop", ",": "comma", "?": "question mark", "!": "exclamation mark",
             "@": "at sign", ";": "semicolon", ":": "colon"}


def spoken_line(text: str, letters: bool = False) -> str:
    """What Kasa says for a line to type. Letter drills are spelled; sentences are said, then spelled if short."""
    if letters:
        return ", ".join(_SAY_SIGN.get(ch, ch) for ch in text)
    if "@" in text:  # an email address is spelled, or nobody can type it from speech
        return text + ". Spelled: " + ", ".join(_SAY_SIGN.get(ch, ch) for ch in text)
    return text


def typing_feedback(result: TypingResult, attempt: int) -> str:
    if result.accuracy >= 0.999:
        return f"Perfect. {result.wpm:g} words a minute."
    if result.passed:
        extra = ""
        if result.wrong:
            word, got = result.wrong[0]
            extra = f" One slip: {word}" + (f", you typed {got}." if got else ", it was missed.")
        return f"Good, {round(result.accuracy * 100)} percent right.{extra}"
    if not result.wrong:
        return "Not quite. Try that line again."
    parts = []
    for word, got in result.wrong[:2]:
        spelled = ", ".join(_SAY_SIGN.get(ch, ch) for ch in word)
        parts.append(f"{word}, spelled {spelled}" + (f", you typed {got}" if got else ", missed"))
    lead = "Try again." if attempt < 2 else "Let us move on; you can practise this line again later."
    return f"{round(result.accuracy * 100)} percent right. Check: " + "; ".join(parts) + f". {lead}"


# ------------------------------------------------------------------------------------------------- progress
class Progress:
    """One learner's progress, kept in academy.json in Kasa's settings folder."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._save_lock = threading.RLock()
        self.data: Dict = {"name": "", "units": {}, "last": "", "certificates": []}
        try:
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                # Recover individual damaged fields instead of losing every finished lesson,
                # or failing to open the Academy on a malformed but parseable file.
                for key in ("name", "last"):
                    if isinstance(loaded.get(key), str):
                        self.data[key] = loaded[key]
                certificates = loaded.get("certificates")
                if isinstance(certificates, list):
                    self.data["certificates"] = [item for item in certificates if isinstance(item, str)]
                units = loaded.get("units")
                if isinstance(units, dict):
                    for unit_id, record in units.items():
                        if not isinstance(record, dict):
                            continue
                        clean = {}
                        for part in ("read", "practice", "drill"):
                            value = record.get(part)
                            if type(value) in (bool, int) and value in (0, 1):
                                clean[part] = value
                        quiz = record.get("quiz")
                        if type(quiz) in (int, float) and 0 <= quiz <= 1:
                            clean["quiz"] = quiz
                        when = record.get("when")
                        if type(when) is int and when >= 0:
                            clean["when"] = when
                        self.data["units"][unit_id] = clean
        except (OSError, ValueError, RecursionError):
            pass

    def save(self) -> None:
        with self._save_lock:
            tmp = None
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                # Certificate and lesson updates can overlap. Unique sibling files and a
                # serialized atomic replace keep the last valid progress file intact.
                with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.path.parent,
                                                 prefix=self.path.name + ".", suffix=".tmp", delete=False) as stream:
                    tmp = Path(stream.name)
                    json.dump(self.data, stream, indent=1, allow_nan=False)
                os.replace(tmp, self.path)
            except (OSError, ValueError, TypeError, RecursionError):
                pass
            finally:
                if tmp is not None:
                    try:
                        tmp.unlink(missing_ok=True)
                    except OSError:
                        pass

    def unit(self, unit_id: str) -> Dict:
        return self.data["units"].setdefault(unit_id, {})

    def mark(self, unit_id: str, part: str, value=1) -> None:
        with self._save_lock:
            record = self.unit(unit_id)
            if part == "quiz":
                record["quiz"] = max(float(record.get("quiz", 0) or 0), float(value))
            else:
                record[part] = value
            record["when"] = int(time.time())
            self.data["last"] = unit_id
            self.save()

    def finished(self, unit: Unit) -> bool:
        record = self.data["units"].get(unit.id, {})
        needs = unit.parts()
        if not needs:
            return bool(record.get("read"))
        return all((record.get("quiz", 0) >= PASS) if p == "quiz" else bool(record.get(p)) for p in needs)

    def label(self, index: int, unit: Unit) -> str:
        record = self.data["units"].get(unit.id, {})
        if self.finished(unit):
            state = " (done)"
        elif any(record.get(p) for p in ("practice", "drill", "quiz", "read")):
            state = " (started)"
        else:
            state = ""
        return f"{index + 1}. {unit.title}{state}"

    def course_done(self, course: Course) -> int:
        return sum(1 for unit in course.units if self.finished(unit))

    def next_unit(self, course: Optional[Course] = None) -> Tuple[int, int]:
        """Where to carry on: the next unfinished unit after the last one used, else the first unfinished."""
        last = find_unit(self.data.get("last", "")) if self.data.get("last") else None
        order = [(c, u) for c, co in enumerate(COURSES) for u in range(len(co.units))]
        if course is not None:
            c0 = COURSES.index(course)
            order = [(c, u) for c, u in order if c == c0]
        start = order.index(last) if last in order else 0
        for c, u in order[start:] + order[:start]:
            if not self.finished(COURSES[c].units[u]):
                return c, u
        return order[0] if order else (0, 0)

    def summary(self) -> str:
        parts = []
        for course in COURSES:
            done = self.course_done(course)
            if done:
                parts.append(f"{course.title}: {done} of {len(course.units)}")
        total = sum(self.course_done(c) for c in COURSES)
        units = sum(len(c.units) for c in COURSES)
        if not parts:
            return f"You have not finished a unit yet. There are {units} units in {len(COURSES)} courses."
        return f"You have finished {total} of {units} units. " + ". ".join(parts) + "."


PASS = 0.66   # two of three questions right


def certificate_text(name: str, course: Course, when: Optional[float] = None) -> str:
    date = time.strftime("%d %B %Y", time.localtime(when or time.time()))
    who = name.strip() or "This learner"
    return (f"{TITLE}\nCertificate of completion\n\n{who}\nhas completed the course\n\n{course.title}\n"
            f"({course.level}, {len(course.units)} units)\n\nwith Kasa Screen Reader, on {date}.\n\n"
            f"{course.about}\n")


def window_data(progress: Progress) -> Dict:
    """Everything the Academy window shows, as plain data for its script."""
    return {
        "title": TITLE,
        "courses": [f"{c.title}, {c.level}, {progress.course_done(c)} of {len(c.units)} done" for c in COURSES],
        "units": [[progress.label(i, u) for i, u in enumerate(c.units)] for c in COURSES],
        "texts": [[u.lines() for u in c.units] for c in COURSES],
        "practice": [[bool(u.practice or u.drill) for u in c.units] for c in COURSES],
        "quiz": [[bool(u.quiz) for u in c.units] for c in COURSES],
    }
