# Kasa Screen Reader: release notes and technical details

This file keeps the longer notes from earlier versions. For everyday use, read USER_GUIDE_AND_KEYMAP.md: it lists every key with a short note.

## 1. Starting and stopping
- **Start: Ctrl+Alt+K** from anywhere (desktop and Start menu shortcut). You hear "Kasa running".
- **Stop speech: Control.** Pause/resume: tap Shift.
- **Exit Kasa: Kasa+Q.**

- Or run **KasaScreenReader.exe** (Start menu after installing, or `Documents\KasaScreenReader\dist\KasaScreenReader\`).
  You will hear "Kasa Screen Reader running".
- Exit: **Kasa+Q**.
- If it ever stops talking: press **Kasa+Alt+R** (reset speech). If that fails, start **Kasa Screen Reader (Safe Mode)**.
- Only one copy runs at a time.

**Using it on a PC that also has NVDA or JAWS:** both use CapsLock/Insert. Quit the other screen reader first
(NVDA: NVDA+Q), run Kasa, exit with Kasa+Q, then restart NVDA with **Ctrl+Alt+N**.

## 2. The Kasa key
**CapsLock** or **Insert** (either one). Hold it and press another key.
- Press CapsLock twice quickly to turn real Caps Lock on or off. Press Insert twice quickly to send a real Insert.
- Change the key in `%APPDATA%\KasaScreenReader\settings.json` (`"kasa_keys": "insert"` or `"capslock"`).

The Windows installer starts a small Ctrl+Alt+K launcher and registers it for your next sign-in.
It listens for that shortcut while Kasa is closed. The separate **Start Kasa when I sign in** setting still
determines whether the screen reader itself opens automatically.

## 3. Voices, speed, pitch and volume
Press **Kasa+K** for the native settings dialog. Tab and Shift+Tab move between the synthesizer,
voice, rate, volume, and other options. Use arrows in dropdowns and number fields, and Space for checkboxes.
**Apply** saves changes and leaves the dialog open. **OK** saves and closes. **Cancel** discards changes
made since the last Apply. If an engine fails at startup, Kasa keeps the preferred engine
saved and uses another engine for speech until it can restart the preferred one.
The hands-free assistant's spoken prompts use the Windows system voice separately.

**Voice settings ring** (like NVDA's synth settings ring):
- **Kasa+Ctrl+Right / Left**: choose a setting: Synthesizer, Voice, Rate, Pitch, Volume, Punctuation.
- **Kasa+Ctrl+Up / Down**: change it.
- Quick keys: **Kasa+PageUp/PageDown** speed, **Kasa+P** punctuation.
Your choices are saved when Kasa exits.

**Synthesizers:**
- **Windows voices** (SAPI5 and OneCore): David, Zira, Mark, plus any you add in Settings > Time & language >
  Speech > Add voices, and any SAPI5 engine you install (RHVoice, eSpeak NG, Eloquence for SAPI,
  natural voices via NaturalVoiceSAPIAdapter).
- **Eloquence**: uses the ECI.DLL from your IBMTTS / Eloquence add-on for NVDA. Kasa finds it
  automatically in `%APPDATA%\nvda\addons`. Voices: Reed, Shelley, Bobby, Rocko, Glen, Sandy, Grandma,
  Grandpa. Language: US English (`"eloquence_language": 65537` in settings for British English).
  Kasa does not include Eloquence; you need your own licensed copy.
- **Plug-ins**: see WRITING_SPEECH_DRIVERS.md.

**Pronunciation:**
- **Kasa+Shift+D** opens your pronunciation dictionary in Notepad. Save it and Kasa reloads it within a
  few seconds ("Dictionary reloaded").
  - With Eloquence it opens `kasa-main.dic`: one entry per line, `word<TAB>how to say it`. The replacement
    can be a respelling (`Kwame<TAB>Kwahmee`) or IBM phonetic code (``Kofi<TAB>`[.1ko.0fi]``).
  - With Windows voices it opens `speech-dictionary.txt`: `word = how to say it`.
- Eloquence loads, in order (later wins): community dictionaries in
  `%APPDATA%\KasaScreenReader\eloquence\community` (AltIBMTTSDictionaries `enumain.dic`, `enuroot.dic`),
  Kasa's built-in Ghanaian names, places, Twi words and Ghana acronyms, then your `kasa-main.dic`.
  Kasa's Ghanaian entries are first drafts: correct any that sound wrong in your own file.
- Announcements are joined with spaces instead of commas, so voices do not pause between name, role and state.
- Emoji and symbols are spoken by name; rows of dashes or equals signs are skipped; long numbers such as
  account numbers are read in groups of digits.
- Single capital letters are spoken at a higher pitch.
- If Eloquence crashes on a word, Kasa restarts it straight away and carries on.

**Named slots (Windows voices):** **Kasa+V** cycles ten named slots, five male and five female; slots
whose Windows voice is not installed are skipped. Kwame (David), Kofi (George, UK), Kojo (Sean, Ireland),
Yaw (Ravi, India), Mensah (Mark), Abena (Zira), Ama (Hazel, UK), Akua (Susan, UK), Efua (Catherine,
Australia), Adwoa (Heera, India).

Recorded audio clips cannot be used as screen reader voices: a screen reader must say new text every
moment, which needs a speech engine.

## 3a. Browse mode (web pages, Facebook, WhatsApp Desktop, X, LinkedIn, Gmail...)
In Chrome, Edge, Firefox and apps built on web technology, Kasa starts in **browse mode**: the arrow
keys and letters move Kasa's reading cursor and **never reach the page**, so edit boxes don't take your
typing and drop-downs don't open while you read.

| Keys (browse mode) | What it does |
| :--- | :--- |
| Down / Up | Next / previous line or item |
| Left / Right | Previous / next character of the current item |
| Page Down / Page Up | 10 items forward / back |
| Ctrl+Home / Ctrl+End | Top / bottom of the page |
| H, 1 to 6 | Next heading, heading of that level |
| K / B / E / F | Next link / button / edit field / any form field |
| C / X / R | Next combo box / checkbox / radio button |
| L / I / G / T / D | Next list / list item / graphic / table / landmark |
| Shift + any of these letters | Previous one |
| Enter or Space | Links and buttons: press. Checkboxes: tick. **Edit boxes and combo boxes: start focus mode** |
| Kasa+Space | Switch between browse mode and focus mode yourself |
| Escape (in focus mode) | Back to browse mode |
| Tab / Shift+Tab | Move between links and fields as usual |

**Focus mode** sends keys to the page so you can type or choose. Kasa only enters it when **you** press
Enter (or Kasa+Space) on a field: landing on a field with the arrows or Tab just says "Press Enter to type".
When focus leaves the field, Kasa returns to browse mode by itself.
Prefer NVDA's behaviour (fields enter focus mode automatically)? Set `"auto_focus_mode": true` in
settings.json.

As you read down, Kasa scrolls the page with you, so social media feeds load more posts; Kasa adds them
and says "N more items".

Desktop programs (File Explorer, Word, Settings) don't use browse mode: there the arrow keys work as
Windows normally does.

## 3b. AI: using screens that programs don't describe
When a program doesn't label its buttons, draws text as pictures, or is a remote desktop, Kasa can look
at the screen the way a sighted colleague would.

