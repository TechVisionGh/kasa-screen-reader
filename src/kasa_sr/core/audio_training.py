"""Original spoken Kasa lessons. No network, recorded audio, or other screen reader required."""
from __future__ import annotations

from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Lesson:
    id: str
    title: str
    text: str


# Tokens resolve against the active input map, not a hard-coded Standard shortcut.
LESSONS = (
    Lesson("welcome", "1. Your first steps with Kasa",
           "Welcome to Kasa Screen Reader. You can operate a computer without seeing the screen. "
           "Kasa speaks the item you are on, such as a button, list, or text box. Listen to one lesson at a time. "
           "In this training window, Tab moves between controls and Shift plus Tab moves backwards. "
           "In the lesson list, Up and Down choose a lesson. Press Alt plus L to listen, Alt plus S to stop, and Escape to close. "
           "Press Control to interrupt speech. Press Shift to pause or continue speech when available. "
           "Your screen reader key is {modifier}. When a lesson says to hold that key, hold just one configured modifier, not both. "
           "You are using {profile}. You can change your keyboard profile in Kasa settings. Take your time."),
    Lesson("keyboard", "2. Understand the keyboard",
           "Find the long Space bar at the bottom of the keyboard. The arrow keys move up, down, left and right. "
           "Tab usually moves to the next control, and Shift plus Tab moves to the previous control. "
           "Enter activates the selected item. Space can press a button or toggle a check box. Escape usually cancels or closes a dialog. "
           "For example, in this training window, press Tab until you hear Practice check box, then press Space. "
           "Try the Practice button with Enter, then return to the lesson list. These controls do not change any real settings. "
           "Keyboard help: {toggle_keyboard_help}. With keyboard help on, try a Kasa shortcut to hear its purpose without performing it. "
           "Use the same keyboard help command to turn it off before continuing."),
    Lesson("windows", "3. Open programs and move between windows",
           "Press the Windows key to open Start. Type Notepad, and when Windows reports the matching app, press Enter. "
           "Alt plus Tab moves between open programs; release Alt after you hear the program you want. "
           "Windows plus D shows the desktop. Ctrl plus Alt plus K starts or restarts Kasa when its launcher is installed. "
           "To hear the current window title: {read_window_title}. "
           "Close this training window before trying those shortcuts. To return, use your Kasa training shortcut: {open_audio_training}."),
    Lesson("typing", "4. Type, correct and select text",
           "Move to an edit box with Tab. Type a short sentence. Backspace removes the character before the cursor, while Delete removes the next one. "
           "Left and Right move by character. Control plus Left or Right moves by word. Home goes to the start of a line, End to the end. "
           "Hold Shift while moving to select text. Control plus A selects all text in most editors. "
           "Control plus C copies, Control plus X cuts, Control plus V pastes, and Control plus Z undoes an edit when supported. "
           "Practice inside the Training practice text box. Type your name or a made-up sentence; do not enter a password. "
           "The practice text stays in this temporary window and is never saved by the trainer."),
    Lesson("reading", "5. Listen to information",
           "When you move, wait for Kasa to announce the item. To hear the focused item again: {say_focus}. "
           "To read the current line: {read_line}. To read continuously from your current position: {say_all}. "
           "Control stops continuous speech. You can return to a shorter section if you missed a word. "
           "To review previous announcements: {open_speech_history}. "
           "Try the commands in a harmless text document after closing the trainer. Do not change the document unless you intend to."),
    Lesson("files", "6. Work with files and folders",
           "Press Windows plus E to open File Explorer. Use Tab to move between areas, then arrow keys to select files and folders. "
           "Press Enter to open your selection. Alt plus Up moves to the parent folder. "
           "Control plus L focuses the address bar in File Explorer, where you can type a known folder address. "
           "Control plus Shift plus N creates a new folder. F2 renames the selected file. "
           "Before moving, renaming or deleting a file, listen to its name and check that it is the correct one. "
           "For practice, use a new empty folder, not your important documents."),
    Lesson("web", "7. Browse the internet",
           "Open a browser. Control plus L focuses the address bar. Enter a web address or a search phrase, then press Enter. "
           "In browse mode, Up and Down read page content. In focus mode, you can type into a form or use the page's own controls. "
           "To switch browse and focus mode: {toggle_browse_focus}. "
           "To open the list of page elements: {elements_list}. "
           "Tab moves between interactive controls. Check the spoken label of each field before typing. "
           "When making a payment or submitting private information, verify the website, amount and recipient before confirming. "
           "If an item is not accessible, stop and investigate rather than guessing."),
    Lesson("documents", "8. Read documents and images",
           "Open the document first. Text you can select is normally read directly; a scan or photo may need text recognition. "
           "For text recognition of the focused item or window: {ocr_focused}. "
           "To open the Document Reader for camera, handwriting, PDF, Word and images: {read_paper}. "
           "Some recognition features need an optional pack and a compatible 64-bit computer. The first use can take longer. "
           "Recognition can make mistakes. Verify names, dates, numbers and other important information before acting."),
    Lesson("assistant", "9. Speak to Kasa Assistant",
           "To summon the voice assistant using the keyboard: {assistant_summon}. "
           "If hands-free wake listening is enabled and your microphone works, say Hello Kasa, then wait for its greeting. "
           "Speak a short, clear request. You could ask it to tell you the time, open Notepad, or help you type a sentence. "
           "If you ask it to type something, listen for the question and dictate only what you want written. "
           "Always check the intended field before asking Kasa to type or send. "
           "Do not dictate passwords, private codes, or payment details. Some commands require confirmation. "
           "To change hands-free wake listening: {assistant_wake_phrase}."),
    Lesson("whatsapp", "10. Use WhatsApp",
           "Open WhatsApp Desktop and use Tab to locate the chat list and search. Choose the correct conversation before typing. "
           "To review recent messages in the current chat: {review_chat_messages}. "
           "To hear the newest received message: {chat_latest}. "
           "Move to the message edit field to type. Before sending, check the recipient and read your message. "
           "Try a conversation with someone who agrees to help you practice. Do not send test messages to strangers."),
    Lesson("settings", "11. Personalize Kasa",
           "Open Kasa settings: {open_settings}. The Help section is inside the Kasa window. "
           "In Speech, choose a synthesizer, an available voice, rate and volume. Use a comfortable rate while learning. "
           "In Keyboard, select Kasa Standard for original shortcuts, Navigator for familiar NVDA commands, or Classic for familiar JAWS commands. "
           "Some features differ between profiles. These lessons use your current bindings when you open them. "
           "Use Apply or OK to confirm changes, or Cancel to leave without applying pending changes."),
    Lesson("recovery", "12. Get help when something goes wrong",
           "If speech stops unexpectedly, check your sound volume and headphones. Press Ctrl plus Alt plus K to start or restart Kasa "
           "if the launcher is installed. You can also restart speech: {restart_speech}. "
           "For the current Kasa version and other help, open Kasa settings and select Help. "
           "To check for software updates: {check_update}. Use official Kasa updates only. "
           "If a feature fails, note the program, what you pressed and what happened. Kasa's Tools page has Send a problem report. "
           "Never put passwords or confidential information in a report. You can return to this trainer any time: {open_audio_training}."),
)

