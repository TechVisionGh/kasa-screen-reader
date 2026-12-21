# Kasa Screen Reader — How Windows software is built, and how Kasa reads it

No screen reader supports "every program in the world" one by one. Windows programs expose their contents
through a small number of technologies. Kasa supports each technology, adds app-specific helpers where a
technology falls short, and uses OCR when a program exposes nothing. This table is the map.

Status words: **Built** = code in v0.10.0, unit-tested; **Verified** = confirmed on a real Windows PC;
**Gap** = not covered yet.

## 1. Families of software

| Family | Examples | How it is built | What Kasa uses | Status |
| :--- | :--- | :--- | :--- | :--- |
| Modern Windows apps (UWP / WinUI / XAML) | Settings, Calculator, Store, Mail, Photos | UI Automation natively | UIA focus, values, states, shortcut keys, notifications | Built |
| Classic Win32 dialogs and controls | File Explorer, Notepad, Control Panel, installers, message boxes | MSAA, bridged to UIA by Windows' proxies | UIA (proxied), dialog text read on open, access/shortcut keys | Built |
| WPF | Many line-of-business and banking desktop apps, Visual Studio parts | UIA natively | UIA | Built |
| Windows Forms (.NET) | Older in-house enterprise tools | MSAA + UIA (better from .NET 4.7.1/4.8) | UIA; shortcut keys exposed from .NET 4.7.2 | Built |
| Chromium browsers | Chrome, Edge, Brave, Opera | Native UIA by default from Chrome 138; MSAA/IA2 still supported | UIA browse mode, quick navigation, live regions | Built |
| Firefox | Firefox, Thunderbird | MSAA/IA2 (bridged to UIA) and growing native UIA | UIA browse mode | Built (slower over the bridge) |
| Electron / WebView2 apps | WhatsApp Desktop, Teams, Slack, Discord, Spotify, Outlook (new) | Chromium inside a desktop window | Browse mode like a web page; apps marked role="application" stay in focus mode; per-app memory | Built |
| VS Code, Cursor | Code editors on Electron | role="application", own screen-reader mode | No browse mode (as VS Code recommends); caret reading, typing echo; terminal via live regions | Built |
| Microsoft Office | Word, Excel, PowerPoint, Outlook classic | UIA + Office object model | UIA; Excel: header, value, address, "has formula" via Excel's object model; Kasa+Shift+F formula | Built |
| Microsoft Access | Tables, queries, forms, reports | UIA in datasheets; legacy/custom forms expose little | UIA cells with headers; Access object model gives native field name, displayed text, record and datasheet position on request; no guessed total | Built; Windows acceptance pending |
| Java desktop (Swing/AWT) | Oracle Forms clients, Java banking/telecom back-office, SAP GUI for Java, IntelliJ, Android Studio | Java Access Bridge, not UIA | Java Access Bridge client: bounded focus lookup and read-only visible control review, name, role, states, text value | Built (needs `jabswitch -enable`) |
| Qt applications | VLC, OBS, KeePassXC, many engineering tools | UIA in Qt 6, MSAA in Qt 5 | UIA | Built |
| GTK, Delphi/VCL custom controls | Older engineering and accounting software | Often little or no MSAA | UIA where present; OCR (Kasa+O) otherwise | Partial |
| Flutter desktop | Newer cross-platform apps | Flutter semantics to UIA | UIA | Built |
| Classic console (ConHost) | Command Prompt, PowerShell 5.1 in its own window | UIA text pattern, "text changed" events only | Kasa compares visible text and speaks new lines; review with Kasa+Alt+Up/Down | Built |
| Windows Terminal | PowerShell 7, WSL, cmd tabs | UIA text pattern + UIA notifications for new output | Speaks notifications; review buffer | Built |
| Inaccessible terminals | PuTTY, Git Bash (mintty), MobaXterm, ConEmu | Draw text themselves; no accessible text | OCR review (Kasa+O) and automatic OCR reading of new text (Kasa+Shift+O) | Built |
| Mainframe 3270/5250 emulators | IBM Personal Communications, Rumba, Reflection | Emulator windows; programmable through EHLLAPI | OCR now; EHLLAPI reader planned | Partial / Gap |
| Remote desktop, Citrix, VMware | RDP, Citrix Workspace | Only pictures of the remote screen reach the PC | Read-only local OCR snapshot for known native clients and foreground-bound monitoring with stale-capture rejection; best: install Kasa inside the remote session | Partial |
| PDF | Adobe Reader, Edge PDF, Foxit | Tagged PDF through MSAA/UIA; scanned PDFs are images | UIA; scanned pages via OCR | Partial |
| Games and fully custom-drawn apps | Canvas apps, kiosks | Nothing exposed | OCR; AI screen recognition (Kasa+Shift+R) turns the picture into clickable buttons and fields | Partial |
| Any app with unlabelled controls | Employer-built forms, icon-only toolbars | Controls without names | AI or nearby-text label suggestion, approved labels remembered per app | Built |

