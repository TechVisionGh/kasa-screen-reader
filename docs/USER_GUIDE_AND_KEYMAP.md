# Kasa Screen Reader: User Guide and Key List

Kasa is a free screen reader for Windows 10 and 11. This guide lists **every Kasa key**, from start to
finish, with a short note on what each one does. Find a topic with your screen reader's find command
(Ctrl+F in Notepad), or read it from the top.

**Contents**

1. First steps: the Kasa key, starting and stopping
2. Help while you work
3. Essential keys
4. Reading
5. Speech and voices
6. Typing and editing
7. Web pages: browse mode and focus mode
8. Finding things on a page
9. Selecting and copying
10. WhatsApp
11. Pictures, scanned pages and documents
12. AI help with screens that do not talk
13. Kasa Assistant (your voice)
14. Mouse and exploring the screen
15. Notifications, clipboard and history
16. Office, terminals and other programs
17. Settings, updates and starting with Windows
18. Reporting problems and the community
19. Kasa Browser keys
20. If something goes wrong

---

## 1. First steps: the Kasa key, starting and stopping

**The Kasa key.** Most Kasa commands start with the Kasa key. It is **Caps Lock** or **Insert**; either
works. Hold it down and press the other key. In this guide, **Kasa+T** means: hold Caps Lock (or Insert)
and press T.

| Keys | What it does |
| --- | --- |
| Caps Lock, Caps Lock (pressed twice quickly) | Turns real Caps Lock on or off. |
| Insert, Insert (pressed twice quickly) | Sends a real Insert key to the program. |
| Kasa+Ctrl+I | Choose which key is the Kasa key: Caps Lock, Insert, or both. |

**Starting and stopping Kasa**

| Keys | What it does |
| --- | --- |
| Ctrl+Alt+K | Start Kasa from anywhere. If Kasa is already on, it restarts the speech. |
| Kasa+Q | Turn Kasa off. Press it twice to confirm. |
| Kasa+Alt+S | Start Kasa by itself when you sign in to Windows (on or off). |

**Using Kasa beside NVDA, JAWS or Narrator.** You never hear two voices at once. While another screen
reader is running, Kasa says so and goes to sleep: it stays quiet and lets every key go to that screen reader.
Turn the other one off (NVDA: NVDA+Q) and Kasa says it is back. To go back to NVDA, start it again with
Ctrl+Alt+N and Kasa goes to sleep by itself. See "When another screen reader is running" at the end of this
guide.

---

## 2. Help while you work

| Keys | What it does |
| --- | --- |
| Kasa+1 | Keyboard help on or off. While it is on, press any key to hear what it does; nothing happens. Press Kasa+1 again to finish. |
| Kasa+F1 | Open Kasa Academy at the lesson where you left off: courses with practice Kasa checks, typing drills and questions. See Kasa Academy below. |
| Kasa+Shift+F1 | Read the list of Kasa commands and their keys: arrow through it, type a letter to jump. |
| Kasa+Shift+H | Usage hints on or off, such as "Press Enter to type" on a text box. Off by default. |
| Kasa+F2 | Send the next key straight to the program, without Kasa using it. |

**Keyboard profiles: keys you already know from JAWS or NVDA**

On the first launch after a fresh installation, Kasa asks which keyboard commands you already know: Kasa Standard for the original Kasa keys, Kasa Classic for JAWS users, or Kasa Navigator for NVDA users. Choose Desktop or Laptop, then select Insert, Caps Lock or both. The selection takes effect immediately and is saved for future starts. Existing installations keep their saved profile. To change it, hold your screen reader modifier and press Control+Shift+K.

Classic users: Shift+Period and Shift+Comma move through web elements. J opens Jump to line; type the line number in the current browse document. Slash and Shift+Slash move forward and backward among enabled clickable elements reported by Windows. Kasa+Shift+F1 speaks the current element; Kasa+Ctrl+Shift+F1 additionally reads available role, line, cell or application details. Navigator: A and Shift+A move among annotations exposed by the application, without guessing spelling errors or missing comments. These commands depend on provider accessibility metadata. Ctrl+Windows+K sets a temporary PlaceMarker in the current web document. Ctrl+Shift+K opens session PlaceMarkers (A sets a slot, D deletes it, Enter moves there). K and Shift+K move among markers. Number-row 7 through 0 reads slots 1 through 4; Shift with those keys moves to them. Kasa+Space then M selects from the temporary marker to the cursor. These markers are session-only and are not permanent JAWS markers. Kasa+Space, T opens the table layer; arrows move between cells, Home/End move within the row, Ctrl+Home/End move to the first or last cell, Shift+Up reads the row, Shift+Numpad5 reads the column, and Escape exits. In browser tables, F8 on the table heading selects the table for Control+C; Windows+Comma or Windows+Numpad5 reads its row, Windows+Period reads its column. Windows+Alt+Up/Down and Left/Right move to the adjacent populated row/column and read it. Control+Windows+J opens an arrow-key cell picker; Enter moves to the chosen cell and Control+Shift+Windows+J returns to the previous cell in the same unchanged table. Question Mark in the table layer lists its keys. These contextual shortcuts are not taken outside Classic browser tables. Irregular tables and nested cells depend on the accessibility information supplied by the page. For Classic, the assistant is on Kasa+Alt+Shift+A, leaving Kasa+Ctrl+A available for the radio-button list. In Navigator laptop mode, the assistant remains on Kasa+Ctrl+A.

In File Explorer, F2, Ctrl+L, Ctrl+F, Ctrl+Shift+N and other native file commands stay with Windows, even in newer Explorer panes. In browsers, reload and history navigation invalidate the old page buffer before reading resumes. In WhatsApp, Ctrl+W closes a chat from its message list or composer, not from unrelated search fields or menus.

In both compatibility profiles, Ctrl+A selects the virtual document while browsing, Shift with navigation keys selects text, Home and End move to line edges, and Ctrl+C copies the selection. In focus mode the application retains its native editing keys.

Some commands that depend on functionality specific to another screen reader are not yet available in Kasa. Kasa reports that rather than invoking a different feature. Input help is on the screen reader modifier+1.

| Keys | What it does |
| --- | --- |
| Kasa+Ctrl+Shift+K | Opens Kasa settings on the Keyboard page, on "Keyboard profile". Use the arrows to choose Kasa Standard (the keys in this guide), Kasa Classic (keys familiar to JAWS users) or Kasa Navigator (keys familiar to NVDA users); your choice is already selected, there is nothing to press. Tab to "Layout" and arrow to Desktop or Laptop, Tab to "Screen reader key" and arrow to Insert, Caps Lock or both. Then press Enter for OK. Kasa says, for example, "Kasa Navigator, Laptop layout, Caps Lock modifier." Speech does not restart. |

This key and Kasa+Q work the same in every profile. Ctrl+Alt+K restarts speech in all profiles; Kasa+Ctrl+K restarts speech in Standard and Classic, but opens Keyboard settings in Navigator. Compatibility profiles now enable both Insert and Caps Lock by default; the Keyboard page still permits either one alone. In Kasa Classic and Kasa Navigator, "Kasa"
means the screen reader key you chose. Their first shortcuts:

| Kasa Classic keys (Desktop, then Laptop) | What it does |
| --- | --- |
| Kasa+Down Arrow; Kasa+A | Read continuously from here until you press a key. |
| Kasa+Ctrl+Alt+R | Continue reading from where Say all was stopped. Your caret is not moved; if the document changed too much, Kasa says "Previous reading position unavailable." In WhatsApp it goes on in the long message you were hearing, from the last sentence you heard. |
| Review keys on a WhatsApp message (numpad 7 to 9, 4 to 6, 1 to 3; laptop: Kasa with the review arrows) | Read inside the message by line, word and letter, and Kasa+Ctrl review keys by paragraph, from Kasa's copy: focus does not move. "Top of message" and "End of message" are said only past the real edge; a message still behind Read more says so. A line is a line of the message, or a sentence when WhatsApp gives no line breaks. |
| Kasa+Ctrl+Alt+H | Start Kasa's WhatsApp and accessibility helper again now (Kasa also retries it by itself after 5, 15, 30 and 60 seconds). |
| Kasa+Space then J | Search Kasa's commands by name. |
| Kasa+Space then H | Speech history. |
| Kasa+Space then O then W | Read the window in front with text recognition. |
| Escape | Says “Escape” once per press, while still closing dialogs or leaving modes normally. Turn this off in Keyboard settings if preferred. |
| Kasa+2 | Cycle typing echo through characters, words, both, and off. |
| Kasa+3 | Send the next key straight to the program. |
| Numpad Plus; Kasa+Semicolon | Follow Windows focus again. |
| Numpad Minus; Kasa+P | Review cursor: explore the screen without moving focus. |
| Kasa+Numpad Plus; Kasa+Apostrophe | Route PC focus to the review object, if it can take focus. |
| Kasa+Numpad Minus; Kasa+Left Bracket | Return the review object and mouse pointer to PC focus. |
| Kasa+Numpad Slash/Star; Ctrl+Windows+8/9 | Lock or release left/right mouse button. |
| Alt+Delete; Kasa+Ctrl+Shift+C | Report the active Kasa cursor. |
| Kasa+Z | Virtual cursor on or off on web pages. |
| Kasa+F6, Kasa+F7 | List the page's headings, or its links. |
| A, R (browse mode) | Next radio button, next region. |
| Kasa+Up Arrow; Kasa+I | Read the current line. |
| Alt+Numpad5, Alt+Numpad Minus, Alt+Numpad Plus; Kasa+H, Kasa+Y, Kasa+N | Read the current, previous or next sentence in browse text or a supported native text control. |
| Ctrl+Up/Down; Kasa+Ctrl+U/O | Move by paragraph where the document exposes text structure. |
| Kasa+Shift+Down | Read the current selection in the virtual page or native editor. |
| Kasa+Numpad 5; Kasa+K | Read the current word. |
| Numpad 5; Kasa+Comma | Read the current character. |
| Kasa+B | Read the window from the top. |
| Kasa+F5; Kasa+F5 | List the page's form fields. Laptop: Kasa+Ctrl+B lists buttons. |
| Kasa+F12 | Say the time. |
| Kasa+Ctrl+Shift+F12 | Toggle the speech viewer for this session. It saves spoken text locally to speech_viewer.txt in Kasa's settings folder. Turning it on starts a fresh file. |
| Kasa+F | Say the font and formatting. |
| Numpad Slash, Numpad Star; Kasa+8, Kasa+9 | Left click, right click. |
| Kasa+Space then O then A or F | Open the document reader to choose camera or picture file. |
| Kasa+Space then O then D | Read PDF. |
| Kasa+Space then O then S or C | Local text recognition of the whole virtual screen or the focused control (read-only). |
| Kasa+Space then O then Q | Cancel pending local screen/control/PDF recognition. A local OCR helper may finish internally, but cancelled results are ignored. Completed PDF pages remain available. |
| Classic: Kasa+Ctrl+Down | Skim reading in browse mode: headings and opening lines of paragraphs. Any key stops. |
| Kasa+Space then P then C | Describe the item you are on with AI. |

| Kasa Navigator keys (Desktop, then Laptop) | What it does |
| --- | --- |
| Kasa+Down Arrow; Kasa+A | Read continuously from here until you press a key. |
| Kasa+Up Arrow; Kasa+L | Read the current line. Twice: spell it. Three times: spell it with words, as in alpha, bravo. |
| Kasa+Shift+Up Arrow; Kasa+Shift+S | Read the selected text. |
| Kasa+Numpad 5; Kasa+Shift+O | Say the object you are reviewing. |
| Kasa+R | Read the item you are on with text recognition. |
| Kasa+2; Kasa+3 | Turn spoken characters or words on or off. |
| Kasa+Numpad7 / Numpad1; laptop Kasa+PageUp / PageDown | Move between object, virtual document and screen review. Screen review takes a local OCR snapshot of the foreground window; it does not move focus or replace your normal browse cursor. Switch out and back to refresh the snapshot. |
| Kasa+Shift+C / Kasa+Shift+R | In an Excel cell or Word table cell, set the column / row header anchor. Press the same command twice quickly to clear it. Header anchors are session-only and do not modify your document. |
| Kasa+Shift+Space | Toggle single-letter navigation for the current web document. When off, letters, number-row digits and punctuation reach the web app while arrows still read the page. |
| Kasa+4 | Turn command-key names (including Escape and other ordinary command keys) on or off. Off by default; the choice is saved independently of Classic. |
| Kasa+F2 | Send the next key straight to the program. |
| Kasa+Space | Switch between browse mode and focus mode. |
| Kasa+X; Kasa+Ctrl+X | Repeat what Kasa just said; copy it to the clipboard (Ctrl key added). |
| Kasa+C | Say the text on the clipboard. |
| Kasa+B | Read the window from the top. |
| Kasa+F12; Kasa+Shift+B | Say the time (press twice to hear the date); report battery percentage and charging state. |
| Kasa+Numpad 8, 2, 4, 6; Kasa+Shift+Up, Down, Left, Right | Review the object that holds this one, the first one inside, the previous one, the next one. |
| Kasa+Numpad Enter; Kasa+Enter | Activate the object you are reviewing. |
| Kasa+Shift+Numpad Minus; Kasa+Shift+Backspace | Move focus to the navigator object; press twice to route a supported native caret to the review position. |
| Kasa+Numpad 9/3; Kasa+Shift+Left/Right Bracket | Previous/next object in flattened tree order. |
| Kasa+Numpad 7/1; Kasa+PageUp/PageDown | Next/previous available object or document review mode. Full screen review is not yet supported by this switch. |
| Kasa+Numpad Slash; Kasa+Shift+M | Move the pointer to the navigator object or exposed review character. |
| Kasa+Numpad Star; Kasa+Shift+N | Set the navigator to the object under the pointer. |
| Shift+Numpad Slash/Star; Kasa+Ctrl+Left/Right Bracket | Hold or release left/right mouse button. |
| Kasa+Numpad Minus; Kasa+Backspace | Go back to the focus. |
| Numpad 8, 5, 2; Kasa+Shift+Period, Kasa+Ctrl+Period, Kasa+Period | Read the current line, word, character. |
| Numpad Plus; Kasa+Shift+A | Read continuously. |
| Numpad Slash, Numpad Star; Kasa+Left Bracket, Kasa+Right Bracket | Left click, right click. |
| Kasa+F9, Kasa+F10 | Mark the review start; first F10 selects up to the review position, second F10 copies. Native selection requires a supported text provider. |
| Kasa+Shift+F9 | Return the review cursor to its marked start. |
| Kasa+Alt+Home/End | Move to the start or end of the current selection. |
| Kasa+F5 | Build the page view again. |
| Kasa+Ctrl+Arrows; Kasa+Ctrl+Shift+Arrows | Settings ring: choose a speech setting, then change it. |

