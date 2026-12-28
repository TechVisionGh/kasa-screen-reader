# Kasa keyboard profiles: shortcut manifest and coverage

Generated from `src/kasa_sr/core/keyboard_profiles.py`. Do not edit by hand.

Kasa means the profile's screen reader key (Insert or Caps Lock, chosen with Kasa+Ctrl+Shift+K).

## References

- `jaws-hotkeys`: Freedom Scientific, JAWS Hotkeys (desktop and laptop tables), JAWS 2026
- `jaws-keystrokes`: Freedom Scientific, JAWS Keystrokes reference, JAWS 2026
- `jaws-web`: Freedom Scientific, JAWS Navigation Quick Keys, JAWS 2026
- `nvda-quickref`: NV Access, NVDA Commands Quick Reference, NVDA 2026.3.2
- `nvda-userguide`: NV Access, NVDA 2026.3.2 user guide, key command tables
- `kasa`: Kasa's own features, kept in every profile

## Coverage

| Profile | Layout | Implemented | App owned | Alternative key | Needs capability | Product specific |
| --- | --- | --- | --- | --- | --- | --- |
| Kasa Classic | Desktop | 192 | 18 | 3 | 1 | 9 |
| Kasa Classic | Laptop | 198 | 12 | 3 | 1 | 9 |
| Kasa Navigator | Desktop | 179 | 16 | 0 | 0 | 6 |
| Kasa Navigator | Laptop | 180 | 16 | 0 | 0 | 6 |

## Kasa Classic, Desktop layout