| Keys | What it does |
| :--- | :--- |
| Kasa+Shift+R | **Screen recognition**: finds every button, field and piece of text in the window and gives you a list to arrow through; letters jump (B buttons, E fields); Enter clicks; Escape finishes. Positions are estimated. |
| Kasa+Shift+I | Describe the focused item, image or chart (or the window) |
| Kasa+Shift+A | Ask a question about the screen ("Where is Submit?", "What does this error mean?") |
| Kasa+Shift+L | Keep the label Kasa suggested for an unlabelled control (remembered for that app) |
| Kasa+Ctrl+L | Type your own name for the control in focus (type remove to take it away) |
| Kasa+Shift+C | Allow or stop **cloud** AI for the current app |
| Kasa+Shift+K | Enter a Claude or Gemini API key (stored in Windows Credential Manager) |

When focus lands on a button or field with no name, Kasa suggests one ("Possibly Send"); press
Kasa+Shift+L to keep it.

**Where the AI runs (privacy):**
1. **Cloud** (Claude or Gemini) only for apps you allow with Kasa+Shift+C. Password fields and private mode
   are never sent. At work, only allow cloud AI where your employer permits it: screenshots can contain
   customer data.
2. **On this PC** with a local vision model through Ollama: install Ollama from ollama.com, then run
   `ollama pull gemma3` (smaller PCs) or `ollama pull qwen2.5vl` (8 GB+ of RAM). Nothing leaves the PC.
3. **With no model**, Kasa uses Windows OCR text: descriptions become "text on screen", recognition becomes
   OCR review, label suggestions use the nearest text.

Screenshots are never saved; they exist only for the moment of the request.

## 4. Commands that work in the live reader (verified building on Windows 11)
| Keys | What it does |
| :--- | :--- |
| Control | Stop speech |
| Shift (tap alone) | Pause / resume speech |
| Kasa+Tab | Where am I: app, window, dialog, control, position |
| Kasa+Up | Read the focused control again |
| Kasa+T | Read the window title |
| Kasa+Shift+T | Time, date and battery level |
| Kasa+W | What changed (window and dialog changes) |
| Kasa+Backspace | Last place you were |
| Kasa+R | Repeat last spoken |
| Kasa+Ctrl+R | Repeat what was interrupted |
| Kasa+Shift+Up / Down | Step back / forward through speech history |
| Kasa+PageUp / PageDown | Faster / slower, one step per press (0 to 100 percent) |
| Kasa+P | Punctuation level: none, some, most, all |
| Kasa+V | Next voice slot (only installed voices) |
| Kasa+Shift+V | Next voice of the current synthesizer |
| Kasa+Ctrl+Right / Left | Voice settings ring: choose setting |
| Kasa+Ctrl+Up / Down | Voice settings ring: change setting |
| Kasa+2 | Typing echo: characters on/off |
| Kasa+3 | Typing echo: words on/off |
| Kasa+Alt+R | Reset speech (restarts audio, keeps your place) |
| Kasa+4 | **Verify amount** in the focused field: in words, then character by character, with warnings for odd commas, two decimal points or leading zeros |
| Kasa+F12 | **Log a barrier** here (app, control, Windows version; no typed content) |
| Kasa+Shift+F12 | Log a barrier where you needed sighted help |
| Kasa+Shift+M | Private mode (no echo of protected input) |
| Kasa+1 | Keyboard help on/off: press any key to hear what it does |
| Kasa+F2 | Pass the next key straight to the application |
| Kasa+F1 | How to find commands |
| Kasa+O | OCR: read the whole window (arrows to read, Enter to click the text, Escape to finish) |
| Kasa+Shift+O | Keep reading new text in this window by OCR (PuTTY, Git Bash, mainframe, remote desktop) |
| Kasa+Shift+Space | Always start this app in the current mode (browse, focus, or no browse mode) |
| Kasa+Shift+F | Excel: read the current cell's formula |
| Kasa+Alt+Up / Down / End | Terminal: review previous / next / last output line |
| Kasa+Q | Exit |

**Typing:** each character is spoken as you type, and each word when you press Space or punctuation.
Backspace speaks the character you removed. In edit fields, Left/Right read the character at the cursor,
Ctrl+Left/Right the word, Up/Down the line. Nothing is spoken for password fields.

Focus changes are announced automatically from Windows UI Automation (name, role, value, checked/expanded/
required/disabled states, position in list, table row/column, headings, dialogs). Password fields are announced
as "Protected" and their contents are never spoken or logged.

## 5. Not available in the live reader yet
These are designed and unit-tested as models but not yet connected to Windows. The keys say
"not available in this build yet" rather than pretending: Read Paper camera
(Kasa+Shift+P), braille displays, magnifier and screen curtain (Kasa+M, Kasa+Alt+C),
WhatsApp review (Kasa+Shift+W/D), typed-character echo, terminal review, Microsoft Access integration.

## 6. Barrier log and the Section 9.1 scorecard
Every Kasa+F12 press is saved to `%APPDATA%\KasaScreenReader\barriers.csv`. To print the scorecard:
`KasaConsole.exe --export-scorecard`

## 7. Useful console commands
`KasaConsole.exe --diag` · `--list-voices` · `--say "text"` · `--verify-amount "GH₵ 1,250.50"` · `--safe-mode`

## 8. Files
Settings `%APPDATA%\KasaScreenReader\settings.json` · Error log (no screen content) `%APPDATA%\KasaScreenReader\kasa.log`

## 9. What works in which programs
See SOFTWARE_COVERAGE.md for every family of Windows software, how it is built, what Kasa uses for it
(UI Automation, Java Access Bridge, Excel/Access object models, OCR) and the known gaps.
Java programs: switch the Java Access Bridge on once with `jabswitch -enable` (in the Java bin folder).

## Starting Kasa (0.12)
Press Ctrl+Alt+K once. You hear a short rising chime at once, then "Loading Kasa Screen Reader, please wait",
then "Kasa ready" and where you are, for example "Desktop. Recycle Bin, list item". If starting left focus on
the taskbar, Kasa gives it back to your last window (or the desktop). Exiting plays a falling chime.
Turn the chime off with `"startup_sound": false` in settings.json.