More keys from JAWS and NVDA that now work in these profiles (desktop keys first, laptop keys second):

| Keys | What it does |
| --- | --- |
| Navigator: Numpad 7 and 9; Kasa+Up and Kasa+Down. Classic laptop: Kasa+U and Kasa+O | Review cursor: previous or next line, without moving the caret. |
| Navigator: Numpad 4 and 6; Kasa+Ctrl+Left and Right. Classic laptop: Kasa+J and Kasa+L | Review cursor: previous or next word. |
| Navigator: Numpad 1 and 3; Kasa+Left and Right. Classic laptop: Kasa+M and Kasa+Period | Review cursor: previous or next character. |
| Navigator: Shift+Numpad 7 and 9; Kasa+Ctrl+Home and End | Review cursor: top or bottom line. |
| Navigator: Kasa+End; Kasa+Shift+End | Read the status bar. |
| Navigator: Kasa+K | Say where the link goes. |
| Navigator: Kasa+S. Classic: Kasa+Space then S | Speech mode: talk, on demand (only what you ask for), off. |
| Navigator: Kasa+Shift+S; Kasa+Shift+Z | Sleep mode for the program in front: Kasa is quiet there until you press it again. |
| Navigator: Kasa+Ctrl+Escape. Classic: Kasa+Space then F11 | Screen curtain: the screen goes black, Kasa still reads it. |
| Navigator: Kasa+Shift+W, Kasa+Shift+Equals, Kasa+Shift+Minus | Windows Magnifier on or off, zoom in, zoom out. |
| Ctrl+Alt+Home, End, Page Up, Page Down (browse mode) | First or last cell of the row, first or last cell of the column. |
| Navigator: Kasa+Ctrl+Alt+Left and Up; Kasa+Ctrl+Alt+Right and Down | Read the whole row or column; read the row or column from here. |
| Classic desktop: Kasa+A | Read the browser's address bar (on laptops Kasa+A reads continuously). |
| Classic: Kasa+F10 | Window list: Up and Down, Enter to switch. |
| Classic: Kasa+Ctrl+V | Say the program's name and version. |
| Classic: Kasa+E | Say the default button of the dialog. |
| Classic: Kasa+W | Windows keys help. |
| Classic: Kasa+Ctrl+Home, Kasa+Ctrl+End | First or last form field of the page. |
| Classic: Kasa+Ctrl+A, C, E, X | List the page's radio buttons, combo boxes, edit boxes, check boxes. |
| Navigator: Kasa+Numpad Delete; Kasa+Delete | Say the line and column of the caret (with Shift: of the review cursor). |
| Comma; Shift+Comma (browse mode) | Move past the end of the list or table you are in; move to its start. |
| Classic: Kasa+Space then P then B | Describe the picture on the clipboard with AI. |
| Browse mode letters | Navigator and Kasa Standard: N text after links, U and V unvisited and visited links, Q block quote, S separator, M frame, O embedded object, P paragraph, 7 to 9 headings. Classic: O article, Q main region, D different element, S same element, apostrophe tab control, dash separator. |

The full list of every JAWS and NVDA key and its status is in KEYBOARD_PROFILES.md.

Number pad keys without the Kasa key work only with Num Lock off, and never while you type in a text box. With
Num Lock on, the number pad types numbers. On laptops, the voice assistant is on Kasa+Alt+Shift+A in Classic and Kasa+Ctrl+A in Navigator,
because Kasa+A reads continuously there.

Kasa+T, Kasa+Tab, Kasa+1, Kasa+F7 and Kasa+Ctrl+F work in both, as in the rest of this guide. The full list,
with where each key comes from, is in KEYBOARD_PROFILES.md in the same folder.

---

## 3. Essential keys

| Keys | What it does |
| --- | --- |
| Control | Stop speaking at once. |
| Shift (tap it alone) | Pause speech; tap again to carry on. |
| Kasa+Up Arrow | Read the item you are on again. |
| Kasa+Tab | Where am I: the program, window, dialog, item and its position. |
| Kasa+T | Read the title of the window in front. |
| Kasa+Shift+T | Say the time, date and battery level. |
| Kasa+Ctrl+T | Say the time only. |
| Kasa+R | Repeat the last thing Kasa said. |
| Kasa+Ctrl+R | Repeat what was cut off before it finished. |
| Kasa+W | What changed: recent windows, dialogs and status messages. |
| Kasa+Backspace | Go back to the last place you were. |

---

## 4. Reading

| Keys | What it does |
| --- | --- |
| Kasa+Down Arrow | Say all: read on from here to the end. Any key stops it, and you stay where the reading stopped. |
| Kasa+L | Read the current line. Press twice quickly to spell it. |
| Kasa+Comma | Read the current word. Press twice quickly to spell it. |
| Kasa+Period | Read the current letter. Press twice quickly to hear it as a word, as in "alpha". |
| Kasa+F | Say the formatting where the cursor is: font, size, bold and so on. |
| Kasa+Ctrl+Shift+A | Read the text selected in the program you are in. |
| Kasa+H | Speech history: everything Kasa said recently, to read and search. Escape closes it. |
| Kasa+Shift+Up Arrow | Step back through what Kasa said, one item at a time. |
| Kasa+Shift+Down Arrow | Step forward through what Kasa said. |

---

## 5. Speech and voices

| Keys | What it does |
| --- | --- |
| Kasa+Page Up | Speak faster. |
| Kasa+Page Down | Speak slower. |
| Kasa+P | Punctuation level: none, some, most or all. |
| Kasa+Ctrl+Right Arrow | Voice settings: go to the next setting (synthesizer, voice, rate, pitch, volume, punctuation). |
| Kasa+Ctrl+Left Arrow | Voice settings: go to the previous setting. |
| Kasa+Ctrl+Up Arrow | Voice settings: raise the setting you are on, or choose the next value. |
| Kasa+Ctrl+Down Arrow | Voice settings: lower the setting you are on, or choose the previous value. |
| Kasa+V | Next named voice (Kwame, Abena and others; only voices installed on your computer). |
| Kasa+Shift+V | Choose any voice of the speech engine you are using. |
| Kasa+Ctrl+V | Say the name and version of the program in front. Press twice quickly to hear Kasa's own version. In the JAWS profile this is Ctrl+Insert+V, matching JAWS; in every layout the Kasa key stands for Insert or Caps Lock. |
| Kasa+Ctrl+Alt+L | Choose a language voice exposed by the installed Windows synthesizer. No automatic download or document-language switching. |
| Kasa+Ctrl+P | Keep the current speech rate and punctuation for this program only. Press again to remove it. |
| Kasa+Shift+D | Pronunciation dictionary: teach Kasa how to say a word, hear it, and keep it. |
| Kasa+Ctrl+K | Restart the speech engine with your own voice settings in Standard and Classic. In Navigator it opens Keyboard settings; Ctrl+Alt+K restarts speech instead. |
| Kasa+Alt+R | Reset speech if it goes silent; you keep your place. |

---

## 6. Typing and editing

| Keys | What it does |
| --- | --- |
| Kasa+2 | Typing echo: say each letter as you type (on or off). |
| Kasa+3 | Typing echo: say each word as you finish it (on or off). |
| Backspace | Deletes the letter before the cursor and says which letter it was. |
| Left and Right Arrow | In a text box: say the letter you move to. |
| Ctrl+Left and Ctrl+Right Arrow | In a text box: say the word you move to. |
| Up and Down Arrow | In a text box: say the line you move to. Says "blank" on an empty line. |
| Shift with the arrows | Select text; Kasa says what was selected or unselected. |
| Kasa+4 | Check an amount in the box you are on: Kasa reads it in words, then digit by digit, and warns about odd commas or two decimal points. |
| Kasa+Shift+4 | Check a payment on this screen: the amount in words, the phone or account number in small groups, and the network it usually belongs to. Kasa also says this by itself when you reach Send, Pay or Confirm on a money screen. PINs and passwords are never read. |
| Kasa+Shift+M | Private mode on or off: nothing you type in protected boxes is spoken. |

Kasa never speaks what you type in password boxes. It says "star" for each character instead.

---

## 7. Web pages: browse mode and focus mode

On web pages and in apps built like web pages (Chrome, Edge, Firefox, Kasa Browser, WhatsApp, Claude),
Kasa uses **browse mode**: the arrows and letters move Kasa's reading cursor through the page. To type in a
box or choose from a list, press Enter on it. That switches to **focus mode**, where keys go to the page.

**Switching modes**

| Keys | What it does |
| --- | --- |
| Enter on a text box or list box | Start typing or choosing there (focus mode). |
| Escape | Leave focus mode and go back to browse mode. |
| Kasa+Space | Switch between browse mode and focus mode yourself. |
| Kasa+Shift+Space | Always start this program in the mode you are using now. |

**Moving through a page** (browse mode)

| Keys | What it does |
| --- | --- |
| Down Arrow, Up Arrow | Next or previous line. A line can hold text and links together, as you see it on screen. |
| Left Arrow, Right Arrow | Previous or next letter. |
| Ctrl+Left Arrow, Ctrl+Right Arrow | Previous or next word. |
| Ctrl+Up Arrow, Ctrl+Down Arrow | Previous or next paragraph. |
| Home, End | Start or end of the line. |
| Page Up, Page Down | Back or forward a screenful. |
| Ctrl+Home, Ctrl+End | Top or bottom of the page. |
| Enter or Space | Press the link or button; tick or untick a checkbox; open a collapsed section. |
| Tab, Shift+Tab | Next or previous link, button or box, as usual. |

**Quick keys** (browse mode). Each letter goes to the next one of its kind. Add **Shift** to go back
to the previous one.

| Key | Goes to the next... |
| --- | --- |
| H | Heading |
| 1 to 6 | Heading of that level (1 for main headings, 2 for subheadings, and so on) |
| K | Link |
| B | Button |
| E | Text box |
| F | Form field of any kind |
| C | Combo box (a list you choose from) |
| X | Checkbox |
| R | Radio button |
| L | List |
| I | Item in a list |
| G | Graphic or picture |
| T | Table |
| D | Landmark (main areas such as navigation or main content) |

**Adverts.** On Facebook, Instagram, X, TikTok, LinkedIn, YouTube and other sites, posts marked Sponsored,
Promoted or Ad are left out, so you read only real posts. Turn this off in Kasa settings (Kasa+K),
Browse mode, "Skip adverts".

**Tables**

| Keys | What it does |
| --- | --- |
| Ctrl+Alt+Arrows | Move one cell up, down, left or right; Kasa says the row and column. |

**Lists of a page's parts**

| Keys | What it does |
| --- | --- |
| Kasa+F7 | Elements list: the page's headings, links, landmarks and form fields. Arrows move, letters choose the type (H, K, D, F, B, G), Enter goes there, Escape closes. |
| Kasa+F11 | List of the tabs in this browser window. Enter goes to one. |

---

## 8. Finding things on a page

| Keys | What it does |
| --- | --- |
| Kasa+Ctrl+F | Find text on the page. |
| Kasa+F3 | Find the next match. |
| Kasa+Shift+F3 | Find the previous match. |

---

## 9. Selecting and copying

| Keys | What it does |
| --- | --- |
| Shift with the arrows | In browse mode: select letter by letter, word by word or line by line. Kasa says what is selected. |
| Shift+Home, Shift+End | Select to the start or end of the line. |
| Ctrl+Shift+Home, Ctrl+Shift+End | Select to the top or bottom of the page. |
| Ctrl+C | Copy what you selected. |
| Kasa+F9 | Mark the start of a piece of text to copy. |
| Kasa+F10 | Copy from that mark to where you are now. |

---

## 10. WhatsApp

Kasa reads new messages in the chat you have open, says when someone is typing or recording, and
describes stickers and photos. While you scroll, old messages are not read out again.

**Keys inside WhatsApp**

| Keys | What it does |
| --- | --- |
| Up Arrow, Down Arrow | Move through the chats or the messages. |
| Home, End | First or last chat, or first or last message. |
| Enter on a message | Reply to it; the cursor goes to the message box. |
| Shift+Enter on a message | WhatsApp's own options for that message (react, forward, delete and so on). |
| Ctrl+C on a message | Copy only the message: no name, number, time or hint. |
| Ctrl+W | Close the chat. |
| Escape in the message box | Leave the message box. |

**Kasa's WhatsApp commands** (work from anywhere in WhatsApp)

| Keys | What it does |
| --- | --- |
| Kasa+Alt+W | Read the newest message you received in this chat (Classic uses Kasa+Ctrl+Alt+W). |
| Kasa+Alt+Shift+W | Move to the newest message (Classic uses Kasa+Ctrl+Alt+Shift+W). |
| Kasa+Shift+W | Inbox: the messages received in this chat. Arrows read them, Escape closes. |
| Kasa+Alt+H | Recent messages Kasa read out, from every chat. |
| Kasa+Ctrl+W | Read new messages by themselves (on or off). |
| Kasa+Ctrl+Shift+W | Keep reading new WhatsApp messages while you use another program (on or off). |
| Kasa+Shift+U | Say or hide the phone numbers of group members who are not in your contacts. Hidden by default, so you hear "Ama", not her number. |
| Kasa+Alt+A | Answer an incoming call. |
| Kasa+Alt+E | End a call, or decline an incoming one. |
| Kasa+Alt+Space | Play or pause the voice message you are on. |
| Kasa+Alt+M | Start recording a voice message. |
| Kasa+Alt+Enter | Send the voice message you recorded. |