## 2. What is spoken when you move with the arrow keys and shortcuts

| Control | Spoken (example) |
| :--- | :--- |
| Menu item | "Save menu item Control S" (access key letter and shortcut) |
| Menu bar | "File menu Alt F" |
| Tree item | "Documents tree item collapsed 2 of 5 level 3" |
| List item | "Report.docx list item selected 4 of 12" |
| Checkbox | "Remember me checkbox not checked" / "checked" |
| Combo box (collapsed, arrows change value) | new value is spoken as it changes |
| Slider, spin box, progress | value spoken on change |
| Table / grid / datasheet cell | column header, value, "row 3 column 2" (Excel: header, value, address, has formula) |
| Tab | "Payments tab 2 of 4 selected" |
| Dialog opening | window title, the dialog's message text, then the focused button |
| Unknown custom control | the program's own role word (e.g. "folder", "message") and status ("3 unread") |
| Typing | each character, each word, Backspace says the deleted letter; passwords silent |
| Caret in text | Left/Right character, Ctrl+Left/Right word, Up/Down line |

## 3. Events Kasa listens to

| Event | Used for |
| :--- | :--- |
| Focus changed | instant announcement (plus a 50 ms safety poll) |
| UIA Notification | app announcements: "Saved", calculator results, Windows Terminal output |
| Live region changed | chat messages, form errors and status in web apps |
| Value polling on focused control | combo boxes and sliders that change without moving focus |
| Visible-text comparison | classic console output |
| OCR comparison | output of inaccessible programs (Kasa+Shift+O) |

## 4. Known gaps and planned work
- EHLLAPI reader for 3270/5250 emulators (exact field-by-field mainframe access).
- Word and Outlook object-model helpers (spelling errors, tracked changes, message headers).
- Full table navigation commands (Ctrl+Alt+arrows) in browse mode.
- Braille display drivers and the magnifier (designed, not yet connected).
- Running Kasa with uiAccess (signed build in Program Files) to read admin windows and UAC prompts.

## 5. Sources
- Chromium native UI Automation default from Chrome 138: https://developer.chrome.com/blog/windows-uia-support-update
- Windows Terminal UIA notifications and ConHost text-changed events: https://github.com/microsoft/terminal (spec #13666)
- VS Code recommends focus mode for NVDA: https://code.visualstudio.com/docs/editor/accessibility
- UIA AcceleratorKey and AccessKey (shortcut keys in .NET 4.7.2+): https://learn.microsoft.com/en-us/accessibility-tools-docs/items/winforms/menuitem_acceleratorkey
- UIA notification events (Windows 10 1709+): https://learn.microsoft.com/en-us/windows/win32/api/uiautomationclient/nn-uiautomationclient-iuiautomationnotificationeventhandler
- Java Access Bridge API: https://docs.oracle.com/en/java/javase/24/access/java-access-bridge-api.html
- Access table and form accessibility, and the limits of legacy forms: https://techcommunity.microsoft.com/blog/accessblog/accessibility-updates-in-access/75244 and https://support.microsoft.com/en-au/office/troubleshoot-voice-access-issues-with-microsoft-access-form-fields-9de0b2a4-c500-496a-99c5-7a846c63c317
- Windows OCR from Windows PowerShell 5.1: https://learn.microsoft.com/windows/powertoys/text-extractor
- mintty bypasses the Windows console: https://groups.google.com/g/git-for-windows/c/jgru0i0cDss
- EHLLAPI for 3270 emulators: https://www.ibm.com/support/knowledgecenter/en/SSEQ5Y_6.0.0/com.ibm.pcomm.doc/books/html/emulator_programming07.htm

## 6. Workplace and studio control review (0.55.66)

Kasa+Alt+Shift+J categorizes foreground UIA controls in Office, general business applications and
supported studio programs. Access additionally attempts a read-only native form-definition field list
when no UIA form fields are available. No payment, submission, record edit, plugin edit or auto-retry
is performed. Kasa does not claim that a particular bank/telecom product or a DAW plugin works
end-to-end without a real Windows acceptance test.

Next: test with sample Access forms/queries/reports, sanitized bank and telecom training screens,
and sample DAW projects. Record the exact program/version, inaccessible control or task and
accessibility provider; verify focus/readback, no unintended actions, keyboard responsiveness and
watchdog recovery. See the user guide for keys and limitations.

- Access form control types: https://learn.microsoft.com/en-us/office/vba/api/access.accontroltype
- Access form view: https://learn.microsoft.com/en-us/office/vba/api/access.form.currentview
- Live 12 keyboard navigation: https://www.ableton.com/en/live-manual/12/accessibility-and-keyboard-navigation/

