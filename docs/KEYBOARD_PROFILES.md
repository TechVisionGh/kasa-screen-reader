# Kasa keyboard profiles: shortcut manifest and coverage

Generated from `src/kasa_sr/core/keyboard_profiles.py`. Do not edit by hand.

Kasa means the profile's screen reader key (Insert or Caps Lock, chosen with Kasa+Ctrl+Shift+K).

## References

- `jaws-hotkeys`: Freedom Scientific, JAWS Hotkeys (desktop and laptop tables), JAWS 2026
- `jaws-keystrokes`: Freedom Scientific, JAWS Keystrokes reference, JAWS 2026
- `jaws-web`: Freedom Scientific, JAWS Navigation Quick Keys, JAWS 2026
- `nvda-quickref`: NV Access, NVDA Commands Quick Reference, NVDA 2026.3.2

## Coverage

| Profile | Layout | Implemented | App owned | Needs capability | Product specific |
| --- | --- | --- | --- | --- | --- |
| Kasa Classic | Desktop | 15 | 0 | 0 | 0 |
| Kasa Classic | Laptop | 15 | 0 | 0 | 0 |
| Kasa Navigator | Desktop | 12 | 0 | 0 | 0 |
| Kasa Navigator | Laptop | 12 | 0 | 0 | 0 |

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

## Layered commands

- `classic.space`: J = open_help_search, H = open_speech_history, O = layer:classic.space.o
- `classic.space.o`: W = ocr_focused