Emoji are read by name, and a row of the same emoji is counted: "4 smiling face". When you stop on a long
message that WhatsApp shortened with "Read more", Kasa opens it and reads the rest for you.

---

## 11. Pictures, scanned pages and documents

Pictures, stickers and GIFs are described when you reach them, without a key.

| Keys | What it does |
| --- | --- |
| Kasa+O | Read the words in the window or item you are on (text recognition). Arrows read line by line; Enter clicks the words in ordinary local window scans; Escape finishes. |
| Kasa+Shift+O | Keep reading new words that appear in this window (for programs that do not talk, such as some terminals). On or off. |
| Kasa+Alt+P | Read a scanned PDF, every page. Arrows read; Escape closes. |
| Kasa+Shift+P | Document Reader: read a page with the camera, a handwritten page, a Word or text file, or a picture or PDF. |
| Kasa+Alt+D | Describe the scene of the video you are watching. |

**Remote Desktop, Citrix and Horizon:** Kasa+O reads a snapshot of the visible remote text locally.
Use the arrows to review it, then Escape to return keyboard control to the session. Recognised remote text
is read only; Kasa cannot verify native controls or hidden remote password fields from a picture. Avoid
screen recognition during credential entry. Use Kasa+Shift+O only when you want monitoring of new visible
text. For full native control access, install a compatible screen reader inside the remote session if your
organisation permits it.

**Reading a paper page with the camera** (Kasa+Shift+P)

