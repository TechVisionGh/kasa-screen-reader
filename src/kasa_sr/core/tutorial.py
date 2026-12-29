"""The Getting started course: a full training course on Kasa, opened from Kasa+F1 and the Help menu.

It opens in its own Kasa window on the PC, the way JAWS opens its help and NVDA its training, not in a web browser
and with no "choose how to open this file" prompt. The window is a course: a list of lessons on top, and the chosen
lesson's text below, which a new user reads with the arrow keys. The Spacebar plays, pauses and resumes a spoken
reading of the current lesson in a dedicated natural voice, separate from Kasa's cursor speech.

The lessons teach the Kasa Standard keys (the default profile). People who know JAWS or NVDA can switch to the
Classic or Navigator profile, and the last lesson says how. Every key here is taken from Kasa's own key list, so
the course stays true to what Kasa really does; the complete key list is always a press away with Kasa+Shift+F1.

The lessons live here as data so the window and the tests read from the same source.
"""

TITLE = "Kasa Screen Reader — Getting started"


# Each lesson: a title and its teaching paragraphs. One idea at a time, with the real keys, in the plain spoken
# form a learner hears ("Kasa plus L", "Control", "Shift"), the way NVDA's basic training and the JAWS help are
# written. The hands-on "Try it now" step and the one-line recap for each lesson live in PRACTICE below, so the
# teaching text stays clean and a lesson is easy to add, edit or group into a new course (see COURSES).
_TEACH = (
    ("Welcome and how this course works", (
        "Welcome to Kasa. Kasa is a free, open source screen reader for Windows. A screen reader speaks what is on "
        "the screen, so you can use a computer by listening instead of looking. Kasa reads menus, buttons, web "
        "pages, documents, messages and much more, and it tells you what you are typing.",
        "This is a full course. At the top of this window is a list of lessons. Press Up Arrow and Down Arrow to "
        "move through the list, and the lesson you land on opens in the text below. Press the Tab key to move from "
        "the list into the lesson text, then read it a line at a time with the Up and Down arrows.",
        "If you would rather listen than read, press the Spacebar. Kasa reads the whole lesson aloud in a natural "
        "voice. Press the Spacebar again to pause, and again to carry on. The Stop button, or pressing Alt plus S, "
        "stops the reading.",
        "The lessons build on each other, so the first few teach the keys you use everywhere, and the later ones "
        "cover the web, writing, WhatsApp, reading pictures, music tools and more. Take them in any order you "
        "like. Let us begin.",
    )),
    ("The Kasa key", (
        "Almost every Kasa command starts with the Kasa key. The Kasa key is the Insert key or the Caps Lock key; "
        "either one works. You hold it down and press another key at the same time.",
        "Throughout this course, when you read Kasa in a command, press that key. For example, Kasa plus T means "
        "hold the Kasa key and press the letter T, which reads the title of the window you are in.",
        "To choose which key is your Kasa key, press Kasa plus Control plus I, and pick Caps Lock, Insert, or both. "
        "If you tap Caps Lock twice quickly, it still works as a normal Caps Lock to turn capital letters on and "
        "off.",
    )),
    ("Starting, stopping and restarting Kasa", (
        "To start Kasa from anywhere, press Control plus Alt plus K. If Kasa is already running, the same keys "
        "restart its speech, which is handy if the voice ever goes quiet. You can also set Kasa to start by itself "
        "every time you sign in to Windows by pressing Kasa plus Alt plus S.",
        "To turn Kasa off, press Kasa plus Q, then press it a second time to confirm.",
        "If speech stops or sounds stuck, you do not have to close Kasa. Control plus Alt plus K restarts the "
        "speech engine, and Kasa plus Alt plus R resets the speech if it falls silent, and you keep your place "
        "either way.",
    )),
    ("Getting help while you work", (
        "Kasa has help you can reach at any time. This course is always on Kasa plus F1. To see every Kasa command "
        "and the keys that run it, press Kasa plus Shift plus F1: a list you can arrow through, and type a letter "
        "to jump.",
        "Keyboard help is the best way to learn the keys by trying them. Press Kasa plus 1 to turn it on. While it "
        "is on, press any key and Kasa tells you what that key does, without doing it. Press Kasa plus 1 again to "
        "turn it off and use the keys normally.",
        "For hands on practice with Kasa guiding you step by step, open the Kasa menu with Kasa plus K and choose "
        "Lessons. And if you ever need a key to go straight to the program instead of to Kasa, press Kasa plus F2 "
        "and then the key.",
    )),
    ("Controlling the speech", (
        "You do not have to wait for Kasa to finish talking. Press the Control key on its own to stop the speech at "
        "once. Tap the Shift key on its own to pause, and tap it again to carry on.",
        "To hear something again, press Kasa plus Up Arrow to read the item you are on, or Kasa plus R to repeat "
        "the very last thing Kasa said. If a message was cut off before it finished, Kasa plus Control plus R "
        "repeats the part you missed.",
        "To find out exactly where you are, press Kasa plus Tab, and Kasa tells you the program, the window and the "
        "item you are on. Everything Kasa has said recently is kept in the speech history: press Kasa plus H to "
        "open it, read through it with the arrows, and press Escape to close it.",
    )),
    ("Reading the screen", (
        "To read everything from where you are to the end, press Kasa plus Down Arrow. This is called Say All. Any "
        "key stops it, and you stay where the reading stopped.",
        "To read in smaller pieces, press Kasa plus L for the current line, Kasa plus Comma for the current word, "
        "and Kasa plus Period for the current letter. Press any of these twice quickly to spell it out. Pressed "
        "twice, Kasa plus Period even gives the letter as a word, as in alpha for A, so you can be sure which "
        "letter it is.",
        "To hear how text is formatted where your cursor is, such as the font, the size, and whether it is bold, "
        "press Kasa plus F.",
    )),
    ("Moving around a program", (
        "Most programs are built from buttons, boxes, lists and menus. Press the Tab key to move forward through "
        "them, and Shift plus Tab to move back. Kasa reads each one and tells you what kind of thing it is, such as "
        "a button or a check box.",
        "In a menu, use the Up and Down arrows to move through the choices, Enter to pick one, and Escape to close "
        "the menu without choosing. In a list, the Up and Down arrows move through the items.",
        "To hear which window is in front, press Kasa plus T. To see every open window and switch between them, "
        "open the Kasa menu with Kasa plus K and choose Windows list. If you move somewhere and want to get back, "
        "Kasa plus Backspace returns you to the last place you were.",
    )),
    ("Typing and checking your text", (
        "As you type, Kasa can read each letter, each finished word, both, or stay quiet. Press Kasa plus 2 to turn "
        "letter echo on or off, and Kasa plus 3 for word echo. In a password box Kasa never reads what you type; "
        "it says star for each character instead, and you can turn on private mode with Kasa plus Shift plus M so "
        "nothing you type in protected boxes is spoken.",
        "To check what you have written, move through the text with the arrow keys. The Up and Down arrows read the "
        "line, the Left and Right arrows read each letter so you can spell a word out, and holding Control with "
        "Left or Right reads a whole word at a time. Holding Shift with the arrows selects text, and Kasa tells you "
        "what you selected.",
        "When you are on a box that holds an amount of money, press Kasa plus 4 and Kasa reads it in words and then "
        "digit by digit, and warns you about odd commas or two decimal points. On a payment screen, Kasa plus "
        "Shift plus 4 reads the amount, the phone or account number in small groups, and the network it belongs "
        "to.",
    )),
    ("The voice: speed, pitch and voices", (
        "You can shape how Kasa sounds. Press Kasa plus Page Up to speak faster and Kasa plus Page Down to speak "
        "slower. Press Kasa plus P to change how much punctuation is spoken, from none, to some, to most, to all.",
        "There is a quick way to reach the voice settings together. Press Kasa plus Control plus Right Arrow and "
        "Left Arrow to move between the settings, such as voice, rate, pitch and volume, and Kasa plus Control plus "
        "Up Arrow and Down Arrow to change the one you are on.",
        "To change the speaking voice, press Kasa plus V to step through the named voices on your computer, or Kasa "
        "plus Shift plus V to choose any voice of the engine you are using. If you would like smoother, more human "
        "sounding voices, open the Kasa menu with Kasa plus K and choose Download natural voices. The voice reading "
        "this course to you is one of those natural voices.",
    )),
    ("Web pages: browse mode and focus mode", (
        "Web pages work a little differently from program windows. On a page, Kasa uses browse mode: the arrow keys "
        "and letters move Kasa's reading cursor through the page without changing anything. Press the Down Arrow "
        "and Up Arrow to read a line at a time, Control with the Left and Right arrows to move word by word, and "
        "Control with the Up and Down arrows to move paragraph by paragraph.",
        "When you reach a link or a button, press Enter or the Spacebar to activate it. When you reach a box to "
        "type in, press Enter on it: that turns on focus mode, where your keys go to the page so you can type. "
        "Press Escape to leave focus mode and go back to browse mode. You can also switch between the two yourself "
        "with Kasa plus Space.",
        "This same browse mode is used in apps that are built like web pages, such as WhatsApp and many chat and "
        "mail programs, so what you learn here works in more than just your browser.",
    )),
    ("Moving quickly on a web page", (
        "Reading a whole page line by line is slow, so browse mode gives you quick keys. Each one jumps to the next "
        "thing of its kind, and adding Shift jumps back to the previous one.",
        "Press H for the next heading, or a number from 1 to 6 for a heading of that level. Press K for the next "
        "link, B for the next button, E for the next text box, F for the next form field of any kind, C for a "
        "combo box, X for a check box, R for a radio button, L for a list, I for an item in a list, G for a graphic "
        "or picture, T for a table, and D for a landmark, which is a main area of the page such as navigation or "
        "main content.",
        "When you just want an overview, press Kasa plus F7 for the elements list: all the page's headings, links, "
        "landmarks and form fields together. Arrow through it, type a letter to choose the kind, press Enter to go "
        "there, and Escape to close. To move between the tabs open in your browser window, press Kasa plus F11.",
        "Kasa Browser has additional tools for page controls, bookmarks, reading view, extensions and accessible media. "
        "In Kasa Academy, select the Kasa Browser and accessible media course for these dedicated lessons.",
    )),
    ("Finding, selecting and copying", (
        "To find words on a page, press Kasa plus Control plus F and type what you are looking for. Press Kasa plus "
        "F3 to find the next match and Kasa plus Shift plus F3 for the previous one.",
        "To select text, hold Shift and use the arrow keys, letter by letter, word by word or line by line; Kasa "
        "says what you have selected. Shift with Home or End selects to the start or end of the line. Then press "
        "Control plus C to copy.",
        "There is also a two step way to copy a long passage. Press Kasa plus F9 where you want the copy to start, "
        "move to where you want it to end, and press Kasa plus F10 to copy everything in between.",
    )),
    ("WhatsApp", (
        "Kasa reads new messages in the chat you have open, tells you when someone is typing or recording, and "
        "describes stickers and photos. In the chat list and in a chat, the Up and Down arrows move through the "
        "chats or the messages, and Home and End jump to the first or last.",
        "On a message, press Enter to reply, which puts your cursor in the message box, or Shift plus Enter for "
        "WhatsApp's own options such as react, forward and delete. Press Control plus C to copy just the message, "
        "with no name, number or time.",
        "Kasa has WhatsApp commands that work from anywhere in WhatsApp. Kasa plus Alt plus W reads the newest "
        "message you received, Kasa plus Shift plus W opens the inbox of messages in this chat, and Kasa plus Alt "
        "plus H shows recent messages from every chat. Kasa plus Control plus W turns automatic reading of new "
        "messages on or off. For calls and voice notes, Kasa plus Alt plus A answers a call, Kasa plus Alt plus E "
        "ends or declines one, Kasa plus Alt plus Space plays or pauses a voice message, Kasa plus Alt plus M "
        "starts recording one, and Kasa plus Alt plus Enter sends it.",
    )),
    ("Reading pictures and scanned pages", (
        "Pictures, stickers and GIFs are described for you when you reach them, with no key to press. For words "
        "inside a picture or a window that does not talk, press Kasa plus O to read the text by recognition; arrow "
        "through it line by line, and press Escape when you are done.",
        "To read a scanned PDF, every page, press Kasa plus Alt plus P. For more, press Kasa plus Shift plus P to "
        "open the Document Reader, which can read a page through your camera, a handwritten page, a Word or text "
        "file, or a picture or PDF.",
        "When you read a printed page with the camera, Kasa guides you: it tells you how the page is sitting, such "
        "as cut off at the left or too small, and beeps when it is steady and ready, so a blind user can line the "
        "page up without help.",
    )),
    ("AI help for screens that do not talk", (
        "Some screens are hard for any screen reader: buttons with no name, pictures of text, charts, and remote "
        "desktops. Kasa can use AI to help with these.",
        "Press Kasa plus Shift plus I to describe the item, picture, chart or window you are on. Press Kasa plus "
        "Shift plus A to ask a question about the screen, such as where is the Submit button. Press Kasa plus Shift "
        "plus R to find every button, box and piece of text in the window, then arrow through them and press Enter "
        "to click one.",
        "If a button has no name, you can press Kasa plus Control plus L to give it a name yourself, and Kasa "
        "remembers it. Kasa always asks before sending any picture of your screen online, and it never sends your "
        "passwords or anything typed in private mode.",
    )),
    ("Talking to Kasa with your voice", (
        "Kasa has an assistant you can talk to. Press Kasa plus A, wait for the tone, and say what you want. You "
        "can turn on a wake phrase with Kasa plus Shift plus F8, so you can say Hello Assistant instead of pressing "
        "a key.",
        "You can ask for many things in plain words. For example: what time is it, open Notepad, go to YouTube, "
        "read my notifications, describe this picture, read from here, search the web for Ghana news, turn up the "
        "volume, next song, switch window, or take a screenshot.",
        "You can also dictate. Say type, then the words you want written. In WhatsApp, focus the message box, say "
        "send a WhatsApp message, dictate your text, and Kasa reads back the draft so you can say send message or "
        "cancel. Kasa asks before it does anything that closes a window or locks the computer.",
    )),
    ("The mouse, the magnifier and braille", (
        "You can explore the screen by touch without moving focus. Press Kasa plus N to turn exploring on, then use "
        "the arrows to move around the screen: Kasa reads what is there, and you press Enter or C to click, R to "
        "right click, or Escape to leave. To click wherever the mouse is, press Kasa plus the Left Bracket for a "
        "left click and Kasa plus the Right Bracket for a right click.",
        "For low vision, Kasa works with Windows Magnifier. Press Kasa plus Alt plus O to turn the magnifier on or "
        "off, Kasa plus Alt plus the Equals key to zoom in, and Kasa plus Alt plus the Minus key to zoom out. Kasa "
        "plus M brings the magnified view and a braille display to whatever Kasa is reading. For privacy, Kasa plus "
        "Alt plus C turns on the screen curtain, which blacks out the screen while Kasa keeps reading it.",
        "Kasa supports braille displays that follow the HID braille standard, over USB or Bluetooth. Turn the "
        "display on and press Kasa plus Control plus Alt plus B, and the display shows what Kasa says.",
    )),
    ("Notifications, Office and terminals", (
        "To go back over notifications you may have missed, press Kasa plus Shift plus N for the notification "
        "history, newest first; press M on one to mute or unmute its program, and Escape to close. For things you "
        "have copied, Kasa plus Alt plus V opens the clipboard history of your last thirty copies, and Enter copies "
        "one again.",
        "In Microsoft Excel, Kasa plus Shift plus F reads the formula of the cell you are on, and Control with Alt "
        "and the arrow keys moves between table cells while Kasa reads the row and column. In lists such as the "
        "File Explorer details view, Kasa plus Control and a number from 1 to 0 reads that column of the row you "
        "are on, with its heading.",
        "In a terminal or command window, where output just scrolls by, Kasa plus Alt plus Up Arrow and Down Arrow "
        "read the previous and next lines of output, Kasa plus Alt plus End reads the last line, and Kasa plus Alt "
        "plus F7 searches the output or reviews errors and prompts.",
    )),
    ("Music: REAPER and VirtualDJ", (
        "Kasa is built with musicians and DJs in mind. For the REAPER recording studio, Kasa has its own bridge "
        "that needs no JAWS and no JAWS scripts. With REAPER in front, press Kasa plus Alt plus Shift plus Z, then "
        "O, and Kasa copies its companion script into REAPER and tells you how to load it. After that, a layer of "
        "commands reads your tracks, the transport, effect parameters, the mixer, markers and more, and lets you "
        "make guarded, confirmed changes without touching your keymap.",
        "VirtualDJ draws its own screen, so no screen reader can read it directly. Kasa installs a small helper "
        "called Kasa Bridge into VirtualDJ for you: press Kasa plus Alt plus I, then close and reopen VirtualDJ "
        "once so it loads. After that, while VirtualDJ is in front, the arrows and Tab read the tracks in the "
        "browser with title, artist and tempo, and Kasa plus 1 through Kasa plus 4 read each deck. To load a track "
        "safely onto a stopped deck, select it and press Kasa plus Alt plus Shift plus 1 or 2.",
        "To hear the full set of music keys, press Kasa plus Alt plus Shift plus V for the VirtualDJ keys, and in "
        "REAPER open the bridge layer with Kasa plus Alt plus Shift plus Z and then H for its help.",
    )),
    ("Profiles, remote help and where to go next", (
        "If you already know JAWS or NVDA, you do not have to learn a new set of keys. Kasa has three keyboard "
        "profiles: Kasa Standard, the keys in this course; Kasa Classic, keys familiar to JAWS users; and Kasa "
        "Navigator, keys familiar to NVDA users. To change your profile, press Kasa plus Control plus Shift plus K "
        "and choose from the list.",
        "If you get stuck, someone you trust can help you from afar. Press Kasa plus Alt plus Page Down for remote "
        "help: Kasa gives you a key to share, and your helper can then hear and control your computer until you end "
        "the session.",
        "That is the end of the course, but not the end of what Kasa can do. The complete list of every command is "
        "always on Kasa plus Shift plus F1, the full written guide is in Kasa's folder, and the Lessons in the Kasa "
        "menu let you practise. You can reopen this course at any time with Kasa plus F1. Welcome to Kasa.",
    )),
)

