"""The Getting started tutorial: a short course on Kasa, opened from Kasa+F1 and the Help menu.

It opens in its own Kasa window on the PC, the way JAWS opens its help and NVDA its training, not in a web browser
and with no "choose how to open this file" prompt. The window is a course: a list of lessons on top (Welcome, The
Kasa key, Reading the screen, Using the web browser, and so on), and the chosen lesson's text below, which a new
user reads with the arrow keys. The Spacebar plays, pauses and resumes a spoken reading of the current lesson in a
dedicated natural voice, separate from Kasa's cursor speech, so the reading is never cut off by what the keys
announce, and someone who cannot yet drive a screen reader can simply listen.

The lessons live here as data so the window and the tests read from the same source.
"""

TITLE = "Kasa Screen Reader — Getting started"


# Each lesson: a title and its paragraphs. Short and plain, taught one idea at a time, like NVDA's basic training.
CHAPTERS = (
    ("Welcome to Kasa", (
        "Welcome. Kasa is a free screen reader for Windows. A screen reader speaks what is on the screen, so you "
        "can use a computer by listening instead of looking. Kasa reads menus, buttons, web pages, documents and "
        "messages aloud, and tells you what you are typing.",
        "This is a short course. Use the lesson list at the top to move from one lesson to the next, and read each "
        "lesson with your arrow keys. To listen instead, press the Spacebar: it plays, pauses and carries on. Kasa "
        "is free and open source, so anyone may use it, share it and build on it.",
    )),
    ("The Kasa key", (
        "Most Kasa commands start with the Kasa key. On a desktop keyboard the Kasa key is the Insert key, near the "
        "Home and Delete keys. On a laptop the Kasa key is Caps Lock. Throughout this course, when you read Kasa in "
        "a command, press that key.",
        "For example, Kasa plus T means hold the Kasa key and press the letter T. That command reads the title of "
        "the window you are in.",
        "You can choose which keyboard layout Kasa uses so its commands feel like the screen reader you already "
        "know. Open Kasa settings and look for Keyboard profile.",
    )),
    ("Starting and stopping Kasa", (
        "To start Kasa from the Start menu, press the Windows key, type the word Kasa, and press Enter. Kasa says a "
        "short greeting when it is ready. You can also set Kasa to start by itself every time you sign in, in Kasa "
        "settings, so it is always waiting for you.",
        "To close Kasa, press Kasa plus F4, or open the Kasa menu with Kasa plus N and choose Exit Kasa. If speech "
        "ever stops or sounds stuck, you do not have to close Kasa: press Control plus Alt plus K to restart just "
        "the speech, and keep working.",
    )),
    ("Reading what is on the screen", (
        "To hear the control you are on right now, such as the button or box that has focus, press Kasa plus Up "
        "Arrow.",
        "To read everything from where you are to the end, press Kasa plus Down Arrow. This is called Say All, and "
        "any key stops it.",
        "As you move with the arrow keys, the Tab key and the normal Windows keys, Kasa reads each line, link or "
        "button you land on. This happens as you move; you do not need a special command for it.",
    )),
    ("Moving around a program", (
        "Use the Tab key to move forward through the buttons and boxes in a window, and Shift plus Tab to move "
        "back. Kasa reads each one and whether it is a button, a check box, a menu and so on.",
        "In menus, use the Up and Down arrows to move through the choices and Enter to pick one. Press Escape to "
        "close a menu without choosing.",
        "To hear which window is in front, press Kasa plus T. To see a list of every open window and switch "
        "between them, open the Kasa menu and choose Windows list.",
    )),
    ("Typing and checking your text", (
        "As you type, Kasa can read each character, each word, both, or stay quiet. This is called typing echo, "
        "and you set it in Kasa settings under Speech.",
        "To check what you have written, move through the text with the arrow keys. Kasa reads the line as you go "
        "up and down, and reads letter by letter as you go left and right, so you can spell a word out.",
    )),
    ("Using the web browser", (
        "A web page is read a little differently from a program window. Move down the page a line at a time with "
        "the Down Arrow, and back up with the Up Arrow; Kasa reads each line as you go.",
        "You can also jump straight to a kind of thing on the page with a single letter. Press H to jump to the "
        "next heading, and Shift plus H for the previous one. Press K for the next link. These single letter keys "
        "let you skip to the part you want instead of reading the whole page.",
        "When you reach a box to type in, such as a search box, just start typing; Kasa steps out of the way. When "
        "you are done, carry on reading the page with the arrow keys.",
    )),
    ("Changing the voice and settings", (
        "Open Kasa settings with Kasa plus F2, or from the Kasa menu with Kasa plus N. In settings you can change "
        "the voice, how fast it talks, how much punctuation it reads, and much more.",
        "If you would like a smoother, more human sounding voice, open the Kasa menu and choose Download natural "
        "voices. The guide you are listening to now is read by one of those natural voices.",
    )),
    ("Lessons, commands and more help", (
        "When you are ready to practise the keys with Kasa guiding you step by step, open the Kasa menu and choose "
        "Lessons.",
        "To see the full list of Kasa's commands and the keys that run them, press Kasa plus Shift plus F1, or "
        "choose Read the command list from the Kasa menu. You can arrow through every command and type a letter to "
        "jump.",
        "You can open this Getting started course again at any time by pressing Kasa plus F1, or from the Kasa menu "
        "under Help. That is the end of the course. Welcome to Kasa.",
    )),
)

# Kept as an alias so older references and tests that say SECTIONS still work.
SECTIONS = CHAPTERS


def chapter_titles() -> list:
    return [title for title, _ in CHAPTERS]


def chapter_lines(index: int) -> list:
    """One lesson as display lines: its title, a blank line, then one line per paragraph to arrow through."""
    title, paragraphs = CHAPTERS[index]
    out = [title, ""]
    out.extend(paragraphs)
    return out


def chapter_speech(index: int) -> str:
    """One lesson as a single spoken string: the title, then its paragraphs, run together with short pauses."""
    title, paragraphs = CHAPTERS[index]
    return title + ".  " + "  ".join(paragraphs)


def lines() -> list:
    """The whole course as display lines, lessons separated by a blank line (used where one block is wanted)."""
    out: list = []
    for index in range(len(CHAPTERS)):
        out.extend(chapter_lines(index))
        out.append("")
    while out and out[-1] == "":
        out.pop()
    return out


def plain_text() -> str:
    return "\n".join(lines())


def speech_text() -> str:
    return "  ".join(chapter_speech(i) for i in range(len(CHAPTERS)))