## Automatic image descriptions (0.12)
When focus or the browse cursor reaches a picture with no useful label, Kasa adds one sentence such as
"Image may contain two people smiling at a table". No key is needed. Sources, in order: the page's own alt text
(Facebook's "May be an image of..." is kept), a local AI model (Ollama, nothing leaves the PC), cloud AI only in
apps you allowed with Kasa+Shift+C, and otherwise Windows OCR ("Image contains text: ..."). Passwords and
private mode are never sent. Turn it off with `"auto_describe_images": false`.

## WhatsApp (0.13, from the Chat Media Access add-on by Tech Vision GH)
Kasa reads the open WhatsApp chat by itself, with no key to press:
new messages ("Kofi: see you at 5"), messages you send ("You sent: on my way"), "Ama is typing",
"Kofi is recording audio", voice notes with sender and length, and stickers, photos, videos and GIFs by type.

| Keys | What it does |
|---|---|
| Kasa+Alt+Shift+W | Go to the newest message; Up and Down arrows then read the conversation |
| Escape or Ctrl+W | Close the chat |
| Kasa+Shift+W | Inbox: messages received in this chat this session (arrows, Escape to finish) |
| Kasa+Shift+U | Say or hide the phone numbers of group senders not in your contacts (hidden by default: "Ama", not "Maybe Ama +233 ...") |
| Kasa+Alt+W | Read the newest received message |
| Kasa+Alt+H | Recent chat announcements from every chat |
| Kasa+Ctrl+W | Automatic chat announcements on or off |
| Kasa+Ctrl+Shift+W | Also read the open chat while another app is in front (off by default) |
| Kasa+Shift+I | Describe the focused photo or sticker |

Nothing is saved to disk and nothing is sent anywhere. Set WhatsApp to English for best results.

## PowerShell and other terminals (0.14.1)
In Windows Terminal (the Windows 11 default for PowerShell and Command Prompt) and in the classic console,
Kasa reads new output by itself as it appears. Up and Down arrows read the command the shell recalls.
Kasa+Alt+Up / Kasa+Alt+Down step through earlier output lines; Kasa+Alt+End reads the last line.

## Calmer speech and your place (from the Talkative screen reader)

- **Notifications** that pop up are read once, after what Kasa is saying, and never move your place: browse
  mode, the page and the line you were reading all stay as they were. Open the notification area yourself
  with Windows+N to move around it. Turn reading them off with `read_notifications` in settings.json.
- **Your place on each page** is remembered (the last 150 pages). When a page is read again, after another
  window or a later visit, Kasa says "Back where you were" and starts there, unless you moved focus elsewhere.
- **Progress bars** give a short beep at most once a second, higher as they fill, and say "Done" at the end.
- **The same words** for the same item are not said twice in a row by accident.
- **Battery news** on laptops: charger connected or removed, battery low at 20, 10 and 5 percent, and
  "unplug the charger" at 100 percent. Kasa+Shift+T says the level at any time.
- **Names you give**: Kasa+Ctrl+L on an unlabelled button opens a box to type its name. Kasa uses it in that
  program from then on, saved at once.

## Starting and focus, like NVDA

- After "Loading Kasa Screen Reader, please wait", Kasa says "Kasa ready" and then where you are. It starts
  where you are, the taskbar included ("Taskbar"), and no longer moves you to the desktop.
- When focus moves into a dialog, a named group, a list, a table, a tree or a toolbar, Kasa names it first,
  outermost first: "Save As dialog, Files list, report.txt". Moving inside the same group reads only the item,
  and leaving a group says nothing, as in NVDA. Turn it off with `announce_focus_context` in settings.json.
- Like NVDA, an arrow key, Tab, Enter, Backspace, Home, End or a Page key stops what Kasa is reading at once,
  even at the top or bottom of a list or a WhatsApp chat where focus cannot move. The new item you land on is
  never cut off. Turn it off with `interrupt_on_navigation` in settings.json.

Use **Kasa+Control+I** to choose Caps Lock, Insert, or both as the Kasa modifier. The change takes effect immediately.

## Document Reader

Press **Kasa+Shift+P**, then choose whether to capture a printed or handwritten page, or open a saved document. Camera 1 is the default. Choose **Choose camera** in the menu to select another attached camera. The camera then opens and stays on while you place the page. Kasa tells you how the page sits (no page seen, cut off at one side, too small, blurry) and beeps when it is ready. Press Enter on **Capture** to take the picture, or choose **Cancel**. Kasa then reads the page.

- Printed pages use Windows text recognition. For a typed Word or text file, Kasa reads the text directly. Printed PDFs use embedded text where available and local recognition on scanned pages.
- Handwritten photos and PDFs use the included TrOCR model locally. Place a single, upright column of English handwriting in good light. Read **Uncertain line** or **Unreadable line** as a cue to rescan and verify important details. Handwriting accuracy varies.
- Kasa reads the result and keeps it available for arrow-key review. For PDF results, use H to move between pages. Press U for the next uncertain or unreadable line and Shift+U for the previous one. Escape closes review. No camera images are sent to a service.

Handwriting model: [Microsoft TrOCR Small Handwritten](https://huggingface.co/microsoft/trocr-small-handwritten), with [Xenova ONNX conversion](https://huggingface.co/Xenova/trocr-small-handwritten/tree/9ef961fec33b56615026fbe77b9da68d6237cddb). Model files are downloaded and verified by the installer build. Installed Kasa runs recognition without an account, API key, or network connection.

Press **Kasa+Control+Shift+A** to read the selection in the active editable field. In Excel or Access, **Kasa+Control+Shift+E** reports the active cell or field context.

## Accessibility recovery

Press **Kasa+Control+F7** when a control is hard to identify. Kasa reports what the application exposed and offers nearby controls or local screen recognition. The menu also lets you teach a label to a control with a stable identity, then review, disable, remove, copy or import that screen’s labels. A copied profile includes the app name and window title. Profiles carry labels only and are applied to the matching screen. Kasa can decline to save names when an application supplies no stable control identity.

Press **Kasa+Alt+F7** to search terminal output or review detected errors and prompts. Arrow through the results and Escape to return to the application. Use **Kasa+Control+P** to save or remove the current app’s speech rate and punctuation settings.

## Terminals for coding

- **Windows Terminal and the classic console** (PowerShell, Command Prompt, WSL): new output is read as it
  appears; Up and Down read the command line, so you hear the command history; Kasa+Alt+Up, Kasa+Alt+Down and
  Kasa+Alt+End review earlier output lines.
- **VS Code and Cursor terminals**: output is now read. These apps report it from a helper process of the same
  program, which Kasa used to ignore as "not the program in front".
- **Git Bash (mintty), PuTTY, KiTTY, Alacritty, WezTerm, ConEmu and MobaXterm** show no readable text. Kasa now
  reads new text in them with screen recognition, switched on by itself while you are in one and off when you
  leave, and explains this the first time. For full support, open Git Bash inside Windows Terminal. Turn it off
  with `auto_read_no_text_terminals` in settings.json; Kasa+Shift+O still switches it on or off by hand.

## WhatsApp: Read more

- When you arrive on a long message that WhatsApp shortened with "Read more", Kasa reads the start, presses
  Read more for you, and reads on to the end. Turn it off with `whatsapp_auto_read_more` in settings.json.
- If you press Enter on Read more yourself, Kasa waits for the message to open, reads all of it and puts your
  place on the message.

## Reading tools, like NVDA

| Keys | What it does |
| --- | --- |
| Kasa+Down Arrow | Say all: read on from here to the end, moving your place with the voice. Any key stops it. Works on web pages (browse mode) and in documents and edit fields (from the cursor). |
| Kasa+L | Read the current line. Press twice to spell it. |
| Kasa+Comma | Read the current word. Press twice to spell it. |
| Kasa+Period | Read the current letter. Press twice to hear it phonetically ("cap P, papa"). |
| Kasa+F7 | Elements list on a web page. Up and Down move; H headings, K links, D landmarks, F form fields, B buttons, G graphics; Enter goes there; Escape closes. |
| Kasa+Ctrl+F | Find text on the page. |
| Kasa+F3 / Kasa+Shift+F3 | Find the next or previous match. |
| Ctrl+Alt+Arrows | In a table on a web page: move up, down, left or right one cell, hearing the row and column. |

## Exploring the screen

| Keys | What it does |
| --- | --- |
| Kasa+N | Object navigation on or off: explore everything on screen without moving focus. Up goes to the parent, Down into the first object inside, Left and Right to the neighbours, Enter activates (and clicks it with the mouse if the program ignores that), C clicks, R right clicks, D double clicks, M moves the mouse pointer there, Escape leaves. |
| Kasa+[ | Left mouse click where the pointer is (in object navigation: on the object). |
| Kasa+] | Right mouse click where the pointer is (in object navigation: on the object). |
| Kasa+\\ | Move the mouse pointer to the focused item, or to the object in object navigation. |
| Kasa+Ctrl+M | Mouse tracking on or off: Kasa reads what is under the mouse when it comes to rest. |
| Kasa+F9 | Mark the start of text to copy (on a web page, at the item and letter you are on). |
| Kasa+F10 | Copy from the mark to here. In object navigation it copies the object's words. |

## History, clock and profiles (from the Talkative screen reader)

| Keys | What it does |
| --- | --- |
| Kasa+Shift+N | Notification history, newest first. M mutes or unmutes the app of the notification you are on (muted apps are kept in the list, not read). |
| Kasa+Alt+V | Clipboard history: the last 30 copies, in memory only. Enter copies one again, F keeps it as a favourite. Copies that password managers mark as private are never kept. |
| Kasa+Ctrl+T | Say the current time. |
| Kasa+Ctrl+P | Keep the current speech rate for this program; Kasa uses it whenever you are in it. Press again to go back to your normal rate there. |

Notifications are read in a higher voice (`notification_pitch` in settings.json), so they sound apart from your reading.

## Awake after idle

Kasa keeps the sound device awake with a silent stream, so the first words after a quiet spell are never late or
cut off, and Kasa and its Eloquence helper stay out of Windows 11's efficiency mode, so a key is answered at
once. Turn the silent stream off with `keep_audio_awake` in settings.json (for example to save a Bluetooth
headset's battery).

## Pictures, stickers, GIFs and emoji (everywhere)

- **Emoji** are read by the names people use, the whole sequence at once: "thumbs up, medium dark skin tone",
  "Ghana flag", "family man woman girl". A row of the same emoji is counted: "3 face with tears of joy".
  Set `speak_emoji` to false in settings.json to leave emoji out.
- **Pictures inside messages, posts and links.** When you reach a WhatsApp message with a sticker, photo or GIF,
  or a link or post with a picture on a website or in any app, Kasa finds the main picture inside and describes
  it a moment later: "Sticker may contain a cartoon man laughing". Profile pictures and small icons are skipped.
  Pictures that the page already labels well are not described again.
- **Without AI**, Kasa reads any words written in the picture ("Sticker with text: Happy Sunday").
  To hear what pictures without words show, press Kasa+Shift+K once and paste a Gemini or Claude key.
  A Gemini key from Google AI Studio is free. Kasa then asks whether to describe pictures in every app; only the
  picture is sent, never your whole screen or a password field. A local model through Ollama works with no key
  and keeps every picture on your computer.
- **Kasa+Shift+I** describes the picture inside the focused item first, then the item, then the window.

## Answers at once

Any Kasa command now silences what Kasa is still saying, so its answer comes straight away. Kasa+U says
"Checking for updates" at once; pressing it again while it works tells you how far it has got, and the download
is reported at 25, 50 and 75 percent.

## Pictures in documents (Word and other editors)

A line that holds a picture is no longer read as "blank". Kasa says "graphic" and the picture's alternative
text, and words inside Word text boxes are read too ("text box, Total sales 2026"). A picture with no
alternative text is described a moment later, by AI when it is set up, otherwise by reading any words in it.

## Browser tabs (Chrome, Edge, Firefox, Brave, Opera, Vivaldi)

| Keys | What Kasa does |
| --- | --- |
| Ctrl+T, Ctrl+N | Says "New tab" or "New window", then the address bar. Browse mode lets go at once, so you can type the address straight away. |
| Ctrl+Shift+T | Says "Tab reopened", then the page. |
| Ctrl+W | Says "Tab closed", then where you are now. |
| Ctrl+Tab, Ctrl+Shift+Tab, Ctrl+Page Up or Down, Ctrl+1 to 9 | Reads the new tab. |
| Ctrl+L, Alt+D, F6, Ctrl+F, Ctrl+K, Ctrl+E, Ctrl+D | Browse mode lets go at once, so the keys you type reach the box. |
| Kasa+F11 | List of the tabs in this window. Up and Down read them, Enter goes to one, Escape closes. |

## Typing in a text box stays put

Once you press Enter (or Kasa+Space) on a text box, you stay in it, in focus mode, until you press Escape.
The arrows move inside what you are typing. A notification, a trip to another window, or the page changing
(as ChatGPT does after you send a message) no longer puts you back in browse mode. Windows notifications that
pop up over a browser are read without moving you.

## Starting, restarting and turning off

| Keys | What it does |
| --- | --- |
| Ctrl+Alt+K | Starts Kasa. The start chime plays straight away. If Kasa is already on, it restarts the speech instead and says "Kasa is already on. Speech restarted." |
| Kasa+Ctrl+K | Restart speech with your own voice and settings. |
| Kasa+Q | Turn Kasa off. Kasa asks first: press Kasa+Q again within 4 seconds to confirm. |

## Typing a key or password

Kasa's own boxes (for example the AI key box, Kasa+Shift+K) now come to the front by themselves, and you go back to your window when they close. Choices (Gemini or Claude, yes or no) are a list: pick with Up and Down and press Enter. In a hidden
box, or any password field, Kasa says "star" for each character, "star deleted" for Backspace, "Start" and
"End" at the edges, and Up Arrow tells you how many characters there are. After a paste it says
"Pasted" and the number of characters. When you press Enter, Kasa tells you the key's length and its last four
characters, so you can check it was pasted whole.

## Quieter and steadier (from the December reports)

- An item is read once. Some programs report the same list item again and again under a new name tag (the
  AI key box did this, reading "Gemini" without end). Kasa now reads it again only after you press a key, and
  Control stops it for good.
- Word: the formatting notes Word sends while you move (alignment, styles) are left out, so you hear the text.
  Press **Kasa+F** for the formatting where the cursor is, for example "Heading 1, Calibri, 14 point, bold,
  centred". Set `report_formatting` to true in settings.json to hear Word's notes while moving.
- WhatsApp: when you open another chat, announcements still waiting from the chat you left are dropped.
- Browse mode: a long list item (a whole chat answer or post) is read paragraph by paragraph, and text with
  line breaks is read line by line, instead of one long block.

## Scanned PDFs: Kasa+Alt+P

Press **Kasa+Alt+P** with a PDF open (in Chrome, Edge, Acrobat or any viewer). Kasa finds the file (from the
browser's address bar, the window title, or a box where you choose it) and reads every page with Windows' own
text recognition, offline. The file never leaves your computer and is never changed.

- Page 1 is ready first: Kasa says the file name and number of pages and starts reading. Later pages are added
  while you read, and Kasa tells you when all pages are ready.
- Down and Up Arrow read line by line. **H** and **Shift+H** move to the next or previous page. Kasa+Ctrl+F finds
  text. Escape closes the view and stops the recognition.
- Pages in two columns are read left column first. A page with nothing on it says so.
- Press Kasa+Alt+P again while it works to hear how far it has got, or to go back to the PDF after leaving it.

## Moving, selecting and copying in browse mode

| Keys | What it does |
| --- | --- |
| Left, Right | Letter by letter, going on to the next line at the end |
| Ctrl+Left, Ctrl+Right | Word by word |
| Ctrl+Up, Ctrl+Down | Paragraph by paragraph |
| Shift with any of these | Select as you go ("big world selected") |
| Shift+Home, Shift+End | Select to the start or end of the line |
| Ctrl+Shift+Home, Ctrl+Shift+End | Select to the top or bottom of the page |
| Ctrl+Shift+Up or Down | Extend or shrink the selection by paragraph and hear the text added or removed |
| Ctrl+C | Copy what you selected (any other time Ctrl+C goes to the page as usual) |

This works on web pages, in the PDF view (Kasa+Alt+P) and in Kasa's other reading views.

Desktop icons and Explorer icons no longer say "partially checked" or a row and column: just the name.

Updates: a slow or dropped download now carries on from where it stopped, and tries other servers.

## Pictures without a key of your own

Kasa describes pictures, stickers and GIFs for everyone through Kasa's shared picture service, with no key to
set up. Only the single picture is sent (never your whole screen, never a password field, never in Private
Mode), and it is not stored. If you add your own free Gemini key (Kasa+Shift+K), Kasa uses yours instead.
Turn the shared service off with `"community_ai": false` in settings.json. The service can be paused by the
Kasa team at any time; Kasa then reads only the words in pictures, as before.

## Setup choices, starting with Windows, and updates

- **Setup choices.** When you install Kasa, the setup asks (as NVDA and JAWS do): start Kasa by itself when you
  sign in to Windows; which Kasa key (CapsLock, Insert or both); check for updates; describe pictures; use the
  free picture service; read emoji by name; and the shortcuts. Updates keep your choices.
- **Kasa starts with Windows.** After you sign in, Kasa starts by itself, no key needed.
  **Kasa+Alt+S** turns this on or off. (Kasa cannot yet speak on the Windows sign-in screen itself: that needs
  a signed build.)
- **Updates ask first.** When Kasa starts, and every six hours, it looks for a newer version. It waits until you
  stop typing, then asks: Install now, Remind me later, or Skip this version. Nothing is installed without your
  yes. Kasa+U still checks and installs any time.

## Offline WhatsApp drafts

Press **Kasa+K** and turn on **Allow microphone for Kasa Assistant on request**. Open WhatsApp Desktop
and press **Kasa+Ctrl+F8**. Dictate one short message after the prompt. Kasa reads the draft back. Say
**copy draft** to copy it, or **cancel** to discard it. Paste the draft into the intended chat and send it
using WhatsApp's controls.

The assistant uses the installed Windows desktop speech recognizer and local system voice. It requires a
microphone and a compatible Windows speech language. It uses no account, API key, or cloud recognition.

### Hands-free listening

Once microphone access is enabled, turn on **Listen for Hello Assistant or Hello Kasa** in Kasa Settings,
or press **Kasa+Shift+F8**. **Kasa+A** opens a conversation at once, without the wake phrase. The first time, Kasa offers its accurate
speech recognizer (a one-time download), which understands people far better than Windows' own recognizer; with it
you can also say the request together with the wake phrase: "Hey Kasa, what time is it?"
Say **Hello Assistant** or **Hello Kasa**, wait for **Yes. How may I help you?**, then say a request such as **Could you open
Notepad?**, **Tell me the time**, or **Help me reply on WhatsApp**. You can also open Calculator or File
Explorer. Ask **What can you do?** for supported requests. You can ask it to read the focused control
or window title, tell you the date, or open Downloads, Documents, and Windows Settings. When it asks
**Anything else?**, make another request without repeating the wake phrase. Say **cancel** to end the
conversation.

On a web page, say **Describe this page**, **List buttons**, **Next heading**, or **Find the Enable button**.
Locating a label moves the Kasa reading cursor without pressing anything. If the web page exposes little
useful information, say **Scan the screen**. Kasa reads visible text locally, then you can say **Next line**
or **Previous line**. Say **Close screen review** to return to normal navigation. Screen recognition reads
visible text and cannot determine whether that text is a working button or identify an icon without text.

Say **Press the Enable button** or **Activate this control** to request a button, link, or checkbox on
the current web page. Kasa reads the label and window, then waits for **Activate control** or **Cancel**.
It checks the page and control again before acting. If a focused app control is unlabeled, say **Read nearby
text** to hear visible words around it. The nearby words are context and may belong to another control.

If Kasa cannot hear you, it now says why. When Windows keeps the microphone from desktop apps, Kasa tells you to
open **Settings, Privacy and security, Microphone** and turn on **Microphone access** and **Let desktop apps access
your microphone**; it does this as soon as you turn the wake phrase on, instead of waiting for silence. When Windows
heard you but could not make out the words, Kasa asks you to speak a little slower and closer to the microphone.
Kasa's log records each try (whether words came and how sure Windows was), never what you said.

The wake phrase stays enabled across restarts until you press **Kasa+Shift+F8** again. Turning off assistant
microphone access in settings also stops listening. Listening pauses in protected fields and Private Mode.

## Windows Sound Recorder and microphone check

Press **Kasa+Ctrl+Shift+R** to open Windows Sound Recorder or record a four-second microphone sample.
With Sound Recorder in front, the same shortcut can list recording controls and move focus to one.
Kasa uses the names the app exposes and supplies readable names for supported automation IDs. The list
depends on which controls your version of Sound Recorder exposes.

The microphone sample is made only when you choose it. Kasa plays it back locally and deletes the
temporary file. The assistant can also open the Windows app when you say **Open Sound Recorder**.

## Kasa Browser

Open **Kasa Browser** from the Windows desktop or Start menu. It runs separately from the screen reader
using Microsoft Edge WebView2. **Ctrl+L** focuses the address and search field, **Ctrl+T** opens a tab, and
**Ctrl+W** closes it. Use **Ctrl+Tab** and **Ctrl+Shift+Tab** between tabs. **F6** and **Shift+F6** move
between the toolbar, tabs and web page. The toolbar also has **Focus page** and **Focus tabs** buttons. Kasa's regular browse mode and screen
recognition are available in this browser.

**Recover missing control labels** is on by default. When a web page leaves a button, link, form field, or supported custom control unlabeled, Kasa Browser can
use an icon title, image description, or tooltip supplied by the page. Label recovery also runs in browser frames.
Existing labels and visible text take priority. Clear the checkbox to remove the recovered labels.
Controls with no useful source may still need **Scan the screen** or a manual Fixxme label.

**Block ads and unwanted pop-ups** is on by default. It blocks requests to a starter list of advertising
hosts, blocks automatic pop-ups, and attempts to press YouTube's visible Skip Ad button when available.
Kasa also hides Facebook feed articles when Facebook exposes a matching **Sponsored** label. Ads with other
markup and sites with different ad controls can still appear. Turn on **Mute detected YouTube ads** if you
want silence during ads Kasa can detect. Kasa restores audio when the ad ends. This option is off by default.
Clear the checkbox if a site needs a pop-up for sign-in or payment.

Say **Hello Assistant**, then **Search the web for** or **Look up** followed by your search terms. Kasa
checks whether it can reach web search, then opens the results in Kasa Browser when installed.

### Restore tabs and recover a page

Turn on **Restore tabs at startup** in the browser toolbar if you want Kasa to reopen up to 20 tabs from
your main browser window. It is off by default. Kasa keeps the list on this computer, strips query strings
and fragments for ordinary pages, and keeps the video ID for supported YouTube pages. Turning the setting
off clears the saved list. Secondary browser windows leave that list alone.

If a page process exits unexpectedly, Kasa tries one reload. Press **F5** to retry or recreate the active
tab if the WebView browser process exited. Reloading restores the page address. Unsaved form entries
depend on what the website saves for you.

### Explore page controls

Press **F9**, choose **Page controls** in the toolbar, or ask the assistant to **Find unlabeled controls**.
Use Tab to reach **Only controls without a label** and Space to toggle it. Return to the list and use the
arrow keys to hear each control's role and nearby section heading. **Move focus** takes you to the selected
control without activating it. The list covers up to 150 visible controls in the page and its same-origin
frames. Protected inputs and disabled controls are skipped.

### Find form errors

Choose **Form fields** in the browser toolbar or press **Ctrl+F9**. Kasa lists visible fields, announces
which are required, and reports validation messages supplied by the browser or the page. Check **Only
fields needing attention** to review issues, then choose **Move focus** to go to a field without changing
its value or submitting the form. The list includes the site's declared current step and visible form alerts.
File upload entries describe allowed file types when available and let you reach the site's picker. For a
standard date field, choose **Enter date** and type YYYY-MM-DD. Kasa checks the website's date constraints
before applying the date. Protected fields are excluded. Custom date widgets still use their own controls.

### Save and share page labels

Open **Page controls**, select a control and choose **Edit label**. The option is available for eligible
controls with a unique ID in the top-level HTTPS page. Leave the label empty to remove a saved label.
Kasa reapplies saved labels when you return to the same site and page path.

Choose **Export labels** to save a JSON profile or **Import labels** to replace the saved labels for that
page. Kasa checks the page and validates every rule before importing. Profiles contain the page address
and label corrections. They carry no executable rules. Review the address and labels before sharing.

### Downloads

Use **Ctrl+J** or the **Downloads** button to open Kasa's downloads list. Each line says the file name, how
far it has got, its size and its state ("report.pdf, 45 percent, 2.3 of 5.1 megabytes, downloading"). Press
**Enter** to open a finished file, **Space** to pause or resume, and **Delete** to remove it from the list. The
buttons also offer Show in folder, Cancel download, Download again and Clear finished. Kasa says when a download
starts, completes or fails, and why it failed (for example "the connection was lost"). The list is kept between
sessions, and media saved with F8 appears in it too.

### Convert media

Press **Ctrl+Shift+M**, choose **Convert media**, or choose **Convert** on a finished download. Add one or more
files, choose a conversion, and fill in only the fields it asks for:

- Convert to MP3, WAV or M4A (MP3 also takes the sound out of a video)
- Extract the audio from a video, keeping its quality
- Compress a video or audio to a smaller file (high quality, standard, or smallest file)
- Trim from a start time to an end time (type seconds, or minutes and seconds like 1:30)
- Normalize the volume, choose the left, right or mono channel, or change the sample rate
- Extract subtitles to a text file, or edit the title, artist and album

The estimated size is shown before you start. Files are converted one after another; Kasa says each quarter of
the way and the result, and every result stays in the Results list. New files are saved beside the original
(or in a folder you choose) and never replace an existing file. Stop removes the unfinished file.

### Document workspace

Press **Ctrl+O** in Kasa Browser (or Enter on a document in Files) to open a Word (DOCX), Excel (XLSX), CSV,
EPUB, RTF, HTML or text file. Kasa turns it into a plain page with real headings, lists and tables, and says how
many it has. Read it with browse mode as any page: **H** for headings, **T** for tables, **Ctrl+Alt+arrows** in
table cells (each cell with its column name), find, select and copy. **Save accessible copy** keeps the page as an
HTML file and **Export text** as a text file. PDF files open in Edge's PDF reader; for scanned pages press
**Kasa+Alt+P**. Documents can run no scripts and load nothing from the internet.

### Files

Press **Ctrl+Shift+E** in Kasa Browser for Kasa's file manager. Each item is one sentence ("report.docx, Word
document, 24 kilobytes, changed 14 December"), folders first.

| Key | Action |
| --- | --- |
| Enter | Open: a folder, a document in the workspace, media in the player, anything else with its program |
| Backspace | Up one folder (or back from search results) |
| Space | Preview: the start of a text file, a picture's size, what Enter will do |
| F2 | Rename (the name is selected without its extension) |
| Delete | Send to the Recycle Bin, after a question |
| Ctrl+C, Ctrl+X, Ctrl+V | Copy, cut, paste (never over an existing file: "name (2)") |
| Ctrl+Z | Undo the last rename, move, copy, new folder, extraction or ZIP |
| Ctrl+Shift+N | New folder |
| Ctrl+F | Search this folder and its folders by name |
| Alt+Enter | Properties |
| Ctrl+E | Extract an archive (ZIP, 7z, RAR, TAR, GZ) into a new folder |
| Ctrl+Shift+Z | Make a ZIP of the selected item |
| Ctrl+L | Type a folder path |

### Safety in Kasa Browser

Kasa Browser keeps Microsoft Defender SmartScreen on (it blocks known phishing and harmful sites and
downloads) and adds its own spoken checks, because a padlock or an odd address cannot be seen:

- Before a page opens, Kasa warns when an address uses the name of a bank, mobile money service or big company
  but does not belong to it (for example mtn-momo-verify.xyz), when a sign-in page is on a bare number address,
  or when an address uses international letters that can imitate another site. You choose whether to go on;
  No is the default.
- A page that asks for a password without a secure connection is announced.
- A site with an invalid security certificate is not opened, and Kasa says so.
- Program and script files (.exe, .msi, .bat, .ps1 and the like) are saved only after you say yes.
- When a site asks for the camera, microphone, location, notifications or your clipboard, Kasa names the site
  and asks; No is the default.
- Pages can never send commands to Kasa or reach files on the computer.

### Media player

Press **Ctrl+Shift+P**, choose **Media player**, or choose **Play** on a finished download. It plays MP3, MP4,
M4A, AAC, WAV, WebM, OGG, Opus and FLAC (convert other files with Convert media first). Each file starts again
where you stopped. Keys, said back in words:

| Key | Action |
| --- | --- |
| Space | Play or pause |
| Left, Right | Back or forward 5 seconds |
| Ctrl+Left, Ctrl+Right | Back or forward 30 seconds |
| [ and ] | Slower or faster (the voice keeps its pitch) |
| Ctrl+Up, Ctrl+Down | Volume up or down |
| Ctrl+G | Go to a time, like 1:30 |
| T | Say the time |
| Ctrl+B | Bookmark this moment (with an optional name) |
| Ctrl+Shift+B | Bookmarks: Enter goes there, Delete removes |
| Ctrl+T | Transcript: arrow through the subtitles, Enter plays from that line |
| N, P | Next or previous track |
| R, H | Repeat, shuffle |
| S | Read subtitles aloud |
| Escape | Close the player |

Subtitles are read from an SRT or VTT file with the same name beside the media file (Convert media can extract
them from a video). While you press keys the volume dips for a moment so Kasa's speech stays clear; switch this
off with the check box in the player.

For a page with a
direct audio or video file, press **F8** or choose **Download media**. Kasa lists available source files by
format and includes quality labels when supplied by the page. Choose a source, then choose where to save it.
You can also say **Hello Assistant**, then **Download this video** to open the same chooser.

Direct media can be kept in its original format or converted to MP3 or WAV. For a public YouTube watch or
Shorts page, choose MP4 with a quality limit, MP3, or WAV. Only download media you have permission to save.
Protected media, sign-in-required videos, and unavailable YouTube formats may fail. A failed download leaves
the previous destination file in place.

## Problem reports and health summaries (0.28.0)

To help the maker find and fix problems on real computers, Kasa can send two kinds of report to
kasa.netwavesolution.net. Both are your choice.

- **Kasa+Ctrl+F12** sends a problem report. Kasa asks first, then lets you type a short note about what went wrong
  (you can leave it empty). The report holds your Kasa version, your Windows version, your voice and main settings,
  the places in Kasa's own code where errors happened, and the last part of Kasa's log with names removed.
  Choose **Copy a report to the clipboard** to paste the report into a support chat yourself.
  For a window switch, the log measures from when Kasa observes the new window to when it queues focus speech.
  It also records the longest focus query during that interval.
- **Kasa+Alt+F12** turns health summaries on or off. With sharing enabled, Kasa attempts an update after startup
  and every 15 minutes. Summaries include the version, Windows version, error locations and numeric focus timings.
  They omit raw logs and screen content. Sharing pauses in Private Mode.

What is never sent: what you read or type, window and page titles, names, email addresses, web addresses, phone and
account numbers, keys and passwords, or your Windows user name. Kasa removes these before anything leaves your
computer. Each computer is known only by a random number, not by your name.

## Kasa boxes keep speech inside them (0.29.0)

When Kasa opens one of its own boxes (a choice list, a question, a report), Kasa says the box's name and question,
then reads only what is in that box, as NVDA and JAWS do with a dialog. If Windows leaves the desktop or the window
behind in front, Kasa brings the box back instead of reading desktop icons. Escape cancels, Enter confirms.

## Teaching Kasa how a word sounds: Kasa+Shift+D (0.29.0)

Kasa+Shift+D opens the pronunciation dictionary as a short series of questions:

1. Choose "Teach Kasa a word".
2. Type the word Kasa says wrongly.
3. Write it the way it should sound in plain letters, for example Kwahbenyah for Kwabenya. Spaces make a short pause.
4. Kasa says it. Choose "Yes, keep it", "Say it again", or "No, let me write it again".

The word is saved in speech-dictionary.txt and works with every voice, Eloquence included. Teaching the same word
again replaces the old sound. "Open the whole dictionary in Notepad" opens the list itself, in front, ready to edit.
Kasa also now says common computer words clearly out of the box: WhatsApp, GitHub, Wi-Fi, URL, NVDA, JSON and more.

## The testers community: Kasa+Alt+J

Kasa+Alt+J opens the Kasa testers community on WhatsApp, where you can send issues and ideas:
https://chat.whatsapp.com/BhE5xVMjQtr3GaxWLgdz4w. The installer offers it on its last page too.

## Usage hints: Kasa+Shift+H (0.30.0)

After Kasa reads an item and a short quiet moment, it says how to use it with the keys Windows already has, as
JAWS tutor messages and NVDA usage hints do. For example: a file in File Explorer, "Press Enter to open. Shift
and F10 for more options"; a picture, "Press Enter to view the picture"; a chat in WhatsApp, "Press Enter to
open"; a check box, "Press Space to check or uncheck"; a collapsed tree item, "Press Right arrow to expand";
a picture viewer, "Press F11 for full screen". A hint is never said if you have already moved on, and any key
stops it. Kasa+Shift+H turns hints off and on.

## Faster start and no lost first word after a quiet spell (0.30.0)

"Kasa ready" now follows "Loading, please wait" within about two seconds, then Kasa says where you are, even if
the voice reports the first phrase as still playing. The stream that keeps your sound device awake now carries
a whisper of sound far too quiet to hear, because many sound cards and headsets switch off on exact silence and
fade back in, which cut off the start of the first sentence after Kasa had been idle.

## WhatsApp calls in the chat (0.31.0)

Calls show in a WhatsApp chat as a row with no message text, so Kasa said nothing. Kasa now reads them, both
when they arrive and when you arrow onto them: "Missed voice call, at 10:42 AM", "Outgoing video call,
12 minutes, at 3:15 PM", "Voice call, no answer, at 8:12".

## Lessons from Talkative (0.31.0)

The speed report for Talkative on Android was checked against Kasa. Kasa already reads only the focused item
on each move, builds a web page in the background and only when the page changes, keeps Eloquence running,
skips repeated announcements, and loads PDF reading, OCR and AI only when you use them. One lesson was new for
Kasa and is now in: when you move quickly, speech still waiting for an item you have already left is dropped,
so only the item you stop on is read. "Kasa ready", answers to your keys, messages and alerts are kept.

## Scanned pages and pictures full of words (0.32.0)

When Word opens a scanned PDF, every page is a picture: Word reports only a word or two for the whole page.
Kasa now reads the words in such pictures as text, line after line, as NVDA and JAWS do with OCR, instead of
describing the picture ("an old page with writing"). It uses Windows' own text recognition, offline. Only the
part of the page showing on the screen can be read this way, so for a scanned PDF Kasa also tells you once:
"This PDF is made of scanned pages. To read every page, press Kasa plus Alt plus P."

Kasa+Alt+P now asks Word which file is open, so it finds a scanned PDF opened in Word wherever it is saved,
OneDrive included, and reads every page offline with "Page N of M" headings (H moves between pages).

## Kasa keys with Alt no longer open program menus (0.33.0)

Kasa keys that use Alt (Kasa+Alt+P, Kasa+Alt+S, Kasa+Alt+J and others) kept the letter but let Word see Alt
pressed and released alone, so Word opened its ribbon and Kasa read ribbon tabs you never asked for. Kasa now
sends a harmless unused key between, as NVDA does, so no menu opens. Kasa's own boxes do the same when they
come to the front.

## Scanned PDFs read again (0.33.0)

Kasa+Alt+P stopped at once on every PDF with a hidden Windows error. The PDF's name now reaches the reader
intact whatever letters it holds (&, brackets, any language), a file Windows refuses to open from its folder
is read from a private copy, and if anything still fails Kasa writes the real reason in its log.

## Speech no longer runs late (0.34.0)

Kasa's log showed Eloquence saying it was "still speaking" for 11 to 14 seconds after every phrase. Its
helper never read the message Windows sends when a sound has finished, so each phrase held up the next one
until Kasa's safety limit. That is why hints and the names of items you had already passed were spoken after
you stopped, and why "Kasa ready" came late. The helper now reads those messages, as NVDA's Eloquence driver
does, and the safety limit is shorter.

## Focus mode stays until Escape (0.34.0)

Once you press Enter on a text box (or Kasa+Space), Up and Down arrow, Enter, and the page moving focus (chat
pages move it to the last message when you press Up) keep you in focus mode. Escape or Kasa+Space returns to
browse mode; Tab out of the box also does, as in NVDA.

## Typing in text boxes, the way you asked (0.36.0)

* When focus lands in a text box by itself (a web page puts the cursor in its message box, or you press Tab
  into it), Kasa switches to focus mode at once and says "Focus mode", as NVDA does. Moving the browse cursor
  onto a box with the arrows or quick keys still needs Enter, so reading a page never starts typing by itself.
* While you are typing, Up, Down, Page Up and Page Down never take you out of the box, even when the website
  tries (chat pages jump to your last message when you press Up). Kasa puts the cursor straight back and says
  "Still in the text box. Escape leaves it." Escape is the way out; Tab also leaves on purpose.

## Eloquence ends phrases on time (0.35.0)

Each phrase now carries a marker at its end, and Eloquence tells Kasa the moment playback reaches it, as in
NVDA's Eloquence driver. Phrases that used to hold up speech for 9 to 14 seconds now end when the voice does.

## Hints wait their turn, and "blank" on empty lines (0.37.0)

* A usage hint ("Press Enter to open") now plays after the item has finished, never cutting it off.
* An empty line says "blank", as in NVDA and JAWS.
* When Kasa puts you back in your text box after Up or Down, it reads the line you are on, or "blank", not the
  box's name ("Type to Claude") and not the message the page jumped to.

## WhatsApp: copy, reply, calls and voice messages (0.38.0)

On a message in a chat:
* **Ctrl+C** copies the whole message, however long, without "For more options press Enter".
* **Enter** replies to it: Kasa chooses Reply for you and puts the cursor in the message box with the message
  quoted. Type and press Enter to send. **Shift+Enter** opens WhatsApp's own options for the message.

Anywhere in WhatsApp (three keys at most):
* **Kasa+Alt+A** answers an incoming call. **Kasa+Alt+E** ends the call, or declines an incoming one.
* **Kasa+Alt+Space** plays or pauses the voice message you are on.
* **Kasa+Alt+M** starts recording a voice message. **Kasa+Alt+Enter** sends it.

For safety the call keys only press call buttons, in call windows and call notifications: never "Leave
group", "Join group" or an invitation's "Accept".

## Mouse reading, like touch on a phone (0.39.0)

Kasa now reads what is under the mouse pointer as you move it, on by default. It speaks as soon as the pointer
pauses for a moment, and moving on cuts the old reading off, so you can sweep across the screen to explore it.
In documents and web pages it reads the line under the pointer. Password boxes say "protected". Kasa+Ctrl+M
turns mouse reading off and on.

## Steadier navigation in WhatsApp (0.39.0)

Moving into WhatsApp sometimes froze speech for about 5 seconds while Kasa looked for Windows groups and
dialog text in WhatsApp's web window, which has none. Kasa no longer looks there, and if any step of reading
an item takes longer than 0.3 seconds, the log now names the step.

## Web pages that change by themselves stay up to date (0.40.0)

Kasa reads a web page from a copy, as NVDA does. On pages that change by themselves (a chat after you send a
message, a reply streaming in, new posts) the copy went stale: you heard the old message and still found your
text in the box until you switched tabs. Now, when the page announces a change, or when you press Escape after
typing, Kasa reads the page again on your next key and keeps your place.

## Reactions, pictures and chat events (0.41.0)

* WhatsApp: when anyone reacts to a message in the open chat, you included, Kasa says it: "Reaction ❤️ 2 on your
  message: on my way". Changed and removed reactions are said too. Messages are never read twice because of
  a reaction.
* WhatsApp: pictures, stickers, GIFs and videos say who sent them, and any words sent with them ("Image from Ama,
  with the words: happy birthday"). When the sender is not named, "Sticker received".
* WhatsApp: what people do in a chat is said as it happens: "Kofi added Ama", "This message was deleted",
  pinned messages, group changes, people leaving or joining.
* Web pages and social media: after you press Like, a reaction or Follow, Kasa says what changed: "Like,
  pressed", or the button's new name ("Unlike").

## Buttons with no name get one (0.42.0)

Some buttons, such as some in the Access and Office ribbons, have no name, and Kasa said only "button". Kasa
now uses the button's tooltip, its older accessibility name, or a readable form of its internal id, as NVDA and
JAWS do. All of this is fetched in the same single request, so moving stays as quick as before.

## Settings, first run, unlocking and video scenes (0.43.0)

* **Kasa+Ctrl+S** opens Kasa settings: a list you move through with the arrows. Each line says a setting and
  its value; Enter changes it and you stay on that line; Escape closes. It holds: keyboard layout (desktop or
  laptop), start Kasa when you sign in, mouse reading, usage hints, picture descriptions, emoji, typing echo,
  notifications, WhatsApp Enter replies, typing when the cursor lands in a text box, speech after unlocking,
  updates and health summaries.
* **First run**, as in NVDA: Kasa asks which keyboard you use (desktop: Insert or CapsLock is the Kasa key;
  laptop: CapsLock) and whether to start by itself when you sign in.
* **After you unlock the computer**, Kasa restarts its speech and says "Kasa ready". Kasa starts by itself when
  you sign in. It cannot speak on the lock screen or the sign in screen itself yet: Windows only allows that for a
  signed screen reader installed in Program Files.
* **Kasa+Alt+D** describes the scene of the video you are watching (VLC, Media Player, YouTube or any player):
  who or what is there, what is happening, and any words on screen such as subtitles.
* **Office**: Excel cells are called cells (not rows), PowerPoint placeholders are called placeholders (not
  images), and the empty panes and Excel's hidden typing box are no longer read on every Tab, Enter or Escape.

## New since 0.56.44 (versions 0.56.77 to 0.57.9, December 2026)

### Keyboard profiles (0.57.9)
- Checked against NVDA 2026.3.3 and JAWS 2026. Kasa Classic gained Windows+Insert+X and Insert+Space C (clipboard),
  Insert+Shift+V, Alt+Windows+K, Insert+Space Shift+S and the touch cursor keys (Page Up, Page Down, Ctrl+Home,
  Ctrl+End). Every NVDA command with a key is in Kasa Navigator. See KEYBOARD_PROFILES.md.
- A notification pop-up that appears while you type no longer interrupts you or moves you out of the text box.

### WhatsApp
- **Long messages and Read more.** Kasa opens Read more for you and reads the whole message once, including
  messages that open in several steps (stories, channel posts), without starting again, without reading the time
  or button names ("Context menu", "React", "View channel") in the middle, and without reading pictures as
  "object replacement character". A message you opened before in the chat is read at once from memory.
- **Continue Reading, Kasa+Ctrl+Alt+R.** Goes on in a long message from the last sentence you heard (also when you
  press it while the message is being read), and in documents and browse mode where Say all stopped. Focus and the
  caret do not move.
- **Reading inside a message.** The review keys read a message by letter, word, line and paragraph from Kasa's
  copy; "Top of message" and "End of message" only at the real edge.
- **Arrows that get stuck.** When WhatsApp's own arrows stop moving between messages, Kasa moves you on. "End of
  messages" and "Top of loaded messages" are said only when Kasa has checked. Kasa+Ctrl+Alt+H restarts Kasa's
  WhatsApp helper at once; it also restarts by itself after 5, 15, 30 and 60 seconds.
- **Typing and notifications.** Notifications wait until you pause typing, as with NVDA and JAWS, and several are
  summarised. Holding Enter on a message replies once.

### Speech
- Every phrase is followed from request to sound; a voice that goes silent is restarted alone and the phrase said
  again only if you have not moved on; a stand-in voice is announced once. Kasa+Ctrl+K restarts speech.
- **Eloquence** plays at 22 kHz (clearer). Settings, Speech: sample rate, head size, inflection, roughness,
  breathiness, and language and accent, as in NVDA's IBMTTS driver.
- Speech recovers when headphones or sound cards change, and the first sound after a quiet period is protected.

### Updates and downloads
- When an update or a voice download fails, Kasa says why (firewall or filter, no connection, secure connection
  or clock, timeout, disk full, antivirus, damaged file) and suggests a problem report (Kasa+Ctrl+F12).
- New releases are for 64-bit Windows only.

## New in 0.44.0

### Search and address bar suggestions
When you type in the Start menu search, Chrome's or Edge's address bar, or any search box with suggestions, Kasa
now reads the suggestion the program picks for you, like NVDA: type "this" in Start and you hear "This PC";
type "c" in Chrome and you hear the site it suggests. Up and Down arrows move through the suggestions and each one
is read while you stay in the box.

### VirtualDJ
VirtualDJ draws its own screen, so no screen reader can read it directly. Kasa reads it through VirtualDJ's own
Network Control plugin (VirtualDJ Pro licence). In VirtualDJ open Settings, Extensions, Effects, Other, and
install Network Control. If you set a port or password there, press Kasa+K and choose VirtualDJ connection.

These keys work while VirtualDJ is in front:

| Key | What it does |
| --- | --- |
| Arrows, Tab, Page Up and Down | Move as usual; Kasa reads the track ("Asa, Jailer, 96 BPM") or the folder |
| Kasa+1 to Kasa+4 | Read a deck: playing or paused, track, BPM, pitch, time left, loop, headphones |
| Kasa+Alt+1, Kasa+Alt+2 | Time left on deck 1 or 2 |
| Kasa+Ctrl+1, Kasa+Ctrl+2 | Tempo and pitch of deck 1 or 2 |
| Kasa+B | Full details of the selected track: key, length, genre, folder |
| Kasa+X | Mixer: crossfader, master volume, which decks the audience hears |
| Kasa+E | Recording: on or off, and for how long |
| Kasa+J | List these keys |
| Kasa+Alt+K | Your VirtualDJ keyboard mappings: add, change or remove a key, with undo (works anywhere) |

Kasa only says values VirtualDJ really gives; if it cannot reach VirtualDJ it says so and tells you how to fix it.
Reading never changes what the audience hears. VirtualDJ's own settings windows are still drawn by VirtualDJ:
Kasa+Shift+R (AI recognition) can read them for you.
