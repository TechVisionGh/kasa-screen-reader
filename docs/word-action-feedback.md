# Desktop Word action feedback

Kasa reports actual Word data after native document commands, rather than assuming a key succeeded.
This applies to Kasa, Navigator and Classic profiles; Word receives the original key, including Undo,
Redo and the normal typing/caret/paste action paths. The Word observer is disabled outside the current
foreground Word context, in private mode, in password fields, on secure screens, and while speech sleeps.

## Acceptance exercise (Windows desktop Word)

Use a disposable, non-sensitive document and verify each behavior on an installed Microsoft 365/Word
build with the Kasa beta. Repeat in all three profiles. Where Word does not expose the result, an
unconfirmed response is expected; no fabricated confirmation is acceptable.

| Exercise | Expected observation |
| --- | --- |
| Select mixed formatting; press Ctrl+B, Ctrl+I, Ctrl+U twice | Actual bold/italic/underline on, off or mixed |
| Ctrl+L/E/R/J; Ctrl+1/2/5; Ctrl+M/T | Alignment, line spacing, indentation |
| Ctrl+Shift+F/P, use Home ribbon to set font and size, color and highlight | Actual font name/size/color/highlight when applied |
| Apply heading 1/2/3 with Ctrl+Alt+1/2/3; use Home ribbon for bullets and numbering | Style/heading/list change |
| Insert a table using Insert ribbon; add/remove rows or columns; remove table | Table insert/remove or verified dimensions |
| Layout ribbon: size A4/Letter, portrait/landscape, margins, columns; open and apply Page Setup dialog | Changed settings only, with units |
| Word Options proofing, automatic bullet/number lists; View formatting marks/field codes; Ctrl+Enter | Verified option, view or break change |
| Apply a dialog without changing a monitored setting | No monitored setting change confirmed, not a false success |
| Copy, cut, paste, replace equal-length text, delete selection | Clipboard sequence or verified body/format/structure change |
| Ctrl+Z after a verified edit; Ctrl+Y; F4; new empty document Ctrl+Z | Change undone/redone/applied; nothing to undo when observed |
| Ctrl+S on saved/unsaved document and Save As | Saved only after Word reports an existing saved document |
| Rapid alternating B/I/U, typing and navigation; switch away during an operation | No late speech from the previous location; latest pending operation wins |
| Protected field, private mode, secure screen, another app | No Word-specific feedback or retained baseline |
| Word modal dialog or COM unresponsive | Normal keyboard and UIA speech remain usable; no queue/thread growth |

## Engineering boundaries

The asynchronous observer keeps a short-lived, window-scoped snapshot with known document state and
a salted digest of at most 4,096 characters near the caret; it retains no body text or file path,
does not read clipboard contents, and sends nothing to an AI/cloud model. No Word methods that change
the document are called. UIA Invoke is supplemental: native notification/state reports are still
available for controls that do not expose document changes.

History confirmation requires contemporaneous evidence (known prior undo/redo state, changed text
digest/length, structural state or same-location formatting). Rapid actions, long documents, other
stories, coauthoring, unavailable COM properties or commands that don't expose state can leave the
result unconfirmed. Word's Ctrl+Y and F4 can also repeat rather than redo; Kasa does not replace their
native semantics. A different document, changed section or changed caret is not by itself proof that
settings were applied. A dialog that remains open can delay the document-level confirmation until
the document regains focus. Unmonitored commands are not treated as successful merely because a key
was invoked.

Unit tests use fake Word objects and keyboard trackers; the exercise above requires real Windows Word.