| Keys | What it does | Where | Repeat | Source | Status |
| --- | --- | --- | --- | --- | --- |
| Kasa+Down | Read continuously from here until you press a key. | anywhere | - | jaws-hotkeys: Reading | implemented |
| Kasa+T | Say the title of the window in front. | anywhere | - | jaws-hotkeys: General | implemented |
| Kasa+Tab | Say the item you are on, with its prompt and value. | anywhere | - | jaws-hotkeys: General | implemented |
| Kasa+1 | Keyboard help on or off: keys say what they do instead of doing it. | anywhere | - | jaws-hotkeys: General | implemented |
| Kasa+Space, then J | Read the list of Kasa commands. | layer | - | jaws-hotkeys: Layered commands | implemented |
| Kasa+2 | Cycle typing echo: characters, words, both or off. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+3 | Send the next key straight to the program. | anywhere | - | jaws-hotkeys: General | implemented |
| Kasa+Space, then H | Speech history: what Kasa said recently. | layer | - | jaws-hotkeys: Layered commands | implemented |
| Kasa+Space, then O, then W | Read the words in the window in front with text recognition. | layer | - | jaws-hotkeys: Layered commands (OCR) | implemented |
| NumpadPlus | Follow Windows focus again (leave the review cursor). | anywhere except while typing in a text box | - | jaws-hotkeys: Cursors | implemented |
| NumpadMinus | Review cursor: explore the screen without moving focus. | anywhere except while typing in a text box | - | jaws-hotkeys: Cursors | implemented |
| Kasa+Z | Virtual cursor on or off: browse the page, or type in it. | web page | - | jaws-web: Web: virtual cursor | implemented |
| Kasa+F6 | List the page's headings. | web page | - | jaws-web: Web: lists | implemented |
| Kasa+F7 | List the page's links. | web page | - | jaws-web: Web: lists | implemented |
| Kasa+Ctrl+F | Find text on this web page (not the browser's own find). | web page | - | jaws-web: Web: find | implemented |
| Kasa+F3 | List virtual page features, or continue a search outside browse mode. | web page | - | jaws-web: Web: find | implemented |
| Kasa+Ctrl+Alt+W | WhatsApp: read the newest message. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+Alt+Shift+W | WhatsApp: move focus to the newest message. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+Shift+A | Call Kasa Assistant. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+P | Save or remove this program's own settings: rate, punctuation, volume, voice, typing echo, ducking. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+Shift+L | Live regions: read all page announcements, only urgent ones, or none. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+Shift+G | Web pointer drag: mark a visible item, then choose a verified destination; Escape cancels. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+O | Magnifier on or off (Windows Magnifier). | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+= | Magnifier: zoom in. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+- | Magnifier: zoom out. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+Shift+I | Magnifier: next colour filter. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+Shift+O | Magnifier: overview of the whole screen. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+Shift+Left | Magnifier: pan left. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+Shift+Right | Magnifier: pan right. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+Shift+Up | Magnifier: pan up. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+Shift+Down | Magnifier: pan down. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+M | Bring the magnifier and braille to where Kasa is reading. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+Alt+B | Connect a braille display you have just turned on or plugged in. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+PageDown | Remote help: get help from someone, help someone, or end the session. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+PageUp | Remote help: control the other computer (Kasa key and F11 comes back). | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Shift+F10 | Native selection mode: select on the web page itself, so Ctrl+C copies with formatting. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+Alt+M | Equation on a page: navigate its exposed mathematical structure. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+K | Kasa menu: settings, tools, help, restart speech and exit. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+Shift+S | Sound split: Kasa in one ear and other programs in the other, or off. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Space, then C | Clipboard text in the review viewer. | anywhere | - | jaws-hotkeys: Layered commands | implemented |
| Kasa+Space, then T | Open the table navigation layer. | anywhere | - | jaws-hotkeys: Tables | implemented |
| Kasa+Shift+Down | Read selected text. | anywhere | - | jaws-hotkeys: Reading | implemented |
| Kasa+8 | Open Kasa settings (requested Kasa shortcut). | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+8 | Click the left mouse button (alternate Kasa shortcut). | anywhere | - | kasa: Kasa features | implemented |
| Kasa+F2 | Open Kasa settings and tools. | anywhere | - | jaws-hotkeys: General | implemented |
| Alt+Left | Back a page: Windows or the program handles this key; Kasa lets it through. | web page | - | jaws-keystrokes: Web | app owned |
| Alt+Right | Forward a page: Windows or the program handles this key; Kasa lets it through. | web page | - | jaws-keystrokes: Web | app owned |
| Kasa+A | Read address bar. | web page | - | jaws-keystrokes: Web | implemented |
| Tab | Next or prior link: Windows or the program handles this key; Kasa lets it through. | web page | - | jaws-keystrokes: Web | app owned |
| Enter | Activate the item you are on. | web page | - | jaws-keystrokes: Web | implemented |
| Kasa+F9 | List frames. | web page | - | jaws-keystrokes: Web | implemented |
| 1, then to, then 6 | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Web | implemented |
| F3 | Find next and previous: Windows or the program handles this key; Kasa lets it through. | web page | - | jaws-keystrokes: Web | app owned |
| Kasa+Ctrl+Tab | Type your own name for the control in focus. | web page | - | jaws-keystrokes: Web | implemented |
| Ctrl+Win+= | ARIA drag and drop: use Kasa+Ctrl+Shift+G (verified visible pointer drag, not every ARIA implementation). This Windows key is not taken. | web page | - | jaws-keystrokes: Web | alternative key |
| Ctrl+Win+- | Live region filter: use Kasa+Ctrl+Shift+L. This Windows key is not taken. | web page | - | jaws-keystrokes: Web | alternative key |
| Kasa+Space, then X | Flexible Web wizard: This belongs to the other screen reader itself; Kasa has no such tool. | web page | - | jaws-keystrokes: Web | product specific |
| Kasa+X | Smart navigation: how much of a row on a page is read as one line. | web page | - | jaws-keystrokes: Web | implemented |
| Ctrl+T | New tab, tabs, close tab (CTRL+T, CTRL+TAB, CTRL+W, CTRL+1 to 9): Windows or the program handles this key; Kasa lets it through. | anywhere | - | jaws-keystrokes: Tabs | app owned |
| A | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| B | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| C | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| D | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| E | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| F | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| G | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| H | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| I | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| J | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| K | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| L | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| M | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| N | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| O | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| P | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| Q | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| R | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| S | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| T | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| U | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| V | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| X | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| Z | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| ' | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| - | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| / | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| ; | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| Shift+. | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| Shift+, | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| Kasa+F5 | List the page's form fields. | web page | - | jaws-keystrokes: Forms | implemented |
| Kasa+Ctrl+Home | First form field. | web page | - | jaws-keystrokes: Forms | implemented |
| Kasa+Ctrl+End | Last form field. | web page | - | jaws-keystrokes: Forms | implemented |
| Kasa+Ctrl+A | List radio buttons. | web page | - | jaws-keystrokes: Forms | implemented |
| Kasa+Ctrl+B | List the page's buttons. | web page | - | jaws-keystrokes: Forms | implemented |
| Kasa+Ctrl+C | List combo boxes. | web page | - | jaws-keystrokes: Forms | implemented |
| Kasa+Ctrl+E | List edit boxes. | web page | - | jaws-keystrokes: Forms | implemented |
| Kasa+Ctrl+X | List check boxes. | web page | - | jaws-keystrokes: Forms | implemented |
| Kasa+Space, then T, then ? | Table layer help: Classic table command (in browser tables or table layer help). | tables | - | jaws-keystrokes: Tables | implemented |
| F8 | Select table: Classic table command (in browser tables or table layer help). | tables | - | jaws-keystrokes: Tables | implemented |
| Alt+Win+Down | Next or prior row: Classic table command (in browser tables or table layer help). | tables | - | jaws-keystrokes: Tables | implemented |
| Win+, | Read row: Classic table command (in browser tables or table layer help). | tables | - | jaws-keystrokes: Tables | implemented |
| Alt+Win+Right | Next or prior column: Classic table command (in browser tables or table layer help). | tables | - | jaws-keystrokes: Tables | implemented |
| Win+. | Read column: Classic table command (in browser tables or table layer help). | tables | - | jaws-keystrokes: Tables | implemented |
| ALT+CTRL+ARROWS | Move between table cells. | tables | - | jaws-keystrokes: Tables | implemented |
| Ctrl+Win+J | Jump to cell: Classic table command (in browser tables or table layer help). | tables | - | jaws-keystrokes: Tables | implemented |
| Ctrl+Shift+Win+J | Return to previous cell: Classic table command (in browser tables or table layer help). | tables | - | jaws-keystrokes: Tables | implemented |
| Ctrl+Win+K | Browse mode letter: move to the next element of this kind (Shift: previous). | anywhere | - | jaws-keystrokes: PlaceMarkers | implemented |
| Ctrl+Shift+K | Browse mode letter: move to the next element of this kind (Shift: previous). | anywhere | - | jaws-keystrokes: PlaceMarkers | implemented |
| 7, then to, then 0 | Browse mode letter: move to the next element of this kind (Shift: previous). | anywhere | - | jaws-keystrokes: PlaceMarkers | implemented |
| Kasa+Space, then M | Select from PlaceMarker. | anywhere | - | jaws-keystrokes: PlaceMarkers | implemented |
| Alt+Win+K | In browse mode: go back to the temporary PlaceMarker set with Ctrl+Windows+K. | anywhere | - | jaws-keystrokes: PlaceMarkers | implemented |
| Kasa+Shift+F1 | Display element. | web page | - | jaws-keystrokes: Elements | implemented |
| Kasa+Ctrl+Shift+F1 | Element details. | web page | - | jaws-keystrokes: Elements | implemented |
| Kasa+Ctrl+Enter | Move the mouse over the current visible mouse-over element without clicking. | web page | - | jaws-keystrokes: Elements | implemented |
| Numpad5 | Read the current letter (twice: phonetic, as in alpha). | anywhere | - | jaws-keystrokes: Reading | implemented |
| Left | Prior character: Windows moves the caret and Kasa reads where it lands. | anywhere | - | jaws-keystrokes: Reading | app owned |
| Right | Next character: Windows moves the caret and Kasa reads where it lands. | anywhere | - | jaws-keystrokes: Reading | app owned |
| Kasa+Numpad5 | Read the current word (twice: spell it). | anywhere | - | jaws-keystrokes: Reading | implemented |
| Kasa+Left | Prior word. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Kasa+Right | Next word. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Kasa+Up | Read the current line (twice: spell it). | anywhere | - | jaws-keystrokes: Reading | implemented |
| Up | Prior line: Windows moves the caret and Kasa reads where it lands. | anywhere | - | jaws-keystrokes: Reading | app owned |
| Down | Next line: Windows moves the caret and Kasa reads where it lands. | anywhere | - | jaws-keystrokes: Reading | app owned |
| Alt+Numpad5 | Say sentence. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Alt+NumpadMinus | Prior sentence. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Alt+NumpadPlus | Next sentence. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Ctrl+Numpad5 | Say paragraph. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Ctrl+Up | Prior paragraph: Windows moves the caret and Kasa reads where it lands. | anywhere | - | jaws-keystrokes: Reading | app owned |
| Ctrl+Down | Next paragraph: Windows moves the caret and Kasa reads where it lands. | anywhere | - | jaws-keystrokes: Reading | app owned |
| Kasa+Home | Say to cursor. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Kasa+PageUp | Say from cursor. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Kasa+5 | Say colour. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Ctrl+Alt+PageUp | Voice rate up for now. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Ctrl+Alt+PageDown | Voice rate down for now. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Ctrl+Alt+Win+PageUp | Voice rate up, kept. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Ctrl+Alt+Win+PageDown | Voice rate down, kept. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Kasa+Ctrl+Down | Read the opening line of each paragraph and headings in browse mode. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Kasa+Ctrl+Shift+Down | Skim reading preferences: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | jaws-keystrokes: Reading | product specific |
| Kasa+Space, then S | Speech mode. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Kasa+Space, then Shift+S | Speech on demand or mute. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Ctrl | Stop speech. | anywhere | - | jaws-keystrokes: Informational | implemented |
| Kasa+F | Report the formatting where the cursor is. | anywhere | - | jaws-keystrokes: Informational | implemented |
| Kasa+Shift+F3 | Find the previous match. | anywhere | - | jaws-keystrokes: Informational | implemented |
| Kasa+End | Top line of window. | anywhere | - | jaws-keystrokes: Informational | implemented |
| Kasa+PageDown | Bottom line of window. | anywhere | - | jaws-keystrokes: Informational | implemented |
| Kasa+Ctrl+V | Version of the program in front (press twice quickly for Kasa's own version). | anywhere | - | jaws-keystrokes: Informational | implemented |
|  | Kasa version: this reference key is not taken. | anywhere | - | jaws-keystrokes: Informational | needs capability |
| Shift+NumpadPlus | Touch-style keyboard review in the current window. | anywhere | - | jaws-keystrokes: Cursors | implemented |
| Kasa+NumpadPlus | PC cursor to JAWS cursor. | anywhere | - | jaws-keystrokes: Cursors | implemented |
| Kasa+NumpadMinus | JAWS cursor to PC cursor. | anywhere | - | jaws-keystrokes: Cursors | implemented |
| NumpadSlash | Click the left mouse button where the pointer is. | anywhere | - | jaws-keystrokes: Cursors | implemented |
| NumpadStar | Click the right mouse button where the pointer is. | anywhere | - | jaws-keystrokes: Cursors | implemented |
| Kasa+NumpadSlash | Left mouse button lock. | anywhere | - | jaws-keystrokes: Cursors | implemented |
| Kasa+NumpadStar | Right mouse button lock. | anywhere | - | jaws-keystrokes: Cursors | implemented |
| Alt+Delete | Say active cursor. | anywhere | - | jaws-keystrokes: Cursors | implemented |
| Kasa+Ctrl+Shift+C | Say cursor type. | anywhere | - | jaws-keystrokes: Cursors | implemented |
| Kasa+Ctrl+NumpadSlash | Drag and drop. | anywhere | - | jaws-keystrokes: Cursors | implemented |
| Kasa+R | Toggle Classic review cursor restriction to the current window. | anywhere | - | jaws-keystrokes: Cursors | implemented |
| Kasa+E | Default button. | anywhere | - | jaws-keystrokes: Dialogs | implemented |
| Kasa+B | Read the window from the top: a page from its start, a dialog's text. | anywhere | - | jaws-keystrokes: Dialogs | implemented |
| Kasa+C | Read the current word (twice: spell it). | anywhere | - | jaws-keystrokes: Dialogs | implemented |
| Shift+Numpad5 | Control hot key. | anywhere | - | jaws-keystrokes: Dialogs | implemented |
| Alt+Down | Open or close combo box: Windows or the program handles this key; Kasa lets it through. | anywhere | - | jaws-keystrokes: Dialogs | app owned |
| Kasa+F1 | Kasa Academy: courses with practice Kasa checks, typing drills and questions, from where you left off. | anywhere | - | jaws-keystrokes: Help | implemented |
| Kasa+H | Read the list of Kasa commands and their keys (arrow through it, type a letter to jump). | anywhere | - | jaws-keystrokes: Help | implemented |
| Kasa+W | Windows key help. | anywhere | - | jaws-keystrokes: Help | implemented |
| Kasa+J | Kasa menu: settings, tools, help, restart speech and exit. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Escape | Build the page view again, to catch what changed. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+6 | Kasa settings, straight away (also in the Kasa menu). | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Shift+B | Battery and network status. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+V | Kasa settings, straight away (also in the Kasa menu). | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+F4 | Turn Kasa off (press twice to confirm). | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+F10 | Window list. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+F11 | System tray icons. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+F12 | System time. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+G | Type your own name for the control in focus. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Ctrl+G | AI: describe the focused item, image or window. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Alt+W | Read the words in the window or item you are on. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Alt+Shift+W | Virtualize control. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Shift+V | Virtualize current control (JAWS 2026 key). | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Alt+S | Select scheme: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | jaws-keystrokes: Miscellaneous | product specific |
| Ctrl+Win+L | Select language: use Kasa+Ctrl+Alt+L. This Windows key is not taken. | anywhere | - | jaws-keystrokes: Miscellaneous | alternative key |
| Kasa+Ctrl+S | Choose any voice of the current synthesizer. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Ctrl+1 | List view: read column 1 of the item you are on. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Ctrl+2 | List view: read column 2 of the item you are on. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Ctrl+3 | List view: read column 3 of the item you are on. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Ctrl+4 | List view: read column 4 of the item you are on. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Ctrl+5 | List view: read column 5 of the item you are on. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Ctrl+6 | List view: read column 6 of the item you are on. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Ctrl+7 | List view: read column 7 of the item you are on. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Ctrl+8 | List view: read column 8 of the item you are on. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Ctrl+9 | List view: read column 9 of the item you are on. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Ctrl+0 | List view: read column 10 of the item you are on. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Win+C | Copy to FSClipboard: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | jaws-keystrokes: Miscellaneous | product specific |
| Kasa+Win+X | Say the text on the clipboard. | anywhere | - | jaws-keystrokes: Editing | implemented |
| Kasa+Space, then D | Audio ducking: lower other sounds while Kasa speaks, always, or off. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Space, then Z | Default mode: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | jaws-keystrokes: Miscellaneous | product specific |
| Kasa+Space, then F11 | Screen curtain: black out the screen for privacy; Kasa still reads it. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Ctrl+Shift+[ | Frame corners and window: This belongs to the other screen reader itself; Kasa has no such tool. | web page | - | jaws-keystrokes: Frames | product specific |
| Kasa+Alt+T | Tandem session keys: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | jaws-keystrokes: Tandem | product specific |
| Kasa+Space, then R | Research It: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | jaws-keystrokes: Research It | product specific |
| Kasa+Win+R | Primary lookup: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | jaws-keystrokes: Research It | product specific |
| Kasa+Space, then O, then A | Document Reader: camera, handwriting, Word, PDF and saved images. | anywhere | - | jaws-keystrokes: OCR | implemented |
| Kasa+Space, then O, then F | Document Reader: camera, handwriting, Word, PDF and saved images. | anywhere | - | jaws-keystrokes: OCR | implemented |
| Kasa+Space, then O, then R | Recognize the text of the selected picture file and open it in Word. | anywhere | - | jaws-keystrokes: OCR | implemented |
| Kasa+Space, then O, then D | Read the PDF in front, every page, with text recognition. | anywhere | - | jaws-keystrokes: OCR | implemented |
| Kasa+Space, then O, then S | Recognize text on all monitors locally, without clicking. | anywhere | - | jaws-keystrokes: OCR | implemented |
| Kasa+Space, then O, then C | Recognize the focused control locally, without clicking. | anywhere | - | jaws-keystrokes: OCR | implemented |
| Kasa+Space, then O, then Q | Cancel local screen or PDF recognition and discard late results. | anywhere | - | jaws-keystrokes: OCR | implemented |
| Kasa+Space, then P, then A | Take a picture with the camera and describe it. | anywhere | - | jaws-keystrokes: Picture Smart | implemented |
| Kasa+Space, then P, then F | Describe the picture file selected in File Explorer. | anywhere | - | jaws-keystrokes: Picture Smart | implemented |
| Kasa+Space, then P, then B | Clipboard image. | anywhere | - | jaws-keystrokes: Picture Smart | implemented |
| Kasa+Space, then P, then C | AI: describe the focused item, image or window. | anywhere | - | jaws-keystrokes: Picture Smart | implemented |
| Kasa+Space, then E, then O | Mouse reading: what is under the pointer is read as it moves (on/off). | anywhere | - | jaws-keystrokes: Mouse echo | implemented |
| Kasa+Space, then E, then C | Cycle the mouse echo between character, word, line and paragraph. | anywhere | - | jaws-keystrokes: Mouse echo | implemented |
| PageUp | In touch-style review: Left and Right move by object or by the type chosen with Page Up and Page Down; Ctrl+Home and Ctrl+End go to the first and last object; Up and Down go to parent and child. | anywhere | - | jaws-keystrokes: Touch cursor | implemented |
| Ctrl+Home | In touch-style review: Left and Right move by object or by the type chosen with Page Up and Page Down; Ctrl+Home and Ctrl+End go to the first and last object; Up and Down go to parent and child. | anywhere | - | jaws-keystrokes: Touch cursor | implemented |
| WINDOWS | Start, Action Center, Explorer, Settings, Run, search, taskbar (WINDOWS+key): Windows or the program handles this key; Kasa lets it through. | anywhere | - | jaws-keystrokes: Windows | app owned |
| Alt+Tab | Switch applications, quit application: Windows or the program handles this key; Kasa lets it through. | anywhere | - | jaws-keystrokes: Windows | app owned |
| Alt | Menus, context menu, child windows: Windows or the program handles this key; Kasa lets it through. | anywhere | - | jaws-keystrokes: Windows | app owned |
| ARROWS | Text moves: characters, words, lines, pages: Windows or the program handles this key; Kasa lets it through. | anywhere | - | jaws-keystrokes: Windows | app owned |
| Ctrl+C | Editing: copy, cut, paste, undo, delete, select: Windows or the program handles this key; Kasa lets it through. | anywhere | - | jaws-keystrokes: Windows | app owned |
| F2 | File Explorer: delete, rename, properties, refresh, panes, up: Windows or the program handles this key; Kasa lets it through. | anywhere | - | jaws-keystrokes: Windows | app owned |

## Kasa Classic, Laptop layout

| Keys | What it does | Where | Repeat | Source | Status |
| --- | --- | --- | --- | --- | --- |
| Kasa+A | Read continuously from here until you press a key. | anywhere | - | jaws-hotkeys: Reading | implemented |
| Kasa+T | Say the title of the window in front. | anywhere | - | jaws-hotkeys: General | implemented |
| Kasa+Tab | Say the item you are on, with its prompt and value. | anywhere | - | jaws-hotkeys: General | implemented |
| Kasa+1 | Keyboard help on or off: keys say what they do instead of doing it. | anywhere | - | jaws-hotkeys: General | implemented |
| Escape | Leave forms mode when editing a web field; otherwise Escape remains native. | web page | - | jaws-hotkeys: Forms | implemented |
| Kasa+Space, then J | Read the list of Kasa commands. | layer | - | jaws-hotkeys: Layered commands | implemented |
| Kasa+2 | Cycle typing echo: characters, words, both or off. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+3 | Send the next key straight to the program. | anywhere | - | jaws-hotkeys: General | implemented |
| Kasa+Space, then H | Speech history: what Kasa said recently. | layer | - | jaws-hotkeys: Layered commands | implemented |
| Kasa+Space, then O, then W | Read the words in the window in front with text recognition. | layer | - | jaws-hotkeys: Layered commands (OCR) | implemented |
| Kasa+; | Follow Windows focus again (leave the review cursor). | anywhere | - | jaws-hotkeys: Cursors | implemented |
| Kasa+P | Review cursor: explore the screen without moving focus. | anywhere | - | jaws-hotkeys: Cursors | implemented |
| Kasa+Z | Virtual cursor on or off: browse the page, or type in it. | web page | - | jaws-web: Web: virtual cursor | implemented |
| Kasa+F6 | List the page's headings. | web page | - | jaws-web: Web: lists | implemented |
| Kasa+F7 | List the page's links. | web page | - | jaws-web: Web: lists | implemented |
| Kasa+Ctrl+F | Find text on this web page (not the browser's own find). | web page | - | jaws-web: Web: find | implemented |
| Kasa+F3 | List virtual page features, or continue a search outside browse mode. | web page | - | jaws-web: Web: find | implemented |
| Kasa+Shift+A | Read selected text (alternate laptop key). | anywhere | - | jaws-hotkeys: Reading | implemented |
| Kasa+Shift+Y | Review the top line (alternate laptop key). | anywhere | - | jaws-hotkeys: Reading | implemented |
| Kasa+Shift+N | Review the bottom line (alternate laptop key). | anywhere | - | jaws-hotkeys: Reading | implemented |
| Kasa+Ctrl+Alt+W | WhatsApp: read the newest message. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+Alt+Shift+W | WhatsApp: move focus to the newest message. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+Shift+A | Call Kasa Assistant. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+P | Save or remove this program's own settings: rate, punctuation, volume, voice, typing echo, ducking. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+Shift+L | Live regions: read all page announcements, only urgent ones, or none. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+Shift+G | Web pointer drag: mark a visible item, then choose a verified destination; Escape cancels. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+O | Magnifier on or off (Windows Magnifier). | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+= | Magnifier: zoom in. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+- | Magnifier: zoom out. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+Shift+I | Magnifier: next colour filter. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+Shift+O | Magnifier: overview of the whole screen. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+Shift+Left | Magnifier: pan left. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+Shift+Right | Magnifier: pan right. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+Shift+Up | Magnifier: pan up. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+Shift+Down | Magnifier: pan down. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+Alt+B | Connect a braille display you have just turned on or plugged in. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+PageDown | Remote help: get help from someone, help someone, or end the session. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+PageUp | Remote help: control the other computer (Kasa key and F11 comes back). | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Shift+F10 | Native selection mode: select on the web page itself, so Ctrl+C copies with formatting. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+Alt+M | Equation on a page: navigate its exposed mathematical structure. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+Shift+S | Sound split: Kasa in one ear and other programs in the other, or off. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Space, then C | Clipboard text in the review viewer. | anywhere | - | jaws-hotkeys: Layered commands | implemented |
| Kasa+Space, then T | Open the table navigation layer. | anywhere | - | jaws-hotkeys: Tables | implemented |
| Kasa+Shift+Down | Read selected text. | anywhere | - | jaws-hotkeys: Reading | implemented |
| Kasa+8 | Open Kasa settings (requested Kasa shortcut). | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+8 | Click the left mouse button (alternate Kasa shortcut). | anywhere | - | kasa: Kasa features | implemented |
| Kasa+F2 | Open Kasa settings and tools. | anywhere | - | jaws-hotkeys: General | implemented |
| Alt+Left | Back a page: Windows or the program handles this key; Kasa lets it through. | web page | - | jaws-keystrokes: Web | app owned |
| Alt+Right | Forward a page: Windows or the program handles this key; Kasa lets it through. | web page | - | jaws-keystrokes: Web | app owned |
| Tab | Next or prior link: Windows or the program handles this key; Kasa lets it through. | web page | - | jaws-keystrokes: Web | app owned |
| Enter | Activate the item you are on. | web page | - | jaws-keystrokes: Web | implemented |
| Kasa+F9 | List frames. | web page | - | jaws-keystrokes: Web | implemented |
| 1, then to, then 6 | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Web | implemented |
| F3 | Find next and previous: Windows or the program handles this key; Kasa lets it through. | web page | - | jaws-keystrokes: Web | app owned |
| Kasa+Ctrl+Tab | Type your own name for the control in focus. | web page | - | jaws-keystrokes: Web | implemented |
| Ctrl+Win+= | ARIA drag and drop: use Kasa+Ctrl+Shift+G (verified visible pointer drag, not every ARIA implementation). This Windows key is not taken. | web page | - | jaws-keystrokes: Web | alternative key |
| Ctrl+Win+- | Live region filter: use Kasa+Ctrl+Shift+L. This Windows key is not taken. | web page | - | jaws-keystrokes: Web | alternative key |
| Kasa+Space, then X | Flexible Web wizard: This belongs to the other screen reader itself; Kasa has no such tool. | web page | - | jaws-keystrokes: Web | product specific |
| Kasa+X | Smart navigation: how much of a row on a page is read as one line. | web page | - | jaws-keystrokes: Web | implemented |
| Ctrl+T | New tab, tabs, close tab (CTRL+T, CTRL+TAB, CTRL+W, CTRL+1 to 9): Windows or the program handles this key; Kasa lets it through. | anywhere | - | jaws-keystrokes: Tabs | app owned |
| A | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| B | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| C | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| D | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| E | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| F | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| G | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| H | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| I | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| J | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| K | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| L | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| M | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| N | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| O | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| P | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| Q | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| R | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| S | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| T | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| U | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| V | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| X | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| Z | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| ' | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| - | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| / | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| ; | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| Shift+. | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| Shift+, | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| Kasa+F5 | List the page's form fields. | web page | - | jaws-keystrokes: Forms | implemented |
| Kasa+Ctrl+Home | First form field. | web page | - | jaws-keystrokes: Forms | implemented |
| Kasa+Ctrl+End | Last form field. | web page | - | jaws-keystrokes: Forms | implemented |
| Kasa+Ctrl+A | List radio buttons. | web page | - | jaws-keystrokes: Forms | implemented |
| Kasa+Ctrl+B | List the page's buttons. | web page | - | jaws-keystrokes: Forms | implemented |
| Kasa+Ctrl+C | List combo boxes. | web page | - | jaws-keystrokes: Forms | implemented |
| Kasa+Ctrl+E | List edit boxes. | web page | - | jaws-keystrokes: Forms | implemented |
| Kasa+Ctrl+X | List check boxes. | web page | - | jaws-keystrokes: Forms | implemented |
| Kasa+Space, then T, then ? | Table layer help: Classic table command (in browser tables or table layer help). | tables | - | jaws-keystrokes: Tables | implemented |
| F8 | Select table: Classic table command (in browser tables or table layer help). | tables | - | jaws-keystrokes: Tables | implemented |
| Alt+Win+Down | Next or prior row: Classic table command (in browser tables or table layer help). | tables | - | jaws-keystrokes: Tables | implemented |
| Win+, | Read row: Classic table command (in browser tables or table layer help). | tables | - | jaws-keystrokes: Tables | implemented |
| Alt+Win+Right | Next or prior column: Classic table command (in browser tables or table layer help). | tables | - | jaws-keystrokes: Tables | implemented |
| Win+. | Read column: Classic table command (in browser tables or table layer help). | tables | - | jaws-keystrokes: Tables | implemented |
| ALT+CTRL+ARROWS | Move between table cells. | tables | - | jaws-keystrokes: Tables | implemented |
| Ctrl+Win+J | Jump to cell: Classic table command (in browser tables or table layer help). | tables | - | jaws-keystrokes: Tables | implemented |
| Ctrl+Shift+Win+J | Return to previous cell: Classic table command (in browser tables or table layer help). | tables | - | jaws-keystrokes: Tables | implemented |
| Ctrl+Win+K | Browse mode letter: move to the next element of this kind (Shift: previous). | anywhere | - | jaws-keystrokes: PlaceMarkers | implemented |
| Ctrl+Shift+K | Browse mode letter: move to the next element of this kind (Shift: previous). | anywhere | - | jaws-keystrokes: PlaceMarkers | implemented |
| 7, then to, then 0 | Browse mode letter: move to the next element of this kind (Shift: previous). | anywhere | - | jaws-keystrokes: PlaceMarkers | implemented |
| Kasa+Space, then M | Select from PlaceMarker. | anywhere | - | jaws-keystrokes: PlaceMarkers | implemented |
| Alt+Win+K | In browse mode: go back to the temporary PlaceMarker set with Ctrl+Windows+K. | anywhere | - | jaws-keystrokes: PlaceMarkers | implemented |
| Kasa+Shift+F1 | Display element. | web page | - | jaws-keystrokes: Elements | implemented |
| Kasa+Ctrl+Shift+F1 | Element details. | web page | - | jaws-keystrokes: Elements | implemented |
| Kasa+Ctrl+Enter | Move the mouse over the current visible mouse-over element without clicking. | web page | - | jaws-keystrokes: Elements | implemented |
| Kasa+, | Read the current letter (twice: phonetic, as in alpha). | anywhere | - | jaws-keystrokes: Reading | implemented |
| Kasa+M | Prior character. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Kasa+. | Next character. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Kasa+K | Read the current word (twice: spell it). | anywhere | - | jaws-keystrokes: Reading | implemented |
| Kasa+J | Prior word. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Kasa+L | Next word. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Kasa+I | Read the current line (twice: spell it). | anywhere | - | jaws-keystrokes: Reading | implemented |
| Kasa+U | Prior line. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Kasa+O | Next line. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Kasa+H | Say sentence. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Kasa+Y | Prior sentence. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Kasa+N | Next sentence. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Kasa+Ctrl+I | Say paragraph. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Kasa+Ctrl+U | Prior paragraph. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Kasa+Ctrl+O | Next paragraph. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Kasa+Shift+J | Say to cursor. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Kasa+Shift+L | Say from cursor. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Left | During say all on a page: Left and Right go back or forward a paragraph, Up and Down make the voice faster or slower; reading carries on. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Kasa+5 | Say colour. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Ctrl+Alt+PageUp | Voice rate up for now. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Ctrl+Alt+PageDown | Voice rate down for now. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Ctrl+Alt+Win+PageUp | Voice rate up, kept. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Ctrl+Alt+Win+PageDown | Voice rate down, kept. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Kasa+Ctrl+Down | Read the opening line of each paragraph and headings in browse mode. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Kasa+Ctrl+Shift+Down | Skim reading preferences: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | jaws-keystrokes: Reading | product specific |
| Kasa+Space, then S | Speech mode. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Kasa+Space, then Shift+S | Speech on demand or mute. | anywhere | - | jaws-keystrokes: Reading | implemented |
| Ctrl | Stop speech. | anywhere | - | jaws-keystrokes: Informational | implemented |
| Kasa+F | Report the formatting where the cursor is. | anywhere | - | jaws-keystrokes: Informational | implemented |
| Kasa+Shift+F3 | Find the previous match. | anywhere | - | jaws-keystrokes: Informational | implemented |
| Kasa+End | Top line of window. | anywhere | - | jaws-keystrokes: Informational | implemented |
| Kasa+PageDown | Bottom line of window. | anywhere | - | jaws-keystrokes: Informational | implemented |
| Kasa+Ctrl+V | Version of the program in front (press twice quickly for Kasa's own version). | anywhere | - | jaws-keystrokes: Informational | implemented |
|  | Kasa version: this reference key is not taken. | anywhere | - | jaws-keystrokes: Informational | needs capability |
| Kasa+Shift+; | Touch-style keyboard review in the current window. | anywhere | - | jaws-keystrokes: Cursors | implemented |
| Kasa+' | PC cursor to JAWS cursor. | anywhere | - | jaws-keystrokes: Cursors | implemented |
| Kasa+[ | JAWS cursor to PC cursor. | anywhere | - | jaws-keystrokes: Cursors | implemented |
| Kasa+9 | Click the right mouse button where the pointer is. | anywhere | - | jaws-keystrokes: Cursors | implemented |
| Ctrl+Win+8 | Left mouse button lock. | anywhere | - | jaws-keystrokes: Cursors | implemented |
| Ctrl+Win+9 | Right mouse button lock. | anywhere | - | jaws-keystrokes: Cursors | implemented |
| Alt+Delete | Say active cursor. | anywhere | - | jaws-keystrokes: Cursors | implemented |
| Kasa+Ctrl+Shift+C | Say cursor type. | anywhere | - | jaws-keystrokes: Cursors | implemented |
| Kasa+Ctrl+8 | Drag and drop. | anywhere | - | jaws-keystrokes: Cursors | implemented |
| Kasa+R | Toggle Classic review cursor restriction to the current window. | anywhere | - | jaws-keystrokes: Cursors | implemented |
| Kasa+E | Default button. | anywhere | - | jaws-keystrokes: Dialogs | implemented |
| Kasa+B | Read the window from the top: a page from its start, a dialog's text. | anywhere | - | jaws-keystrokes: Dialogs | implemented |
| Kasa+C | Read the current word (twice: spell it). | anywhere | - | jaws-keystrokes: Dialogs | implemented |
| Kasa+Shift+, | Control hot key. | anywhere | - | jaws-keystrokes: Dialogs | implemented |
| Alt+Down | Open or close combo box: Windows or the program handles this key; Kasa lets it through. | anywhere | - | jaws-keystrokes: Dialogs | app owned |
| Kasa+F1 | Kasa Academy: courses with practice Kasa checks, typing drills and questions, from where you left off. | anywhere | - | jaws-keystrokes: Help | implemented |
| Kasa+Ctrl+Shift+H | Read the list of Kasa commands and their keys (arrow through it, type a letter to jump). | anywhere | - | jaws-keystrokes: Help | implemented |
| Kasa+W | Windows key help. | anywhere | - | jaws-keystrokes: Help | implemented |
| Kasa+Ctrl+Shift+J | Kasa menu: settings, tools, help, restart speech and exit. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Escape | Build the page view again, to catch what changed. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+6 | Kasa settings, straight away (also in the Kasa menu). | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Shift+B | Battery and network status. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+V | Kasa settings, straight away (also in the Kasa menu). | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+F4 | Turn Kasa off (press twice to confirm). | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+F10 | Window list. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+F11 | System tray icons. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+F12 | System time. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+G | Type your own name for the control in focus. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Ctrl+G | AI: describe the focused item, image or window. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Alt+W | Read the words in the window or item you are on. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Alt+Shift+W | Virtualize control. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Shift+V | Virtualize current control (JAWS 2026 key). | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Alt+S | Select scheme: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | jaws-keystrokes: Miscellaneous | product specific |
| Ctrl+Win+L | Select language: use Kasa+Ctrl+Alt+L. This Windows key is not taken. | anywhere | - | jaws-keystrokes: Miscellaneous | alternative key |
| Kasa+Ctrl+S | Choose any voice of the current synthesizer. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Ctrl+1 | List view: read column 1 of the item you are on. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Ctrl+2 | List view: read column 2 of the item you are on. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Ctrl+3 | List view: read column 3 of the item you are on. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Ctrl+4 | List view: read column 4 of the item you are on. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Ctrl+5 | List view: read column 5 of the item you are on. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Ctrl+6 | List view: read column 6 of the item you are on. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Ctrl+7 | List view: read column 7 of the item you are on. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Ctrl+9 | List view: read column 9 of the item you are on. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Ctrl+0 | List view: read column 10 of the item you are on. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Win+C | Copy to FSClipboard: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | jaws-keystrokes: Miscellaneous | product specific |
| Kasa+Win+X | Say the text on the clipboard. | anywhere | - | jaws-keystrokes: Editing | implemented |
| Kasa+Space, then D | Audio ducking: lower other sounds while Kasa speaks, always, or off. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Space, then Z | Default mode: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | jaws-keystrokes: Miscellaneous | product specific |
| Kasa+Space, then F11 | Screen curtain: black out the screen for privacy; Kasa still reads it. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Ctrl+Shift+[ | Frame corners and window: This belongs to the other screen reader itself; Kasa has no such tool. | web page | - | jaws-keystrokes: Frames | product specific |
| Kasa+Alt+T | Tandem session keys: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | jaws-keystrokes: Tandem | product specific |
| Kasa+Space, then R | Research It: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | jaws-keystrokes: Research It | product specific |
| Kasa+Win+R | Primary lookup: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | jaws-keystrokes: Research It | product specific |
| Kasa+Space, then O, then A | Document Reader: camera, handwriting, Word, PDF and saved images. | anywhere | - | jaws-keystrokes: OCR | implemented |
| Kasa+Space, then O, then F | Document Reader: camera, handwriting, Word, PDF and saved images. | anywhere | - | jaws-keystrokes: OCR | implemented |
| Kasa+Space, then O, then R | Recognize the text of the selected picture file and open it in Word. | anywhere | - | jaws-keystrokes: OCR | implemented |
| Kasa+Space, then O, then D | Read the PDF in front, every page, with text recognition. | anywhere | - | jaws-keystrokes: OCR | implemented |
| Kasa+Space, then O, then S | Recognize text on all monitors locally, without clicking. | anywhere | - | jaws-keystrokes: OCR | implemented |
| Kasa+Space, then O, then C | Recognize the focused control locally, without clicking. | anywhere | - | jaws-keystrokes: OCR | implemented |
| Kasa+Space, then O, then Q | Cancel local screen or PDF recognition and discard late results. | anywhere | - | jaws-keystrokes: OCR | implemented |
| Kasa+Space, then P, then A | Take a picture with the camera and describe it. | anywhere | - | jaws-keystrokes: Picture Smart | implemented |
| Kasa+Space, then P, then F | Describe the picture file selected in File Explorer. | anywhere | - | jaws-keystrokes: Picture Smart | implemented |
| Kasa+Space, then P, then B | Clipboard image. | anywhere | - | jaws-keystrokes: Picture Smart | implemented |
| Kasa+Space, then P, then C | AI: describe the focused item, image or window. | anywhere | - | jaws-keystrokes: Picture Smart | implemented |
| Kasa+Space, then E, then O | Mouse reading: what is under the pointer is read as it moves (on/off). | anywhere | - | jaws-keystrokes: Mouse echo | implemented |
| Kasa+Space, then E, then C | Cycle the mouse echo between character, word, line and paragraph. | anywhere | - | jaws-keystrokes: Mouse echo | implemented |
| PageUp | In touch-style review: Left and Right move by object or by the type chosen with Page Up and Page Down; Ctrl+Home and Ctrl+End go to the first and last object; Up and Down go to parent and child. | anywhere | - | jaws-keystrokes: Touch cursor | implemented |
| Ctrl+Home | In touch-style review: Left and Right move by object or by the type chosen with Page Up and Page Down; Ctrl+Home and Ctrl+End go to the first and last object; Up and Down go to parent and child. | anywhere | - | jaws-keystrokes: Touch cursor | implemented |
| WINDOWS | Start, Action Center, Explorer, Settings, Run, search, taskbar (WINDOWS+key): Windows or the program handles this key; Kasa lets it through. | anywhere | - | jaws-keystrokes: Windows | app owned |
| Alt+Tab | Switch applications, quit application: Windows or the program handles this key; Kasa lets it through. | anywhere | - | jaws-keystrokes: Windows | app owned |
| Alt | Menus, context menu, child windows: Windows or the program handles this key; Kasa lets it through. | anywhere | - | jaws-keystrokes: Windows | app owned |
| ARROWS | Text moves: characters, words, lines, pages: Windows or the program handles this key; Kasa lets it through. | anywhere | - | jaws-keystrokes: Windows | app owned |
| Ctrl+C | Editing: copy, cut, paste, undo, delete, select: Windows or the program handles this key; Kasa lets it through. | anywhere | - | jaws-keystrokes: Windows | app owned |
| F2 | File Explorer: delete, rename, properties, refresh, panes, up: Windows or the program handles this key; Kasa lets it through. | anywhere | - | jaws-keystrokes: Windows | app owned |

## Kasa Navigator, Desktop layout

| Keys | What it does | Where | Repeat | Source | Status |
| --- | --- | --- | --- | --- | --- |
| Kasa+Down | Read continuously from here until you press a key. | anywhere | - | nvda-quickref: Reading | implemented |
| Kasa+Up | Read the current line. | anywhere | twice: spell it; three times: spell it with words, as in alpha, bravo | nvda-quickref: Reading | implemented |
| Kasa+Shift+Up | Read the selected text. | anywhere | - | nvda-quickref: Reading | implemented |
| Kasa+Tab | Say the item that has focus. | anywhere | - | nvda-quickref: Focus | implemented |
| Kasa+T | Say the title of the window in front. | anywhere | twice: spell it | nvda-quickref: Focus | implemented |
| Kasa+1 | Input help on or off: keys say what they do instead of doing it. | anywhere | - | nvda-quickref: General | implemented |
| Kasa+2 | Toggle spoken typed characters. | anywhere | - | nvda-quickref: Keyboard | implemented |
| Kasa+3 | Toggle spoken typed words. | anywhere | - | nvda-quickref: Keyboard | implemented |
| Kasa+4 | Toggle spoken command keys. | anywhere | - | nvda-quickref: Keyboard | implemented |
| Kasa+F2 | Send the next key straight to the program. | anywhere | - | nvda-quickref: General | implemented |
| Kasa+Space | Switch between browse mode and focus mode. | web page | - | nvda-quickref: Browse mode | implemented |
| Kasa+F7 | Elements list: headings, links, landmarks and form fields, chosen by letter. | web page | - | nvda-quickref: Browse mode | implemented |
| Kasa+Ctrl+F | Find text in the document. | web page | - | nvda-quickref: Browse mode | implemented |
| Kasa+Numpad5 | Say the object you are reviewing (the focus, or the object you explore with Kasa+N). | anywhere | - | nvda-quickref: Object navigation | implemented |
| Kasa+R | Read the words in the item you are on with text recognition. | anywhere | - | nvda-quickref: OCR | implemented |
| Kasa+Ctrl+1 | List view: read column 1 of the item you are on. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+2 | List view: read column 2 of the item you are on. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+3 | List view: read column 3 of the item you are on. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+4 | List view: read column 4 of the item you are on. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+5 | List view: read column 5 of the item you are on. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+6 | List view: read column 6 of the item you are on. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+7 | List view: read column 7 of the item you are on. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+8 | List view: read column 8 of the item you are on. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+9 | List view: read column 9 of the item you are on. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+0 | List view: read column 10 of the item you are on. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+Shift+L | Live regions: read all page announcements, only urgent ones, or none. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+Shift+G | Web pointer drag: mark a visible item, then choose a verified destination; Escape cancels. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+Shift+X | Smart navigation: how much of a row is read as one line. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+M | Bring the magnifier and braille to where Kasa is reading. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+Shift+F | Describe the picture file selected in File Explorer. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+Shift+C | Take a picture with the camera and describe it. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+Shift+R | Recognize the text of the selected picture file and open it in Word. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+Alt+B | Connect a braille display you have just turned on or plugged in. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+PageDown | Remote help: get help from someone, help someone, or end the session. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+K | Kasa menu: settings, tools, help, restart speech and exit. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Shift+K | Say where the link you are on goes. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+F1 | Open Kasa Academy. | anywhere | - | kasa: Help | implemented |
| Kasa+Shift+F1 | Read the list of Kasa commands. | anywhere | - | kasa: Help | implemented |
| Kasa+Ctrl+C | Save current Kasa settings. | anywhere | - | nvda-quickref: Configuration | implemented |
| Kasa+Ctrl+Shift+V | Version of the program in front (press twice quickly for Kasa's own version). | anywhere | - | nvda-quickref: Configuration | implemented |
| Ctrl+Alt+N | Start or restart: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | nvda-userguide: Basic | product specific |
| Ctrl | Stop speech. | anywhere | - | nvda-userguide: Basic | implemented |
| Shift | Pause or resume speech. | anywhere | - | nvda-userguide: Basic | implemented |
| Kasa+X | Repeat the last thing Kasa said. | anywhere | - | nvda-userguide: Basic | implemented |
| Kasa+Ctrl+X | Copy the last thing Kasa said to the clipboard. | anywhere | - | nvda-userguide: Basic | implemented |
| Kasa+N | Kasa menu: settings, tools, help, restart speech and exit. | anywhere | - | nvda-userguide: Basic | implemented |
| Kasa+Q | Turn Kasa off (press twice to confirm). | anywhere | - | nvda-userguide: Basic | implemented |
| Kasa+Shift+S | Sleep mode. | anywhere | - | nvda-userguide: Basic | implemented |
| Kasa+F12 | Date and time. | anywhere | - | nvda-userguide: System information | implemented |
| Kasa+Shift+B | Battery status. | anywhere | - | nvda-userguide: System information | implemented |
| Kasa+C | Say the text on the clipboard. | anywhere | - | nvda-userguide: System information | implemented |
| Kasa+S | Cycle speech mode. | anywhere | - | nvda-userguide: Speech modes | implemented |
| Kasa+B | Read the window from the top: a page from its start, a dialog's text. | anywhere | - | nvda-userguide: Focus | implemented |
| Kasa+End | Status bar. | anywhere | - | nvda-userguide: Focus | implemented |
| Shift+Numpad2 | Shortcut key. | anywhere | - | nvda-userguide: Focus | implemented |
| Kasa+F | Report the formatting where the cursor is. | anywhere | - | nvda-userguide: Caret | implemented |
| Kasa+NumpadDecimal | Caret location. | anywhere | - | nvda-userguide: Caret | implemented |
| Alt+Down | Next sentence: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: Caret | app owned |
| Alt+Up | Previous sentence: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: Caret | app owned |
| Ctrl+Alt+Left | Move between table cells. | tables | - | nvda-userguide: Tables | implemented |
| Ctrl+Alt+Right | Move between table cells. | tables | - | nvda-userguide: Tables | implemented |
| Ctrl+Alt+Up | Move between table cells. | tables | - | nvda-userguide: Tables | implemented |
| Ctrl+Alt+Down | Move between table cells. | tables | - | nvda-userguide: Tables | implemented |
| Ctrl+Alt+Home | Move between table cells. | tables | - | nvda-userguide: Tables | implemented |
| Ctrl+Alt+End | Move between table cells. | tables | - | nvda-userguide: Tables | implemented |
| Ctrl+Alt+PageUp | Move between table cells. | tables | - | nvda-userguide: Tables | implemented |
| Ctrl+Alt+PageDown | Move between table cells. | tables | - | nvda-userguide: Tables | implemented |
| Kasa+Ctrl+Alt+Down | Say all in column. | tables | - | nvda-userguide: Tables | implemented |
| Kasa+Ctrl+Alt+Right | Say all in row. | tables | - | nvda-userguide: Tables | implemented |
| Kasa+Ctrl+Alt+Up | Read entire column. | tables | - | nvda-userguide: Tables | implemented |
| Kasa+Ctrl+Alt+Left | Read entire row. | tables | - | nvda-userguide: Tables | implemented |
| Kasa+Numpad8 | Review the object that holds this one. | anywhere | - | nvda-userguide: Objects | implemented |
| Kasa+Numpad4 | Review the previous object. | anywhere | - | nvda-userguide: Objects | implemented |
| Kasa+Numpad9 | Previous object, flattened. | anywhere | - | nvda-userguide: Objects | implemented |
| Kasa+Numpad6 | Review the next object. | anywhere | - | nvda-userguide: Objects | implemented |
| Kasa+Numpad3 | Next object, flattened. | anywhere | - | nvda-userguide: Objects | implemented |
| Kasa+Numpad2 | Review the first object inside. | anywhere | - | nvda-userguide: Objects | implemented |
| Kasa+NumpadMinus | Focus object. | anywhere | - | nvda-userguide: Objects | implemented |
| Kasa+NumpadEnter | Activate the object you are reviewing. | anywhere | - | nvda-userguide: Objects | implemented |
| Kasa+Shift+NumpadMinus | Focus to navigator object. | anywhere | - | nvda-userguide: Objects | implemented |
| Kasa+Shift+NumpadDecimal | Review cursor location. | anywhere | - | nvda-userguide: Objects | implemented |
| Shift+Numpad7 | Top line. | anywhere | - | nvda-userguide: Review | implemented |
| Numpad7 | Previous line. | anywhere | - | nvda-userguide: Review | implemented |
| Numpad8 | Current line. | anywhere | - | nvda-userguide: Review | implemented |
| Numpad9 | Next line. | anywhere | - | nvda-userguide: Review | implemented |
| Shift+Numpad9 | Bottom line. | anywhere | - | nvda-userguide: Review | implemented |
| Numpad4 | Previous word. | anywhere | - | nvda-userguide: Review | implemented |
| Numpad5 | Current word. | anywhere | - | nvda-userguide: Review | implemented |
| Numpad6 | Next word. | anywhere | - | nvda-userguide: Review | implemented |
| Shift+Numpad1 | Start of line. | anywhere | - | nvda-userguide: Review | implemented |
| Numpad1 | Previous character. | anywhere | - | nvda-userguide: Review | implemented |
| Numpad2 | Current character. | anywhere | - | nvda-userguide: Review | implemented |
| Numpad3 | Next character. | anywhere | - | nvda-userguide: Review | implemented |
| Shift+Numpad3 | End of line. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+PageUp | Previous page. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+PageDown | Next page. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+Alt+Home | Start of selection. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+Alt+End | End of selection. | anywhere | - | nvda-userguide: Review | implemented |
| NumpadPlus | Say all with review. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+F9 | Copy from mark. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+F10 | Copy to here. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+Shift+F9 | Move to marked start. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+Shift+F | Report the formatting where the cursor is. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+Numpad7 | Next review mode. | anywhere | - | nvda-userguide: Review modes | implemented |
| Kasa+Numpad1 | Previous review mode. | anywhere | - | nvda-userguide: Review modes | implemented |
| NumpadSlash | Click the left mouse button where the pointer is. | anywhere | - | nvda-userguide: Mouse | implemented |
| Shift+NumpadSlash | Left button lock. | anywhere | - | nvda-userguide: Mouse | implemented |
| NumpadStar | Click the right mouse button where the pointer is. | anywhere | - | nvda-userguide: Mouse | implemented |
| Shift+NumpadStar | Right button lock. | anywhere | - | nvda-userguide: Mouse | implemented |
| Kasa+NumpadSlash | Mouse to navigator object. | anywhere | - | nvda-userguide: Mouse | implemented |
| Kasa+NumpadStar | Navigator to object under mouse. | anywhere | - | nvda-userguide: Mouse | implemented |
| Kasa+Shift+Space | Toggle single-letter navigation. | web page | - | nvda-userguide: Browse mode | implemented |
| Escape | Leave focus mode and go back to browsing. | web page | - | nvda-userguide: Browse mode | implemented |
| Kasa+F5 | Build the page view again, to catch what changed. | web page | - | nvda-userguide: Browse mode | implemented |
| Kasa+F3 | Find the next match. | web page | - | nvda-userguide: Browse mode | implemented |
| Kasa+Shift+F3 | Find the previous match. | web page | - | nvda-userguide: Browse mode | implemented |
| Kasa+Ctrl+Space | Containing document. | web page | - | nvda-userguide: Browse mode | implemented |
| Kasa+Shift+F10 | Native selection mode: select on the web page itself, so Ctrl+C copies with formatting. | web page | - | nvda-userguide: Browse mode | implemented |
| Shift+, | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Browse mode | implemented |
| , | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Browse mode | implemented |
| H | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| L | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| I | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| T | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| K | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| N | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| F | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| U | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| V | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| E | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| B | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| X | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| C | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| R | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| Q | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| S | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| M | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| G | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| D | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| O | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| 1, then to, then 6 | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| 7, then to, then 9 | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| A | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| P | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| W | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| Kasa+Alt+M | Equation on a page: open it to read word by word. | anywhere | - | nvda-userguide: Math | implemented |
| in, then math | In equation review: arrows and Home/End move across mathematical parts; numbers enter children, Space repeats and Escape leaves. | anywhere | - | nvda-userguide: Math | implemented |
| Kasa+Ctrl+Escape | Screen curtain: black out the screen for privacy; Kasa still reads it. | anywhere | - | nvda-userguide: Vision | implemented |
| Kasa+Shift+W | Magnifier on or off (Windows Magnifier). | anywhere | - | nvda-userguide: Magnifier | implemented |
| Kasa+Shift+= | Magnifier: zoom in. | anywhere | - | nvda-userguide: Magnifier | implemented |
| Kasa+Shift+- | Magnifier: zoom out. | anywhere | - | nvda-userguide: Magnifier | implemented |
| Kasa+Shift+I | Magnifier: next colour filter. | anywhere | - | nvda-userguide: Magnifier | implemented |
| Kasa+Shift+L | Magnifier: overview of the whole screen. | anywhere | - | nvda-userguide: Magnifier | implemented |
| Kasa+Alt+Left | Magnifier: pan left. | anywhere | - | nvda-userguide: Magnifier | implemented |
| Kasa+Alt+Right | Magnifier: pan right. | anywhere | - | nvda-userguide: Magnifier | implemented |
| Kasa+Alt+Up | Magnifier: pan up. | anywhere | - | nvda-userguide: Magnifier | implemented |
| Kasa+Alt+Down | Magnifier: pan down. | anywhere | - | nvda-userguide: Magnifier | implemented |
| Kasa+Alt+Shift+Left | Pan to left edge. | anywhere | - | nvda-userguide: Magnifier | implemented |
| Kasa+Alt+Shift+Right | Pan to right edge. | anywhere | - | nvda-userguide: Magnifier | implemented |
| Kasa+Alt+Shift+Up | Pan to top edge. | anywhere | - | nvda-userguide: Magnifier | implemented |
| Kasa+Alt+Shift+Down | Pan to bottom edge. | anywhere | - | nvda-userguide: Magnifier | implemented |
| Kasa+Shift+C | Set column headers. | tables | - | nvda-userguide: Excel and Word | implemented |
| Kasa+Shift+R | Set row headers. | tables | - | nvda-userguide: Excel and Word | implemented |
| Ctrl+Shift+S | Speaker notes: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: PowerPoint | app owned |
| Ctrl+Shift+R | Remaining time: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: foobar2000 | app owned |
| Ctrl+Shift+E | Elapsed time: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: foobar2000 | app owned |
| Ctrl+Shift+T | Track length: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: foobar2000 | app owned |
| NVDA+control+1-4 | Recent message: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | nvda-userguide: Miranda IM | product specific |
| Ctrl+Shift+A | Translator notes: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: Poedit | app owned |
| Ctrl+Shift+C | Comment: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: Poedit | app owned |
| Ctrl+Shift+O | Old source text: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: Poedit | app owned |
| Ctrl+Shift+W | Translation warning: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: Poedit | app owned |
| Enter | Enter: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: Azardi | app owned |
| applications | Context menu: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: Azardi | app owned |
| Ctrl+Up | Scroll up: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: Console | app owned |
| Ctrl+Down | Scroll down: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: Console | app owned |
| Ctrl+Home | Scroll to start: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: Console | app owned |
| Ctrl+End | Scroll to end: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: Console | app owned |
| Kasa+Ctrl+Right | Voice settings: next setting. | anywhere | - | nvda-userguide: Settings ring | implemented |
| Kasa+Ctrl+Left | Voice settings: previous setting. | anywhere | - | nvda-userguide: Settings ring | implemented |
| Kasa+Ctrl+Up | Voice settings: increase or next value. | anywhere | - | nvda-userguide: Settings ring | implemented |
| Kasa+Ctrl+PageUp | Increase in large steps. | anywhere | - | nvda-userguide: Settings ring | implemented |
| Kasa+Ctrl+Down | Voice settings: decrease or previous value. | anywhere | - | nvda-userguide: Settings ring | implemented |
| Kasa+Ctrl+PageDown | Decrease in large steps. | anywhere | - | nvda-userguide: Settings ring | implemented |
| Kasa+Alt+S | Sound split: Kasa in one ear and other programs in the other, or off. | anywhere | - | nvda-userguide: Sound split | implemented |
| Kasa+Shift+D | Audio ducking: lower other sounds while Kasa speaks, always, or off. | anywhere | - | nvda-userguide: Audio | implemented |
| Kasa+Ctrl+P | Save or remove this program’s own settings: rate, punctuation, volume, voice, typing echo, ducking. | anywhere | - | nvda-userguide: Configuration | implemented |
| Kasa+Ctrl+G | General settings. | anywhere | - | nvda-userguide: Configuration | implemented |
| Kasa+Ctrl+S | Synthesizer settings. | anywhere | - | nvda-userguide: Configuration | implemented |
| Kasa+Ctrl+V | Speech settings. | anywhere | - | nvda-userguide: Configuration | implemented |
| Kasa+Ctrl+K | Keyboard settings. | anywhere | - | nvda-userguide: Configuration | implemented |
| Kasa+Ctrl+D | Document formatting settings. | anywhere | - | nvda-userguide: Configuration | implemented |
| Kasa+Ctrl+B | Browse mode settings. | anywhere | - | nvda-userguide: Configuration | implemented |
| Kasa+Ctrl+M | Mouse settings. | anywhere | - | nvda-userguide: Configuration | implemented |
| Kasa+Ctrl+O | Object presentation settings. | anywhere | - | nvda-userguide: Configuration | implemented |
| Kasa+Ctrl+R | Revert configuration: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | nvda-userguide: Configuration | product specific |
| Kasa+Alt+R | Remote help: get help from someone, help someone, or end the session. | anywhere | - | nvda-userguide: Remote access | implemented |
| Kasa+Alt+Tab | Remote help: control the other computer (Kasa key and F11 comes back). | anywhere | - | nvda-userguide: Remote access | implemented |
| Kasa+Ctrl+Shift+F1 | Copy log fragment: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | nvda-userguide: Tools | product specific |
| Kasa+Ctrl+F3 | Reload plugins: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | nvda-userguide: Tools | product specific |
| Kasa+Ctrl+F1 | Loaded app module: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | nvda-userguide: Tools | product specific |

## Kasa Navigator, Laptop layout

| Keys | What it does | Where | Repeat | Source | Status |
| --- | --- | --- | --- | --- | --- |
| Kasa+A | Read continuously from here until you press a key. | anywhere | - | nvda-quickref: Reading | implemented |
| Kasa+L | Read the current line. | anywhere | twice: spell it; three times: spell it with words, as in alpha, bravo | nvda-quickref: Reading | implemented |
| Kasa+Shift+S | Read the selected text. | anywhere | - | nvda-quickref: Reading | implemented |
| Kasa+Tab | Say the item that has focus. | anywhere | - | nvda-quickref: Focus | implemented |
| Kasa+T | Say the title of the window in front. | anywhere | twice: spell it | nvda-quickref: Focus | implemented |
| Kasa+1 | Input help on or off: keys say what they do instead of doing it. | anywhere | - | nvda-quickref: General | implemented |
| Kasa+2 | Toggle spoken typed characters. | anywhere | - | nvda-quickref: Keyboard | implemented |
| Kasa+3 | Toggle spoken typed words. | anywhere | - | nvda-quickref: Keyboard | implemented |
| Kasa+4 | Toggle spoken command keys. | anywhere | - | nvda-quickref: Keyboard | implemented |
| Kasa+F2 | Send the next key straight to the program. | anywhere | - | nvda-quickref: General | implemented |
| Kasa+Space | Switch between browse mode and focus mode. | web page | - | nvda-quickref: Browse mode | implemented |
| Kasa+F7 | Elements list: headings, links, landmarks and form fields, chosen by letter. | web page | - | nvda-quickref: Browse mode | implemented |
| Kasa+Ctrl+F | Find text in the document. | web page | - | nvda-quickref: Browse mode | implemented |
| Kasa+Shift+O | Say the object you are reviewing (the focus, or the object you explore with Kasa+N). | anywhere | - | nvda-quickref: Object navigation | implemented |
| Kasa+R | Read the words in the item you are on with text recognition. | anywhere | - | nvda-quickref: OCR | implemented |
| Kasa+Ctrl+A | Call Kasa Assistant. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+1 | List view: read column 1 of the item you are on. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+2 | List view: read column 2 of the item you are on. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+3 | List view: read column 3 of the item you are on. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+4 | List view: read column 4 of the item you are on. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+5 | List view: read column 5 of the item you are on. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+6 | List view: read column 6 of the item you are on. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+7 | List view: read column 7 of the item you are on. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+8 | List view: read column 8 of the item you are on. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+9 | List view: read column 9 of the item you are on. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+0 | List view: read column 10 of the item you are on. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+Shift+L | Live regions: read all page announcements, only urgent ones, or none. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+Shift+G | Web pointer drag: mark a visible item, then choose a verified destination; Escape cancels. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+Shift+X | Smart navigation: how much of a row is read as one line. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+M | Bring the magnifier and braille to where Kasa is reading. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+Shift+F | Describe the picture file selected in File Explorer. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+Shift+C | Take a picture with the camera and describe it. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+Shift+R | Recognize the text of the selected picture file and open it in Word. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Ctrl+Alt+B | Connect a braille display you have just turned on or plugged in. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Alt+PageDown | Remote help: get help from someone, help someone, or end the session. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+K | Kasa menu: settings, tools, help, restart speech and exit. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+Shift+K | Say where the link you are on goes. | anywhere | - | kasa: Kasa features | implemented |
| Kasa+F1 | Open Kasa Academy. | anywhere | - | kasa: Help | implemented |
| Kasa+Shift+F1 | Read the list of Kasa commands. | anywhere | - | kasa: Help | implemented |
| Kasa+Ctrl+C | Save current Kasa settings. | anywhere | - | nvda-quickref: Configuration | implemented |
| Kasa+Ctrl+Shift+V | Version of the program in front (press twice quickly for Kasa's own version). | anywhere | - | nvda-quickref: Configuration | implemented |
| Ctrl+Alt+N | Start or restart: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | nvda-userguide: Basic | product specific |
| Ctrl | Stop speech. | anywhere | - | nvda-userguide: Basic | implemented |
| Shift | Pause or resume speech. | anywhere | - | nvda-userguide: Basic | implemented |
| Kasa+X | Repeat the last thing Kasa said. | anywhere | - | nvda-userguide: Basic | implemented |
| Kasa+Ctrl+X | Copy the last thing Kasa said to the clipboard. | anywhere | - | nvda-userguide: Basic | implemented |
| Kasa+N | Kasa menu: settings, tools, help, restart speech and exit. | anywhere | - | nvda-userguide: Basic | implemented |
| Kasa+Q | Turn Kasa off (press twice to confirm). | anywhere | - | nvda-userguide: Basic | implemented |
| Kasa+Shift+Z | Sleep mode. | anywhere | - | nvda-userguide: Basic | implemented |
| Kasa+F12 | Date and time. | anywhere | - | nvda-userguide: System information | implemented |
| Kasa+Shift+B | Battery status. | anywhere | - | nvda-userguide: System information | implemented |
| Kasa+C | Say the text on the clipboard. | anywhere | - | nvda-userguide: System information | implemented |
| Kasa+S | Cycle speech mode. | anywhere | - | nvda-userguide: Speech modes | implemented |
| Kasa+B | Read the window from the top: a page from its start, a dialog's text. | anywhere | - | nvda-userguide: Focus | implemented |
| Kasa+Shift+End | Status bar. | anywhere | - | nvda-userguide: Focus | implemented |
| Kasa+Ctrl+Shift+. | Shortcut key. | anywhere | - | nvda-userguide: Focus | implemented |
| Kasa+F | Report the formatting where the cursor is. | anywhere | - | nvda-userguide: Caret | implemented |
| Kasa+Delete | Caret location. | anywhere | - | nvda-userguide: Caret | implemented |
| Alt+Down | Next sentence: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: Caret | app owned |
| Alt+Up | Previous sentence: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: Caret | app owned |
| Ctrl+Alt+Left | Move between table cells. | tables | - | nvda-userguide: Tables | implemented |
| Ctrl+Alt+Right | Move between table cells. | tables | - | nvda-userguide: Tables | implemented |
| Ctrl+Alt+Up | Move between table cells. | tables | - | nvda-userguide: Tables | implemented |
| Ctrl+Alt+Down | Move between table cells. | tables | - | nvda-userguide: Tables | implemented |
| Ctrl+Alt+Home | Move between table cells. | tables | - | nvda-userguide: Tables | implemented |
| Ctrl+Alt+End | Move between table cells. | tables | - | nvda-userguide: Tables | implemented |
| Ctrl+Alt+PageUp | Move between table cells. | tables | - | nvda-userguide: Tables | implemented |
| Ctrl+Alt+PageDown | Move between table cells. | tables | - | nvda-userguide: Tables | implemented |
| Kasa+Ctrl+Alt+Down | Say all in column. | tables | - | nvda-userguide: Tables | implemented |
| Kasa+Ctrl+Alt+Right | Say all in row. | tables | - | nvda-userguide: Tables | implemented |
| Kasa+Ctrl+Alt+Up | Read entire column. | tables | - | nvda-userguide: Tables | implemented |
| Kasa+Ctrl+Alt+Left | Read entire row. | tables | - | nvda-userguide: Tables | implemented |
| Kasa+Shift+Up | Review the object that holds this one. | anywhere | - | nvda-userguide: Objects | implemented |
| Kasa+Shift+Left | Review the previous object. | anywhere | - | nvda-userguide: Objects | implemented |
| Kasa+Shift+[ | Previous object, flattened. | anywhere | - | nvda-userguide: Objects | implemented |
| Kasa+Shift+Right | Review the next object. | anywhere | - | nvda-userguide: Objects | implemented |
| Kasa+Shift+] | Next object, flattened. | anywhere | - | nvda-userguide: Objects | implemented |
| Kasa+Shift+Down | Review the first object inside. | anywhere | - | nvda-userguide: Objects | implemented |
| Kasa+Backspace | Focus object. | anywhere | - | nvda-userguide: Objects | implemented |
| Kasa+Enter | Activate the object you are reviewing. | anywhere | - | nvda-userguide: Objects | implemented |
| Kasa+Shift+Backspace | Focus to navigator object. | anywhere | - | nvda-userguide: Objects | implemented |
| Kasa+Shift+Delete | Review cursor location. | anywhere | - | nvda-userguide: Objects | implemented |
| Kasa+Ctrl+Home | Top line. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+Up | Previous line. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+Shift+. | Current line. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+Down | Next line. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+Ctrl+End | Bottom line. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+Ctrl+Left | Previous word. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+Ctrl+. | Current word. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+Ctrl+Right | Next word. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+Home | Start of line. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+Left | Previous character. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+. | Current character. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+Right | Next character. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+End | End of line. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+Shift+PageUp | Previous page. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+Shift+PageDown | Next page. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+Alt+Home | Start of selection. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+Alt+End | End of selection. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+Shift+A | Say all with review. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+F9 | Copy from mark. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+F10 | Copy to here. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+Shift+F9 | Move to marked start. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+Shift+F | Report the formatting where the cursor is. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+PageUp | Next review mode. | anywhere | - | nvda-userguide: Review modes | implemented |
| Kasa+PageDown | Previous review mode. | anywhere | - | nvda-userguide: Review modes | implemented |
| Kasa+[ | Click the left mouse button where the pointer is. | anywhere | - | nvda-userguide: Mouse | implemented |
| Kasa+Ctrl+[ | Left button lock. | anywhere | - | nvda-userguide: Mouse | implemented |
| Kasa+] | Click the right mouse button where the pointer is. | anywhere | - | nvda-userguide: Mouse | implemented |
| Kasa+Ctrl+] | Right button lock. | anywhere | - | nvda-userguide: Mouse | implemented |
| Kasa+Shift+M | Mouse to navigator object. | anywhere | - | nvda-userguide: Mouse | implemented |
| Kasa+Shift+N | Navigator to object under mouse. | anywhere | - | nvda-userguide: Mouse | implemented |
| Kasa+Shift+Space | Toggle single-letter navigation. | web page | - | nvda-userguide: Browse mode | implemented |
| Escape | Leave focus mode and go back to browsing. | web page | - | nvda-userguide: Browse mode | implemented |
| Kasa+F5 | Build the page view again, to catch what changed. | web page | - | nvda-userguide: Browse mode | implemented |
| Kasa+F3 | Find the next match. | web page | - | nvda-userguide: Browse mode | implemented |
| Kasa+Shift+F3 | Find the previous match. | web page | - | nvda-userguide: Browse mode | implemented |
| Kasa+Ctrl+Space | Containing document. | web page | - | nvda-userguide: Browse mode | implemented |
| Kasa+Shift+F10 | Native selection mode: select on the web page itself, so Ctrl+C copies with formatting. | web page | - | nvda-userguide: Browse mode | implemented |
| Shift+, | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Browse mode | implemented |
| , | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Browse mode | implemented |
| H | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| L | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| I | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| T | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| K | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| N | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| F | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| U | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| V | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| E | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| B | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| X | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| C | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| R | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| Q | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| S | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| M | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| G | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| D | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| O | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| 1, then to, then 6 | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| 7, then to, then 9 | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| A | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| P | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| W | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| Kasa+Alt+M | Equation on a page: open it to read word by word. | anywhere | - | nvda-userguide: Math | implemented |
| in, then math | In equation review: arrows and Home/End move across mathematical parts; numbers enter children, Space repeats and Escape leaves. | anywhere | - | nvda-userguide: Math | implemented |
| Kasa+Ctrl+Escape | Screen curtain: black out the screen for privacy; Kasa still reads it. | anywhere | - | nvda-userguide: Vision | implemented |
| Kasa+Shift+W | Magnifier on or off (Windows Magnifier). | anywhere | - | nvda-userguide: Magnifier | implemented |
| Kasa+Shift+= | Magnifier: zoom in. | anywhere | - | nvda-userguide: Magnifier | implemented |
| Kasa+Shift+- | Magnifier: zoom out. | anywhere | - | nvda-userguide: Magnifier | implemented |
| Kasa+Shift+I | Magnifier: next colour filter. | anywhere | - | nvda-userguide: Magnifier | implemented |
| Kasa+Shift+L | Magnifier: overview of the whole screen. | anywhere | - | nvda-userguide: Magnifier | implemented |
| Kasa+Alt+Left | Magnifier: pan left. | anywhere | - | nvda-userguide: Magnifier | implemented |
| Kasa+Alt+Right | Magnifier: pan right. | anywhere | - | nvda-userguide: Magnifier | implemented |
| Kasa+Alt+Up | Magnifier: pan up. | anywhere | - | nvda-userguide: Magnifier | implemented |
| Kasa+Alt+Down | Magnifier: pan down. | anywhere | - | nvda-userguide: Magnifier | implemented |
| Kasa+Alt+Shift+Left | Pan to left edge. | anywhere | - | nvda-userguide: Magnifier | implemented |
| Kasa+Alt+Shift+Right | Pan to right edge. | anywhere | - | nvda-userguide: Magnifier | implemented |
| Kasa+Alt+Shift+Up | Pan to top edge. | anywhere | - | nvda-userguide: Magnifier | implemented |
| Kasa+Alt+Shift+Down | Pan to bottom edge. | anywhere | - | nvda-userguide: Magnifier | implemented |
| Kasa+Shift+C | Set column headers. | tables | - | nvda-userguide: Excel and Word | implemented |
| Kasa+Shift+R | Set row headers. | tables | - | nvda-userguide: Excel and Word | implemented |
| Ctrl+Shift+S | Speaker notes: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: PowerPoint | app owned |
| Ctrl+Shift+R | Remaining time: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: foobar2000 | app owned |
| Ctrl+Shift+E | Elapsed time: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: foobar2000 | app owned |
| Ctrl+Shift+T | Track length: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: foobar2000 | app owned |
| NVDA+control+1-4 | Recent message: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | nvda-userguide: Miranda IM | product specific |
| Ctrl+Shift+A | Translator notes: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: Poedit | app owned |
| Ctrl+Shift+C | Comment: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: Poedit | app owned |
| Ctrl+Shift+O | Old source text: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: Poedit | app owned |
| Ctrl+Shift+W | Translation warning: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: Poedit | app owned |
| Enter | Enter: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: Azardi | app owned |
| applications | Context menu: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: Azardi | app owned |
| Ctrl+Up | Scroll up: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: Console | app owned |
| Ctrl+Down | Scroll down: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: Console | app owned |
| Ctrl+Home | Scroll to start: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: Console | app owned |
| Ctrl+End | Scroll to end: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: Console | app owned |
| Kasa+Ctrl+Shift+Right | Voice settings: next setting. | anywhere | - | nvda-userguide: Settings ring | implemented |
| Kasa+Ctrl+Shift+Left | Voice settings: previous setting. | anywhere | - | nvda-userguide: Settings ring | implemented |
| Kasa+Ctrl+Shift+Up | Voice settings: increase or next value. | anywhere | - | nvda-userguide: Settings ring | implemented |
| Kasa+Ctrl+Shift+PageUp | Increase in large steps. | anywhere | - | nvda-userguide: Settings ring | implemented |
| Kasa+Ctrl+Shift+Down | Voice settings: decrease or previous value. | anywhere | - | nvda-userguide: Settings ring | implemented |
| Kasa+Ctrl+Shift+PageDown | Decrease in large steps. | anywhere | - | nvda-userguide: Settings ring | implemented |
| Kasa+Alt+S | Sound split: Kasa in one ear and other programs in the other, or off. | anywhere | - | nvda-userguide: Sound split | implemented |
| Kasa+Shift+D | Audio ducking: lower other sounds while Kasa speaks, always, or off. | anywhere | - | nvda-userguide: Audio | implemented |
| Kasa+Ctrl+P | Save or remove this program’s own settings: rate, punctuation, volume, voice, typing echo, ducking. | anywhere | - | nvda-userguide: Configuration | implemented |
| Kasa+Ctrl+G | General settings. | anywhere | - | nvda-userguide: Configuration | implemented |
| Kasa+Ctrl+S | Synthesizer settings. | anywhere | - | nvda-userguide: Configuration | implemented |
| Kasa+Ctrl+V | Speech settings. | anywhere | - | nvda-userguide: Configuration | implemented |
| Kasa+Ctrl+K | Keyboard settings. | anywhere | - | nvda-userguide: Configuration | implemented |
| Kasa+Ctrl+D | Document formatting settings. | anywhere | - | nvda-userguide: Configuration | implemented |
| Kasa+Ctrl+B | Browse mode settings. | anywhere | - | nvda-userguide: Configuration | implemented |
| Kasa+Ctrl+M | Mouse settings. | anywhere | - | nvda-userguide: Configuration | implemented |
| Kasa+Ctrl+O | Object presentation settings. | anywhere | - | nvda-userguide: Configuration | implemented |
| Kasa+Ctrl+R | Revert configuration: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | nvda-userguide: Configuration | product specific |
| Kasa+Alt+R | Remote help: get help from someone, help someone, or end the session. | anywhere | - | nvda-userguide: Remote access | implemented |
| Kasa+Alt+Tab | Remote help: control the other computer (Kasa key and F11 comes back). | anywhere | - | nvda-userguide: Remote access | implemented |
| Kasa+Ctrl+Shift+F1 | Copy log fragment: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | nvda-userguide: Tools | product specific |
| Kasa+Ctrl+F3 | Reload plugins: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | nvda-userguide: Tools | product specific |
| Kasa+Ctrl+F1 | Loaded app module: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | nvda-userguide: Tools | product specific |

## Layered commands

- `classic.space`: J = open_help_search, H = open_speech_history, O = layer:classic.space.o, C = view_clipboard, T = layer:classic.table, M = classic_marker_select, S = cycle_speech_mode, SHIFT+S = cycle_speech_mode, D = cycle_audio_ducking, F11 = toggle_screen_curtain, P = layer:classic.space.p, E = layer:classic.space.e
- `classic.space.o`: W = ocr_focused, A = read_paper, F = read_paper, R = picture_to_word, D = read_pdf, S = ocr_entire_screen, C = ocr_selected_control, Q = cancel_recognition
- `classic.space.p`: A = describe_camera_picture, F = describe_picture_file, B = describe_clipboard_image, C = ai_describe
- `classic.space.e`: O = mouse_tracking, C = cycle_mouse_echo_unit
- `classic.table`: UP = table_move_up, DOWN = table_move_down, LEFT = table_move_left, RIGHT = table_move_right, HOME = table_first_column, END = table_last_column, CTRL+LEFT = table_first_column, CTRL+RIGHT = table_last_column, CTRL+UP = table_first_row, CTRL+DOWN = table_last_row, CTRL+HOME = table_first_cell, CTRL+END = table_last_cell, NUMPAD5 = table_current, SHIFT+UP = read_row, SHIFT+NUMPAD5 = read_column, CTRL+ENTER = table_next, CTRL+SHIFT+ENTER = table_previous