1. Press **Kasa+Shift+P** and choose **Capture a printed page** (or **a handwritten page**).
2. The camera opens full screen. Place the page under it. Kasa tells you how the page sits ("cut off at the
   left", "too small", "hold steady") and beeps when it is ready.
3. Press **Enter** on **Capture**, or Escape to cancel.
4. The words open in Notepad, saved in **Documents, Kasa Scans**, and Kasa reads them from the top.

Choose **Choose camera** in the same menu if you have more than one camera.

---

## 12. AI help with screens that do not talk

For buttons with no name, pictures of text, charts and remote desktops.

| Keys | What it does |
| --- | --- |
| Kasa+Shift+I | Describe the item, picture, chart or window you are on. |
| Kasa+Shift+A | Ask a question about the screen, such as "Where is the Submit button?" |
| Kasa+Shift+X | Transcribe. On a WhatsApp voice message, Kasa plays it, stays quiet while it listens, and then reads out what was said (also kept as lines you can arrow through). Anywhere else it writes out what plays next, such as a video, until it goes quiet. Recognized on your computer with accurate speech recognition (English). If you chose Gemini, voice messages in other languages such as Twi go to Gemini, with an English translation. Any key stops it. By voice: "transcribe this voice message". |
| (Kasa+K, Tools) | "Speech recognition, English or Twi": downloads the recognizer for the language you talk in and switches Kasa to it. Both run on your computer with no internet. Twi (about 318 megabytes, Whisper Small trained for Akan by the WAXAL benchmark, CC BY 4.0) covers dictation, voice messages and Kasa Assistant; Kasa AI understands requests in Twi. About two words in three come out right, so read back what was dictated. A quiet microphone is now made louder automatically. |
| (Kasa+K, Speech) | "Twi voice words": how the Twi voice says words, like an Eloquence dictionary. Add or change a word (type it, then type how it sounds in Twi, such as desktop as dɛskitɔp), or remove one. "Learn new words from Gemini": when the Twi voice meets a word it does not know, such as an English word or a name, Kasa asks Gemini once how a Ghanaian says it and keeps the answer. Only single words are sent, never sentences, and nothing from a password box or in private mode. Words you set yourself are never changed by learning. |
| (Kasa+K, Speech) | Abena AI: online Twi, Fante, Ghanaian English, Pidgin, Ewe and Hausa voices from Mobobi (abena.mobobi.com). Choose "Abena AI" as the synthesizer, then a voice such as Abena, Ama, Yaa or Kofi. It needs the internet and uses credits for every letter: without a key there is only a small free trial, so make a free account, then paste your key in "Abena AI voice key". Phrases already fetched are kept, so menus you revisit cost nothing. If credits run out or the internet drops, Kasa goes back to Eloquence by itself and tells you. |
| Kasa+Ctrl+Shift+T | Translate into Twi: the selected text, or a document from where you are (a Word document, a web page), translated by your AI (Claude or Gemini, needs the internet) and read aloud in the Twi voice, also kept as lines to arrow through. Words Twi has no everyday word for, such as computer or desktop, stay English. Any key stops the reading. By voice: "read this in Twi". The Twi voice itself (Kasa+K, Speech, Download natural voices, Twi voice) works without the internet and can be your screen reader voice: choose "Natural Twi" as the voice. |
| Kasa+Ctrl+Shift+X | Transcribe every voice message on screen in the open WhatsApp chat, oldest first, with who sent each one and when. Kasa plays them one after another and stays quiet. Any key stops it. By voice: "read my voice notes". |
| Kasa+Shift+G | Kasa AI does a task for you: "fill in this form with my name", "find the cheapest MTN bundle", "summarise this WhatsApp group", "open Word", "what can I do here?". It looks, presses and types, telling you each step. It always asks before anything that sends, pays, submits or deletes, never touches password boxes, and only reads in WhatsApp. Press any key to stop it. By voice, Kasa Assistant hands it anything it has no built-in answer for, and asks its questions out loud: answer yes or no. Follow-ups within 15 minutes carry on the same conversation ("now do the same for my sister", "tell me more about point two"). Say "remember my phone number is ..." and it keeps your name, phone, email or address in Windows Credential Manager to fill in forms later (never passwords, PINs, card numbers or codes); say "forget my details" to delete them. "Summarise this page" reads the whole page or document. Needs a Claude key in AI settings; with another AI it explains the steps instead. |
| Kasa+Shift+R | Find every button, box and piece of text in this window. Arrows move, Enter clicks, Escape finishes. |
| Kasa+Shift+L | Keep the name Kasa suggested for a button with no name. |
| Kasa+Ctrl+L | Type your own name for the button or item you are on. |
| Kasa+Ctrl+F7 | Recovery: inspect, teach Kasa or recognize a screen that is not working. |
| Kasa+Shift+C | Allow or stop online AI for the program you are in. Kasa asks before sending any picture of your screen. |
| Kasa+Shift+K | Enter your own Claude or Gemini key, kept safely in Windows. |

Passwords and private mode are never sent anywhere.

---

## 13. Kasa Assistant (your voice)

| Keys | What it does |
| --- | --- |
| Kasa+A | Talk to Kasa Assistant now. After the tone, say what you want. |
| Kasa+Shift+F8 | Turn the wake phrase on or off: say "Hello Assistant" instead of pressing a key. |
| Kasa+Ctrl+F8 | Dictate a WhatsApp message draft. |

**Things you can say**, for example: "what time is it", "open Notepad", "open my Downloads folder", "go to
YouTube", "type hello comma how are you", "delete the last word", "undo", "select all", "copy", "save",
"read my notifications", "describe this picture", "read from here", "search the web for Ghana news",
"click", "right click", "start recording", "what can you do".

To dictate and send in WhatsApp Desktop, focus the empty message box and tell Kasa Assistant
“send a WhatsApp message.” Dictate the text. Kasa reads back the chat and draft. Say “send message”
to let Kasa press Enter, or say “cancel” to leave the draft for manual review. If you use the keyboard or
mouse during confirmation, or if the chat or draft changes, Kasa leaves it for you to review.

Everyday computer tasks: "turn up the volume", "mute the sound", "pause the music", "next song", "minimise
this window", "switch window", "go to the desktop", "take a screenshot" (saved in Pictures, Screenshots),
"open a new tab", "close this tab", "refresh the page", "go back", "connect to Wi-Fi", "connect my
headphones", "check for Windows updates", "how much battery", "speak faster", "slow down". Kasa asks before
it closes a window or locks the computer.

---

**Advanced profile reading commands**

- Classic: Kasa+5 reports text and background colours when the focused text caret exposes colour attributes. Kasa does not guess colours of browse items without a real caret.
- Classic: Kasa+Alt+Shift+W opens a read-only control review. Use arrows, Control+C for selected text, and Escape to leave. The review is limited to the selected control's text or its accessible summary, with a 16,000-character limit.
- Classic: Kasa+6 or Kasa+V opens settings (also Kasa+8, a Kasa-specific alias; Kasa+Alt+8 clicks the left mouse button instead); Kasa+J (desktop) or Kasa+Ctrl+Shift+J (laptop) opens settings too. Kasa+Shift+B reports battery and charger status immediately, then Windows network profile, connection type and reported internet access. Wi-Fi hotspots are identified by their network name; Windows does not reliably distinguish hotspot devices from other access points. The network report can be disabled in Object presentation. Kasa+F12 reports time or date on a second press. Ctrl+Alt+PageUp/PageDown temporarily changes speech rate; Ctrl+Alt+Up/Down also works outside browser and Word table navigation. Ctrl+Alt+Windows+PageUp/PageDown (or Up/Down) changes the speech rate and requests an immediate settings save. When an application speech profile is active, the rate is saved in that profile.
- Navigator: Kasa+N opens settings; Kasa+Ctrl+G, Ctrl+S/V, and Ctrl+K (all with the modifier) open General, Speech, and Keyboard pages respectively; Ctrl+D, Ctrl+B, Ctrl+M and Ctrl+O with the modifier open Document formatting, Browse mode, Mouse and Object presentation. Kasa+Shift+B reports battery only; Kasa+F12 reports time or date on a second press.
- Navigator: Kasa+Ctrl+Space requests focus in the outer web document when Windows exposes an embedded document or web application. If the provider refuses focus, Kasa reports that instead.

## 14. Mouse and exploring the screen

| Keys | What it does |
| --- | --- |
| Kasa+N | Explore the screen without moving focus, on or off. Up goes out, Down goes in, Left and Right go to the next item, Enter activates, C clicks, R right-clicks, D double-clicks, M moves the mouse there, Escape leaves. |
| Kasa+[ | Left mouse click where the mouse pointer is (or on the item you are exploring). |
| Kasa+] | Right mouse click where the mouse pointer is (or on the item you are exploring). |
| Kasa+\ | Move the mouse pointer to the item you are on. |
| Kasa+Ctrl+M | Mouse reading on or off: Kasa reads what is under the mouse pointer. |
| Classic: Kasa+Space then E then C | Cycle mouse echo unit: character, word, line, paragraph. If the application does not supply UIA text at the pointer, Kasa reads the object instead. |
| Kasa+M | Bring the magnifier and braille display to where Kasa is reading (the item on a page, or the focus). |
| Kasa+Alt+C | Screen curtain: blacks out the screen for privacy while Kasa keeps working. Press again to see the screen. Navigator: Kasa+Ctrl+Escape. |
| Kasa+Ctrl+Shift+D | Audio ducking: lower other programs while Kasa speaks, keep them low always, or off. Navigator: Kasa+Shift+D. Classic: Kasa+Space D. Also in Kasa settings, Speech. |
| Kasa+Ctrl+1, Kasa+Ctrl+2, Kasa+Ctrl+3, Kasa+Ctrl+4, Kasa+Ctrl+5, Kasa+Ctrl+6, Kasa+Ctrl+7, Kasa+Ctrl+8, Kasa+Ctrl+9, Kasa+Ctrl+0 | List view columns: read column 1 to 10 of the item you are on, with its header, as in JAWS (File Explorer details view, Outlook, Task Manager). Same keys in every profile. |
| Kasa+Ctrl+Shift+L | Live regions: read all announcements a page makes, only urgent ones, or none (JAWS's live region filter). Same key in every profile. |
| Kasa+Alt+Shift+X | Smart navigation: read nearby text with one inline link (normal), include one labelled control per line, or read one element per line. Separate actionable controls stay on distinct lines in every mode. Classic: Kasa+X, as in JAWS. |
| Kasa+Ctrl+Shift+G | Drag and drop: press on the item to pick it up, move to where it should go, press again to drop it. Works on web pages and in apps. Same key in every profile. |
| Kasa+Alt+O | Magnifier on or off (Windows Magnifier). |
| Kasa+Alt+= | Magnifier: zoom in. |
| Kasa+Alt+- | Magnifier: zoom out. |
| Kasa+Alt+Shift+I | Magnifier: next colour filter. |
| Kasa+Alt+Shift+O | Magnifier: overview of the whole screen. |
| Kasa+Alt+Shift+Left Arrow | Magnifier: pan left. |
| Kasa+Alt+Shift+Right Arrow | Magnifier: pan right. |
| Kasa+Alt+Shift+Up Arrow | Magnifier: pan up. |
| Kasa+Alt+Shift+Down Arrow | Magnifier: pan down. |
| Kasa+Alt+Shift+F | Describe the picture file selected in File Explorer. Classic: Kasa+Space P F, P A and O R, as in JAWS. |
| Kasa+Alt+Shift+C | Take a picture with the camera and describe it. Classic: Kasa+Space P F, P A and O R, as in JAWS. |
| Kasa+Alt+Shift+R | Recognize the text of the selected picture file and open it in Word. Classic: Kasa+Space P F, P A and O R, as in JAWS. |
| Kasa+Ctrl+Alt+B | Braille display: Kasa finds displays that follow the HID braille standard (USB or Bluetooth) when it starts; press this after turning one on. The display shows what Kasa says. Thumb keys pan, routing keys activate (on a page) or say the word, the joystick moves, and the braille keys type (dot 7 Backspace, dot 8 Enter). Same key in every profile. |
| Kasa+Alt+Page Down | Remote help. "Get help from anyone" copies a link you send by WhatsApp or email: your helper opens it in any browser, sees your screen (if you allow it; password boxes never) and what Kasa says, and sends tips Kasa speaks to you. They cannot press anything. Or, as NVDA Remote: get help (Kasa says a ten digit key and copies it; your helper can then hear and control this computer until you end it here), help someone (type their key: you hear their computer), or end the session. Navigator: also Kasa+Alt+R. |
| Kasa+Alt+Page Up | Remote help: control the other computer; your keys go there, Kasa's commands too. Kasa key and F11 comes back to your own computer. Navigator: Kasa+Alt+Tab, as in NVDA. |
| Kasa+Shift+F10 | Native selection mode on or off, as in NVDA: in browse mode Shift and the arrows select on the page itself, so Ctrl+C copies with links and formatting and a sighted helper sees what you selected. Same key in every profile. |
| Kasa+Ctrl+Alt+M | Equations on web pages are read in words in browse mode (fraction, a plus 1 over 2, end fraction). Open the equation to navigate its exposed parts: Down enters, Up returns, Left/Right move, Home/End go to edges, 1–9 choose children, Space repeats, Escape closes. Navigator: Kasa+Alt+M, as in NVDA. |
| Kasa+Alt+Shift+S | Sound split: Kasa in your left ear and other programs in your right, the other way round, or off. Navigator: Kasa+Alt+S. Also in Kasa settings, Speech. |

---

## 15. Notifications, clipboard and history

| Keys | What it does |
| --- | --- |
| Kasa+Shift+N | Notification history, newest first. M mutes or unmutes the program of the notification you are on. Escape closes. |
| Kasa+Alt+V | Clipboard history: your last 30 copies. Enter copies one again, F keeps it as a favourite. Escape closes. |

Notifications are read in a slightly higher voice so you can tell them apart.

---

## 16. Office, terminals and other programs

In Word tables, Classic and Navigator can use Control+Alt+arrow keys to move between cells.
Classic also supports its table layer (Kasa+Space, then T): arrows move by cell; Home and End
move to the first and last column; Control+Up and Down move to the first and last row;
Shift+Up reads the row; Shift+Numpad 5 reads the column. Escape leaves the layer.
In Excel, use the native spreadsheet arrow keys or the explicit table layer, keeping ordinary
Excel shortcuts available. Navigator's row and column reading commands also work in Office.
Office row/column reading does not move the selection and reads at most 40 cells per command;
Excel uses the worksheet's used range. If Word cannot resolve a merged or irregular table,
Kasa reports that limitation rather than guessing a cell. These commands require desktop
Office and the foreground Office document. Native Windows/Office testing remains necessary.

**Word action feedback (desktop Word, all keyboard profiles).** Native shortcuts remain with Word. Ctrl+B/I/U reports actual bold, italic and underline states; Ctrl+L/E/R/J reports alignment; Ctrl+1/2/5 reports spacing. Font and size, color, lists, headings, tables, page margins, orientation and paper size, Word Options and View changes can be confirmed from Word after applying a ribbon or dialog action. Ctrl+C/X/V, Delete, Ctrl+Z and Ctrl+Y/F4 report a verified clipboard or document change, or explicitly say the operation could not be confirmed. Ctrl+S says whether Word has saved the document. Rapid keys or unavailable Word information can suppress feedback without blocking the native shortcut. Practise in Kasa Academy, Writing in Word.

| Keys | What it does |
| --- | --- |
| Kasa+Shift+F | Excel: read the formula of the cell you are on. |
| Kasa+Ctrl+Shift+E | Excel: cell context. Access: focused field, display and record position. Word: tracked-change, spelling and grammar counts for the current selection. |
| Kasa+Alt+Up Arrow | Terminal: read the previous line of output. |
| Kasa+Alt+Down Arrow | Terminal: read the next line of output. |
| Kasa+Alt+End | Terminal: read the last line of output. |
| Kasa+Alt+F7 | Terminal: search the output, or review errors and prompts. |
| Kasa+Ctrl+Shift+R | Open Windows Sound Recorder, or check your microphone. |
| Kasa+Alt+Shift+J | Review exposed controls in the foreground application, including Office and studio software. |
| Kasa+Alt+Shift+E | Access, supported studio and video applications: review visible screen text locally, including text not exposed to Windows. |
| Kasa+Alt+Shift+G | Access native field navigation on an existing clean form record. |
| Kasa+Alt+Shift+N | Access native database object catalog and guarded Navigation Pane selection. |
| Kasa+Alt+Shift+U | Access: read-only grid snapshot with row and column review. |
| Kasa+Alt+Shift+B | Banking control review (read only). |
| Kasa+Alt+Shift+T | Telecom control review (read only). |
| Kasa+Alt+Shift+L | Loops, stems and live music control review. |
| Kasa+Alt+Shift+H | Local watchdog: report monitored failures and recorded recoveries. |
| Kasa+Alt+Shift+1 | VirtualDJ: load and verify the selected track on stopped deck 1. |
| Kasa+Alt+Shift+2 | VirtualDJ: load and verify the selected track on stopped deck 2. |
| Kasa+Alt+Shift+V | VirtualDJ: list Kasa's VirtualDJ keys. |
| Kasa+Alt+Shift+D | Turn VirtualDJ's optional two-deck workflow on or off. |
| Kasa+Alt+Shift+P | Open Windows Volume mixer and speak private-audio setup guidance. |
| Kasa+Alt+K | VirtualDJ: your keyboard shortcuts; add, change or remove one. |
| Kasa+Alt+I | Install Kasa Bridge, the helper that lets Kasa read VirtualDJ, in the free and Pro editions. Kasa finds VirtualDJ's folder itself, copies the helper into its sound effects and adds "Kasa Bridge" to VirtualDJ's master effects (keeping a copy of VirtualDJ's settings), then tells you the result. VirtualDJ must be closed for that last step; if it is open, Kasa finishes by itself once you close it. Kasa Bridge passes the sound through untouched. You can also say "install VirtualDJ bridge" to the assistant. |

**VirtualDJ** (free and Pro editions)

VirtualDJ draws its own screen, so no screen reader can read it directly. Kasa puts a small helper, Kasa
Bridge, into VirtualDJ's plugins folder by itself. The first time, close VirtualDJ and open it again so it
loads Kasa Bridge; after that Kasa reads VirtualDJ every time. These keys work while VirtualDJ is in front:

| Keys | What it does |
| --- | --- |
| Arrows, Tab, Page Up, Page Down | Move in VirtualDJ's browser as usual; Kasa reads the track (title, artist, BPM) or the folder. |
| Kasa+1, Kasa+2, Kasa+3, Kasa+4 | Read that deck: playing or paused, track, BPM, pitch, time left, loop, headphones. |
| Kasa+Alt+1, Kasa+Alt+2 | Time left on deck 1 or deck 2. |
| Kasa+Ctrl+1, Kasa+Ctrl+2 | Tempo and pitch of deck 1 or deck 2. |
| Kasa+B | Full details of the selected track: key, length, genre, folder. |
| Kasa+X | Mixer: crossfader, master volume, and which decks the audience hears. |
| Kasa+E | Recording: on or off, and for how long. |
| Kasa+Alt+Shift+V | List the VirtualDJ keys in every Kasa keyboard profile. |
| Ctrl+Left, Ctrl+Right | Guarded load of deck 1 or 2, respectively, outside text fields when enabled. |

Reading never changes what the audience hears. To load music, switch to the Songs list with Tab,
select a track with the arrows, then press Kasa+Alt+Shift+1 or Kasa+Alt+Shift+2. Kasa checks that the destination
is not playing or audible, checks the selection again, requests a single load, and reads back the deck's
reported filepath to verify it. Kasa does not press Play or automatically retry a load. If a state cannot
be confirmed, it refuses to replace the deck. A response that cannot be verified is explicitly reported.
In VirtualDJ's [default keyboard mapping](https://virtualdj.com/manuals/hardware/keyboard/default.html),
Ctrl+Left and Ctrl+Right load the selected track on the left and right decks respectively. VirtualDJ 2026
can also have custom keyboard mappings, which may assign those keys differently. Kasa now intercepts these
two chords outside editable fields when the VirtualDJ application has focus, and routes them to its explicit
numbered deck 1 or deck 2 loader (not the selected or active deck). This protection is enabled by default;
turn off "VirtualDJ: protect Control Left and Right when loading decks" in Kasa Settings, Keyboard, to use
your own VirtualDJ mapper instead. The explicit Kasa load keys remain available. Hold neither load key down;
a held chord is handled only once. Kasa checks the other playing deck after a load and speaks whether it
is still playing, or warns if playback, track or audibility changed or could not be confirmed. It never
tries to restore playback by itself. This does not prevent independent action by VirtualDJ, its controllers,
or other software. In the factory default VirtualDJ mapping Alt+1 plays or pauses the left deck and Alt+7
the right deck; Alt+Left/Right moves the crossfader. The play keys play the song already on the deck,
not the selected song in the browser. For continuous two-deck mixing, load and start the next song on the
stopped deck, transition to that deck with the crossfader, pause the old deck, then select, load and play a
new song on that old deck. Kasa+X reads the mixer and audibility. Verify your current map before using
native keys. Test a two-deck load away from a live event.


**Optional two-deck and private headphone workflow (VirtualDJ 2026)**

After updating Kasa, close VirtualDJ and press Kasa+Alt+I to update Kasa Bridge, then open VirtualDJ again.
In VirtualDJ, press Kasa+Alt+Shift+D to enable or disable this mode. Native keyboard mappings stay in
place when it is disabled, and editable fields and exposed dialogs keep their normal keys. Tab to Songs and
use Up/Down to select a track.

| Key in two-deck mode | Action |
| --- | --- |
| Enter | Load a selected song into a confirmed stopped, off-air deck. Start with deck 1 if both are empty. If deck 1 is playing, prepare deck 2, and vice versa. Announce which deck was prepared. |
| Shift+Space | Match the prepared deck's BPM against the other loaded deck, without starting or stopping either deck. This matches tempo, not beat phase. Pitch Lock and Auto Pitch Lock must be off. |
| Shift+Enter | Enable headphone PFL on the prepared deck; if the headphone blend is master-only, set the headphone blend to 50%. Does not move the master crossfader. |
| Space | Start the prepared deck off-air, only if the normal two-deck mixer, crossfader endpoint, reference deck, PFL and headphone blend can be confirmed. |
| Ctrl+Space | Explicitly fade to the prepared playing deck over 1.5 seconds and check master audibility. Does not stop the previous deck. |
| Kasa+X | Report master mixer, headphone blend and known cue decks. |

Private preview requires actual independent master and headphone outputs. With two USB/audio devices,
use Windows Sound or Volume mixer to select the headphones as the Windows output and any Kasa or
speech-helper app output. In VirtualDJ Settings, Audio, choose Speaker + Headphone, select the separate
speakers as Master and headphones as Headphones, then Apply. Avoid exclusive access on the headphone
device if it prevents Kasa from speaking. Use Kasa+Alt+Shift+P to open Windows Volume mixer and hear
the setup guidance. The Kasa shortcut opens settings; it does not silently change Windows device defaults.
Kasa's ducking and sound-split logic exempts VirtualDJ's audio sessions.

Before using preview or release, test with speakers at a low level: verify Kasa is heard only in headphones,
a stopped deck can be cued privately with PFL, and the playing deck remains in the master speakers. Include
the actual selected synthesizer and its fallback in the test. Afterward enable "VirtualDJ: I tested separate
headphone and master outputs" in Kasa Settings, Keyboard. Re-test and disable that confirmation if a
headphone or audio device disconnects or the audio configuration changes. Kasa cannot independently prove
how physical cables or Windows fallback audio are routed.

Play the first track with the native Alt+1 or Alt+7 in the factory default mapping, and keep the crossfader
fully toward the playing deck. Prepare the next song with Enter, wait for spoken confirmation, press
Shift+Space if you want BPM matching, Shift+Enter, then Space to start the preview. Listen in headphones.
When ready, press Ctrl+Space to release the preview deck to master. Pause the old deck before selecting
and preparing another track. The new mode refuses to issue a preview or release when it cannot check the
mixer or when its prepared track has changed; it never repeats an uncertain command automatically.
If a controller or custom skin does not return the necessary mixer states, use VirtualDJ's native transport
and crossfader only after independently confirming the audio routing. You can turn the mode off at any time.

**Watchdog and local diagnostics**

Kasa's watchdog independently checks keyboard hooks, speech, focus, dictionaries, clipboard and other
maintenance jobs, so an exception in one cannot skip the other checks. Existing recovery of speech, focus
and keyboard hooks remains active. While VirtualDJ is in front, a separate background worker periodically
requests a read-only deck status; it backs off if the bridge is unavailable and discovers its current port
and token on later attempts. It records connection, partial read and load-verification failures and observed
recoveries as local component/reason codes, not music names, paths, passwords or audio. Press Kasa+Alt+Shift+H
for the current session summary. To send a problem report, press Kasa+Ctrl+F12 and explicitly approve.
Automatic diagnostics remain controlled by the existing opt-in setting. Focus tracking reports a stalled or
exited worker as failed, and retries an exited or stuck worker with a cooldown when you are using the keyboard.
A replacement must complete a focus iteration before Kasa reports recovery; a repair attempt alone does not
prove speech is working. Problem reports include numeric timing and watchdog counters and omit known legacy
content-bearing debug records. Avoid including personal information in your own report description.
The watchdog never replays a load, restarts VirtualDJ, changes the mixer, or replaces the bridge DLL while
VirtualDJ is running.

**Studio and video programs: Cubase, Nuendo, FL Studio, Ableton Live, Pro Tools, Studio One, DaVinci Resolve, CapCut**

The first time you reach one of these programs, Kasa names it. While it is in front, Kasa+J lists its main
default keys (playing, recording, the mixer and the main windows). Many of these programs draw buttons without a
name; when focus lands on one, Kasa reads the words shown on it from the screen, just after the item itself. This
works in any program, banking software too, and can be turned off in Settings, Object presentation, "Read the
words on buttons a program leaves unnamed". Ableton Live 12 and Cubase 12 and later are built to work with screen
readers: in Live's preferences, turn on Use Tab to Move Focus.

**Workplace control review: Access, Office, banking and telecom applications**

Press Kasa+Alt+Shift+J in the foreground application (any Kasa keyboard profile). This is an on-demand
UI Automation control list, not an integration with the bank or telecom provider. Up/Down reads each
item with its exposed label, value and state. Use F for form fields, D for tables and records, A for actions
and navigation, R for text and status, O for other controls. Enter or Space attempts to move keyboard
focus to a still-matching named, available control; Kasa never invokes the button or changes a value.
An application may itself validate or save edits when focus changes: finish or cancel pending edits first.
Escape closes; reopen to refresh. The review ends if the original window or protection state changes.

In Access, if UIA exposes no form fields, Kasa also tries the active form's native definition using COM.
This fallback lists eligible native fields by attached label or control name, with availability when exposed.
It reads no record values or bound expressions and does not focus controls; use native Tab navigation.
It is not a datasheet reader or a guarantee that every defined field is on the visible tab.

**Microsoft Access: native form field navigation**

On an existing, clean record in Microsoft Access Form view, press Kasa+Alt+Shift+G.
This uses Access's native form definition to list eligible detail-section text boxes,
combo boxes and check boxes in tab order, including labels, lock state and current focus.
It does not read field contents, raw database values, recordsets, SQL or hidden
credentials. It requires a native visible, enabled, tab-stop field on the current
form and a valid current-record bookmark. It excludes unsupported controls, unknown
input masks, credential-labelled fields, controls whose parent is not the current
form, and fields outside the detail section.

Use Up/Down to choose a field. Enter or X previews moving focus; Y confirms within
30 seconds. Other navigation cancels the preview and Escape closes. Kasa verifies
the database, form window, current displayed record, bookmark, current focus
and the target field again before calling Access's documented native
[SetFocus method](https://learn.microsoft.com/en-us/office/vba/api/access.form.setfocus)
once. It then checks whether focus actually reached that field without a change
of record. Kasa never sends edits, saving, record movement, button invocation or SQL.
Access can run its own field events on focus changes, so finish or cancel pending
edits first and test custom forms in a disposable database. The feature refuses
dirty/new/unknown records, missing bookmarks, partial reviews or stale targets.
If the request cannot be verified, Kasa does not retry. To read the newly focused
field, use Kasa+Ctrl+Shift+E. The original general review and Tab navigation remain
available for unsupported forms, datasheets and subforms. The watchdog stores only
counts and failure categories, not field names, database paths, bookmarks or values.

**Microsoft Access: database object navigation**

Press Kasa+Alt+Shift+N in the foreground Microsoft Access database. Up/Down
review saved tables, queries, forms and reports; T, Q, F and R cycle the
corresponding object type. Each item reports its name and open/closed state and
whether Access identifies it as the current object. Escape closes. This uses the
saved-object collections rather than the Navigation Pane's current filter, so
the catalog is not a literal copy of the pane. Objects marked hidden, system
objects and credential-labelled names are excluded. No table rows, SQL, report
contents or database file paths are read aloud.

For safe selection, first close tables, queries, forms and reports using Access
itself, and select one saved object in the Navigation Pane. Kasa must have a
complete, unchanged catalog and confirm the current object is closed. Enter or X
previews selecting the chosen object; Y within 30 seconds confirms. Navigation
cancels the preview. The native SelectObject call selects in the Navigation Pane
without opening the object; Kasa checks the resulting selection and never
retries an uncertain action. Use Access's own keyboard commands if you choose
to open it. Kasa never executes a query or macro, opens a form/report, saves,
changes hidden attributes or invokes actions on database records. Partial or
unavailable catalogs are reported and cannot select. Live Windows validation
with a disposable database is required, including custom Navigation Pane groups
and Access Runtime configurations.

**Microsoft Access: datasheet and report text review**

Focus a cell in an open Access datasheet, then press Kasa+Alt+Shift+U. Kasa
locates the nearest semantic grid containing keyboard focus in the foreground
window and reads a bounded snapshot of its exposed visible cells. It uses the
provider's GridItem row/column positions and linked visible column headers:
these are grid coordinates, not guaranteed database record IDs. It reports
actual exposed text, blank values, zero and available check states. Protected,
clipped, hidden, nested, duplicate and foreign grid cells are excluded. If a
column label cannot be verified, the snapshot withholds the corresponding value
rather than guessing.

Use Left/Right to review columns, Up/Down to review adjacent rows, Home/End to
review the first/last exposed cell in a row, R to read up to 20 exposed cells in
the current row, C for the column, F to return to captured focus, and Escape to
close. Enter repeats the cell. A missing adjacent cell is announced; the review
does not scroll or jump over it. The snapshot is read-only and must be reopened
after navigating through Access itself. It never invokes Grid.GetItem, reads a
DAO recordset, changes focus, commits a record or executes SQL. If the provider
does not expose the grid, use Access's standard navigation (Up/Down for
records and Tab for fields in Navigation mode) and Kasa+Ctrl+Shift+E to read
the actual focused field where available.

For an open report, Print Preview or any Access window, Kasa+Alt+Shift+E now
offers a read-only local OCR snapshot of visible text. Use Up/Down and section
letters to review; Enter, Space or Escape closes without moving the mouse or
clicking. It does not open another report, print, change pages or infer table
structure from OCR. Use the native report navigation and rescan the new page.
OCR is recognition, not guaranteed transcription or a secure redaction tool;
do not scan a screen containing credentials. Both reviews require a foreground
Access window and the speech transcript viewer off. Diagnostics record counts
and failure categories rather than record data. Actual provider and print
preview versions require acceptance tests on Windows with disposable data.



**Microsoft Access: focused field and datasheet**

With a real Access form or datasheet field focused, press Kasa+Control+Shift+E.
Kasa asks the running Access instance for its active native field, label, record
number and (when a datasheet supplies it) focused data-column position or starting
selection position. It can also report new records, unsaved changes and an active
filter. It reads the focused native textbox or combo box's current displayed Text
property rather than raw stored values, including text not yet saved. Empty displayed
text is called blank, not assumed to be a database NULL. An exposed native
checkbox/option/toggle state is also read. It never changes focus, opens a table,
queries data, sends a payment, saves, moves a recordset or modifies the database.

Protected, credential-labelled, hidden, disabled, unknown-mask or unsupported
controls are not read through this fallback. The shortcut is on demand; if the
focus, foreground window or actual Access record changes, discard the old result.
The watchdog bounds the wait and prevents new requests stacking behind a stalled
provider. Use Tab and Shift+Tab for the app's own field navigation. Reopen
Kasa+Alt+Shift+J for its control review, or Kasa+O for visible screen text.
Use an offline voice and approved test records, as the speech history can contain
information you deliberately request. Access's DAO RecordCount can be incomplete:
Kasa does not present that number as a total or fetch all records to count them.
The design/SQL editor and custom ActiveX widgets still depend on native UIA or
other supported access methods.

Microsoft documents the active record, [focused Text](https://learn.microsoft.com/en-us/office/vba/api/access.textbox.text),
[datasheet selection](https://learn.microsoft.com/en-us/office/vba/api/access.form.selleft) and
[partial DAO RecordCount](https://learn.microsoft.com/en-us/office/client-developer/access/desktop-database-reference/recordset-recordcount-property-dao).

The same review works with Excel, Word, PowerPoint, Outlook, OneNote, Publisher, Visio, Project and
other foreground UIA applications, including employer tools. Java programs still require their existing
Java Access Bridge support. Drawing-only screens and inaccessible remote sessions need OCR or
vendor-specific access. Password and hidden controls are excluded where identifiable; private and
secure sessions disable review. Diagnostic logs contain counts and component codes, not field content.
Use an offline speech synthesizer with confidential information and test using synthetic records;
do not assume a particular banking app is accessible until its employer-approved workflow passes testing.

**Task-specific review (any Windows foreground application)**

- Kasa+Alt+Shift+B: banking. C customers/accounts, A amounts, T transactions,
  D records, S status, O other.
- Kasa+Alt+Shift+T: telecom. C customers/subscribers, P plans, B billing,
  R requests/cases, S status, D records/tables, O other.
- Kasa+Alt+Shift+L: loops and stems. S stems/instruments, L loops/sections,
  C tempo/click, M mixer/routing, R tracks/transport, B library/setlist, O other.

Up/Down reviews exposed labels and values; these are snapshots, not live states.
From 0.55.70, banking and telecom review resolves explicit UI Automation label
and header relationships to visible, unprotected controls in the same window.
When the application exposes a real grid cell position, Kasa reads one-based row
and column numbers, linked row/column headers and the value. It reports read-only
or editable only when the provider supplies this state, not from a guess. A field
with an unsafe or unresolved supplied relationship is excluded rather than reading
potentially protected content. Credential-like automation IDs are also checked.
From 0.55.80, F returns to the captured focused control, M cycles exposed fields
explicitly marked required, and V cycles fields the provider reports as invalid.
Kasa reads explicitly blank values, linked visible descriptions and supplied item
status/expansion states. No reported errors does not mean a form is valid or complete.
G enters or cycles verified grids, then returns to normal review after the last
grid. In grid mode the arrows move to adjacent exposed cells, H reads the exposed
row and K the exposed column (up to 20 cells per group). Grid navigation requires
an unambiguous cell identity, matching containing-grid relationship and unit spans;
gaps, merged cells and duplicate coordinates are not guessed. Category keys return
to ordinary review. Reopen after navigating or scrolling in the original application.
This does not make the review itself editable or bypass a provider's missing data.
Banking and telecom reviews are strictly read-only; Enter or Space closes without
moving focus. Escape closes all modes. Turn off the speech transcript viewer
before opening banking or telecom review. Use approved test data, headphones and
an offline voice; ordinary speech history may still contain spoken information.
In live music review Enter/Space can move focus but cannot activate any control.
Reopen the review to refresh. See [the research and acceptance plan](ACCESSIBILITY_TARGETS_GHANA.md).

**Additional music and video review**

The same shortcut now supports Ableton Live (T tracks/clips, M mixer/devices, R transport/arrangement, S scenes/loops, B browser/samples, O other),
FL Studio (C channels/patterns, M mixer/plugins, R playlist/transport), REAPER and Studio One
(T tracks, M mixer, R transport), and CapCut (B media, T timeline, I effects, P projects, C captions, A audio, E export). O is other controls.
REAPER's ReaScript integration provides the deeper project-level option. In 0.55.71 Ableton and loops/stems review reads item status and collapse/expand/selection states when explicitly supplied by UI Automation; a clip is not declared playing or queued based on its name. Scene/loop and browser/sample review sections categorize exposed labels, not inferred project structure.
For Live 12, open Settings using Control comma and enable keyboard focus navigation in Display & Input;
the Accessibility submenu is under Options (Alt+O). See the [Ableton accessibility manual](https://www.ableton.com/en/live-manual/12/accessibility-and-keyboard-navigation/).
These are snapshot reviews of exposed controls; they do not replace native plugin support or confirm
audio meters, waveforms or unavailable values. Watchdog status is Kasa+Alt+Shift+H.

**CapCut Desktop: visible text and editing controls**

Open the CapCut project or editing panel. Kasa+Alt+Shift+J reads native Windows
accessibility labels, including exposed names, values, selection and states. Enter
or Space attempts to focus a named available native control without activating it.
If a panel is drawn without accessible names, close the review and press
Kasa+Alt+Shift+E. Kasa uses the local Windows OCR engine to read the visible
foreground window. Use Up and Down for recognized text and its approximate
screen location, or B media, T timeline, I effects/properties, P projects,
C captions, A audio, E export and O other. In the OCR review, Enter or Space
rechecks the same text and location and moves the pointer without clicking.
Escape closes. Kasa cannot establish an icon-only control's meaning, actual
playhead position, selected state or clickability from OCR alone. The ordinary
Kasa+O screen recognition mode is separately available for deliberate clicks on
recognized lines; verify the screen and location first. Reopen the review when
the screen changes. Text visible in the video preview may also be recognized.

In the native review (Kasa+Alt+Shift+J), F returns to the uniquely focused item,
T opens the timeline category, and S cycles the exposed selected timeline items
in the snapshot. Names of files alone do not prove that they are timeline items.
If a named, available list or data item explicitly exposes the SelectionItem
pattern and its selection container matches an identified Timeline or track
within that timeline, Kasa announces an exposed timeline item. Press X to preview
selection and Y within 30 seconds to confirm; moving to another item cancels.
Kasa announces that selection may replace other selected items in that container.
It rechecks the visible foreground window, item and selection-container identities
and selection state before calling the documented native
[SelectionItem Select operation](https://learn.microsoft.com/en-us/windows/win32/api/uiautomationclient/nn-uiautomationclient-iuiautomationselectionitempattern)
once, then verifies the reported state. Kasa never sends a split, delete, export,
click or focus command as part of selection. If partial, unavailable or unconfirmed,
reopen the review; do not assume a clip was selected. Confirm focus and selection
before using editing shortcuts. This is provider-dependent, not a complete
CapCut timeline bridge or a guarantee that every clip is exposed.
The watchdog records only counts and failure categories; use private test media
when reporting a problem.

Kasa+J lists the verified Windows defaults, based on the CapCut Desktop 9.9.0
Shortcut 1 map. Check the Shortcut settings if your map/version differs:
[official CapCut desktop guide](https://www.capcut.com/resource/capcut-desktop-tutorial).
Control+I imports, Control+B splits, Control+Z undoes, Control+T adds text,
Control+E opens export. With timeline focus, Space plays/pauses, Left and Right
step a frame; Shift+Left or Right steps five frames. Native shortcuts depend on
focus, a selected clip and the active editing context.

**Cubase and Nuendo: track, mixer and transport control review**

Open the Project window, MixConsole (F3), or a Channel Settings window. Press Kasa+Alt+Shift+J
in any keyboard profile to review the named or otherwise reviewable controls Windows UI Automation exposes in
that foreground window. This does not use a cloud service or a MIDI bridge. It is a snapshot, not live meters;
if a control or its value is not exposed by Cubase, it cannot be reported reliably. Reopen the list for fresh values.

| Key in the review | Action |
| --- | --- |
| Up / Down, Ctrl+Home / Ctrl+End, Page Up / Page Down | Read controls, including exposed values and states. |
| T | First exposed track or channel control. |
| M | First exposed mixer or effects control. |
| R | First exposed transport or timeline control. |
| I | Instruments and MIDI. |
| B | Media and loops. |
| F | Return to the uniquely focused item in this snapshot, if available. |
| O | First other control. |
| Q / W | Preview a decrease / increase of an adjustable native slider. |
| X | Preview one native mute, solo or bypass switch change, if exposed. |
| Y | Confirm the preview within 30 seconds. |
| Enter / Space | Move keyboard focus to the named, available control, if it still matches. Does not press or change it. |
| Escape | Leave review without changing the project. |

Where exposed, parent names distinguish similarly named controls on different tracks. A missing value or
toggle state is not assumed to be zero or off. Hidden/protected controls are omitted, and very large windows
can produce a partial review. Unavailable items are review only. If the window exposes no controls, use
the existing OCR command for visible text; it cannot confirm a parameter value or pressed state.

In Cubase 15 MixConsole, Tab and Shift+Tab cycle focused sections; arrows navigate within a focused section;
Return operates a switch or opens a slot, and Escape closes a pop-up or plug-in panel. These are Cubase keys,
not Kasa commands, and depend on focus and the user's key configuration. See the
[Steinberg MixConsole navigation manual](https://www.steinberg.help/r/cubase-pro/15.0/en/cubase_nuendo/topics/mixconsole/mixconsole_navigating_t.html).
The control review uses the same Windows API in Nuendo; versions and plug-in accessibility may vary.

**Pro Tools and DaVinci Resolve: control review**

Open the Pro Tools Edit or Mix window, or DaVinci Resolve's Media, Edit, Fairlight or Inspector panel.
Press Kasa+Alt+Shift+J. Up and Down read the snapshot, Enter or Space attempts to focus the chosen
control without activating it, and Escape closes the review. The available shortcuts are:

| Program | Category keys |
| --- | --- |
| Pro Tools | T tracks and clips, M mixer and inserts, R edit timeline and transport, D routing/recording setup, A automation/edit tools, B import/export, O other. |
| DaVinci Resolve | B media and bins, T timeline and playback, I inspector and effects, O other. |

Names, values, units and states depend on the application's Windows accessibility provider. Categories
are navigation aids, not proof of a control's function. The review is not a DAW control surface, a clip
exporter, or a live meter. It will not start a recording, move or delete a clip, or export
a file. Only an explicitly confirmed native slider or mixer switch adjustment can change a control. Kasa+O can read visible text when the accessibility provider exposes too little.
A delayed control review is detected by Kasa's local watchdog. It reports the timeout after about four
seconds if that window is still current and does not start another scan while the original call is blocked.
Kasa+Alt+Shift+H reports monitored failures. The log stores counts and error codes, not track or clip names
or parameter values. Live acceptance testing in these applications is still required.

**Adjusting native sliders in studio applications**

In Cubase/Nuendo, FL Studio, Ableton Live, Pro Tools, Studio One, REAPER and DaVinci Resolve,
open Kasa+Alt+Shift+J and locate a named, available control announced as an adjustable slider.
Press Q to preview one lower native step or W for one higher step. Kasa announces the current
and proposed numeric values in the application's own units. Press Y within 30 seconds to confirm,
or use arrows, a category key or Escape to cancel the preview. Enter/Space retains its focus-only
behavior. After confirmation the review closes; reopen it to get fresh values.
Kasa uses the documented [Windows UI Automation RangeValue pattern](https://learn.microsoft.com/en-us/windows/win32/api/uiautomationclient/nn-uiautomationclient-iuiautomationrangevaluepattern).
There is no simulated click or arrow key, and Kasa never guesses a step, unit or parameter from OCR.
If the control changed, if the snapshot is partial, or if a writable numeric range is unavailable,
Kasa refuses to send an adjustment. If the provider fails to confirm a request, Kasa does not retry;
reopen the review and check its actual value before deciding what to do next.

This first step applies only to provider-exposed sliders, not custom drawn knobs, live audio meters,
VirtualDJ, generic loop/stem software, CapCut, Office, banking or telecom controls. Real DAW and
plug-in acceptance tests remain necessary.

**Mute, solo and effects-bypass switches**

In the same studio control review, locate a control announced as an adjustable mixer switch.
Press X to hear its current checked/not checked state and preview one switch change.
Press Y within 30 seconds to confirm; navigation cancels the preview. Kasa rechecks the same
window, control identity, availability of Windows UI Automation's
[Toggle pattern](https://learn.microsoft.com/en-us/windows/win32/api/uiautomationclient/nn-uiautomationclient-iuiautomationtogglepattern)
and current state before issuing a single native toggle.
Some providers cycle through three states; Kasa reads the actual returned state, including mixed
or unchanged, without cycling again. These are accessibility-provider states, not independent
verification of audible output. If readback fails, Kasa never retries. Reopen review to check.

This supports named Mute, Solo, Bypass, Track/Channel Mute or Solo, and Effect/FX/Plugin Bypass
buttons or checkboxes only, in the same seven native studio profiles as sliders. It does not
activate record-arm, transport, routing, delete, export, unnamed controls or OCR text.
For a partial review, open a smaller panel before adjusting. Real Windows application and
plug-in testing is still required.

**FL Studio and other studio windows: local visible-text review**

In FL Studio, Kasa+Alt+Shift+J includes C channel rack, M mixer, R transport,
P piano roll and note editing, B browser/samples and O other. Use F to return
to the uniquely focused item in a native control-review snapshot when available.
Across supported studio profiles, Kasa reads explicit exposed item, selection
and expansion states; reopen the review for fresh values.

Kasa+Alt+Shift+E opens local OCR text review in FL Studio, Cubase/Nuendo, Pro
Tools, Ableton Live, Studio One, REAPER and DaVinci Resolve, as well as CapCut.
Up/Down review actual recognized text and approximate locations; section
letters jump to relevant groups. Enter or Space rechecks the
same text and location in the foreground window and attempts to move the
mouse pointer there without clicking. If the text is missing, moved, ambiguous,
or the pointer is not safe to move, Kasa refuses. Escape closes the review.

OCR cannot prove the meaning of unlabelled icons, the value of unmarked knobs,
the actual playback state, or whether text is a clickable control. Text from
a preview can also be recognized. Use manual activation only when you have
verified the destination. The native UI Automation review remains separate.
These additions require manual acceptance testing on Windows in the installed
studio programs.

**vMix (live video production and streaming)**

vMix draws its inputs and its preview and live pictures itself, so screen readers cannot read them. Kasa asks
vMix directly, through vMix's own TCP API on this computer (port 8099, on by default in vMix). Nothing needs
installing. Kasa says what goes live and what goes into preview as it happens, even when a controller or someone
else does it, and when recording or streaming starts or stops. These keys work while vMix is in front:

| Keys | What it does |
| --- | --- |
| Kasa+L | What is live, what is in preview, the overlays, and anything on air. |
| Kasa+I | The inputs, in a list: Up and Down choose, Enter puts the input in preview, C cuts it live, F fades it live, Escape closes. Each input says its number, name, kind, and whether it is live, in preview, an overlay, muted, or how far a video has played. |
| Kasa+C | Cut: preview goes live at once. |
| Kasa+F | Fade: preview fades live over one second. |
| Kasa+R | Recording, streaming and external output on or off, and the master volume. |
| Kasa+Alt+R | Start or stop recording. |
| Kasa+Alt+S | Start or stop streaming. Kasa asks first, because viewers see it. |
| Kasa+Alt+B | Fade to black, or back. |
| Kasa+J | List the vMix keys. |

vMix's own windows (Registration, Settings, Add Input) are ordinary Windows windows: Tab and the arrows work there
as usual.

**Adobe Premiere Pro (video editing)**

Premiere draws its timeline, clips and monitors as pictures, so screen readers get almost nothing from them. Kasa
reads them through the Kasa plugin for Premiere, which Premiere's own plugin system allows (Premiere 25.6 or
later). The plugin only reads the project and moves the playhead when you ask; it changes nothing else.

To set it up once: in Premiere, press Kasa+Alt+I. Creative Cloud installs the plugin. Restart Premiere, open the
Window menu, UXP Plugins, and choose Kasa Bridge. Kasa says "Premiere is connected to Kasa".

| Keys (while Premiere is in front) | What it does |
| --- | --- |
| Kasa+L | The sequence, the playhead time, and the clip on each track at the playhead. |
| Kasa+T | The playhead time only, and the sequence's length. |
| Kasa+S | The selected clips, with where each starts and ends. |
| Kasa+M | The markers, in a list: Enter moves the playhead to that marker. |
| Kasa+K | The tracks, in a list: each with its clips and whether it is muted. |
| Kasa+Alt+I | Install the Kasa plugin for Premiere. |
| Kasa+J | List the Premiere keys. |

Premiere's own keys still work and Kasa leaves them alone: Space plays, J, K and L shuttle, Up and Down arrow jump
between edits, I and O set in and out, C is the razor, V the selection tool.

---

## 17. Settings, updates and starting with Windows

| Keys | What it does |
| --- | --- |
| Kasa+K | Kasa menu, like NVDA's Insert+N: Settings (every category), Tools (speech history, natural voices, braille, updates), Help, Restart speech and Exit. Arrow through it and press Enter. Navigator: also Kasa+N, as in NVDA. Classic: Kasa+K on desktop, Kasa+Ctrl+Shift+J on laptop. |
| Kasa+Alt+Shift+K | Kasa settings, arranged like NVDA's. Categories are on the left (General, Speech, Keyboard, Browse mode, WhatsApp and more): Up and Down choose one, Tab goes into its settings. In a list such as Synthesizer, Voice or Keyboard profile, the arrows change the choice at once. Space ticks or unticks a checkbox. Tab moves to the next setting; Ctrl+Tab moves between categories from anywhere. Enter (OK) saves everything and closes, Apply saves and stays, Escape (Cancel) closes without saving. |
| Kasa+U | Check for a Kasa update and install it. |
| Kasa+Alt+U | What's new: every Kasa version from the first to now, oldest at the top, with the date and what changed. It opens on the newest version. |
| Kasa+Alt+S | Start Kasa by itself when you sign in to Windows (on or off). |
| Kasa+Ctrl+I | Choose Caps Lock, Insert, or both as the Kasa key. |

---

## 18. Reporting problems and the community

| Keys | What it does |
| --- | --- |
| Kasa+F12 | Note a problem at this exact place, so it can be fixed. Nothing you typed is saved. |
| Kasa+Shift+F12 | Note a place where you needed sighted help. |
| Kasa+Ctrl+F12 | Send a problem report to the Kasa team. Kasa asks first; nothing you read is sent. |
| Kasa+Alt+F12 | Share a small daily health summary of Kasa (on or off; off unless you turn it on). |
| Kasa+Alt+J | Join the Kasa testers community on WhatsApp. |

---

## 19. Kasa Browser keys

Kasa Browser is Kasa's own web browser. Open it from the desktop or the Start menu. All the browse mode
keys in section 7 work in it too. Open Kasa Academy with Kasa+F1 and choose **Kasa Browser and accessible media** for separate browser-specific lessons, guided exercises and quizzes.

**Tabs and pages**

| Keys | What it does |
| --- | --- |
| Ctrl+L | Go to the address and search box. |
| Ctrl+T | Open a new tab. |
| Ctrl+W | Close the tab. |
| Ctrl+Shift+T | Reopen the most recently closed web tab in this browser window. |
| Ctrl+Plus, Ctrl+Minus | Enlarge or reduce page zoom from 50 to 300 percent. |
| Ctrl+0 | Reset page zoom to 100 percent. |
| Ctrl+Tab, Ctrl+Shift+Tab | Next or previous tab. |
| F6, Shift+F6 | Move between the toolbar, the tabs and the page. |
| F5 | Reload the page. |
| F9 | Page controls: every button and box on the page, and which have no name. |
| Ctrl+F9 | Form fields: which are required and which have mistakes. |
| Ctrl+Shift+F9 | Open the searchable page outline: visible headings and landmarks. Select one to move focus without activating it. |
| Ctrl+Shift+X | Open Kasa Browser's extension manager. |
| Ctrl+D | Save a bookmark for the current regular website. |
| Ctrl+Shift+B | Open, search, import, export or remove bookmarks. |
| Ctrl+Shift+A | Search open tabs and switch to a matching tab. |
| Ctrl+F | Open the accessible Find on page window. Enter a term and press Find. |
| F3, Shift+F3 | Next or previous match while the Kasa Find window is open. |
| Ctrl+Alt+R | Open a simplified, read-only text snapshot of the current page. |
| Ctrl+Alt+M | Open media accessibility for available HTML audio and video on the current page. |
| Ctrl+H | Open Kasa's optional local browsing history. |
| Ctrl+Shift+Delete | Choose browsing data categories to clear. |
| F8 | Download the video or audio on this page. |
| Ctrl+J | Downloads list. |
| Ctrl+O | Open a document (Word, Excel, CSV, EPUB, RTF, web page or text) as an easy page to read. |
| Ctrl+Shift+E | Files: Kasa's file manager. |
| Ctrl+Shift+M | Convert media: MP3, WAV, smaller videos, trimming and more. |
| Ctrl+Shift+P | Media player. |

When Restore tabs at startup is on, the selected tab starts first. Other saved tabs appear in the tab list and load only when selected. The Zoom in, Zoom out, Reset page zoom and Reopen closed tab buttons also work from the toolbar. Recently closed tabs are kept in memory for the current window, not in a persistent history file.

**Browser extensions.** In Extensions (Ctrl+Shift+X), enter or browse to a trusted unpacked Chromium extension folder containing `manifest.json`. Read the permission preview before installing. The list reports installed extensions and whether they are enabled; use Enable or disable selected, Remove selected, or Refresh. Compatible extensions may run immediately after installation and can potentially inspect websites and browser documents. Keep the source folder available, and disable unneeded extensions before handling sensitive information. Chrome/Edge store installation, arbitrary Firefox add-ons, toolbar popups, and all extension APIs are not guaranteed. Kasa Player runs in a separate extension-free web profile.

**Bookmarks and low vision.** Save a bookmark with Ctrl+D. Query strings and fragments are excluded unless you explicitly choose to keep them; internal document addresses and URLs with embedded credentials are not saved. Ctrl+Shift+B opens the searchable bookmarks list and HTML import/export (standard browser bookmark exports, up to 500 bookmarks). Import does not execute or open any website. Ctrl+Shift+A searches open tabs by title or host without loading unselected tabs. View, Large browser controls increases the size of the menu bar, navigation toolbar, tab labels and status text and is remembered locally. Page zoom remains separate; Windows system contrast settings still apply to native controls.

**Reading view and website appearance.** Ctrl+Alt+R opens a local native text snapshot of the visible main content (or the page body). It retains visible heading labels and text, omits hidden material and form controls, and reports when its bounded snapshot is truncated. It does not include images, interactive fields, frames, or guarantee complete article extraction. Choose reader text size or system/white-on-black/yellow-on-black/black-on-white contrast; Escape returns to the original site. No page content is uploaded or written to a reader file. Ctrl+F or the Find on page button opens native WebView2 search with match count, case sensitivity, and previous/next; F3 and Shift+F3 navigate matches while Find is open, and closing Find stops the search. Website appearance lets the user request the Windows, light, or dark color scheme for compatible sites and browser dialogs; websites may ignore that preference. The original page and native zoom remain available.

**Web media accessibility.** Ctrl+Alt+M opens accessible media controls for up to 30 visible HTML media elements in the current document. Select media and a provided caption, subtitle or description text track to show or disable it. Open transcript reviews the first 500 available text cues, and Seek to selected cue moves the media position without starting playback. Sites with embedded, protected or custom players may not expose their tracks. Kasa does not generate browser live captions or interpret sign language. When a website supplies a separate real interpreter video with a known duration, select the main video then Sync a site-provided interpreter video and choose the companion. This attempts to synchronize time, playback and rate; the companion is muted while paired and its original mute/rate are restored on Stop interpreter sync. The language must be supplied by the site: Kasa does not identify or translate ASL, GSL, BSL or other sign languages. The feature does not create a separate interpreter window. The Academy's Kasa Browser and accessible media course includes these new lessons and quizzes.

**Avoiding stale page actions.** The page outline, control/form inspector, native Find, reading view and media accessibility tools use the document and tab that opened them. If a page reloads, changes address within the document, the renderer fails or you switch tabs, reopen the tool after the intended page has finished loading. A delayed result from a prior page is discarded rather than acting on the new one.

**Browser focus regions.** F6 cycles forward between the address/toolbar, the tab strip and the selected web page; Shift+F6 reverses the cycle. Unavailable regions are skipped, including a page whose browser view has not initialized or needs recovery. Tab and Shift+Tab follow the toolbar's displayed control order. Use Ctrl+L or the Navigate menu’s Focus tabs/Focus page commands if a website or assistive technology intercepts a browser shortcut. Focus page reports when its target is unavailable rather than silently remaining there. No inactive tab is loaded by region navigation.

**Dynamic control names.** Automatic label recovery checks eligible focused controls immediately and limits candidate inspection per scheduled scan. It leaves author-supplied names intact, removes its own obsolete names when control types or protected autocomplete tokens change, and rechecks native labels when the website changes their association. Explicit saved page labels are withdrawn if their target becomes protected, hidden, ambiguous or changes type; a fresh author-provided name on the same element is not overwritten. This does not edit field values or bypass site accessibility/security boundaries.

**Finding fields in modern web forms.** Ctrl+F9 (Form fields) and F9 (Page controls) now offer a search box. Type a field name, type or context (for example, `amount number`); press Down to review matches and Enter on a selected result to move keyboard focus. The inspector distinguishes number, date, email, telephone and other field types and reports read-only status instead of treating those fields as editable. Open shadow components and same-origin frame fields can be inspected when visible, but closed components and cross-origin frames cannot. Password, one-time-code and payment-card autocomplete tokens are excluded. If the target is replaced, hidden or changes read-only state, reopen the inspector; there is no automatic form submission, payment activation or change to a site's permissions. Manual saved label profiles remain limited to eligible top-document controls.

**Browser status and activity.** Ctrl+Shift+F8 or the Accessibility menu’s Browser status and activity command opens the current app status in a readable text box. Optional in-memory activity recording is off by default; enable it to review up to 50 recent status messages in the current window, newest first, with consecutive duplicates suppressed. Refresh to see later notices. Some notices can contain file names or addresses. Clear the list, disable recording (which clears it), or close the window to remove its history. Nothing is written to disk by this feature, and it is independent of website browsing history.

**Browser command guide.** Press F1 when browser controls have focus or choose Help, Browser command guide. Search by command name or key, press Down to review results, and Escape to close. Results are informational and never execute commands. Browser shortcuts are separate from screen reader profile commands; use Ctrl+L to focus the browser chrome, then Alt or F10 for the native menus if a website or screen reader intercepts a key. Ctrl+Alt+N is deliberately not used for browser status because it can launch NVDA.

**Optional page visual aids.** Ctrl+Alt+V or the View menu’s Page visual aids command opens three independently selectable options: highlight keyboard focus with a stronger system-color outline, underline links, and reduce CSS animations, transitions and smooth scrolling. All are off by default. Apply saves the choices for browser pages, including subsequent page loads; clear each checkbox to restore normal styling. Existing initialized tabs receive the change without loading dormant tabs. These are cosmetic top-document styles: some sites may block or override them, and reduced motion does not stop video, animated images, or script-driven movement. If a website relies on CSS motion, turn that option off. The separate Player and internal document pages are not changed. The Academy includes a lesson for each choice.

**History, search and privacy.** Ctrl+H opens optional local browsing history. Recording is off by default; enable it explicitly to save up to 200 recent successful active-tab website addresses (no query strings, fragments, page titles, internal document pages or embedded credentials). Website paths may still be private. Search, open, remove or clear entries; disabling local history clears its list. This is not incognito mode: WebView2 profile data is separate. Choose Search engine to select Bing, Google or DuckDuckGo for address-bar searches; direct URLs still open directly. Ctrl+Shift+Delete opens a dialog to choose cached resources, cookies/site data, WebView2 browsing history and/or Kasa local history. No categories are selected by default. Clearing site data can sign you out or remove offline content; open websites can recreate data. The dialog does not select saved passwords, downloaded files, bookmarks or Kasa Player's separate profile. The Kasa Browser Academy course includes these three privacy and browsing lessons.

**Downloads list** (Ctrl+J)

| Keys | What it does |
| --- | --- |
| Up Arrow, Down Arrow | Move through downloads; each says its name, how far it has got and its size. |
| Enter | Open a finished file. |
| Space | Pause or resume. |
| Delete | Remove it from the list. |

**Files** (Ctrl+Shift+E)

| Keys | What it does |
| --- | --- |
| Enter | Open the folder or file. |
| Backspace | Go up one folder. |
| Space | Preview: the start of a text file, or what Enter will do. |
| F2 | Rename. |
| Delete | Send to the Recycle Bin (asks first). |
| Ctrl+C, Ctrl+X, Ctrl+V | Copy, cut, paste. Nothing is ever pasted over an existing file. |
| Ctrl+Z | Undo the last rename, move, copy, new folder, unzip or zip. |
| Ctrl+Shift+N | New folder. |
| Ctrl+F | Search this folder by name. |
| Alt+Enter | Properties. |
| Ctrl+E | Unzip an archive (ZIP, 7z, RAR, TAR, GZ) into a new folder. |
| Ctrl+Shift+Z | Make a ZIP of the item. |
| Ctrl+L | Type a folder's path. |

**Media player** (Ctrl+Shift+P)

| Keys | What it does |
| --- | --- |
| Space | Play or pause. |
| Left Arrow, Right Arrow | Back or forward 5 seconds. |
| Ctrl+Left Arrow, Ctrl+Right Arrow | Back or forward 30 seconds. |
| [ and ] | Slower or faster (the voice keeps its pitch). |
| Ctrl+Up Arrow, Ctrl+Down Arrow | Volume up or down. |
| Ctrl+G | Go to a time, such as 1:30. |
| T | Say the time. |
| Ctrl+B | Bookmark this moment. |
| Ctrl+Shift+B | Bookmarks: Enter goes there, Delete removes one. |
| Ctrl+T | Subtitles as text: Enter plays from that line. |
| N, P | Next or previous track. |
| R | Repeat on or off. |
| H | Shuffle on or off. |
| S | Read captions or timed audio descriptions aloud on or off. |
| Ctrl+Shift+C | Open a local SRT or VTT caption or description file. |
| Ctrl+Shift+S | Load the first embedded text subtitle track. |
| Ctrl+Shift+M | Open the media converter directly. |
| F1 | Player keyboard help. |
| Escape | Close the player. |

**Kasa Player on its own.** Kasa Player has its own shortcut on the desktop and in the Start menu, beside
Kasa Browser. It opens straight into the media player; the keys above work the same. In File Explorer, use Open with and choose Kasa Player for supported audio or video files; installation does not change your default app. The Captions menu’s Generate speech captions command uses an installed Windows recognizer locally; its approximate captions describe speech, not visual scenes. The Captions menu’s Save current video frame command saves a PNG for Kasa's picture-description command. For further instructions and conversion options, see [Kasa Player](KASA_PLAYER.md).

**Ad blocking.** Kasa Browser blocks adverts the way AdGuard does, with the same public filter lists
(AdGuard Base, AdGuard Social media and EasyList), refreshed every few days. Ad servers are never contacted,
and ad boxes on pages are hidden, so you never have to read past them. Untick "Block ads and unwanted
pop-ups" in the toolbar for a site that needs them.

Kasa Browser also warns you about fake bank and mobile money sites, unsafe sign-in pages and program
files before you download them.

---

## 20. If something goes wrong

| Problem | What to do |
| --- | --- |
| Kasa stopped talking | Press Kasa+Alt+R. If that fails, press Ctrl+Alt+K to restart Kasa. |
| Keys type capitals | You turned Caps Lock on: press Caps Lock twice quickly to turn it off. |
| Arrows do not move in a text box | You are in browse mode: press Enter on the box, or Kasa+Space. |
| Letters jump around a page instead of typing | You are in browse mode: press Enter on the text box first. |
| A program's buttons have no names | Try Kasa+Shift+I, Kasa+Shift+R or Kasa+O (section 12 and section 11). |
| Kasa is talking about things you did not ask for | Turn usage hints off with Kasa+Shift+H, and tell us in the community (Kasa+Alt+J). |
| Something else | Press Kasa+F12 at that place, or send a report with Kasa+Ctrl+F12. |

The longer notes from earlier versions are in **RELEASE_NOTES_AND_DETAILS.md** in the same folder.

### REAPER music production (all profiles)

Kasa includes an original REAPER ReaScript bridge. No JAWS installation or
JAWS scripts are required. While REAPER has focus, press Kasa+Alt+Shift+Z, then O
to copy the companion into the REAPER Scripts folder
and hear setup instructions. In REAPER's Actions list (Question Mark in the
default keymap), choose New action, Load ReaScript, select
`Kasa REAPER Bridge.lua` in that folder, and run the action once per REAPER
session. Running the companion again stops it. This does not change your REAPER
keymap, start recording, or enable any web interface. If you use a portable
copy of REAPER, load the script from the location Kasa announces.
Stop the existing bridge action before copying the new script, then load/run the
updated script. The new universal layer is available in Standard, Navigator and
Classic; the shorter Modifier+Z layer, direct Modifier+Tab/Page Down commands
and advanced dialog shortcuts remain Classic-only. Every layer command is one-shot.
For other profiles, reopen Kasa+Alt+Shift+Z before each command; ordinary screen
reader and REAPER keys are preserved outside this explicit layer.

| Key | Action |
| --- | --- |
| Modifier + Tab | Last touched track/track FX parameter, when exposed |
| Modifier + Page Down | Project, transport state, position and selected track |
| Modifier + Z then H | REAPER layer help |
| Modifier + Z then T | List this project's track bookmarks |
| Modifier + Z then Shift + 1 through 0 | Save selected track to one of 10 slots |
| Modifier + Z then 1 through 0 | Select that bookmarked track |
| Modifier + Z then V | Read up to 100 exposed track FX parameters in an accessible review |
| Modifier + Z then M | Toggle spoken gain-reduction monitoring on the selected track; stops when REAPER loses focus |
| Modifier + Z then Shift + M | Read supported compressor gain reduction once |
| Modifier + Z then L | Read the track list, including selected, muted, soloed and record-armed states |
| Modifier + Z then U | Announce the available undo and redo actions without executing either |
| Modifier + Z then B | Read selected track volume, pan, mute, solo and record-arm; permit one guarded mixer adjustment |
| Modifier + Z then Ctrl + Up / Down | Adjust volume by 1 dB after reading mixer with B |
| Modifier + Z then Ctrl + Left / Right | Adjust supported balance pan by 5 percentage points after reading mixer with B |
| Modifier + Z then F | Start read-only review of the first exposed track FX parameter |
| Modifier + Z then Left / Right | Review previous / next parameter, crossing effects without moving keyboard focus |
| Modifier + Z then P | Repeat the current parameter's name and value |
| Modifier + Z then Shift + P | Prepare an edit of the reviewed effect parameter |
| Modifier + Z then Ctrl + Shift + Up / Down | Preview a 1 percentage point increase/decrease, or on/off for exposed toggles |
| Modifier + Z then Shift + Up / Down | Preview a fine 0.1 percentage point change |
| Modifier + Z then Shift + Enter | Confirm and apply the previewed parameter value, creating an undo point |
| Modifier + Z then Shift + Escape | Cancel the pending parameter edit |
| Modifier + Z then R | Toggle foreground-only transport/repeat announcements |
| Modifier + Z then C | Read edit cursor and actual playback position |
| Modifier + Z then S | Read time selection and loop points (start, end and duration) |
| Modifier + Z then I | Review up to 20 selected audio/MIDI items, their positions, lengths and lock/mute states |
| Modifier + Z then A | Review record-armed tracks |
| Layer then N | Read project marker and region names, numbers, positions, lengths and regions containing the edit cursor (up to 100) |
| Layer then G | Read tempo and time signature at the edit cursor and, during playback/recording/pause, the play position |
| Layer then D | Review one selected track or master's sends, receives, hardware-output names, levels, mute states, and send mode (up to 20 of each) |
| Modifier + Z then O | Install companion and hear setup instructions |
| Modifier + Z then Escape | Close the layer |
| Shift + Alt + Home | Pass the next key through |
| Ctrl + Windows + Tab | In a detected dialog, remember a named control with stable UIA identity |
| Windows + Tab | In the same named dialog, focus the uniquely matching saved control |
| Modifier + Z then Shift + Home | Remember a stable, named control in the open dialog for read-only monitoring |
| Modifier + Z then Ctrl + Home | Read the monitor control's current value without moving focus |
| Ctrl + Shift + F / L | Focus the filter / results in Actions or Add FX |
| Ctrl + Shift + C | Close Actions; only focus Close in Add FX, so no effect is accidentally inserted |
| Ctrl + Modifier + 1 through 0 | Read exposed columns 1 through 10 in a focused row in Actions, Track Manager, Render Queue, Undo History or Media Explorer |
| Modifier + H | Contextual help in those recognized REAPER dialogs |

Track bookmarks are stored per project by track GUID; save the project normally
to retain them. Dialog bookmarks stay in Kasa settings. Kasa refuses ambiguous
or protected controls. Ctrl+Tab and Ctrl+Shift+Tab remain native to REAPER.
Ordinary effect parameter review never writes values; optional editing requires a separate preview and confirmation. Compressor monitoring is opt-in, uses only foreground REAPER,
announces changes of at least two decibels at most every two seconds, and only speaks when the speech engine is idle, without queuing old meter readings. Shift+M gives a one-off reading. Take FX, custom inaccessible effect controls,
nudge autoplay and full plug-in editing still require additional work. The dialog commands rely on recognizable English window titles and UI Automation metadata. A missing, protected or ambiguous control is never guessed or activated. The monitor object is bound to the open dialog and is not carried over to another dialog.
The new commands N, G and D do not change transport, markers, track selection,
levels or routing. The hardware names are reported by REAPER itself; verify
physical headphone/main speaker assignments before relying on them. The watchdog
records bridge response failures and recoveries without storing project contents
(Kasa+Alt+Shift+H); it never retries or applies edits on its own.
Bridge availability and UIA dialog support depend on the installed REAPER version
and plug-in. Real Windows/REAPER testing is required.

### Windows package size

The Windows release build checks the final installer against a 20 MB download
budget and the complete installed program against a 50 MB program-folder
budget (decimal MB). The report lists the largest ten shipped files. A build
that exceeds either budget fails before publication, instead of silently
growing. Large optional vision, offline voice and media packs remain separate,
on-demand downloads. These budgets apply to the core installer, not to the
space used by separately downloaded optional features.


**REAPER mixer and parameter review:** The mixer permits one adjustment within
20 seconds of a reading, only while stopped with exactly one selected track,
trim/read automation and no track envelopes. If the project, selected track or
values change, read the mixer again. Each accepted adjustment creates an undo
point. Silent tracks, unsupported pan modes and out-of-range volume changes are
not adjusted. Parameter review supports exposed top-level track FX, including supported
instruments. For an eligible continuous parameter or explicit toggle, Shift+P
prepares an edit, the preview commands announce a proposed value without writing,
and Shift+Enter confirms it. Every step is entered after reopening the modifier+Z
layer. Shift+Escape cancels. Preview authorization expires after 30 seconds of
inactivity. Editing requires stopped transport, one selected track, trim/read
automation, no track or parameter envelopes, an enabled online effect, a stable
parameter identifier, and an unchanged project and original value. Unsupported
stepped parameters, internal wet/bypass/delta, nested FX, take FX and arbitrary
plug-in GUI controls are not edited. The confirmed actual value is read back. Reinstall the companion through Modifier + Z then O and restart its action
after updating Kasa to load the new commands.


**Transport and editing review:** R enables optional announcements of observed play,
pause, record, recording paused, stop and repeat changes. It does not intercept
REAPER's native transport shortcuts, and stops when REAPER loses focus. It
announces only the newest sampled state when speech is idle; very brief or
intermediate transitions may be skipped. C reports distinct edit and play
positions. S, I and A are read-only, without moving the cursor, changing selection,
arming tracks or starting/stopping playback. Reinstall and restart the bridge as
described above.

**Table speech:** Ordinary desktop icons, chat messages and controls no longer receive
default row/column numbers. Real grid/table cells retain their position. Turn off
“Say row and column in real table focus announcements” in Document formatting
if you prefer less verbosity; explicit table navigation still works.

### Classic touch-style keyboard review

Shift+Numpad Plus on the desktop layout or Kasa+Shift+Semicolon on the laptop layout opens touch-style keyboard review. Left and Right walk the exposed objects in reading order within the active window. Up goes to the parent, Down to the first child, Enter explicitly activates, and Escape restores ordinary navigation. Physical touchscreen gestures are not implemented by this mode.


## Kasa Academy

Kasa+F1, or Kasa menu (Kasa+K), Help, Kasa Academy. You can also say "open Kasa Academy" to Kasa Assistant.
The Academy teaches the whole computer, not only Kasa, the way a trainer does: it explains one idea, you do it
while Kasa checks, and then it asks you a few questions. It remembers how far you got, and Kasa+F1 opens the
lesson where you left off.

Courses: Getting started with Kasa (20 lessons), Keyboard and typing, Windows essentials, Using the web, Writing
and editing, WhatsApp and email, Kasa AI and the assistant, and Staying safe online.

In the Academy window:

| Keys | What it does |
| --- | --- |
| Up and Down, in Courses or Lessons | Choose a course or a lesson. A finished lesson says "done". |
| Tab | Move to the lesson text, and read it with the arrows. |
| Spacebar | Listen to the lesson in a natural voice; press again to pause. |
| Alt+R | Practise: Kasa gives one step at a time and says well done when you do it. Some steps are checked by the key you press, some by the window that opens, such as Notepad or File Explorer. Typing lessons open a typing box: Kasa says a line, you type it and press Enter, and Kasa tells you which words were wrong and your speed. |
| Alt+Q | Questions: two or three questions in a list. Two out of three right passes. |
| Alt+N | Next lesson. |
| Alt+E | Your progress in every course. |

When you finish every lesson of a course, Kasa asks for your name and saves a certificate in Documents, Kasa
Academy, to print or show a trainer. Your progress is in academy.json in Kasa's settings folder.

Practise keys (Kasa menu, Help) still lets you run a key-practice lesson during a lesson: press it again to stop
it or to hear the step again.

## Remote help for teachers

While you help someone (Kasa+Alt+PageDown), open remote help again and choose "Send a spoken note". What you type is
spoken on their computer as "Your helper says ...", without taking over their keyboard.

## Add-ons

An add-on is a small data file that renames badly labelled controls or keeps Kasa quiet on clutter in one program.
Put files named something.kasa.json in %APPDATA%\KasaScreenReader\app_addons and choose Reload add-ons in the
Kasa menu (Tools). The format is described at the top of src/kasa_sr/core/app_addons.py.

**Why add-ons are safe to download and share.** An add-on is data, never a program. It can only rename a
control or keep Kasa quiet on one; it cannot run anything, read your files, open the internet or change Kasa.
Kasa checks every add-on before using it and refuses anything odd: it loads only files you placed in your own
add-ons folder (Kasa never downloads them for you), reads at most 100 files of up to 128 KB each, allows at
most 500 rules per file, and refuses a matching pattern that could freeze Kasa. So the worst a bad add-on can
do is fail to load, with a reason shown in Reload add-ons. Kasa's own downloads (updates, voices, the vision
pack) are different: those are programs, and Kasa checks each one against a fixed SHA-256 fingerprint and
refuses to install anything that does not match.

## Test versions (beta)

Kasa settings, General, "Get test versions (beta) before everyone else". Testers get every new Kasa as soon as it
is published; everyone else gets the tested version once a week.

## Typing passwords

In a password box Kasa says "star" for each character you type, as NVDA and JAWS do. To hear the letters instead,
turn on Kasa settings, Keyboard, "In password boxes, say the letters I type instead of star". The screen still shows
dots. Each letter is spoken once and kept nowhere: speech history, the speech viewer, braille, remote help and
"repeat what was said" all get "star". Use headphones if other people are near you.

## When another screen reader is running

If NVDA, JAWS or Narrator is running, Kasa says so and goes to sleep: it stops speaking and lets every key go
to that screen reader, so two voices never talk over each other. When you turn the other screen reader off,
Kasa says it is back. You can switch this off in Kasa settings, General: "Sleep while NVDA, JAWS or Narrator
is running".

## About Kasa and who made it

In the Kasa menu (Kasa+K), under Help, choose **About Kasa**. Kasa reads out its version, who made it
(Benjamin Ofori, Tech Vision GH, Accra, Ghana), that it is free and open source under the MIT licence, and a
short build code that identifies the exact version. From a command line, `KasaScreenReader --about` prints the
same, with the copyright line.

Kasa is open source, so anyone may read the code and build their own add-ons and tools. Kasa's authorship is
built into the program, so the genuine Kasa can always be told apart. If a copy has been changed after it was
built, About Kasa says so.


## Eloquence voice settings (0.57.2)

Kasa settings, Speech, has the same Eloquence controls as NVDA's IBMTTS driver:

- **Language and accent**: choose English (United States) - American English, English (United Kingdom) - British English, or another listed Eloquence dialect; availability depends on the installed ECI voice. Apply or OK restarts Eloquence with the selected language. If it cannot start, Kasa restores the previous language or uses fallback speech.
- **Sample rate**: 22 kHz (clearest, the new default), 11 kHz (Eloquence's classic sound) or 8 kHz (telephone sound).
  Changing it restarts the voice for a moment.
- **Head size, inflection, roughness, breathiness**: 0 to 100. -1 keeps the chosen voice's own value. Lower
  roughness and breathiness usually make Eloquence clearer; more inflection makes it less flat.

Your values stay when you change between Reed, Shelley and the other Eloquence voices.



## Desktop Office action confirmation

Kasa observes native Office commands; it does not execute them a second time. Word has its own document observer. Excel, PowerPoint and Access use read-only native state when the active window can be verified. Outlook (classic/new), OneNote, Publisher, Visio and Project additionally use available UI Automation formatting attributes. Unsupported operations or inaccessible views are not reported as successful.

- Excel: bold/italic/underline/strikethrough, number formats, alignment, wrapping, merging, colors, filtering, freeze panes, margins, orientation, worksheet/table/object counts, small-range edits and save state.
- PowerPoint: selected text formatting, bullets, alignment, slide dimensions, slide/object/table counts and save state.
- Access: record save (Shift+Enter), filter/sort and record/form metadata; no record values are read by this feature.
- Other desktop Office: exposed text formatting, and verified native metadata where supported. Mail sending and autosave are not inferred.
- Copy/cut use clipboard sequence numbers, not clipboard contents. Undo/redo require observed changes or history state; a missing provider is not evidence that nothing changed.
- The observer cancels results if the foreground window, keyboard profile, or input sequence changes. It does not run in protected/private fields. Office Online is not included in the desktop integration.

### Manual acceptance before beta promotion

Use disposable, non-sensitive files. In each application test keyboard and ribbon commands, mixed selection, keyboard and mouse dialog Apply/Cancel, undo/redo including empty history, copy/cut/paste, deletion, save/Save As, app switching while feedback is pending, rapid repeated commands and protected inputs. Verify normal focus/typing speech, keyboard profile parity, and that disabled or cancelled commands are never spoken as success. Test classic/new Outlook drafts without sending messages. Check UIA-only views separately. Test responsiveness while an Office provider is busy. Run the Academy Office lessons with speech enabled.


### Kasa Browser and Player window layout

The Browser keeps Back, Forward, Reload, Address or search, Go and New tab in a single adaptive navigation strip. Other commands are organized in File, Navigate, View, Accessibility, Bookmarks, Media, Settings and Help. Press Alt or F10 to enter the native menu, arrow keys to browse, Enter to activate, and Escape to leave it. If a web page intercepts the key, Ctrl+L first focuses the address bar. Existing shortcuts remain in place. The current tab and content are not changed merely by opening a menu.

Player uses one now-playing field, video workspace, playlist, caption field, and a compact transport row. File, Playback, Sound, Captions, Bookmarks and Help contain the full feature set. Alt or F10 opens the menu; F6/Shift+F6 cycles now playing, playlist, captions and transport. The time display does not continually rewrite the focused Now playing text; T requests the current time. System high contrast switches the native chrome to Windows colors. Real Windows DPI scaling, screen-reader focus delivery and menu keyboard behavior must be checked before stable.
