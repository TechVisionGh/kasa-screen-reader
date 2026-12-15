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

| Profile | Layout | Implemented | App owned | Needs capability | Product specific |
| --- | --- | --- | --- | --- | --- |
| Kasa Classic | Desktop | 62 | 12 | 87 | 10 |
| Kasa Classic | Laptop | 56 | 12 | 97 | 10 |
| Kasa Navigator | Desktop | 65 | 16 | 74 | 10 |
| Kasa Navigator | Laptop | 66 | 16 | 74 | 10 |

## Kasa Classic, Desktop layout

| Keys | What it does | Where | Repeat | Source | Status |
| --- | --- | --- | --- | --- | --- |
| Kasa+Down | Read continuously from here until you press a key. | anywhere | - | jaws-hotkeys: Reading | implemented |
| Kasa+T | Say the title of the window in front. | anywhere | - | jaws-hotkeys: General | implemented |
| Kasa+Tab | Say the item you are on, with its prompt and value. | anywhere | - | jaws-hotkeys: General | implemented |
| Kasa+1 | Keyboard help on or off: keys say what they do instead of doing it. | anywhere | - | jaws-hotkeys: General | implemented |
| Kasa+Space, then J | Search Kasa's commands by name. | layer | - | jaws-hotkeys: Layered commands | implemented |
| Kasa+3 | Send the next key straight to the program. | anywhere | - | jaws-hotkeys: General | implemented |
| Kasa+Space, then H | Speech history: what Kasa said recently. | layer | - | jaws-hotkeys: Layered commands | implemented |
| Kasa+Space, then O, then W | Read the words in the window in front with text recognition. | layer | - | jaws-hotkeys: Layered commands (OCR) | implemented |
| NumpadPlus | Follow Windows focus again (leave the review cursor). | anywhere except while typing in a text box | - | jaws-hotkeys: Cursors | implemented |
| NumpadMinus | Review cursor: explore the screen without moving focus. | anywhere except while typing in a text box | - | jaws-hotkeys: Cursors | implemented |
| Kasa+Z | Virtual cursor on or off: browse the page, or type in it. | web page | - | jaws-web: Web: virtual cursor | implemented |
| Kasa+F6 | List the page's headings. | web page | - | jaws-web: Web: lists | implemented |
| Kasa+F7 | List the page's links. | web page | - | jaws-web: Web: lists | implemented |
| Kasa+Ctrl+F | Find text on this web page (not the browser's own find). | web page | - | jaws-web: Web: find | implemented |
| Kasa+F3 | Find the next match on the page. | web page | - | jaws-web: Web: find | implemented |
| Alt+Left | Back a page: Windows or the program handles this key; Kasa lets it through. | web page | - | jaws-keystrokes: Web | app owned |
| Alt+Right | Forward a page: Windows or the program handles this key; Kasa lets it through. | web page | - | jaws-keystrokes: Web | app owned |
| Kasa+A | Read address bar: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Web | needs capability |
| Tab | Next or prior link: Windows or the program handles this key; Kasa lets it through. | web page | - | jaws-keystrokes: Web | app owned |
| Enter | Activate the item you are on. | web page | - | jaws-keystrokes: Web | implemented |
| Kasa+F9 | List frames: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Web | needs capability |
| 1, then to, then 6 | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Web | implemented |
| F3 | Find next and previous: Windows or the program handles this key; Kasa lets it through. | web page | - | jaws-keystrokes: Web | app owned |
| Kasa+Ctrl+Tab | Type your own name for the control in focus. | web page | - | jaws-keystrokes: Web | implemented |
| Ctrl+Win+= | ARIA drag and drop: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Web | needs capability |
| Ctrl+Win+- | Live region filter: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Web | needs capability |
| Kasa+Space, then X | Flexible Web wizard: This belongs to the other screen reader itself; Kasa has no such tool. | web page | - | jaws-keystrokes: Web | product specific |
| Kasa+X | Smart navigation: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Web | needs capability |
| Ctrl+T | New tab, tabs, close tab (CTRL+T, CTRL+TAB, CTRL+W, CTRL+1 to 9): Windows or the program handles this key; Kasa lets it through. | anywhere | - | jaws-keystrokes: Tabs | app owned |
| A | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| B | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| C | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| D | Different element: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| E | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| F | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| G | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| H | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| I | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| J | Jump to line: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| K | PlaceMarker: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| L | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| M | Frame: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| N | Skip past links: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| O | Article: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| P | Paragraph: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| Q | Main region: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| R | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| S | Same element: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| T | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| U | Unvisited link: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| V | Visited link: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| X | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| Z | Division: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| ' | Tab control: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| - | Separator: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| / | Clickable element: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| ; | Mouse over element: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| Shift+. | Next element: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| Shift+, | Previous element: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| Kasa+F5 | List the page's form fields. | web page | - | jaws-keystrokes: Forms | implemented |
| Kasa+Ctrl+Home | First form field: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Forms | needs capability |
| Kasa+Ctrl+End | Last form field: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Forms | needs capability |
| Kasa+Ctrl+A | List radio buttons: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Forms | needs capability |
| Kasa+Ctrl+B | List the page's buttons. | web page | - | jaws-keystrokes: Forms | implemented |
| Kasa+Ctrl+C | List combo boxes: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Forms | needs capability |
| Kasa+Ctrl+E | List edit boxes: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Forms | needs capability |
| Kasa+Ctrl+X | List check boxes: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Forms | needs capability |
| INSERT+SPACEBAR, then T, then ? | Table layer help: Kasa cannot do this yet. | tables | - | jaws-keystrokes: Tables | needs capability |
| F8 | Select table: Kasa cannot do this yet. | tables | - | jaws-keystrokes: Tables | needs capability |
| Alt+Win+Down | Next or prior row: Kasa cannot do this yet. | tables | - | jaws-keystrokes: Tables | needs capability |
| Win+, | Read row: Kasa cannot do this yet. | tables | - | jaws-keystrokes: Tables | needs capability |
| Alt+Win+Right | Next or prior column: Kasa cannot do this yet. | tables | - | jaws-keystrokes: Tables | needs capability |
| Win+. | Read column: Kasa cannot do this yet. | tables | - | jaws-keystrokes: Tables | needs capability |
| ALT+CTRL+ARROWS | Move between table cells. | tables | - | jaws-keystrokes: Tables | implemented |
| Ctrl+Win+J | Jump to cell: Kasa cannot do this yet. | tables | - | jaws-keystrokes: Tables | needs capability |
| Ctrl+Shift+Win+J | Return to previous cell: Kasa cannot do this yet. | tables | - | jaws-keystrokes: Tables | needs capability |
| Ctrl+Win+K | Temporary PlaceMarker: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: PlaceMarkers | needs capability |
| Ctrl+Shift+K | Manage PlaceMarkers: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: PlaceMarkers | needs capability |
| 7, then to, then 0 | Read or move to PlaceMarkers 1 to 4: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: PlaceMarkers | needs capability |
| Kasa+Space, then M | Select from PlaceMarker: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: PlaceMarkers | needs capability |
| Kasa+Shift+F1 | Display element: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Elements | needs capability |
| Kasa+Ctrl+Shift+F1 | Element details: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Elements | needs capability |
| Kasa+Ctrl+Enter | Activate mouse over: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Elements | needs capability |
| Numpad5 | Read the current letter (twice: phonetic, as in alpha). | anywhere | - | jaws-keystrokes: Reading | implemented |
| Left | Prior character: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Right | Next character: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Kasa+Numpad5 | Read the current word (twice: spell it). | anywhere | - | jaws-keystrokes: Reading | implemented |
| Kasa+Left | Prior word: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Kasa+Right | Next word: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Kasa+Up | Read the current line (twice: spell it). | anywhere | - | jaws-keystrokes: Reading | implemented |
| Up | Prior line: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Down | Next line: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Alt+Numpad5 | Say sentence: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Alt+NumpadMinus | Prior sentence: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Alt+NumpadPlus | Next sentence: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Ctrl+Numpad5 | Say paragraph: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Ctrl+Up | Prior or next paragraph: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Kasa+Home | Say to cursor: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Kasa+PageUp | Say from cursor: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Kasa+5 | Say colour: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Ctrl+Alt+PageUp | Voice rate up for now: Kasa does this with its own key (speech rate up); this key is not taken. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Ctrl+Alt+PageDown | Voice rate down for now: Kasa does this with its own key (speech rate down); this key is not taken. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Ctrl+Alt+Win+PageUp | Voice rate up, kept: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Kasa+Ctrl+Down | Skim reading: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Kasa+Ctrl+Shift+Down | Skim reading preferences: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | jaws-keystrokes: Reading | product specific |
| Kasa+Space, then S | Speech mode: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Ctrl | Stop speech. | anywhere | - | jaws-keystrokes: Informational | implemented |
| Kasa+F | Report the formatting where the cursor is. | anywhere | - | jaws-keystrokes: Informational | implemented |
| Kasa+Shift+F3 | Find the previous match. | anywhere | - | jaws-keystrokes: Informational | implemented |
| Kasa+End | Top line of window: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Informational | needs capability |
| Kasa+PageDown | Bottom line of window: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Informational | needs capability |
| Kasa+Shift+Down | Read the text selected in the program you are in. | anywhere | - | jaws-keystrokes: Informational | implemented |
| Kasa+Ctrl+V | Application version: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Informational | needs capability |
| Shift+NumpadPlus | Touch cursor: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Cursors | needs capability |
| Kasa+NumpadPlus | PC cursor to JAWS cursor: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Cursors | needs capability |
| Kasa+NumpadMinus | Move the mouse pointer to the focused item or object. | anywhere | - | jaws-keystrokes: Cursors | implemented |
| NumpadSlash | Click the left mouse button where the pointer is. | anywhere | - | jaws-keystrokes: Cursors | implemented |
| NumpadStar | Click the right mouse button where the pointer is. | anywhere | - | jaws-keystrokes: Cursors | implemented |
| Kasa+Ctrl+NumpadSlash | Drag and drop: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Cursors | needs capability |
| Kasa+R | Restrict JAWS cursor: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Cursors | needs capability |
| Kasa+E | Default button: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Dialogs | needs capability |
| Kasa+B | Read the window from the top: a page from its start, a dialog's text. | anywhere | - | jaws-keystrokes: Dialogs | implemented |
| Kasa+C | Word in context: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Dialogs | needs capability |
| Shift+Numpad5 | Control hot key: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Dialogs | needs capability |
| Alt+Down | Open or close combo box: Windows or the program handles this key; Kasa lets it through. | anywhere | - | jaws-keystrokes: Dialogs | app owned |
| Kasa+F1 | Search the list of Kasa commands by name. | anywhere | - | jaws-keystrokes: Help | implemented |
| Kasa+H | Search the list of Kasa commands by name. | anywhere | - | jaws-keystrokes: Help | implemented |
| Kasa+W | Windows key help: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Help | needs capability |
| Kasa+J | Kasa settings: start at sign in, keyboard layout, mouse, hints and more. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Escape | Build the page view again, to catch what changed. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+V | Kasa settings: start at sign in, keyboard layout, mouse, hints and more. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+F2 | JAWS manager: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | jaws-keystrokes: Miscellaneous | product specific |
| Kasa+F4 | Turn Kasa off (press twice to confirm). | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+F10 | Window list: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Miscellaneous | needs capability |
| Kasa+F11 | System tray icons: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Miscellaneous | needs capability |
| Kasa+F12 | Say the time on demand. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+G | Type your own name for the control in focus. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Ctrl+G | AI: describe the focused item, image or window. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Alt+W | Read the words in the window or item you are on. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Shift+V | Virtualize control: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Miscellaneous | needs capability |
| Kasa+Alt+S | Select scheme: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | jaws-keystrokes: Miscellaneous | product specific |
| Ctrl+Win+L | Select language: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Miscellaneous | needs capability |
| Kasa+Ctrl+S | Choose any voice of the current synthesizer. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| CTRL+INSERT+1, then to, then 0 | List view columns 1 to 10: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Miscellaneous | needs capability |
| Kasa+Win+C | Copy to FSClipboard: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | jaws-keystrokes: Miscellaneous | product specific |
| Kasa+Space, then D | Audio ducking: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Miscellaneous | needs capability |
| Kasa+Space, then Z | Default mode: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | jaws-keystrokes: Miscellaneous | product specific |
| Kasa+Space, then F11 | Screen shade: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Miscellaneous | needs capability |
| Ctrl+Shift+[ | Frame corners and window: This belongs to the other screen reader itself; Kasa has no such tool. | web page | - | jaws-keystrokes: Frames | product specific |
| Kasa+Alt+T | Tandem session keys: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | jaws-keystrokes: Tandem | product specific |
| Kasa+Space, then R | Research It: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | jaws-keystrokes: Research It | product specific |
| Kasa+Win+R | Primary lookup: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | jaws-keystrokes: Research It | product specific |
| Kasa+Space, then O, then A | Document Reader: camera, handwriting, Word, PDF and saved images. | anywhere | - | jaws-keystrokes: OCR | implemented |
| Kasa+Space, then O, then F | Document Reader: camera, handwriting, Word, PDF and saved images. | anywhere | - | jaws-keystrokes: OCR | implemented |
| Kasa+Space, then O, then R | Image into Word: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: OCR | needs capability |
| Kasa+Space, then O, then D | Read the PDF in front, every page, with text recognition. | anywhere | - | jaws-keystrokes: OCR | implemented |
| Kasa+Space, then O, then S | AI: find every button, field and text in this window. | anywhere | - | jaws-keystrokes: OCR | implemented |
| Kasa+Space, then O, then C | Read the words in the window or item you are on. | anywhere | - | jaws-keystrokes: OCR | implemented |
| Kasa+Space, then O, then Q | Cancel recognition: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: OCR | needs capability |
| Kasa+Space, then P, then A | From camera or scanner: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Picture Smart | needs capability |
| Kasa+Space, then P, then F | Selected image file: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Picture Smart | needs capability |
| Kasa+Space, then P, then B | Clipboard image: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Picture Smart | needs capability |
| Kasa+Space, then P, then C | AI: describe the focused item, image or window. | anywhere | - | jaws-keystrokes: Picture Smart | implemented |
| Kasa+Space, then E, then O | Mouse reading: what is under the pointer is read as it moves (on/off). | anywhere | - | jaws-keystrokes: Mouse echo | implemented |
| Kasa+Space, then E, then C | Echo character, word, line, paragraph: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Mouse echo | needs capability |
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
| Kasa+Space, then J | Search Kasa's commands by name. | layer | - | jaws-hotkeys: Layered commands | implemented |
| Kasa+3 | Send the next key straight to the program. | anywhere | - | jaws-hotkeys: General | implemented |
| Kasa+Space, then H | Speech history: what Kasa said recently. | layer | - | jaws-hotkeys: Layered commands | implemented |
| Kasa+Space, then O, then W | Read the words in the window in front with text recognition. | layer | - | jaws-hotkeys: Layered commands (OCR) | implemented |
| Kasa+; | Follow Windows focus again (leave the review cursor). | anywhere | - | jaws-hotkeys: Cursors | implemented |
| Kasa+P | Review cursor: explore the screen without moving focus. | anywhere | - | jaws-hotkeys: Cursors | implemented |
| Kasa+Z | Virtual cursor on or off: browse the page, or type in it. | web page | - | jaws-web: Web: virtual cursor | implemented |
| Kasa+F6 | List the page's headings. | web page | - | jaws-web: Web: lists | implemented |
| Kasa+F7 | List the page's links. | web page | - | jaws-web: Web: lists | implemented |
| Kasa+Ctrl+F | Find text on this web page (not the browser's own find). | web page | - | jaws-web: Web: find | implemented |
| Kasa+F3 | Find the next match on the page. | web page | - | jaws-web: Web: find | implemented |
| Kasa+Ctrl+A | Call the Kasa voice assistant. | anywhere | - | kasa: Kasa features | implemented |
| Alt+Left | Back a page: Windows or the program handles this key; Kasa lets it through. | web page | - | jaws-keystrokes: Web | app owned |
| Alt+Right | Forward a page: Windows or the program handles this key; Kasa lets it through. | web page | - | jaws-keystrokes: Web | app owned |
| Tab | Next or prior link: Windows or the program handles this key; Kasa lets it through. | web page | - | jaws-keystrokes: Web | app owned |
| Enter | Activate the item you are on. | web page | - | jaws-keystrokes: Web | implemented |
| Kasa+F9 | List frames: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Web | needs capability |
| 1, then to, then 6 | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Web | implemented |
| F3 | Find next and previous: Windows or the program handles this key; Kasa lets it through. | web page | - | jaws-keystrokes: Web | app owned |
| Kasa+Ctrl+Tab | Type your own name for the control in focus. | web page | - | jaws-keystrokes: Web | implemented |
| Ctrl+Win+= | ARIA drag and drop: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Web | needs capability |
| Ctrl+Win+- | Live region filter: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Web | needs capability |
| CAPS, then LOCK+SPACEBAR, then X | Flexible Web wizard: This belongs to the other screen reader itself; Kasa has no such tool. | web page | - | jaws-keystrokes: Web | product specific |
| Kasa+X | Smart navigation: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Web | needs capability |
| Ctrl+T | New tab, tabs, close tab (CTRL+T, CTRL+TAB, CTRL+W, CTRL+1 to 9): Windows or the program handles this key; Kasa lets it through. | anywhere | - | jaws-keystrokes: Tabs | app owned |
| A | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| B | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| C | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| D | Different element: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| E | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| F | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| G | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| H | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| I | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| J | Jump to line: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| K | PlaceMarker: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| L | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| M | Frame: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| N | Skip past links: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| O | Article: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| P | Paragraph: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| Q | Main region: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| R | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| S | Same element: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| T | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| U | Unvisited link: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| V | Visited link: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| X | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | jaws-keystrokes: Quick keys | implemented |
| Z | Division: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| ' | Tab control: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| - | Separator: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| / | Clickable element: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| ; | Mouse over element: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| Shift+. | Next element: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| Shift+, | Previous element: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Quick keys | needs capability |
| Escape | Exit forms mode: Kasa does this with its own key (pc cursor); this key is not taken. | web page | - | jaws-keystrokes: Forms | needs capability |
| Kasa+F5 | List the page's form fields. | web page | - | jaws-keystrokes: Forms | implemented |
| Kasa+Ctrl+Home | First form field: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Forms | needs capability |
| Kasa+Ctrl+End | Last form field: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Forms | needs capability |
| Kasa+Ctrl+B | List the page's buttons. | web page | - | jaws-keystrokes: Forms | implemented |
| Kasa+Ctrl+C | List combo boxes: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Forms | needs capability |
| Kasa+Ctrl+E | List edit boxes: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Forms | needs capability |
| Kasa+Ctrl+X | List check boxes: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Forms | needs capability |
| CAPS, then LOCK+SPACEBAR, then T, then ? | Table layer help: Kasa cannot do this yet. | tables | - | jaws-keystrokes: Tables | needs capability |
| F8 | Select table: Kasa cannot do this yet. | tables | - | jaws-keystrokes: Tables | needs capability |
| Alt+Win+Down | Next or prior row: Kasa cannot do this yet. | tables | - | jaws-keystrokes: Tables | needs capability |
| Win+, | Read row: Kasa cannot do this yet. | tables | - | jaws-keystrokes: Tables | needs capability |
| Alt+Win+Right | Next or prior column: Kasa cannot do this yet. | tables | - | jaws-keystrokes: Tables | needs capability |
| Win+. | Read column: Kasa cannot do this yet. | tables | - | jaws-keystrokes: Tables | needs capability |
| ALT+CTRL+ARROWS | Move between table cells. | tables | - | jaws-keystrokes: Tables | implemented |
| Ctrl+Win+J | Jump to cell: Kasa cannot do this yet. | tables | - | jaws-keystrokes: Tables | needs capability |
| Ctrl+Shift+Win+J | Return to previous cell: Kasa cannot do this yet. | tables | - | jaws-keystrokes: Tables | needs capability |
| Ctrl+Win+K | Temporary PlaceMarker: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: PlaceMarkers | needs capability |
| Ctrl+Shift+K | Manage PlaceMarkers: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: PlaceMarkers | needs capability |
| 7, then to, then 0 | Read or move to PlaceMarkers 1 to 4: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: PlaceMarkers | needs capability |
| CAPS, then LOCK+SPACEBAR, then M | Select from PlaceMarker: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: PlaceMarkers | needs capability |
| Kasa+Shift+F1 | Display element: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Elements | needs capability |
| Kasa+Ctrl+Shift+F1 | Element details: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Elements | needs capability |
| Kasa+Ctrl+Enter | Activate mouse over: Kasa cannot do this yet. | web page | - | jaws-keystrokes: Elements | needs capability |
| Kasa+, | Read the current letter (twice: phonetic, as in alpha). | anywhere | - | jaws-keystrokes: Reading | implemented |
| Kasa+M | Prior character: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Kasa+. | Next character: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Kasa+K | Read the current word (twice: spell it). | anywhere | - | jaws-keystrokes: Reading | implemented |
| Kasa+J | Prior word: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Kasa+L | Next word: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Kasa+I | Read the current line (twice: spell it). | anywhere | - | jaws-keystrokes: Reading | implemented |
| Kasa+U | Prior line: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Kasa+O | Next line: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Kasa+H | Say sentence: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Kasa+Y | Prior sentence: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Kasa+N | Next sentence: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Kasa+Ctrl+I | Say paragraph: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Kasa+Ctrl+U | Prior or next paragraph: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Kasa+Shift+J | Say to cursor: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Kasa+Shift+L | Say from cursor: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Left | Rewind, fast forward, rate during say all: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Kasa+5 | Say colour: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Ctrl+Alt+PageUp | Voice rate up for now: Kasa does this with its own key (speech rate up); this key is not taken. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Ctrl+Alt+PageDown | Voice rate down for now: Kasa does this with its own key (speech rate down); this key is not taken. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Ctrl+Alt+Win+PageUp | Voice rate up, kept: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Kasa+Ctrl+Down | Skim reading: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Kasa+Ctrl+Shift+Down | Skim reading preferences: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | jaws-keystrokes: Reading | product specific |
| CAPS, then LOCK+SPACEBAR, then S | Speech mode: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Reading | needs capability |
| Ctrl | Stop speech. | anywhere | - | jaws-keystrokes: Informational | implemented |
| Kasa+F | Report the formatting where the cursor is. | anywhere | - | jaws-keystrokes: Informational | implemented |
| Kasa+Shift+F3 | Find the previous match. | anywhere | - | jaws-keystrokes: Informational | implemented |
| Kasa+Shift+Y | Top line of window: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Informational | needs capability |
| Kasa+Shift+N | Bottom line of window: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Informational | needs capability |
| Kasa+Shift+A | Read the text selected in the program you are in. | anywhere | - | jaws-keystrokes: Informational | implemented |
| Kasa+Ctrl+V | Application version: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Informational | needs capability |
| Kasa+Shift+; | Touch cursor: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Cursors | needs capability |
| Kasa+' | PC cursor to JAWS cursor: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Cursors | needs capability |
| Kasa+[ | Move the mouse pointer to the focused item or object. | anywhere | - | jaws-keystrokes: Cursors | implemented |
| Kasa+8 | Click the left mouse button where the pointer is. | anywhere | - | jaws-keystrokes: Cursors | implemented |
| Kasa+9 | Click the right mouse button where the pointer is. | anywhere | - | jaws-keystrokes: Cursors | implemented |
| Kasa+Ctrl+8 | Drag and drop: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Cursors | needs capability |
| Kasa+R | Restrict JAWS cursor: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Cursors | needs capability |
| Kasa+E | Default button: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Dialogs | needs capability |
| Kasa+B | Read the window from the top: a page from its start, a dialog's text. | anywhere | - | jaws-keystrokes: Dialogs | implemented |
| Kasa+C | Word in context: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Dialogs | needs capability |
| Kasa+Shift+, | Control hot key: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Dialogs | needs capability |
| Alt+Down | Open or close combo box: Windows or the program handles this key; Kasa lets it through. | anywhere | - | jaws-keystrokes: Dialogs | app owned |
| CAPS, then LOCK+SPACEBAR, then J | Command search: Kasa does this with its own key (open help search); this key is not taken. | anywhere | - | jaws-keystrokes: Help | needs capability |
| Kasa+F1 | Search the list of Kasa commands by name. | anywhere | - | jaws-keystrokes: Help | implemented |
| Kasa+Ctrl+Shift+H | Search the list of Kasa commands by name. | anywhere | - | jaws-keystrokes: Help | implemented |
| Kasa+W | Windows key help: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Help | needs capability |
| Kasa+Ctrl+Shift+J | Kasa settings: start at sign in, keyboard layout, mouse, hints and more. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Escape | Build the page view again, to catch what changed. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+V | Kasa settings: start at sign in, keyboard layout, mouse, hints and more. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+F2 | JAWS manager: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | jaws-keystrokes: Miscellaneous | product specific |
| Kasa+F4 | Turn Kasa off (press twice to confirm). | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+F10 | Window list: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Miscellaneous | needs capability |
| Kasa+F11 | System tray icons: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Miscellaneous | needs capability |
| Kasa+F12 | Say the time on demand. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+G | Type your own name for the control in focus. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Ctrl+G | AI: describe the focused item, image or window. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Alt+W | Read the words in the window or item you are on. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| Kasa+Shift+V | Virtualize control: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Miscellaneous | needs capability |
| Kasa+Alt+S | Select scheme: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | jaws-keystrokes: Miscellaneous | product specific |
| Ctrl+Win+L | Select language: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Miscellaneous | needs capability |
| Kasa+Ctrl+S | Choose any voice of the current synthesizer. | anywhere | - | jaws-keystrokes: Miscellaneous | implemented |
| CAPS, then LOCK+CTRL+1, then to, then 0 | List view columns 1 to 10: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Miscellaneous | needs capability |
| Kasa+Win+C | Copy to FSClipboard: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | jaws-keystrokes: Miscellaneous | product specific |
| CAPS, then LOCK+SPACEBAR, then H | Speech history: Kasa does this with its own key (open speech history); this key is not taken. | anywhere | - | jaws-keystrokes: Miscellaneous | needs capability |
| CAPS, then LOCK+SPACEBAR, then D | Audio ducking: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Miscellaneous | needs capability |
| CAPS, then LOCK+SPACEBAR, then Z | Default mode: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | jaws-keystrokes: Miscellaneous | product specific |
| CAPS, then LOCK+SPACEBAR, then F11 | Screen shade: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Miscellaneous | needs capability |
| Ctrl+Shift+[ | Frame corners and window: This belongs to the other screen reader itself; Kasa has no such tool. | web page | - | jaws-keystrokes: Frames | product specific |
| Kasa+Alt+T | Tandem session keys: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | jaws-keystrokes: Tandem | product specific |
| CAPS, then LOCK+SPACEBAR, then R | Research It: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | jaws-keystrokes: Research It | product specific |
| Kasa+Win+R | Primary lookup: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | jaws-keystrokes: Research It | product specific |
| CAPS, then LOCK+SPACEBAR, then O, then A | From camera or scanner: Kasa does this with its own key (read paper); this key is not taken. | anywhere | - | jaws-keystrokes: OCR | needs capability |
| CAPS, then LOCK+SPACEBAR, then O, then F | Selected image file: Kasa does this with its own key (read paper); this key is not taken. | anywhere | - | jaws-keystrokes: OCR | needs capability |
| CAPS, then LOCK+SPACEBAR, then O, then R | Image into Word: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: OCR | needs capability |
| CAPS, then LOCK+SPACEBAR, then O, then D | Open PDF: Kasa does this with its own key (read pdf); this key is not taken. | anywhere | - | jaws-keystrokes: OCR | needs capability |
| CAPS, then LOCK+SPACEBAR, then O, then W | Application window: Kasa does this with its own key (ocr focused); this key is not taken. | anywhere | - | jaws-keystrokes: OCR | needs capability |
| CAPS, then LOCK+SPACEBAR, then O, then S | Entire screen: Kasa does this with its own key (ai recognize); this key is not taken. | anywhere | - | jaws-keystrokes: OCR | needs capability |
| CAPS, then LOCK+SPACEBAR, then O, then C | Selected control: Kasa does this with its own key (ocr focused); this key is not taken. | anywhere | - | jaws-keystrokes: OCR | needs capability |
| CAPS, then LOCK+SPACEBAR, then O, then Q | Cancel recognition: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: OCR | needs capability |
| CAPS, then LOCK+SPACEBAR, then P, then A | From camera or scanner: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Picture Smart | needs capability |
| CAPS, then LOCK+SPACEBAR, then P, then F | Selected image file: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Picture Smart | needs capability |
| CAPS, then LOCK+SPACEBAR, then P, then B | Clipboard image: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Picture Smart | needs capability |
| CAPS, then LOCK+SPACEBAR, then P, then C | Current control: Kasa does this with its own key (ai describe); this key is not taken. | anywhere | - | jaws-keystrokes: Picture Smart | needs capability |
| CAPS, then LOCK+SPACEBAR, then E, then O | Mouse echo on or off: Kasa does this with its own key (mouse tracking); this key is not taken. | anywhere | - | jaws-keystrokes: Mouse echo | needs capability |
| CAPS, then LOCK+SPACEBAR, then E, then C | Echo character, word, line, paragraph: Kasa cannot do this yet. | anywhere | - | jaws-keystrokes: Mouse echo | needs capability |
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
| Kasa+F2 | Send the next key straight to the program. | anywhere | - | nvda-quickref: General | implemented |
| Kasa+Space | Switch between browse mode and focus mode. | web page | - | nvda-quickref: Browse mode | implemented |
| Kasa+F7 | Elements list: headings, links, landmarks and form fields, chosen by letter. | web page | - | nvda-quickref: Browse mode | implemented |
| Kasa+Ctrl+F | Find text in the document. | web page | - | nvda-quickref: Browse mode | implemented |
| Kasa+Numpad5 | Say the object you are reviewing (the focus, or the object you explore with Kasa+N). | anywhere | - | nvda-quickref: Object navigation | implemented |
| Kasa+R | Read the words in the item you are on with text recognition. | anywhere | - | nvda-quickref: OCR | implemented |
| Ctrl+Alt+N | Start or restart: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | nvda-userguide: Basic | product specific |
| Ctrl | Stop speech. | anywhere | - | nvda-userguide: Basic | implemented |
| Shift | Pause or resume speech. | anywhere | - | nvda-userguide: Basic | implemented |
| Kasa+X | Repeat the last thing Kasa said. | anywhere | - | nvda-userguide: Basic | implemented |
| Kasa+Ctrl+X | Copy the last thing Kasa said to the clipboard. | anywhere | - | nvda-userguide: Basic | implemented |
| Kasa+N | Kasa settings: start at sign in, keyboard layout, mouse, hints and more. | anywhere | - | nvda-userguide: Basic | implemented |
| Kasa+Q | Turn Kasa off (press twice to confirm). | anywhere | - | nvda-userguide: Basic | implemented |
| Kasa+Shift+S | Sleep mode: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Basic | needs capability |
| Kasa+F12 | Say the time, date and battery level. | anywhere | - | nvda-userguide: System information | implemented |
| Kasa+Shift+B | Say the time, date and battery level. | anywhere | - | nvda-userguide: System information | implemented |
| Kasa+C | Say the text on the clipboard. | anywhere | - | nvda-userguide: System information | implemented |
| Kasa+S | Cycle speech mode: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Speech modes | needs capability |
| Kasa+B | Read the window from the top: a page from its start, a dialog's text. | anywhere | - | nvda-userguide: Focus | implemented |
| Kasa+End | Status bar: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Focus | needs capability |
| Shift+Numpad2 | Shortcut key: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Focus | needs capability |
| Kasa+F | Report the formatting where the cursor is. | anywhere | - | nvda-userguide: Caret | implemented |
| Kasa+K | Link destination: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Caret | needs capability |
| Kasa+NumpadDecimal | Caret location: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Caret | needs capability |
| Alt+Down | Next sentence: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: Caret | app owned |
| Alt+Up | Previous sentence: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: Caret | app owned |
| Ctrl+Alt+Left | Move between table cells. | tables | - | nvda-userguide: Tables | implemented |
| Ctrl+Alt+Right | Move between table cells. | tables | - | nvda-userguide: Tables | implemented |
| Ctrl+Alt+Up | Move between table cells. | tables | - | nvda-userguide: Tables | implemented |
| Ctrl+Alt+Down | Move between table cells. | tables | - | nvda-userguide: Tables | implemented |
| Ctrl+Alt+Home | First column: Kasa cannot do this yet. | tables | - | nvda-userguide: Tables | needs capability |
| Ctrl+Alt+End | Last column: Kasa cannot do this yet. | tables | - | nvda-userguide: Tables | needs capability |
| Ctrl+Alt+PageUp | First row: Kasa cannot do this yet. | tables | - | nvda-userguide: Tables | needs capability |
| Ctrl+Alt+PageDown | Last row: Kasa cannot do this yet. | tables | - | nvda-userguide: Tables | needs capability |
| Kasa+Ctrl+Alt+Down | Say all in column: Kasa cannot do this yet. | tables | - | nvda-userguide: Tables | needs capability |
| Kasa+Ctrl+Alt+Right | Say all in row: Kasa cannot do this yet. | tables | - | nvda-userguide: Tables | needs capability |
| Kasa+Ctrl+Alt+Up | Read entire column: Kasa cannot do this yet. | tables | - | nvda-userguide: Tables | needs capability |
| Kasa+Ctrl+Alt+Left | Read entire row: Kasa cannot do this yet. | tables | - | nvda-userguide: Tables | needs capability |
| Kasa+Numpad8 | Review the object that holds this one. | anywhere | - | nvda-userguide: Objects | implemented |
| Kasa+Numpad4 | Review the previous object. | anywhere | - | nvda-userguide: Objects | implemented |
| Kasa+Numpad9 | Previous object, flattened: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Objects | needs capability |
| Kasa+Numpad6 | Review the next object. | anywhere | - | nvda-userguide: Objects | implemented |
| Kasa+Numpad3 | Next object, flattened: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Objects | needs capability |
| Kasa+Numpad2 | Review the first object inside. | anywhere | - | nvda-userguide: Objects | implemented |
| Kasa+NumpadMinus | Follow Windows focus again. | anywhere | - | nvda-userguide: Objects | implemented |
| Kasa+NumpadEnter | Activate the object you are reviewing. | anywhere | - | nvda-userguide: Objects | implemented |
| Kasa+Shift+NumpadMinus | Focus to navigator object: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Objects | needs capability |
| Kasa+Shift+NumpadDecimal | Review cursor location: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Objects | needs capability |
| Shift+Numpad7 | Top line: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Review | needs capability |
| Numpad7 | Previous line: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Review | needs capability |
| Numpad8 | Read the current line (twice: spell it). | anywhere | - | nvda-userguide: Review | implemented |
| Numpad9 | Next line: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Review | needs capability |
| Shift+Numpad9 | Bottom line: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Review | needs capability |
| Numpad4 | Previous word: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Review | needs capability |
| Numpad5 | Read the current word (twice: spell it). | anywhere | - | nvda-userguide: Review | implemented |
| Numpad6 | Next word: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Review | needs capability |
| Shift+Numpad1 | Start of line: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Review | needs capability |
| Numpad1 | Previous character: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Review | needs capability |
| Numpad2 | Read the current letter (twice: phonetic, as in alpha). | anywhere | - | nvda-userguide: Review | implemented |
| Numpad3 | Next character: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Review | needs capability |
| Shift+Numpad3 | End of line: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Review | needs capability |
| Kasa+PageUp | Previous page: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Review | needs capability |
| Kasa+PageDown | Next page: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Review | needs capability |
| Kasa+Alt+Home | Start of selection: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Review | needs capability |
| Kasa+Alt+End | End of selection: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Review | needs capability |
| NumpadPlus | Say all: read on from here until a key is pressed. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+F9 | Mark the start of text to copy. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+F10 | Copy from the mark to here. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+Shift+F9 | Move to marked start: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Review | needs capability |
| Kasa+Shift+F | Report the formatting where the cursor is. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+Numpad7 | Next review mode: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Review modes | needs capability |
| Kasa+Numpad1 | Previous review mode: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Review modes | needs capability |
| NumpadSlash | Click the left mouse button where the pointer is. | anywhere | - | nvda-userguide: Mouse | implemented |
| Shift+NumpadSlash | Left button lock: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Mouse | needs capability |
| NumpadStar | Click the right mouse button where the pointer is. | anywhere | - | nvda-userguide: Mouse | implemented |
| Shift+NumpadStar | Right button lock: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Mouse | needs capability |
| Kasa+NumpadSlash | Move the mouse pointer to the focused item or object. | anywhere | - | nvda-userguide: Mouse | implemented |
| Kasa+NumpadStar | Navigator to object under mouse: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Mouse | needs capability |
| Escape | Leave focus mode and go back to browsing. | web page | - | nvda-userguide: Browse mode | implemented |
| Kasa+F5 | Build the page view again, to catch what changed. | web page | - | nvda-userguide: Browse mode | implemented |
| Kasa+F3 | Find the next match. | web page | - | nvda-userguide: Browse mode | implemented |
| Kasa+Shift+F3 | Find the previous match. | web page | - | nvda-userguide: Browse mode | implemented |
| Kasa+Ctrl+Space | Containing document: Kasa cannot do this yet. | web page | - | nvda-userguide: Browse mode | needs capability |
| Kasa+Shift+F10 | Native selection mode: Kasa cannot do this yet. | web page | - | nvda-userguide: Browse mode | needs capability |
| Shift+, | Start of container: Kasa cannot do this yet. | web page | - | nvda-userguide: Browse mode | needs capability |
| , | Past end of container: Kasa cannot do this yet. | web page | - | nvda-userguide: Browse mode | needs capability |
| H | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| L | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| I | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| T | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| K | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| N | Text after links: Kasa cannot do this yet. | web page | - | nvda-userguide: Single letters | needs capability |
| F | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| U | Unvisited link: Kasa cannot do this yet. | web page | - | nvda-userguide: Single letters | needs capability |
| V | Visited link: Kasa cannot do this yet. | web page | - | nvda-userguide: Single letters | needs capability |
| E | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| B | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| X | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| C | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| R | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| Q | Block quote: Kasa cannot do this yet. | web page | - | nvda-userguide: Single letters | needs capability |
| S | Separator: Kasa cannot do this yet. | web page | - | nvda-userguide: Single letters | needs capability |
| M | Frame: Kasa cannot do this yet. | web page | - | nvda-userguide: Single letters | needs capability |
| G | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| D | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| O | Embedded object: Kasa cannot do this yet. | web page | - | nvda-userguide: Single letters | needs capability |
| 1, then to, then 6 | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| 7, then to, then 9 | Heading levels 7 to 9: Kasa cannot do this yet. | web page | - | nvda-userguide: Single letters | needs capability |
| A | Annotation: Kasa cannot do this yet. | web page | - | nvda-userguide: Single letters | needs capability |
| P | Text paragraph: Kasa cannot do this yet. | web page | - | nvda-userguide: Single letters | needs capability |
| W | Spelling error: Kasa cannot do this yet. | web page | - | nvda-userguide: Single letters | needs capability |
| Kasa+Alt+M | Interact with math: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Math | needs capability |
| in, then math | Math navigation keys (arrows, Home, End, Space, numbers): Kasa cannot do this yet. | anywhere | - | nvda-userguide: Math | needs capability |
| Kasa+Ctrl+Escape | Screen curtain: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Vision | needs capability |
| Kasa+Shift+W | Magnifier on or off: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Magnifier | needs capability |
| Kasa+Shift+= | Zoom in: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Magnifier | needs capability |
| Kasa+Shift+- | Zoom out: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Magnifier | needs capability |
| Kasa+Shift+I | Colour filters: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Magnifier | needs capability |
| Kasa+Shift+L | Screen overview: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Magnifier | needs capability |
| Kasa+Alt+Left | Pan left: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Magnifier | needs capability |
| Kasa+Alt+Right | Pan right: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Magnifier | needs capability |
| Kasa+Alt+Up | Pan up: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Magnifier | needs capability |
| Kasa+Alt+Down | Pan down: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Magnifier | needs capability |
| Kasa+Alt+Shift+Left | Pan to left edge: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Magnifier | needs capability |
| Kasa+Alt+Shift+Right | Pan to right edge: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Magnifier | needs capability |
| Kasa+Alt+Shift+Up | Pan to top edge: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Magnifier | needs capability |
| Kasa+Alt+Shift+Down | Pan to bottom edge: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Magnifier | needs capability |
| Kasa+Shift+C | Set column headers: Kasa cannot do this yet. | tables | - | nvda-userguide: Excel and Word | needs capability |
| Kasa+Shift+R | Set row headers: Kasa cannot do this yet. | tables | - | nvda-userguide: Excel and Word | needs capability |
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
| Kasa+Ctrl+PageUp | Increase in large steps: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Settings ring | needs capability |
| Kasa+Ctrl+Down | Voice settings: decrease or previous value. | anywhere | - | nvda-userguide: Settings ring | implemented |
| Kasa+Ctrl+PageDown | Decrease in large steps: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Settings ring | needs capability |
| Kasa+Alt+S | Cycle sound split: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Sound split | needs capability |
| Kasa+Ctrl+C | Save configuration: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | nvda-userguide: Configuration | product specific |
| Kasa+Ctrl+R | Revert configuration: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | nvda-userguide: Configuration | product specific |
| Kasa+Alt+R | Remote connection: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | nvda-userguide: Remote access | product specific |
| Kasa+Alt+Tab | Toggle control: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | nvda-userguide: Remote access | product specific |
| Kasa+F1 | Log viewer: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | nvda-userguide: Tools | product specific |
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
| Kasa+F2 | Send the next key straight to the program. | anywhere | - | nvda-quickref: General | implemented |
| Kasa+Space | Switch between browse mode and focus mode. | web page | - | nvda-quickref: Browse mode | implemented |
| Kasa+F7 | Elements list: headings, links, landmarks and form fields, chosen by letter. | web page | - | nvda-quickref: Browse mode | implemented |
| Kasa+Ctrl+F | Find text in the document. | web page | - | nvda-quickref: Browse mode | implemented |
| Kasa+Shift+O | Say the object you are reviewing (the focus, or the object you explore with Kasa+N). | anywhere | - | nvda-quickref: Object navigation | implemented |
| Kasa+R | Read the words in the item you are on with text recognition. | anywhere | - | nvda-quickref: OCR | implemented |
| Kasa+Ctrl+A | Call the Kasa voice assistant. | anywhere | - | kasa: Kasa features | implemented |
| Ctrl+Alt+N | Start or restart: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | nvda-userguide: Basic | product specific |
| Ctrl | Stop speech. | anywhere | - | nvda-userguide: Basic | implemented |
| Shift | Pause or resume speech. | anywhere | - | nvda-userguide: Basic | implemented |
| Kasa+X | Repeat the last thing Kasa said. | anywhere | - | nvda-userguide: Basic | implemented |
| Kasa+Ctrl+X | Copy the last thing Kasa said to the clipboard. | anywhere | - | nvda-userguide: Basic | implemented |
| Kasa+N | Kasa settings: start at sign in, keyboard layout, mouse, hints and more. | anywhere | - | nvda-userguide: Basic | implemented |
| Kasa+Q | Turn Kasa off (press twice to confirm). | anywhere | - | nvda-userguide: Basic | implemented |
| Kasa+Shift+Z | Sleep mode: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Basic | needs capability |
| Kasa+F12 | Say the time, date and battery level. | anywhere | - | nvda-userguide: System information | implemented |
| Kasa+Shift+B | Say the time, date and battery level. | anywhere | - | nvda-userguide: System information | implemented |
| Kasa+C | Say the text on the clipboard. | anywhere | - | nvda-userguide: System information | implemented |
| Kasa+S | Cycle speech mode: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Speech modes | needs capability |
| Kasa+B | Read the window from the top: a page from its start, a dialog's text. | anywhere | - | nvda-userguide: Focus | implemented |
| Kasa+Shift+End | Status bar: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Focus | needs capability |
| Kasa+Ctrl+Shift+. | Shortcut key: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Focus | needs capability |
| Kasa+F | Report the formatting where the cursor is. | anywhere | - | nvda-userguide: Caret | implemented |
| Kasa+K | Link destination: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Caret | needs capability |
| Kasa+Delete | Caret location: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Caret | needs capability |
| Alt+Down | Next sentence: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: Caret | app owned |
| Alt+Up | Previous sentence: Windows or the program handles this key; Kasa lets it through. | anywhere | - | nvda-userguide: Caret | app owned |
| Ctrl+Alt+Left | Move between table cells. | tables | - | nvda-userguide: Tables | implemented |
| Ctrl+Alt+Right | Move between table cells. | tables | - | nvda-userguide: Tables | implemented |
| Ctrl+Alt+Up | Move between table cells. | tables | - | nvda-userguide: Tables | implemented |
| Ctrl+Alt+Down | Move between table cells. | tables | - | nvda-userguide: Tables | implemented |
| Ctrl+Alt+Home | First column: Kasa cannot do this yet. | tables | - | nvda-userguide: Tables | needs capability |
| Ctrl+Alt+End | Last column: Kasa cannot do this yet. | tables | - | nvda-userguide: Tables | needs capability |
| Ctrl+Alt+PageUp | First row: Kasa cannot do this yet. | tables | - | nvda-userguide: Tables | needs capability |
| Ctrl+Alt+PageDown | Last row: Kasa cannot do this yet. | tables | - | nvda-userguide: Tables | needs capability |
| Kasa+Ctrl+Alt+Down | Say all in column: Kasa cannot do this yet. | tables | - | nvda-userguide: Tables | needs capability |
| Kasa+Ctrl+Alt+Right | Say all in row: Kasa cannot do this yet. | tables | - | nvda-userguide: Tables | needs capability |
| Kasa+Ctrl+Alt+Up | Read entire column: Kasa cannot do this yet. | tables | - | nvda-userguide: Tables | needs capability |
| Kasa+Ctrl+Alt+Left | Read entire row: Kasa cannot do this yet. | tables | - | nvda-userguide: Tables | needs capability |
| Kasa+Shift+Up | Review the object that holds this one. | anywhere | - | nvda-userguide: Objects | implemented |
| Kasa+Shift+Left | Review the previous object. | anywhere | - | nvda-userguide: Objects | implemented |
| Kasa+Shift+[ | Previous object, flattened: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Objects | needs capability |
| Kasa+Shift+Right | Review the next object. | anywhere | - | nvda-userguide: Objects | implemented |
| Kasa+Shift+] | Next object, flattened: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Objects | needs capability |
| Kasa+Shift+Down | Review the first object inside. | anywhere | - | nvda-userguide: Objects | implemented |
| Kasa+Backspace | Follow Windows focus again. | anywhere | - | nvda-userguide: Objects | implemented |
| Kasa+Enter | Activate the object you are reviewing. | anywhere | - | nvda-userguide: Objects | implemented |
| Kasa+Shift+Backspace | Focus to navigator object: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Objects | needs capability |
| Kasa+Shift+Delete | Review cursor location: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Objects | needs capability |
| Kasa+Ctrl+Home | Top line: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Review | needs capability |
| Kasa+Up | Previous line: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Review | needs capability |
| Kasa+Shift+. | Read the current line (twice: spell it). | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+Down | Next line: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Review | needs capability |
| Kasa+Ctrl+End | Bottom line: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Review | needs capability |
| Kasa+Ctrl+Left | Previous word: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Review | needs capability |
| Kasa+Ctrl+. | Read the current word (twice: spell it). | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+Ctrl+Right | Next word: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Review | needs capability |
| Kasa+Home | Start of line: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Review | needs capability |
| Kasa+Left | Previous character: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Review | needs capability |
| Kasa+. | Read the current letter (twice: phonetic, as in alpha). | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+Right | Next character: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Review | needs capability |
| Kasa+End | End of line: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Review | needs capability |
| Kasa+Shift+PageUp | Previous page: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Review | needs capability |
| Kasa+Shift+PageDown | Next page: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Review | needs capability |
| Kasa+Alt+Home | Start of selection: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Review | needs capability |
| Kasa+Alt+End | End of selection: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Review | needs capability |
| Kasa+Shift+A | Say all: read on from here until a key is pressed. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+F9 | Mark the start of text to copy. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+F10 | Copy from the mark to here. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+Shift+F9 | Move to marked start: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Review | needs capability |
| Kasa+Shift+F | Report the formatting where the cursor is. | anywhere | - | nvda-userguide: Review | implemented |
| Kasa+PageUp | Next review mode: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Review modes | needs capability |
| Kasa+PageDown | Previous review mode: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Review modes | needs capability |
| Kasa+[ | Click the left mouse button where the pointer is. | anywhere | - | nvda-userguide: Mouse | implemented |
| Kasa+Ctrl+[ | Left button lock: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Mouse | needs capability |
| Kasa+] | Click the right mouse button where the pointer is. | anywhere | - | nvda-userguide: Mouse | implemented |
| Kasa+Ctrl+] | Right button lock: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Mouse | needs capability |
| Kasa+Shift+M | Move the mouse pointer to the focused item or object. | anywhere | - | nvda-userguide: Mouse | implemented |
| Kasa+Shift+N | Navigator to object under mouse: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Mouse | needs capability |
| Escape | Leave focus mode and go back to browsing. | web page | - | nvda-userguide: Browse mode | implemented |
| Kasa+F5 | Build the page view again, to catch what changed. | web page | - | nvda-userguide: Browse mode | implemented |
| Kasa+F3 | Find the next match. | web page | - | nvda-userguide: Browse mode | implemented |
| Kasa+Shift+F3 | Find the previous match. | web page | - | nvda-userguide: Browse mode | implemented |
| Kasa+Ctrl+Space | Containing document: Kasa cannot do this yet. | web page | - | nvda-userguide: Browse mode | needs capability |
| Kasa+Shift+F10 | Native selection mode: Kasa cannot do this yet. | web page | - | nvda-userguide: Browse mode | needs capability |
| Shift+, | Start of container: Kasa cannot do this yet. | web page | - | nvda-userguide: Browse mode | needs capability |
| , | Past end of container: Kasa cannot do this yet. | web page | - | nvda-userguide: Browse mode | needs capability |
| H | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| L | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| I | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| T | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| K | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| N | Text after links: Kasa cannot do this yet. | web page | - | nvda-userguide: Single letters | needs capability |
| F | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| U | Unvisited link: Kasa cannot do this yet. | web page | - | nvda-userguide: Single letters | needs capability |
| V | Visited link: Kasa cannot do this yet. | web page | - | nvda-userguide: Single letters | needs capability |
| E | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| B | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| X | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| C | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| R | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| Q | Block quote: Kasa cannot do this yet. | web page | - | nvda-userguide: Single letters | needs capability |
| S | Separator: Kasa cannot do this yet. | web page | - | nvda-userguide: Single letters | needs capability |
| M | Frame: Kasa cannot do this yet. | web page | - | nvda-userguide: Single letters | needs capability |
| G | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| D | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| O | Embedded object: Kasa cannot do this yet. | web page | - | nvda-userguide: Single letters | needs capability |
| 1, then to, then 6 | Browse mode letter: move to the next element of this kind (Shift: previous). | web page | - | nvda-userguide: Single letters | implemented |
| 7, then to, then 9 | Heading levels 7 to 9: Kasa cannot do this yet. | web page | - | nvda-userguide: Single letters | needs capability |
| A | Annotation: Kasa cannot do this yet. | web page | - | nvda-userguide: Single letters | needs capability |
| P | Text paragraph: Kasa cannot do this yet. | web page | - | nvda-userguide: Single letters | needs capability |
| W | Spelling error: Kasa cannot do this yet. | web page | - | nvda-userguide: Single letters | needs capability |
| Kasa+Alt+M | Interact with math: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Math | needs capability |
| in, then math | Math navigation keys (arrows, Home, End, Space, numbers): Kasa cannot do this yet. | anywhere | - | nvda-userguide: Math | needs capability |
| Kasa+Ctrl+Escape | Screen curtain: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Vision | needs capability |
| Kasa+Shift+W | Magnifier on or off: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Magnifier | needs capability |
| Kasa+Shift+= | Zoom in: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Magnifier | needs capability |
| Kasa+Shift+- | Zoom out: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Magnifier | needs capability |
| Kasa+Shift+I | Colour filters: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Magnifier | needs capability |
| Kasa+Shift+L | Screen overview: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Magnifier | needs capability |
| Kasa+Alt+Left | Pan left: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Magnifier | needs capability |
| Kasa+Alt+Right | Pan right: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Magnifier | needs capability |
| Kasa+Alt+Up | Pan up: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Magnifier | needs capability |
| Kasa+Alt+Down | Pan down: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Magnifier | needs capability |
| Kasa+Alt+Shift+Left | Pan to left edge: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Magnifier | needs capability |
| Kasa+Alt+Shift+Right | Pan to right edge: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Magnifier | needs capability |
| Kasa+Alt+Shift+Up | Pan to top edge: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Magnifier | needs capability |
| Kasa+Alt+Shift+Down | Pan to bottom edge: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Magnifier | needs capability |
| Kasa+Shift+C | Set column headers: Kasa cannot do this yet. | tables | - | nvda-userguide: Excel and Word | needs capability |
| Kasa+Shift+R | Set row headers: Kasa cannot do this yet. | tables | - | nvda-userguide: Excel and Word | needs capability |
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
| Kasa+Ctrl+Shift+PageUp | Increase in large steps: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Settings ring | needs capability |
| Kasa+Ctrl+Shift+Down | Voice settings: decrease or previous value. | anywhere | - | nvda-userguide: Settings ring | implemented |
| Kasa+Ctrl+Shift+PageDown | Decrease in large steps: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Settings ring | needs capability |
| Kasa+Alt+S | Cycle sound split: Kasa cannot do this yet. | anywhere | - | nvda-userguide: Sound split | needs capability |
| Kasa+Ctrl+C | Save configuration: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | nvda-userguide: Configuration | product specific |
| Kasa+Ctrl+R | Revert configuration: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | nvda-userguide: Configuration | product specific |
| Kasa+Alt+R | Remote connection: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | nvda-userguide: Remote access | product specific |
| Kasa+Alt+Tab | Toggle control: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | nvda-userguide: Remote access | product specific |
| Kasa+F1 | Log viewer: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | nvda-userguide: Tools | product specific |
| Kasa+Ctrl+Shift+F1 | Copy log fragment: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | nvda-userguide: Tools | product specific |
| Kasa+Ctrl+F3 | Reload plugins: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | nvda-userguide: Tools | product specific |
| Kasa+Ctrl+F1 | Loaded app module: This belongs to the other screen reader itself; Kasa has no such tool. | anywhere | - | nvda-userguide: Tools | product specific |

## Layered commands

- `classic.space`: J = open_help_search, H = open_speech_history, O = layer:classic.space.o, P = layer:classic.space.p, E = layer:classic.space.e
- `classic.space.o`: W = ocr_focused, A = read_paper, F = read_paper, D = read_pdf, S = ai_recognize, C = ocr_focused
- `classic.space.p`: C = ai_describe
- `classic.space.e`: O = mouse_tracking