# For each lesson, in the same order as _TEACH: a hands-on step to do right now, and a one-line recap. This is
# what makes the course teach like JAWS and NVDA training, where you practise the key, not only read about it.
PRACTICE = (
    ("Press the Spacebar now to hear this lesson read aloud, and press it again to pause. Then press the Tab key "
     "to move into the text and read a line with the Down Arrow.",
     "Arrow the lesson list, press Tab to read, and the Spacebar to listen."),
    ("Find your Kasa key, the Insert key or Caps Lock, hold it down and press T. You should hear the title of "
     "this window, which tells you that you have found your Kasa key.",
     "The Kasa key is Insert or Caps Lock, held down while you press another key."),
    ("Press Control plus Alt plus K now to restart Kasa. You will hear the start sound, then Kasa is ready, and "
     "you will come straight back here.",
     "Control plus Alt plus K starts or restarts Kasa, and Kasa plus Q, pressed twice, turns it off."),
    ("Press Kasa plus 1 to turn on keyboard help, then press the Up Arrow, the Tab key and a letter and listen "
     "to what each one does. Press Kasa plus 1 again to turn it off.",
     "Kasa plus 1 lets you explore any key, Kasa plus Shift plus F1 lists every command, and Kasa plus F1 opens "
     "this course."),
    ("Press Kasa plus Down Arrow to start reading, then press the Control key on its own to stop it. Now press "
     "Kasa plus R to hear the last thing again.",
     "Control stops the speech, the Shift key pauses it, and Kasa plus R repeats the last thing said."),
    ("Press Kasa plus L to hear this line, then Kasa plus Comma for a word, and Kasa plus Period twice quickly to "
     "spell a letter as a word, like alpha for A.",
     "Kasa plus Down Arrow reads to the end; Kasa plus L, Comma and Period read a line, a word and a letter."),
    ("Press the Tab key a few times to move through the buttons and boxes of a window, listening to what each "
     "one is, then Shift plus Tab to step back.",
     "Tab moves forward through a window and Shift plus Tab back; Kasa plus Backspace returns you to where you "
     "were."),
    ("Open a text box, press Kasa plus 2 to turn on letter echo, and type your name to hear each letter. Then "
     "arrow back over it with the Left and Right arrows to check it.",
     "Kasa plus 2 and Kasa plus 3 control letter and word echo, and the arrows read your text back to check it."),
    ("Press Kasa plus Page Up a few times to speed the voice up, then Kasa plus Page Down to slow it down, and "
     "Kasa plus V to step through the voices on your computer.",
     "Kasa plus Page Up and Page Down change the speed, and Kasa plus V changes the voice."),
    ("Open any web page, press the Down Arrow to read it a line at a time, and when you reach a box to type in, "
     "press Enter to switch to focus mode and Escape to come back.",
     "On a page you read with the arrows in browse mode; Enter on a box, or Kasa plus Space, switches to focus "
     "mode for typing."),
    ("On a web page, press H to jump to the next heading and Shift plus H for the previous one, then press K to "
     "jump between the links.",
     "Single letters jump by kind, H for heading, K for link, B for button; add Shift to go back, and Kasa plus "
     "F7 lists them all."),
    ("On a page, press Kasa plus Control plus F, type a word you can see, and press Enter to jump to it. Then "
     "hold Shift and press the Right Arrow to select, and Control plus C to copy.",
     "Kasa plus Control plus F finds text, Shift with the arrows selects it, and Control plus C copies."),
    ("Open WhatsApp, arrow up and down through your messages, and press Kasa plus Alt plus W to hear the newest "
     "message you received.",
     "The arrows move through chats and messages, Enter replies, and Kasa plus Alt plus W reads the newest "
     "message."),
    ("On a window or picture whose text is not being read, press Kasa plus O, then arrow through the recognised "
     "text and press Escape when you are done.",
     "Pictures are described as you reach them; Kasa plus O reads text by recognition, and Kasa plus Shift plus P "
     "opens the Document Reader."),
    ("On a screen that is hard to read, press Kasa plus Shift plus I to have Kasa describe what you are on. Kasa "
     "will ask before it sends any picture online.",
     "Kasa plus Shift plus I describes the screen, Kasa plus Shift plus A asks a question about it, and nothing "
     "is sent without your yes."),
    ("Press Kasa plus A, wait for the tone, and say what time is it. Then try once more and say open Notepad.",
     "Kasa plus A starts the assistant; speak in plain words, and it asks before anything that closes a window "
     "or locks the computer."),
    ("Press Kasa plus N to turn on screen exploring, move around with the arrows to hear what is there, and "
     "press Escape to leave.",
     "Kasa plus N explores the screen by touch, Kasa plus Alt plus O turns the magnifier on, and HID braille "
     "displays connect with Kasa plus Control plus Alt plus B."),
    ("Press Kasa plus Shift plus N to open your recent notifications, arrow through them newest first, and press "
     "Escape to close.",
     "Kasa plus Shift plus N reviews notifications and Kasa plus Alt plus V the clipboard history, with extra "
     "reading keys built for Excel and terminals."),
    ("When you are ready for this one, bring REAPER or VirtualDJ to the front and press Kasa plus Alt plus Shift "
     "plus V to hear the full set of music keys before you set up the bridge.",
     "Kasa has its own bridges for REAPER and VirtualDJ; set them up once, then dedicated keys read the tracks, "
     "the decks and the mixer."),
    ("Press Kasa plus Control plus Shift plus K to open the profile chooser, and if you know JAWS or NVDA, pick "
     "Kasa Classic or Kasa Navigator so your keys feel familiar.",
     "Kasa plus Control plus Shift plus K switches keyboard profiles, Kasa plus Shift plus F1 is the full "
     "command list, and Kasa plus F1 reopens this course."),
)


def _lesson_paragraphs(teach, practice):
    """A lesson's teaching paragraphs followed by its hands-on step and recap, as display and speech both use."""
    try_it, recap = practice
    return tuple(teach) + (f"Try it now. {try_it}", f"Recap. {recap}")


# The public lessons: teaching text plus the practice step and recap folded in. Still (title, paragraphs) pairs,
# so everything that reads CHAPTERS keeps working.
CHAPTERS = tuple(
    (title, _lesson_paragraphs(paragraphs, PRACTICE[i]))
    for i, (title, paragraphs) in enumerate(_TEACH)
)

# Kept as an alias so older references and tests that say SECTIONS still work.
SECTIONS = CHAPTERS

# Academy-ready: a course is a name, a short description and its lessons (each a (title, paragraphs) pair, the
# same shape as CHAPTERS). "Getting started" is the first course. Future people can add more courses here, for
# example a deeper web course or a music-production course, and present them through the same window and helpers
# to grow Kasa into a learning academy. The helpers below operate on the default (first) course.
COURSES = (
    ("Getting started", "Learn Kasa from the beginning, one hands-on lesson at a time.", CHAPTERS),
)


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