PROFILE_NAMES = {"standard": "Kasa Standard", "navigator": "Kasa Navigator", "classic": "Kasa Classic"}
MODIFIER_NAMES = {"capslock": "Caps Lock", "insert": "Insert", "capslock,insert": "either Caps Lock or Insert"}
TOKEN = re.compile(r"\{([a-z_]+)\}")


def shortcut_words(bindings, command: str) -> str:
    """Resolve only active direct and layered commands; never invent an unavailable key."""
    from .keyboard_profiles import LAYERS
    aliases = {"read_line": ("read_line_nvda", "read_line"),
               "elements_list": ("elements_list", "elements_links")}
    commands = aliases.get(command, (command,))

    def spoken(gesture):
        return re.sub(r"\bKasa\b", "your screen reader key", gesture).replace("+", " plus ").replace("Ctrl", "Control")

    def find_layer(name, wanted, seen=()):
        if name in seen:
            return []
        found = []
        for key, action in LAYERS.get(name, {}).items():
            if action == wanted:
                found.append([key])
            elif action.startswith("layer:"):
                found.extend([[key, *path] for path in find_layer(action[6:], wanted, (*seen, name))])
        return found

    for wanted in commands:
        options = [b.gesture for b in bindings.values() if b.command == wanted]
        if options:
            gesture = min(options, key=lambda g: (len(g.split()), len(g), g.lower()))
            return spoken(gesture)
        layered = [(b.gesture, path) for b in bindings.values() if b.command.startswith("layer:")
                   for path in find_layer(b.command[6:], wanted)]
        if layered:
            opener, sequence = min(layered, key=lambda entry: len(entry[1]))
            return spoken(opener) + ", release the keys, then " + ", then ".join(k.upper() for k in sequence)
    fallback = {"open_speech_history": "open Kasa settings, Tools, Speech history",
                "check_update": "open Kasa settings, Tools, Check for updates",
                "restart_speech": "open Kasa settings, Tools, Restart speech"}
    return fallback.get(command, "no direct key is assigned in this profile; use Kasa keyboard help to explore available commands")


def render_lessons(bindings, profile: str, modifier: str) -> list[dict]:
    tokens = {"modifier": MODIFIER_NAMES.get(modifier, "the modifier chosen in Kasa settings"),
              "profile": PROFILE_NAMES.get(profile, "your chosen keyboard profile")}
    def replace(match):
        key = match.group(1)
        return tokens.get(key) or shortcut_words(bindings, key)
    return [{"id": l.id, "title": l.title, "text": TOKEN.sub(replace, l.text)} for l in LESSONS]


def start_index(lessons: list[dict], saved: str) -> int:
    return next((i for i, lesson in enumerate(lessons) if lesson["id"] == saved), 0)
