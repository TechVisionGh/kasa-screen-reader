"""The Getting started tutorial: a readable, listenable guide to Kasa, opened from Kasa+F1 and the Help menu.

It opens in its own Kasa window on the PC, the way JAWS opens its help and NVDA its guide, not in a web browser and
with no "choose how to open this file" prompt. A new user can READ it by arrowing through the text with their screen
reader, or LISTEN to it: the window has Play, Pause and Stop buttons that read the whole guide aloud in a Windows
voice, so someone who cannot yet drive a screen reader can still learn. The window stays open and holds its place
when the person switches away; listening pauses while the window is in the background and carries on when they return.

The sections live here as data so the window and the tests read from the same source.
"""

TITLE = "Kasa Screen Reader — Getting started"


SECTIONS = (
    ("What is Kasa Screen Reader", (
        "Kasa is a free screen reader for Windows. A screen reader speaks what is on the screen, so you can use a "
        "computer by listening instead of looking. Kasa reads menus, buttons, web pages, documents and messages "
        "aloud, and tells you what you are typing.",
        "Kasa is free and open source. Anyone may use it, share it and build on it. It works alongside the programs "
        "you already use, like your web browser, WhatsApp and Microsoft Word.",
    )),
    ("The Kasa key", (
        "Most Kasa commands start with the Kasa key. On a desktop keyboard the Kasa key is the Insert key, near the "
        "Home and Delete keys. On a laptop the Kasa key is Caps Lock. Throughout this guide, when you read Kasa in a "
        "command, press that key.",
        "For example, Kasa plus T means hold the Kasa key and press the letter T. That command reads the title of "
        "the window you are in.",
        "You can choose which keyboard layout Kasa uses so its commands feel like the screen reader you already "
        "know. Open Kasa settings and look for Keyboard profile.",
    )),
    ("Starting Kasa", (
        "If Kasa is installed, you can start it from the Start menu: press the Windows key, type the word Kasa, and "
        "press Enter. Kasa says a short greeting when it is ready.",
        "You can also set Kasa to start by itself every time you sign in to Windows, so it is always waiting for "
        "you. That setting is in Kasa settings.",
        "To start or restart Kasa's speech at any time, press Control plus Alt plus K.",
    )),
    ("Stopping Kasa", (
        "To close Kasa, press Kasa plus F4, or open the Kasa menu and choose Exit Kasa. The Kasa menu opens with "
        "Kasa plus N.",
        "If speech ever stops or sounds stuck, you do not have to close Kasa. Press Control plus Alt plus K to "
        "restart just the speech, and keep working.",
    )),
    ("Reading what is on the screen", (
        "To hear the control you are on right now, such as the button or box that has focus, press Kasa plus Up "
        "Arrow.",
        "To read everything from where you are to the end, press Kasa plus Down Arrow. This is called Say All. "
        "Press any key to stop it.",
        "As you move with the arrow keys, the Tab key and the normal Windows keys, Kasa reads each line, link or "
        "button you land on. You do not need a special command for this; it happens as you move.",
    )),
    ("Moving around a program", (
        "Use the Tab key to move forward through the buttons and boxes in a window, and Shift plus Tab to move "
        "back. Kasa reads each one and whether it is a button, a check box, a menu and so on.",
        "In menus, use the Up and Down arrows to move through the choices and Enter to pick one. Press Escape to "
        "close a menu without choosing.",
        "To hear which window is in front, press Kasa plus T. To see a list of all open windows and switch between "
        "them, open the Kasa menu and choose Windows list.",
    )),
    ("Typing and spelling", (
        "As you type, Kasa can read each character, each word, both, or stay quiet. This is called typing echo, "
        "and you can change it in Kasa settings under Speech.",
        "To check what you have written, use the arrow keys to move through the text. Kasa reads the line, and you "
        "can move letter by letter with the Left and Right arrows to spell a word out.",
    )),
    ("Using the web", (
        "On a web page you can read with the Up and Down arrows, line by line. You can also jump by heading, by "
        "link and by other kinds of content using single letter keys, so you can skip to the part you want "
        "instead of reading the whole page.",
        "When you reach a box you need to type in, start typing; when you are done, carry on reading with the "
        "arrows. Kasa handles the switch for you.",
    )),
    ("Changing how Kasa sounds", (
        "Open Kasa settings with Kasa plus F2, or from the Kasa menu with Kasa plus N. In settings you can change "
        "the voice, how fast it talks, how much punctuation it reads, and much more.",
        "You can also download extra voices from the Kasa menu, under Download natural voices, if you would like a "
        "different sound.",
    )),
    ("Lessons and more help", (
        "This guide teaches the ideas. When you are ready to practise the keys with Kasa guiding you step by step, "
        "open the Kasa menu and choose Lessons.",
        "To see the full list of Kasa's commands and the keys that run them, press Kasa plus Shift plus F1, or open "
        "the Kasa menu and choose Read the command list. You can arrow through every command and type a letter to "
        "jump.",
        "You can open this Getting started guide again at any time by pressing Kasa plus F1, or from the Kasa menu "
        "under Help. Welcome to Kasa.",
    )),
)


def lines() -> list:
    """The guide as a list of text lines: a heading, its paragraphs, then a blank line between sections.

    Returned as lines because the window reads text one line at a time, so each paragraph is its own line to
    arrow through, and blank lines separate the sections.
    """
    out: list = []
    for heading, paragraphs in SECTIONS:
        out.append(heading)
        out.extend(paragraphs)
        out.append("")
    while out and out[-1] == "":
        out.pop()
    return out


def plain_text() -> str:
    """The whole guide as one block of readable text."""
    return "\n".join(lines())


def speech_text() -> str:
    """The guide as one string for reading aloud; sections run together with a pause between them."""
    return "  ".join(line for line in lines() if line)