See [industry deployments, live music targets and acceptance gates](ACCESSIBILITY_TARGETS_GHANA.md) for the task-specific banking, telecom and loops/stems reviews in 0.55.67.


## CapCut Desktop visible-text review (0.55.68)

User feedback indicated that CapCut Desktop remains inaccessible. The native review
now retains visible ungrouped UIA labels and adds project, caption, audio and export
sections. A separate foreground-only OCR review (Kasa+Alt+Shift+E) reads text the
application draws without exposing semantic controls. It groups by words, preserves
unknown text and reports approximate screen position; it does not infer clickability
or selection. It uses local OCR, not a cloud upload. The default 9.9.0 keyboard map is
documented by [CapCut](https://www.capcut.com/resource/capcut-desktop-tutorial).
Real Windows acceptance remains open: create a demo project, import a sample video,
place/select a clip, move the playhead, split/undo, edit a caption, read audio settings,
and export a local copy. Report the application build and exact inaccessible step
using Kasa+F12 or an approved sanitized problem report. Do not declare a complete
editor integration from synthetic tests alone.


## Access focused field and datasheet context (0.55.69)

Kasa+Ctrl+Shift+E reads the active native field's exposed display/checkbox state,
record number, selection start/column, unsaved/new record and filter status when
available. This is a focused, foreground-verified snapshot: no database query,
recordset enumeration, underlying raw value fallback, field modification or
automatic save. Credential labels and password/unknown masks exclude values.
A blocked COM provider holds a single worker until it returns; the watchdog
reports a timeout and discards late results. Existing native navigation remains
unchanged. Test a real Windows sample form, a standalone query/table datasheet,
edited-but-unsaved text, checkbox states, new/filtered records and password masking
in a sanitized local database before claiming support.


## Banking and telecom field and table context (0.55.70)

The read-only banking and telecom review resolves explicit LabeledBy and TableItem
header relationships against bounded foreground UIA snapshots. It reports GridItem
positions only inside exposed data grids/tables and only when both coordinates are
supplied. It reads explicit Value.IsReadOnly states and adds a telecom records/tables
section. Related controls outside the visible, unprotected foreground snapshot are
not trusted; unresolved supplied relationships suppress that entry. Credential-like
names and automation IDs are filtered before speech, but this cannot guarantee
recognition of every sensitive field where the application mislabels its controls.
No focus, click, write, OCR capture, network request or transaction is performed
by this review. Vendor environments still need manual acceptance tests.

Microsoft UIA reference:
- https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-automation-element-propids
- https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-control-pattern-propids


## Studio routing, marker and scene review (0.55.71)

The REAPER bridge adds local read-only queries for project markers and regions,
tempo and meter at the edit/play position, and track/master routing (sends,
receives and hardware-output names with exposed levels, mute and modes). It uses
documented ReaScript calls, bounded enumeration and no automatic routing changes.
The universal foreground layer Kasa+Alt+Shift+Z works across profiles; existing
Classic and application shortcuts remain intact. Stop, reinstall and restart
the companion when upgrading. The watchdog records bounded request failures and
recoveries, not project content.

Ableton Live and the loops/stems profile now review provider-supplied ItemStatus,
expand/collapse and selection states. Ableton adds scene/loop and browser/sample
sections. This is not a proprietary Ableton project bridge, nor a guarantee that
a plug-in provides those accessibility properties. Test a sample project on
Windows; verify hardware output versus actual headphone/speaker signal, and
verify that reviewing while playing does not trigger clips or change routing.

- https://www.reaper.fm/sdk/reascript/reascripthelp.html
- https://www.ableton.com/en/live-manual/12/accessibility-and-keyboard-navigation/
- https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-automation-element-propids


## Studio visual review and exposed control states (0.55.72)

The local foreground-window OCR review extends to FL Studio, Cubase/Nuendo,
Pro Tools, Ableton, Studio One, REAPER and DaVinci Resolve. Alongside the
existing native control review (Kasa+Alt+Shift+J), Kasa+Alt+Shift+E reads actual
visible text with program-specific categories. Outside CapCut, Enter/Space
rechecks the selected text at the same location and moves only the pointer
if the point belongs to the same foreground window and no mouse button is held.
No click, drag, audio/transport operation, or project change is requested.
At 0.55.72 CapCut was still read-only. Native review includes explicit
provider-supplied selection, item and expansion states, and F returns to the
unique focused item in the snapshot if available.

OCR text is not proof of a control or its state. Icon-only controls, meters
without text and unexposed values still need dedicated accessibility support.
This is not a native FL Studio, Cubase or Pro Tools bridge. Manual vendor
application and multi-monitor acceptance tests remain outstanding.

- https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-windowfrompoint
- https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getancestor


## CapCut timeline selection and visual pointer location (0.55.76)

CapCut's existing local text review now supports the same rechecked pointer-only
location as other studio apps. The native review exposes item state and focused
control; S cycles exposed selected timeline items, X previews single-item
selection, and Y confirms. The native UI Automation SelectionItem pattern,
explicit selection state and matching named timeline/track ancestor are required.
The select operation may replace the provider's selection; no automatic edit or
transport action follows. The provider's result is checked and unclear outcomes
are not retried. This does not identify the meaning of icon-only buttons or
establish selection for unavailable controls. Manual CapCut Desktop acceptance
testing with a disposable project remains outstanding.

- https://learn.microsoft.com/en-us/windows/win32/api/uiautomationclient/nn-uiautomationclient-iuiautomationselectionitempattern
- https://www.capcut.com/resource/capcut-desktop-tutorial


## Access native field navigation (0.55.77)

Kasa+Alt+Shift+G lists eligible native detail-section fields of an existing clean
Access form record in tab order, even if UI Automation omits their names. Enter
or X previews focus, Y confirms. Kasa checks the form identity and current record
bookmark, focus, tab stop, label and availability, and invokes SetFocus once.
It verifies the resulting focus without reading record values or issuing a save,
edit, query, or record movement. Access itself may run custom field events.
Dirty, new, unsupported, partial and stale situations are refused, with no
automatic retry. Actual Windows acceptance testing on disposable databases is
required; navigation of multiple database objects and subforms remains future work.

- https://learn.microsoft.com/en-us/office/vba/api/access.form.setfocus
- https://learn.microsoft.com/en-us/office/vba/api/access.form.bookmark

## Access native object catalog (0.55.78)

Kasa+Alt+Shift+N reviews saved table, query, form and report names and loaded
states using CurrentData and CurrentProject. Hidden/system and credential-labelled
objects are excluded; the catalog is not a literal view of Navigation Pane
filters. Up/Down and T/Q/F/R navigate its entries. Kasa permits a confirmed
SelectObject(..., True) call only when the bounded catalog is complete, none of
the four supported object types is loaded, a closed current object is identified
and the catalog is unchanged on recheck. No objects are opened, queries/macros
executed, records inspected, or database settings changed. Partial and uncertain
results are announced without retry. The watchdog bounds review time and logs only
counts and failure types. Real Windows acceptance testing of current Access
versions, custom groups, datasheets and report contents remains outstanding.

- https://learn.microsoft.com/en-us/office/vba/api/access.currentdata
- https://learn.microsoft.com/en-us/office/vba/api/access.currentproject
- https://learn.microsoft.com/en-us/office/vba/api/access.docmd.selectobject
- https://learn.microsoft.com/en-us/office/vba/api/access.application.gethiddenattribute
- https://learn.microsoft.com/en-us/office/vba/api/access.application.currentobjectname

## Access datasheet and report review (0.55.79)

Kasa+Alt+Shift+U reads a bounded snapshot of visible cells in the actual focused
semantic UIA grid, grouped by native GridItem positions and verified linked
column headers. It reads exposed display metadata, not entire database records.
Left/Right and Up/Down navigate adjacent exposed cells; R/C read up to 20 exposed
cells of a row/column, F returns to captured focus. No implicit scrolling,
realization, focus, record motion, saving or SQL execution. Unverified-header
values are withheld and hidden/protected/foreign/ambiguous cells excluded.
Kasa+Alt+Shift+E provides read-only local OCR for displayed Access reports and
other Access windows, with no pointer routing or printing. Both reviews block
the speech transcript viewer and use the existing single-worker watchdog.
Live Access testing remains necessary; provider omissions and OCR accuracy
limit coverage. These commands cannot read report pages not currently displayed.

- https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-implementinggriditem
- https://support.microsoft.com/en-us/access/preview-and-print-a-report
- https://support.microsoft.com/en-us/accessibility/access/keyboard-shortcuts-for-access


## Banking and telecom form validation and table review (0.55.80)

Read-only foreground review now exposes explicit required-field markings, invalid
field data, blank values, safe DescribedBy relationships, item status and expansion
state. F returns to captured focus, M cycles marked required fields and V cycles
reported invalid fields. Missing properties are unknown, not proof of validation.

G cycles individually verified grids; arrows navigate adjacent exposed coordinates,
H reads the current exposed row and K the column. Matching containing-grid identity
and explicit unit row/column spans are required; ambiguous duplicates, merged cells
and gaps are not treated as navigable cells. Separate tables with identical labels
are never combined. All review remains bounded and read-only with no native action,
transaction or financial decision. Synthetic fixtures do not certify real employer
banking/telecom systems; sanitized Windows acceptance testing remains necessary.
