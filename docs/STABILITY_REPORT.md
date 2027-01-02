# Kasa stability work: engineering report

This report follows the core stability directive, which sets out five batches: accessibility accuracy, speech
stability, performance, reliability and quality assurance. Each batch goes to beta testers first. A version reaches
everyone only after the owner has tried it and promoted it (`.github/workflows/promote-stable.yml`). To roll back,
promote the previous version again: the stable channel always points at a version that has already been tested.

## Batch 1: accessibility accuracy (WhatsApp Read more and message boundaries)

### Confirmed root causes (owner's log, 25 December 2026)

| Symptom | Cause found in the log |
| --- | --- |
| Speech stops in the middle of a long message without a key press | About half a second after focus lands on a message, WhatsApp moves focus to the box around **the same message**. That box has the same name: 863 letters, class `x1n2onr6`. Kasa took it for the message list and announced it, which interrupted the message it was reading. |
| "Top of loaded messages" in the middle of a chat | Same event. The box was announced as the top or end of the chat, depending on the last arrow key. |
| "Bottom" on a web page before the end | The page was read while it was still loading: 18 items, with nothing more after 3.5 s. Down at the end of that copy said "Bottom". |
| Enter on a box does nothing | Four Enters were dropped in silence because Kasa's copy of the page had just changed. |
| Read more "not fixed" on a 3,797-letter story | The message was already open, and Kasa did read all 3,797 letters. The speech was then cut by the event above. A message whose name is shorter than its content is now also read from the page's text provider. |

### Second round (owner's test of 0.56.62: "it reads but it breaks and misses sentences, and says blank")

| Symptom | Cause found in the log | Fix (0.56.63) |
| --- | --- | --- |
| A long message breaks and loses sentences | The story is several WhatsApp messages of about 870 letters each, and each one is cut by Read more. Kasa read the cut part first, then opened Read more and added the rest as a second reading. Words were lost at the join. Once (23:01) the rest never came at all. | A message whose label is longer than 700 letters is held until Read more has been checked, for 1.8 seconds at most. Then the start and the rest are read as **one** piece. |
| "Blank" on every arrow until the chat is reopened | Focus landed on the conversation document (role document, 22 letters, at 23:06:41). Up and Down then moved nothing, and the caret read "blank". | Up or Down on the conversation document puts focus back on the message next to the last one you heard. |

### Third round (owner's test of 0.56.63: "it jumps to the recently posted message, and Read more is not solved")

| Symptom | Cause found in the log (23:24) | Fix (0.56.64) |
| --- | --- | --- |
| Read more still cut | WhatsApp needed about 2.05 s to open Read more, but Kasa waited 1.8 s. Kasa read the cut part, and the rest that arrived 0.25 s later was thrown away. | Kasa waits up to 3.5 s. If Read more opens after the start has been read, the rest is read after it, never dropped. |
| Arrows do nothing, then focus jumps to the newest message | When Read more is pressed, WhatsApp rebuilds the message and keyboard focus falls off it. Six arrow presses (23:24:28–33) produced no focus change, and focus then landed on another message. | After Read more opens, focus is put back on the same message: on the row itself, or on the row whose text starts as the message did. This happens quietly, so nothing is read twice and waiting speech is not dropped. |

### Fourth round (watched live with the owner, 23:42)

Read more now opened, and the whole message (3,862 letters) started as one piece. 80 ms later the next focus event
came from **msedgewebview2**, WhatsApp's web engine, because a window of that process was now in front. Kasa took it
for another program. It said "window switch", turned on browse mode, built a page copy of WhatsApp (120 items) and
cut the message off. From then on the arrows moved through the page copy instead of the messages, which was the
"jumping" and the "blank".

Fix (0.56.65): `winevents.foreground_window` treats a window of a WebView2 process as its host app's window. It
finds the host by following the web engine's parent processes, then takes the host window that owns the WebView2
window, or failing that the host's last window in front. `foreground_process_id` and `foreground_window_title` use
the same lookup, so the program in front is still WhatsApp.

### Fifth round (watched live, 23:58, on 0.56.65)

Confirmed working: WhatsApp stays the program in front, browse mode no longer comes on, and every story message
opened and was read as one piece (3,823 to 3,862 letters). Two smaller problems were left:

- After Read more, WhatsApp rebuilt the message, sometimes with a different label (871 letters, then 801). The
  quiet re-focus matched on the label text, so in that case the short version was read over the whole message.
- The re-focus also started a second Read more check, which would have read the rest again afterwards.

Fix (0.56.66): until you press a key, which is at most 3 seconds after Kasa puts focus back, no WhatsApp message
focus is read and no Read more check starts.

### Sixth round (owner's test of 0.56.66: "after Read more the arrow keys stopped working")

The log (00:16:20 and 00:16:32) shows that after each Read more pressed by Kasa, 4 and then 8 Up arrows changed nothing
before focus jumped to another message. The 0.56.64 re-focus did nothing because Windows still reported focus on the
old copy of the message, so Kasa believed focus was still on it.

Fix (0.56.67):
- The re-focus never trusts the reported focus. It waits 0.2 s for WhatsApp to rebuild the message, then focuses the
  rebuilt message, which it finds by its text.
- Safety net: if Up or Down on a WhatsApp message has not moved focus after 0.5 s, Kasa moves it to the message
  above or below. It finds where you are by the message's identity or its text. If it cannot tell, it does nothing
  rather than jump.

### Seventh round (watched live, 00:35 to 00:39, on 0.56.67)

Working: from 00:38:45 to 00:38:53, four story messages in a row opened, were read whole and moved with the
arrows. Problem found: after the owner arrowed onto WhatsApp's Read more button and back down to a message, 11 arrows
did nothing (00:38:59 to 00:39:04). The safety net fired but failed with COM error -2147220991 ("an event was unable
to invoke any of the subscribers"), because it called UI Automation from its own timer thread.

Fix (0.56.68): the safety net hands the move to Kasa's UI Automation thread (`wa_back` request). After Read more,
reading now starts before focus is put back, which saves about 0.9 s.

### Eighth round (watched live, 01:00, on 0.56.68)

The safety net now ran on the UI Automation thread and still failed with COM error -2147220991. The failure was in
reading the class name of one row in the list. After Read more, WhatsApp leaves dead copies of the message in the
list, and reading a dead copy raised the error, which stopped the whole move.

Fix (0.56.69): each row, each parent step and each starting point is read on its own. A dead copy is skipped, and
the move goes on with the live rows.

### Ninth round (watched live, 01:22, on 0.56.69)

No more errors, but the safety net never fired. At 01:22:36, Up on the story message produced focus events for
copies of **the same message**: a row, its box, then the row again, all 871 letters. The safety net counted any focus
event as "moved", so it stayed quiet while the owner was stuck on that one message.

Fix (0.56.70): the arrow counts as moved only if focus reached a **different** message, judged by identity or by
text. When Kasa moves you, it steps past copies of the same message to the next real one, and it does nothing at
the first or last message.

### Tenth round (watched live, 06:40, on 0.56.70)

At 06:40:50 the owner pressed Up and reached the next message correctly (875 letters). Then the re-focus after Read
more, which ran 0.2 s or more after the expansion, put focus back on the message he had just left (its 801-letter
copy), and four later Up presses did nothing. The safety net decided not to move and logged nothing, so the reason
could not be seen.

Fix (0.56.71): Kasa never puts focus back after Read more if a key was pressed since the expansion started. Each
time the safety net decides not to move you, it now logs why: message not found, already at the first or last
message, or no list of messages found.

### Eleventh round (watched live, 07:00, on 0.56.71)

The new reason logging showed: "not moved: no list of messages found around focus". The safety net and the
re-focus both looked only for rows marked `focusable-list-item`, but in this chat many messages have no class names
at all (the 4,069-letter message, and the rows at 07:00:43 to 49). Kasa's own message rule (`is_message_row`)
already handles those rows.

Fix (0.56.72): both now find messages by `is_message_row` among the focusable elements that have the same control
type as the message you are on. Each element is read on its own, so a dead copy is skipped.

### Twelfth round: Read more in stages (07:03, on 0.56.71)

One story message opened to 3,954 letters on the first visit and to 5,901 letters on a later one (07:03:28).
WhatsApp opens very long messages in stages: after the first Read more there is a second. Kasa pressed only the
first, so about a third of that message was never read. This is the original "Read more is not solved".

Fix (0.56.73): `expand_fully` keeps pressing Read more, up to 4 more times, while the message keeps growing, and
only then is the message read.

### Thirteenth round (watched live, 07:26 to 07:31, on 0.56.73)

- Opening every stage of Read more before reading took about 8 s (07:26:55 to 07:27:03), longer than the 3.5 s
  hold, so the start was read alone. Fix: the message is read as soon as the first stage opens, and each later stage
  is read right after it, as deferred speech.
- The safety net logged "not moved: row 1 of 2 is the last that way" again and again. It stopped at a small
  container holding only two copies of the story message. Fix: a group of rows that holds only copies of the
  current message is skipped, and the search goes on further out.

### Fourteenth round (watched live, 07:45 to 07:49, on 0.56.74)

Working: later stages of Read more now open and are read straight after the first (4,963 and 5,901 letters, at
07:46:20 and 07:46:30). When the owner pressed a key, Kasa left focus where he went. Still failing: at 07:46:22 and
07:48:53 the safety net logged "no list of messages found around focus". It filtered on the kind of element in focus,
which can be WhatsApp's box around a message rather than the message itself, and it climbed only 10 levels.

Fix (0.56.75): it filters on the element kinds recorded for real messages as they are read, climbs up to 20 levels,
and logs what it found (levels, focusable elements, messages) whenever it cannot move.

### Fifteenth round (owner's test at 08:04 to 08:05, on 0.56.75)

The safety net now ran each time. It logged "row 1 of 2 is the last that way" and "this message not found among 23
rows". It stopped at the first group with two or more messages, which could be one message's own box or the chat
list.

Fix (0.56.76): at each level outward, Kasa moves only if the group contains the current message **and** has
another message in the direction of the key. Otherwise it keeps climbing, up to 20 levels.

### Changes

| Change | File | Version |
| --- | --- | --- |
| The box around the message just read is silent: no false edge, no interruption (`_same_message_wrapper`) | `platform_win/runtime.py` | 0.56.61 |
| At the end of a page copy, the page is read again once before "Bottom" is said | `platform_win/runtime.py` | 0.56.61 |
| Enter that arrives while the page changes presses the same item in the new copy, or says "The page is still changing. Press Enter again." | `platform_win/runtime.py` | 0.56.61 |
| A long message is read from the page's UI Automation **TextPattern** (`RangeFromChild`), not only from its name, before it is called complete | `platform_win/uia_adapter.py` (`provider_text`) | 0.56.62 |
| A message Kasa has opened is never pressed again unless it grew (prevents loops) | `platform_win/uia_adapter.py` | 0.56.62 |
| Read more is also recognised as See more and Show more, and in French, Spanish, Portuguese, German and Italian | `apps/chat_rows.py` | 0.56.62 |
| The log records a long message's shape (lengths and how it ends), never its words | `platform_win/uia_adapter.py` | 0.56.61 |

### Tests

`tests/test_whatsapp_edges_0_56_61.py`, `tests/test_read_more_provider_0_56_62.py`, and the full suite: 1,604 passed
on Linux. The Windows Forms and Windows-only tests run in CI on `windows-latest`.

### Manual acceptance (owner, on beta)

Run each of these on the beta before promoting the version to stable:

- Open a long story message. It should be read to the end with no key pressed.
- Arrow up and down through a chat. You should never hear "Top" or "End" except at the real first or last message.
- On a slow page, press Down to the end. You should not hear "Bottom" before the page has finished.

### Remaining limitations

- Kasa can only press Read more when WhatsApp exposes it as a control or as text.
- WhatsApp's own accessibility tree changes with its updates. A change there can need a new adapter fix.

## What already exists for the other batches

- **Speech (batch 2):** there is one speech engine (`speech/speech_engine.py`). It has priorities (background, continuous reading, direct request, keyboard navigation, urgent alert), a deferred queue that is bounded, and rules for interrupting by context. Typing feedback, `stop_for_typing`, sends one cancellation per key and keeps queued alerts.
- **Watchdog (batch 4):** `core/watchdog.py` and `core/focus_watch.py` check focus and speech health and recover each one separately. Ctrl+Alt+K restarts speech.
- **Performance targets:** `tests/test_performance_stress.py` measures the median, 95th and 99th percentiles of speech start (target 80 ms) and speech cancellation (target 30 ms), under load as well.

## Batch 2: speech stability while typing (0.56.78, beta)

### Root causes found in the code and the owner's log

1. **Notifications started between two letters and were cut off by the next one.** A notification (a WhatsApp
   toast, for example) waited only while a letter was sounding. In the short gap before the next key it started,
   then the next key stopped it mid-word. Anything that arrived during typing was heard as broken pieces of
   speech. This matches the owner's "speech breaking and coming back in mid typing". Background speech (update
   progress, tips) behaved the same way.
2. **A cancellation was sent for every key, even when nothing was sounding.** `stop_for_typing` always called the
   synthesizer's cancel. With Eloquence that is a stop plus a reset of the sound card's queue in the helper
   process for every letter: needless work in the audio path, and a possible cause of clicks and of lost starts of
   letters. The owner's log had 2,375 cancellations in a few hours.
3. **A typed letter was not marked as key feedback.** A focus or text-change announcement caused by the same key
   could therefore replace the letter instead of waiting for it.
4. **The log said "first phrase after 500 s quiet" before nearly every phrase.** Speech that was cut off never
   reset the quiet timer. The log was misleading, not the speech.

### Changes

- `speech/speech_engine.py`:
  - While you type, a notification waits and is said whole once you pause for 1.5 seconds. A notification that a
    key cut off is kept and said again from the start, not lost.
  - Duplicate notices are said once, and at most 20 are kept.
  - Background speech always waits for a pause in typing.
  - No cancellation is sent when the synthesizer is already quiet.
  - At the end of each burst of typing, a **typing report** line goes to the log. It holds only counts and times,
    never text: keys, speech cut, cancellations sent, notices held, kept whole and released, and the median and
    slowest time from key to voice.
- `platform_win/runtime.py`:
  - Typed letters and words are spoken as key feedback.
  - Key-to-voice time is measured from the keyboard hook's time stamp.
  - Toast notifications use the wait.
- Settings, Keyboard: **"Notifications wait while I type, then are read whole"**, on by default. `typing_pause_ms`
  sets the pause (1500 ms by default, 300 to 5000).
- `speech/backends.py`: the quiet timer is fixed.
- Kasa's own app notifications (UIA notifications from the program you are in, such as search suggestions) are not
  held, because they belong to what you are typing.

### Tests

- `tests/test_typing_speech_0_56_78.py` has 10 tests:
  - a notice waits, then is said
  - continued typing keeps it waiting
  - a notice cut off by a key is said again whole
  - the same notice twice is said once
  - background speech waits
  - the setting off behaves as before
  - letters are never held
  - a quiet synthesizer gets no cancel
  - a letter that is sounding is still replaced
  - the report has counts and no text
- Two existing tests were updated for the new behaviour.
- Full suite: 1636 passed, 16 skipped.

### Measurements still needed (owner, on beta)

Type for a minute with WhatsApp open, then Kasa reads the "typing report" lines. Those give the before and after
numbers that the directive asks for: key-to-voice median and slowest, and how often speech was cut.

## Batch 3 begins: Kasa must not freeze (0.56.82, beta)

### Root causes found in the owner's log (26 December, 00:38 to 10:41)

1. **Focus tracking froze 31 times, for 5 to 10 seconds each, and the watchdog had to restart it.** The owner
   twice pressed Ctrl+Alt+K himself. All 14 recent freezes had the same stack:
   `_process_uia_requests → _wa_back_to_messages → live_rows`. This is the WhatsApp arrow safety net (0.56.67 to
   0.56.76). When an arrow left him on the same message (111 times that morning), it searched WhatsApp's tree
   level by level, up to 20 levels from two starting points. At each level it read every row's name, class and
   kind with separate cross-process calls, up to 800 rows. On a long chat that took 5 to 10 seconds on Kasa's UI
   Automation thread, and during that time Kasa read and said nothing. This was a true blocking call in the
   accessibility path, the problem the directive's section 5 names.
2. **One phrase was lost when the sound card refused to open** (`waveOutOpen` error 32 at 10:25). It never
   retried.
3. **The typing report from 0.56.78 only appeared when a notification had been held**, so most typing produced
   no measurements.

### Changes

- `_wa_back_to_messages`:
  - Each level is one `FindAllBuildCache` call that brings back runtime id, kind, name and class together,
    instead of up to 2,400 separate calls.
  - The search never searches a whole window, and stops when a search returns more than 1,500 elements.
  - It has a **0.8 second time limit** (`WA_BACK_BUDGET_S`), well under the watchdog's 5 seconds.
  - Every outcome is logged with how long it took.
- `wave_out.WaveOut`: tries to open the sound card three times over about a third of a second, then the Windows
  default device, before it gives up.
- `stop_for_typing` schedules the typing report at every pause.

### Measurements to take on beta

The time on each "whatsapp: moved / not moved" line (target under 800 ms), the count of "focus tracking
restarted" lines (target none), and the typing report lines.

## Senior engineering decisions, Batch 1: immediate responsiveness (0.56.83, beta)

These follow the senior engineer's four decisions of 26 December. The three parts share no thread with each other
or with the synthesizer.

### 1. Helper process for slow accessibility searches

- `platform_win/uia_helper.py` is the helper; it starts as `KasaConsole.exe --uia-helper`. It has its own UI
  Automation object, in a multithreaded apartment, with UI Automation's transaction and connection time limits
  set to 2 seconds.
- It runs the WhatsApp message search, the one search proven slow (5 to 10 seconds, 31 freezes). It returns only
  serializable data and moves focus itself, so no COM object ever crosses between processes.
- `platform_win/uia_helper_client.py` is Kasa's side. It never waits: a request is one short write to a pipe.
  - **Request ids** on every message, and a **deadline** on every search (2.5 s).
  - **Stale results rejected** three ways:
    - the helper cancels a search when a newer one arrives (a bounded queue of 8, newest wins);
    - the helper does nothing if focus moved while it searched;
    - Kasa drops an answer if another key came in the meantime.
  - **Heartbeat** every 2 s. The helper is ended if it gives no answer for 4 s, if a search runs 3 s past its
    deadline, or if it does not get ready within 20 s.
  - **At most 3 restarts in 10 minutes**, then the helper stays off and Kasa uses its own search (cached, with a
    0.8 s limit).
  - **Measured overhead:** a real second process answering JSON pings took a median 0.07 ms, a 95th percentile of
    0.12 ms and a 99th of 0.22 ms over 200 pings, with a 36 ms start (Linux test machine). The client logs the
    same figures on the owner's computer every 5 minutes.
- Only this search moves. Keyboard handling and cheap queries stay where they are, as the engineer specified.

### 2. Typing over speech

- An **urgent alert is never cut by typing**. Only the newest typed letter waits behind it; older letters are
  dropped, so speech never runs seconds behind your typing.
- **Continuous reading (Say all)** stops when you type, as before; browse-mode Say all leaves the cursor on the
  item it was reading. It is not resumed by itself.
- New setting, Keyboard: **"Typing does not stop Say all"**. Reading goes on, and letters are not said over it.
- Stale navigation speech is dropped on each key, as before. A cancel is sent only when something is sounding
  (0.56.78). Modifier keys alone are not typing.
- The existing settings remain: stop speech when you type, stop speech when you press a navigation key, speak typed
  characters, speak typed words. The keyboard profiles are unchanged.

### 3. Adaptive notification scheduling

- The default pause is **800 ms** (setting `typing_pause_ms`, 250 to 5000). Settings saved with 0.56.78's 1500 ms
  move to 800 ms; a value you chose yourself is kept.
- A held notice is released only when all of these are true:
  - you have stopped typing for the pause;
  - **nothing you asked for has spoken in the last 300 ms**;
  - no navigation speech is waiting.
- It then plays after what is sounding, never cutting it off. If you type again first, it waits again.
- **Three or more notices** become one summary: "Three notifications while you typed. The newest: … Kasa plus
  Shift plus N for all of them." With the new setting **"Several notifications while I type: one short summary"**,
  two or more are summarized.
- A notice held for more than 2 minutes is not read out; it stays in the notification history.
- New setting: **"Never read notifications aloud, only keep them"**. Notification history, Kasa+Shift+N, is the
  review command.
- Policies: immediately (the "wait" setting off), when idle (the default), summarize, and history only. Sender-only
  and sender-and-message need a reliable sender in each Windows notification, which still has to be checked on the
  owner's computer.

### 4. Real sound start, with percentiles

- The Eloquence helper now reports when a phrase's first sound reaches the sound card (`O` line). The natural voices
  report their first `play`.
- The typing report now gives **key to request** and **key to sound**, each as median, 95th and 99th percentile.

### Tests

- `test_uia_helper_0_56_83.py` (14 tests): the search on a fake WhatsApp tree (moving, rebuilt messages, the edge,
  the window never searched, cancel, the time limit, no pull-back when focus moved), the server's lines, and the
  client's heartbeat, deadline, restart limit and statistics. It also covers a real second process, and a frozen
  helper that must not hold up 50 rapid requests (under 50 ms in total).
- `test_speech_batch1_0_56_83.py` (8 tests): an alert kept with only the newest letter waiting, Say all stopped or
  kept, the 800 ms default, waiting for your own speech, the summary of three, summarizing from two, a stale notice,
  and key to sound percentiles.
- `test_eci_host_compiles.py`: on the Windows CI runner the Eloquence helper's C# is compiled, so a mistake there
  cannot reach beta.
- Three existing tests changed for the new rule that typing never cuts an urgent alert.
- Full suite: 1670 passed.

### Mandatory stress tests: status

| Test | Status |
| --- | --- |
| Stop speech while the helper is unresponsive | Automated: requests never wait; stop does not touch the helper |
| Terminate the helper and verify recovery | Automated: heartbeat restart, callbacks failed, loop guard |
| Simulate an accessibility provider timeout | Automated (time limit, cancel); real timeout through UIA's TransactionTimeout |
| Switch applications while a slow search runs | Automated: answer dropped when focus moved or a newer key came |
| Type rapidly while Kasa reads a long document | Automated at engine level; needs the owner on beta |
| Type while WhatsApp receives several messages | Automated (summary); needs the owner on beta |
| Navigate rapidly and expand long messages | Needs the owner on beta (WhatsApp is only on his computer) |
| Profiles, fast and slow rates, low-end computers, 24 to 72 hours | Needs the owner on beta |

### Remaining limitations

- The helper runs only on Windows builds that include KasaConsole.exe (all installers do). From source it runs
  under Python.
- Only the WhatsApp search moved. Other slow searches move once their logs prove them slow.
- Key-to-sound is measured for Eloquence in buffered mode (Kasa's default) and for the natural voices. For Windows
  voices it is not yet measured.

### 0.56.84: the helper did not start (owner's test, 26 December, 11:37 to 11:40)

- **What the log showed.** The helper started, then closed at once, three times. After the third, the client did as
  designed: it turned the helper off ("restarted 3 times in 10 minutes, so it stays off"). Kasa then fell back to
  its own search, and froze 3 more times: one call into WhatsApp took 14.4 seconds, despite the 0.8 s limit.
- **Root cause.** The helper called `CoInitializeEx(MULTITHREADED)` on a thread that comtypes had already set up as
  single-threaded. That raises an error, and the helper exited before it was ready. Kasa's own reader has always
  caught that error; the helper did not. It also made its UI Automation object on the main thread and used it from
  the worker thread, which would have needed a message pump.
- **Fixes:**
  - COM in the helper is multithreaded from the start (`sys.coinit_flags = 0`).
  - UI Automation is made on the worker thread that uses it, and the error is caught.
  - The helper says it is ready only after its UI Automation exists.
  - Every helper error is written to `uia_helper_errors.txt` in Kasa's settings folder, and an exit is logged with
    its exit code.
  - **A new Windows CI test starts the real helper**, waits for ready, pings it, and runs a real search. This is the
    test that was missing.
  - Kasa's own fallback search rests for 10 minutes after any search longer than 1.5 s: a stuck arrow is better
    than a frozen Kasa.
- **What the same test showed already working on 0.56.83:**
  - typing: key to sound a median of 16 to 31 ms, with a 99th percentile of 47 ms, over about 240 keys;
  - key to request a median of 0 ms and a 95th percentile of 16 ms;
  - no letter over 150 ms.

  All are within the engineer's targets (typing feedback within 100 ms).

### 0.56.85: owner's test of 0.56.84 (26 December, 12:09 to 12:20)

**Results.**
- **No freezes**: zero "focus tracking restarted" lines, against 10 on 0.56.83 and 31 that morning. Running the
  search in a separate process does keep Kasa responsive.
- **Typing**: key to sound a median of 16 to 31 ms again, with no key over 150 ms.

**Remaining problems and their causes.**
1. **The helper's searches were still slow, and the helper was switched off.** WhatsApp kept the descendant search
   waiting 5 to 6 seconds, even in the helper. The client took each slow search for a hang, ended the helper, and
   after three it stayed off. From then on, stuck arrows got "Kasa's own search is resting".
   - **Fix:**
     - **a quick search, tried first.** From the stuck message, Kasa asks WhatsApp only for the element beside it,
       one step at a time. It steps over date lines, spacers, wrappers and Read more copies, and checks before
       moving that focus has not moved meanwhile. A test on a 120-message chat moves in 1 step, with no full
       search.
     - The full search runs only if the quick one cannot tell where it is.
     - Kasa's own fallback uses the quick search too.
     - **A slow search is no longer a hang.** The helper answers pings while WhatsApp keeps it waiting, so a
       search more than 1 s past its limit is answered "too slow" to Kasa and the helper keeps going. Only one
       12 s past its limit, or no ping answered for 4 s, ends the helper.
     - After a helper restart, Kasa no longer searches by itself; the next arrow uses the new helper.
2. **Notifications still cut into typing** (owner: "NVDA and JAWS wait until you stop typing or using the PC, not
   the other way round"). Only Windows pop-up notifications waited. WhatsApp's own announcements in the open chat
   (new messages, "Ama is typing") went straight to speech at navigation priority, and the urgent ones did not even
   wait for the letter being said. Live regions behaved the same way.
   - **Fix:**
     - WhatsApp chat announcements and unprompted live regions (more than 0.6 s after your last key) now wait like
       notifications.
     - "Is typing" or "is recording" while you are typing is dropped, because it is stale by the time you stop.
     - **Every key counts as using the computer**, not only typed letters, so notices wait while you navigate
       too.
     - A live region that answers the key you just pressed, such as search suggestions or "Saved", is still said
       at once.
3. **Windows+M sometimes does nothing.** Kasa's keyboard hook passes every Windows-key shortcut straight to
   Windows: it swallows none except Kasa's own table commands. Windows itself does not minimise some windows with
   Windows+M, for example WhatsApp's or a window showing a dialog, while Windows+D always shows the desktop. To be
   confirmed: the owner tries Windows+M on the same window with Kasa closed.

### 0.56.86: Windows+M with Kasa running (owner, 26 December, 12:47)

With Kasa off, Windows+M worked; with Kasa on, it sometimes did not. Kasa was at fault.

**Root cause.** When focus lands on a long WhatsApp message, Kasa opens Read more. Once WhatsApp has rebuilt the
message, Kasa puts focus back on it (`refocus_message`, 0.56.64), skipping that step if you pressed a key in the
meantime. But Kasa's keyboard hook passes every Windows-key shortcut straight to Windows, so Windows+M never
counted as a key. Kasa then moved focus into the minimised WhatsApp, which brings a window back up. It happened only
when Windows+M came while a long message was being opened, hence "sometimes".

**Fix.**
- The keyboard hook records Windows-key shortcuts (`last_win_key`) and still passes them to Windows untouched.
- Kasa's "you moved on" check (`_last_any_key`) includes them.
- Before Kasa moves focus by itself after Read more, the window must still be in front and not minimised
  (`_window_still_in_front`).

## Senior engineering review of Batch 1 (26 December): changes in 0.56.87

### Architecture concerns

- **A. The fallback must not freeze.** When the helper is resting, Kasa no longer searches WhatsApp itself on
  Windows. It says once: "Kasa's help for stuck arrows in WhatsApp is resting for a few minutes. Your keys still
  work." The helper is tried again after 10 minutes. The in-process search remains only off Windows (tests).
- **B. A stale result must not move focus.** Search and focus are now separate operations:
  - `wa_find` only finds the target and keeps it in the helper.
  - Kasa authorizes the move only if all of these hold:
    - no key since the request (navigation generation, Windows-key shortcuts included);
    - the same window still in front and not minimised;
    - the same conversation (a chat generation counter, raised on every chat change);
    - Kasa still in app mode;
    - the request within its deadline.
  - `wa_focus` then has the helper check, right before `SetFocus`, that focus has not moved and the foreground
    window is unchanged.
  - A found target expires with its request and can be used only once ("expired"), so an expired request has no
    visible effect.
- **C. Process health is not worker health.** Pings now report the search worker's current request and how long it
  has run, and the queue length.
  - The helper is replaced when its worker has been stuck for 8 s *and* a newer request is waiting. That limit is
    based on measured WhatsApp waits of 5 to 6 s.
  - A busy worker with nothing waiting is left alone.
  - The 12 s past-deadline rule is kept only as a last resort.
- **D. No blocking pipe writes.** Messages go through a bounded outbox (64) and one writer thread per helper. A
  helper that stops reading can block only that thread; a full outbox refuses the request instead of waiting.
  Test: 100 requests to a helper whose pipe is blocked take under 100 ms in total.
- **E. No lost movement.** Arrows pressed while a search runs add up: five Downs search for the fifth message, not
  the first. A change of direction starts the count again. The helper moves as far as there are messages.
- **F. Timing accuracy.**
  - Key times now come from `time.perf_counter()` (QueryPerformanceCounter), taken in the keyboard hook.
  - "Key to request" is the time to Kasa's speech request.
  - "Key to first audio" is the time to the first audio buffer handed to the sound card: Eloquence's first
    `waveOutWrite`, or a natural voice's first `play`.
  - Audible sound follows that by the sound card's buffering, which Kasa cannot measure. The report now says
    exactly this.

### Decision 1: Continue Reading

- `core/reading_session.py` is the Reading Session Manager.
- Each Say all, browse mode or document, follows the piece being read and moves on only when the voice reports it
  finished. So the place saved when Say all stops is the piece being heard, which is read again from its start,
  never skipped.
- A session records the program, the document identity, the mode, the index, anchor words for the piece and the
  one before it, the reason it stopped (typing or another key), and a document generation.
- **Kasa+Ctrl+Alt+R, Continue Reading**, is free in the Standard, Classic and Navigator profiles (checked by a
  test).
  - It validates the place against the document as it is now: first the saved index, then a search for the anchor,
    preferring the copy whose previous piece matches.
  - It reads on without moving the editing caret. For documents it reads the whole text through the text pattern.
  - If the place cannot be found safely: "Previous reading position unavailable."
- Ordinary Say all is unchanged.

### Decision 2: Notifications

- Summaries now name the source when Kasa knows it, never guessing a sender:
  - "Three new messages in Kasa Testing."
  - "Five new messages from three conversations."
  - "Two WhatsApp messages and one other notification."
  - "Four new notifications."

  They then say "Latest: …", unless the new setting "Notification summaries do not read the message" is on.
- Held notices wait while Say all reads (`reading_session_active`).
- A notice cut off twice by typing is not restarted again; it stays in the history.
- Ctrl (stop speech) also silences waiting notices, urgent ones included, and they stay in the history.
- Sender-only and sender-and-message modes wait for verified sender metadata, as the review decided.

### Decision 3

No new queries were moved to the helper. Windows measurements of the helper come first: round trip, worker time
and queue length are logged every 5 minutes, and every search logs its own time.

### Tests

- `test_wa_two_phase_0_56_87.py`: find then authorized focus; no focus after a key, a window change, a chat change
  or a mode change; expiry; five Downs move five; a change of direction; the degraded mode said once.
- In `test_uia_helper_0_56_83.py`:
  - steps, stopping at the last message, server find then focus, a single use, refusal on a focus or window
    change;
  - pings report the worker; a stuck worker with newer requests is replaced, and one without is left alone;
  - a blocked pipe never blocks requests.
- `test_reading_session_0_56_87.py`: the saved place is the heard piece; the place moves with edits; repeated
  paragraphs use the context; a rewritten document is unavailable; one session per document; the key is free in
  all profiles.
- `test_speech_batch1_0_56_83.py`: summaries by source, private summaries, cut off twice, Say all protected, stop
  silences waiting notices.

## Batch 2: WhatsApp accuracy (0.56.88, beta, before the owner's WhatsApp test)

### Fix 1: complete Read more expansion

- `apps/wa_expansion.py` is the Message Expansion Controller. Each message, keyed by its runtime id or the start
  of its text, has one of these states: unknown, collapsed, requested, waiting, expanded, failed or gone.
- **Expanded needs proof:** longer text that no longer offers Read more. Longer text that still offers Read more
  is a stage of a very long message, and the next stage may be opened.
- **No duplicate expansion:** while a request is pending, Read more is not pressed again. A request WhatsApp never
  answers counts as failed after 8 s.
- **Failure is said:** "Message is partially displayed. Unable to expand." This is said only for messages that
  really offer Read more. When the user pressed Read more themselves, Kasa adds "Press Enter on Read more to try
  again."
- Already in place since 0.56.62 to 0.56.76:
  - full text is read from the text provider without pressing when WhatsApp exposes it;
  - stages are opened and read in order;
  - the rest is read after the start without repeating it.

### Fix 2: accurate message boundaries

- **Root cause.** "End of messages" and "Top of loaded messages" were said whenever focus slipped from a message
  onto the chat list after Up or Down. That is not proof of an edge: a rebuilt, virtualised or failed row looks
  the same.
- **Fix.** The helper now verifies first. If a message lies beyond, Kasa moves you to it (with the two-step
  authorization). Only if the helper confirms there is none is the edge said. If it cannot tell (a time limit, no
  list), nothing is said and the log records "boundary not verified".
- Kasa never says "End of message" for a single message in WhatsApp. A message is reported complete only when the
  controller has proof.

### Fix 3: reading position after rebuild

- In place: the rebuilt message is found by its text (`refocus_message`), and the rest is read from where the
  start ended.
- New guards: no refocus and no further Read more stage once the conversation has changed (a chat generation
  counter), a key was pressed (Windows shortcuts included), or the window was left or minimised.

### Tests

- `test_wa_batch2_0_56_88.py`:
  - expanded needs proof;
  - a press with no new text fails;
  - a stage is not complete;
  - no duplicate press while pending, and pending expires;
  - gone;
  - the wiring: the controller, the failure words, the conversation guard, the verified boundary.
- `test_wa_two_phase_0_56_87.py`: the edge is said only when verified (not on a time limit or "no list"), and a
  message beyond means a move, not an edge.

### Still needs the owner's WhatsApp

- The full regression list: the message types, rapid navigation, switching conversations, Windows+M and Alt+Tab
  during expansion, the helper killed during expansion, and group chats.
- A reading position within a long message that was interrupted part-way is not yet resumable with Continue
  Reading; that command works in browse mode and documents. (Done in 0.56.90, below.)

## Directive section 12: navigation and stop timing measured (0.56.89)

- **Navigation report.** Every 60 announcements that follow a navigation key, Kasa logs "navigation report: N
  keys". The line gives key to first audio and key to request, each at the median, 95th and 99th percentile.
- **Stop time.** The same line gives how quickly speech really stopped after a stop: from Kasa sending the stop to
  the Eloquence helper's "D stop", which it sends after `eciStop` and `waveOutReset` have silenced the card.
- These cover the directive's targets for navigation speech (100 to 150 ms) and explicit cancellation (100 ms), on
  the owner's computer. Typing is already reported.
- Timestamps come from `perf_counter` (QueryPerformanceCounter) and contain no text.

### The rest of the first directive (sections 5 to 15): where each stands

| Section | Status |
| --- | --- |
| 5. Nonblocking accessibility | The proven blocking call (the WhatsApp search) is isolated in the helper process; others move only when profiled (review, decision 3) |
| 6. Event deduplication | Measured first: 5 repeats of the same announcement within 0.4 s in 1,136 (0.4 %), so no rework needed now; the repeat guard and stale-speech dropping remain |
| 7. Navigation and app switching | Browse buffers are cached per page (0.55.x); old speech from the app you leave is dropped (`drop_from`) |
| 8. Synthesizer and audio stability | Already in place: recovery and fallback synthesizer, device-loss handling, keep the device awake. Since then: a sound card that is busy for a moment is retried, and the Eloquence helper's C# is compiled in CI |
| 9. Watchdog and recovery | `core/watchdog.py` recovers each component separately, with bounded attempts; Ctrl+Alt+K is the emergency restart; the helper has its own heartbeat and worker check |
| 10. Application adapters | WhatsApp logic lives in `apps/whatsapp.py`, `apps/chat_rows.py`, `apps/wa_expansion.py` and the helper; Word and Chrome do not use them |
| 11. Keyboard profiles | New keys are checked free in Standard, Classic and Navigator by tests; no new hooks |
| 12. Performance targets | Typing, navigation and stopping are reported with percentiles; app switching and cached retrieval are logged per event (`elapsed`, `max_query`) |
| 13. Structured logs | Every report is counts and timings only, never text |
| 14 and 15. Regression tests and order | 1,719 automated tests; batches in the engineer's order; beta only |

## Second senior review, Batch 2 corrections, and the owner's Read more notes (0.56.90, beta)

**Owner's notes (26 December, 21:30).**
- *The reading restarted after Read more.* Focus that comes back to the message being read was kept quiet for 3 s
  only; when opening took longer, the rebuilt message was announced again. Now it stays quiet until your next key
  for the same message (by its start, up to 20 s), and the 3 s window starts when Kasa puts focus back, not
  before the stages. (`_wa_refocused_here`)
- *The time was read at the join.* The start of a cut message ended with "… Read more 10:42"; the time and ticks
  are now removed before the rest is joined, so the time is said once, at the end. (`_without_tail_time`)
- *Long messages slow to load.* WhatsApp itself takes up to about 2 s to open Read more. Kasa now remembers the
  full text of messages it opened in this conversation (memory only, cleared when you change chat), so a second
  visit is read at once; the pause before pressing Read more is 0.2 s instead of 0.35 s.

**Item 1, WhatsApp Message Reading Session.** Long messages are spoken with a mark after each sentence. The
Eloquence host reports a sentence as heard ("H n") only once the sound card has played every buffer written
before it (buffers written versus buffers done), and drops pending marks on stop. Kasa+Ctrl+Alt+R in WhatsApp
finds the message again by its identity, maps the place into the text as it is now (after Read more too, by the
words of the last sentence heard) and reads on, without moving focus or the caret. Other voices: the saved place
is the start of the message. (`apps/wa_reading.py`, `_read_message_tracked`, `_continue_message`)

**Item 2, composite identity.** Conversation title and generation, sender, time, direction, a fingerprint of the
start, first and last words, the neighbours' fingerprints, and the runtime id as a hint. Two equally good matches
are never resolved by taking the first: Kasa says "Message position unavailable." The Read more request key uses
the same identity when there is no runtime id.

**Item 3, boundary states.** Message, paragraph, visible end, loaded end and top, conversation begin and end,
unknown. Only a verified "edge" from the helper is a boundary; a failed neighbour call is now "unreadable" (it was
treated as no neighbour), 15 non-message neighbours are "too far", and in degraded mode no boundary is said.
"Beginning of conversation" needs evidence that nothing older exists; a collapsed message never has an end.

**Item 4, expansion failure cases.** Tested: control gone without new text, rebuilt before the text came, stale
text (now "gone", not read, focus untouched), shown but not in UI Automation, conversation change while pending
(cancelled), identical messages (separate requests), expiry, arrow during expansion (dropped, not failed), and at
most 3 presses per message in 2 minutes.

**Item 5, adaptive recovery.** The helper is retried after 5, 15, 30, 60 s, then 2, 4 and 5 minutes; one failure
after a retry turns it off again, so there is no restart loop. Kasa+Ctrl+Alt+H restarts it now. Arrows still go to
WhatsApp while it is off; nothing blocking runs in Kasa's main process. (`core/recovery.py`)

**Item 6, separate deadlines.** User-facing answer 2.5 s (an answer past it neither moves focus nor speaks), one
request 2.5 s, worker stuck 8 s, process restart 12 s past the deadline. The helper's report adds how long
requests waited beyond their own work, and how many waited over 250 ms behind a busy one. The client clock is now
`perf_counter` (the old reading of 0 or 16 ms was the clock's resolution).

**Item 7, rapid navigation.** Presses while a search runs are a signed total from the committed position (Down,
Down, Up is one Down; Down, Up is nothing). An older search that answers late is ignored and cannot change the
count. Once a focus move is sent it is committed, so the next press counts from there and nothing moves twice.
Tests: 20 Downs, 20 Ups, alternating, a direction change while blocked, late answers, edges, a list rebuilt
during loading.

**Not yet done (next):** Batch 3A to 3C (speech continuity instrumentation, synthesizer lifecycle, the Speech
Health Monitor) and the Windows acceptance measurements, which need the owner's computer.

## Second senior review, Batch 3A to 3C: speech continuity, lifecycle and health (0.56.91, beta)

**3A, continuity instrumentation** (`speech/continuity.py`). Every phrase is followed from request to first audio
buffer to completion. Every phrase that stops early is attributed to its cause: a newer announcement (by kind:
keyboard navigation, direct request, alert...), typing, typing with the notice kept for later, a navigation key,
stop or the stop command, focus moved, app left, voice change, time-out, recovery, speech restart. Phrases dropped
from the queue before they were heard are counted apart, by cause. The Eloquence host now reports **underruns**
("UR"): the sound card ran out of audio while Eloquence was still producing the phrase, which is heard as a break
mid-phrase. Every 200 phrases Kasa logs a "speech continuity" line: phrases, finished, stopped early by cause,
dropped by cause, underruns, stalls, and request to first buffer at the median, 95th and 99th, with phrases after
20 s or more of quiet counted apart (devices that sleep). Counts and timings only; no text. First buffer is when
audio reached the card's queue, not audible onset: the card's own latency comes after it and needs a loopback
recording to measure.

**3B, synthesizer lifecycle.** Tested: a voice change leaves exactly one speech worker (the old ones closed);
typing never restarts the voice; a cancel drops queued audio, so old speech never resumes (Eloquence also drops
its heard-progress marks before `waveOutReset`; natural voices drop pieces of an older generation); rate and
volume survive a recovery. One dispatcher (`BackendWorker`) owns each voice; cancel is generation-based.

**3C, Speech Health Monitor.** `SpeechEngine.speech_state()`: idle, processing, playing, interrupted (paused),
stalled, device failure, crashed worker. Silence with nothing to say is idle. **Stalled** means a voice that
reports its first audio (Eloquence through Kasa's sound stream, natural voices) was asked 4 s ago (plus its
building time for natural voices) and produced none: Kasa restarts that voice only, keeping settings, profiles,
rate, volume and reading sessions, and says the phrase again since none was heard. SAPI does not report first
audio, so it is never called stalled (the existing hang watchdog covers it). Stalls are paced 5, 15, 30, 60 s,
then up to 5 minutes, reset only when audio plays again, so a voice that restarts fine but stalls each time never
loops. Failed recoveries use the same schedule (it was a fixed 5 s). When Kasa has to use another voice it says so
once per stand-in voice. Kasa+Ctrl+K (emergency restart) starts every schedule afresh.

**Still needs the owner's computer:** the acceptance measurements (typing, navigation and cancel at the 95th,
keyboard processing, the 24 and 72 hour runs), audible onset by loopback, and device changes (USB and Bluetooth
reconnects, sleep and resume) on real hardware.

## Regression fixed: Read more text thrown away as stale (0.56.92, beta)

The owner reported that Read more stopped working after 0.56.90. His log showed "expansion gone, chars 400 to
531 ... stale: not read" for a real expansion. The stale check added in 0.56.90 (Batch 2, item 4) compared how the
cut label and the opened label *start*, but WhatsApp's label starts differently once a message is opened, so a real
expansion looked like another message and only the start was read. The check now compares words: the text is
called stale only when fewer than 4 in 10 of the cut message's words are in the opened text (and never with fewer
than 5 words to judge). A test with a differently starting opened label guards it.

## Read more in stages, and object characters (0.56.93, test build first)

- **Restart at the second Read more.** For very long messages WhatsApp opens the text in stages. Kasa found where
  the part already heard ended by its exact letters; when the stage showed the start differently, or pictures and
  emoji appeared as object characters in one and not the other, nothing matched and the whole message was read
  again (owner, 27 December, 02:10). The heard part is now found by its last words (12, 9, 6 or 4), at the place
  it should end, and only the rest is read. Messages Kasa opened before are remembered with every stage, and a
  press after reading from memory reads only what goes beyond it.
- **"Object replacement character".** U+FFFC stands for a picture or emoji WhatsApp draws itself; it is now never
  spoken.
- Released to the owner as a test build before it goes to main, at his request.

## Third senior review, Batch 3.5 (0.56.94, test build, not on main)

**Message verification.** The 40 % word-overlap check is replaced by ordered anchors (`verify_expansion`): the
message's own words are separated from WhatsApp's metadata first (the sender label at the start, "Read more", the
time and delivery or edited marks at the end, only those exact patterns), then runs of five words from the start,
middle and end of the cut message must appear in the opened text in that order. Two anchors in order: the same
message. None anywhere: another message (stale). One: unsure, kept, since discarding a real expansion loses the
message. Overlap alone never decides.

**Focus suppression.** The 20-second quiet window is replaced by an expansion transaction: id, message label,
conversation generation, the window in front, the key count when it began and an 8-second deadline. A focus event
is treated as Kasa's own echo only when all hold and the focused element is that message (also when rebuilt with a
different label). Any key (Alt+Tab, Windows+M, Escape, Tab, arrows), another window or another conversation ends
it at once. Mouse activity is not yet tracked as ending it.

**Opened-message memory is revision-aware.** Remembered text is used only while the message as it shows now still
matches it by ordered anchors and its edited mark is unchanged; otherwise it is dropped and the message opened again.
It lives in session memory only and is cleared on a conversation change.

**Replay after recovery.** A stalled phrase is said again only if no key was pressed since it was asked for, and
never for typed letters or password stars. A stop you pressed always wins.

**Interruption classes.** The continuity line now also groups interruptions into the nine classes (user
cancellation, typing, navigation, notification, synthesizer failure, audio device failure, buffer underrun,
recovery, unknown). "replaced" (a phrase that ended without its cause being recorded) counts as unknown, to be
investigated.

**Navigation never lost silently.** When a WhatsApp search expires or cannot read, Kasa says "Not moved yet,
WhatsApp is slow. Press again." (at most every 10 s) instead of nothing; still never a boundary.

**Helper queue health.** The helper report adds the most requests waiting at once, expired and cancelled requests,
the oldest expired age and how long the worker has been busy.

**Application switching.** Measured from the owner's logs (73 switches): median 108 ms, 95th 375 ms, worst 1,328 ms
to the new focus being said, with the slow ones in other apps where the provider query itself was short. The log
line now records the first focus read after the switch and how many passes it took, to find where the time goes
before changing anything.

**Not yet done:** the logical message buffer (character, word, line and paragraph navigation inside a message),
loopback audio measurements, and reproducing each of the owner's failed acceptance tests on the latest build.

## Logical message buffer and letter-level matching (0.56.95, test build, not on main)

- **Logical message buffer** (`apps/wa_buffer.py`). The review keys on a WhatsApp message read inside it by
  letter, word, line and paragraph from Kasa's copy (the verified full text when Kasa opened it, else what WhatsApp
  shows), without asking WhatsApp for each step and without moving focus. The place is kept per message, and kept
  when Read more brings more. Lines are the message's own lines; with no line breaks a line is a sentence (screen
  wrapping is not known). "Top of message" and "End of message" are said only when you try to go past them, and a
  message still behind Read more says so instead of claiming its end.
- **Letter-level anchors.** The owner's log showed every remembered message failing its check. The most likely
  cause is that WhatsApp runs the words of two lines together in one of the two texts, so word runs never line up.
  Anchors (start, middle, end) are now 24 letters long and compared on letters only. The heard part of a staged
  message is lined up the same way when its words do not line up, instead of reading the whole message again.
  The log now gives how many anchors matched (counts only).
- **Tested on the owner's computer** (see the next section).

## Live test 1 on the owner's computer (27 December, 08:08) and fix (0.56.96)

**Test.** A three-step Read more message (880, then 3,945, 7,017 and 8,623 letters) in a group, read without
pressing anything. **Result: failed.** The first 3,883 letters were read whole in 143.7 s, then nothing more.

**Cause, from the log and the speech viewer.** Newer WhatsApp adds the names of the buttons inside a message to its
text after the time: "… Read more 08:01 Context menu for message from <sender> React". (1) Kasa read these words
out. (2) With them at the end, "Read more" was no longer recognised as the end of the cut text, so when the next
steps opened, the part already heard was lined up with the very end of the opened text (where the same button
names stand) and the rest came out empty: steps 2 and 3 were never read.

**Fix.** The button names (only "Context menu / Message options for message from …" and a "React" right after the
time) are removed before anything else, in what is spoken, in recognising Read more and in lining up the parts. A
message ending with the real word "react" keeps it. Regression tests use the exact shape from the log.

## Live test 2 on the owner's computer (27 December, 08:16) and fix (0.56.97)

**Test.** In the same group, about 20 fast Down presses, then 20 fast Up presses. **Result: failed.** WhatsApp's own
arrows did not move between messages, and Kasa said nothing for the whole burst.

**Cause.** The safety net found the next message every time, but its focus move was always refused as "window
changed": Kasa sends the app's window (WhatsApp's web engine window counted as WhatsApp's), while the helper
compared it with the raw foreground window, which is the web engine's. The two never matched. In all of the
owner's logs the helper never moved once ("helper moved" appears 0 times; "window changed" 14 times).

**Fix.** The helper names the window in front exactly as Kasa does. A test guards it. The rule itself stays: if you
really switch windows or minimise, Kasa never moves focus.

## Held Enter on a message (0.56.98)

The owner's log (27 December, 13:36) shows Enter on a message held down: Windows repeated it about 30 times a
second and Kasa opened the message's menu for Reply 40 times in one second before the reply finally opened. The
same WhatsApp message command (reply, menu, copy) within 0.7 s is now taken as the key repeating and swallowed.

## Live test 1 again (27 December, 14:01 to 14:07) and fix (0.56.99)

**Result: failed, two causes found.** A 7,000-letter story forwarded from a channel: Kasa read the first 3,822
letters, then at 14:02:44 started the whole story again from the beginning and read all 7,076 letters (264 s).
1. The label ended "… Read more 13:17 View channel": another button name after the time, so Read more was not
   recognised and the second step's new part came out empty. Button names after the time (React, View channel,
   Forward, Reply, Reactions) are now removed; never words of the message.
2. 100 s into the reading WhatsApp rebuilt the message and sent a focus event for it; the expansion transaction
   (8 s) had ended, so Kasa took it for you arriving on the message and read it again from memory. Now, while
   Kasa is reading a message and you have pressed no key since it began, a focus event for that same message is
   not read again. Any key, or another conversation, ends this at once.

Test 2 (fast arrows) passed: 180 presses, every move announced within 30 to 60 ms; 18 very fast repeats were
coalesced. The memory of opened messages now works (read at once from memory at 14:02:44).

## Live test 1 passed on 0.56.99 (27 December, 14:31 to 14:35), with one detail fixed in 0.57.0

**Result: passed.** Chapter Fourteen, a channel-forwarded story in two Read more steps: Kasa read the first 3,802
letters (139.6 s), then the next 2,391 letters right after (89.1 s) to "TO BE CONTINUED…", without starting over.
**Detail:** the time ("14:19") was read between the two steps. A step that still ends in Read more now ends
without its time; the time is said once, at the very end.

**Helper "window changed".** Two of six helper moves at 14:35 were still refused as "window changed". A WhatsApp
window other than its main one was briefly in front. The helper now accepts any window of the same app (by its
host process) and still refuses when you are in another app or WhatsApp is minimised.

## Live test 3, Continue Reading (27 December, 14:57) and fix (0.57.1)

**Result: failed in two ways.** (1) Kasa+Ctrl+Alt+R pressed while the story was being read said "Nothing to
continue here": the key itself stopped the reading a moment before Kasa recorded that it had been stopped. (2)
After that, Continue Reading went on from the right sentence, but only in the text WhatsApp shows up to its first
Read more, so it ended there; pressed again, it repeated the same part.
**Fix.** A press while the message is being read counts as stopping it there. Continue Reading now goes on in the
whole message: the text Kasa opened (if it still matches) or the text Kasa was reading. Tests reproduce both.
**Also seen:** the helper moved focus for the first time in the owner's logs ("helper moved 1 message(s), 62 ms"),
confirming the 0.56.97 fix. The review keys were not pressed in this run, so the message buffer is still to be
tested live.

## Eloquence clarity, and download failures that said why (0.57.2)

- **Eloquence clarity** (owner and other users, 27 December). Eloquence ran at its own 11 kHz. It now starts at
  22 kHz (ECI `eciSampleRate` = 2, set before the output buffer; the sound stream opens at the rate Eloquence
  reports back, so a library that refuses 22 kHz stays at 11 kHz). Settings, Speech: sample rate (8, 11, 22 kHz),
  head size, inflection (pitch fluctuation), roughness and breathiness (ECI voice parameters 1, 3, 4, 5), as in
  NVDA's IBMTTS driver; -1 keeps the voice's own value, and the values are re-applied after a voice change.
- **Downloads.** A friend in the United States could not download the natural voices, and another user could not
  update; both only heard a general failure. The release files and the voice files were checked from here and all
  answer (sizes and checksums match), so the cause is on those computers. Kasa now says which kind of failure it
  was (refused by a firewall or filter, no connection, a secure-connection problem such as a wrong clock, timed
  out, disk full, blocked from saving by an antivirus, damaged file), logs it with its place in Kasa's code so a
  problem report (Kasa+Ctrl+F12) shows it, and suggests sending one.

## 0.57.3 to 0.57.7 (27 December, other developers' work on main)

These were committed directly to main by the owner's other developers on 27 December; summarised here from their
release notes so this report stays complete:

| Version | What changed |
| --- | --- |
| 0.57.3 | Each speech request is owned and tracked; stalled voices recover; long readings keep their place on a driver failure; Eloquence language and accent (American or British English) in Settings, Speech |
| 0.57.4 | Speech recovers when audio devices change or disconnect; the first sound after a quiet period is protected; rapid Eloquence reading; old speech never replays after you move on. Releases are x64 only; stable promotion became manual and needs the owner's tested approval |
| 0.57.5 | Fewer needless speech resets; abandoned speech is skipped; application switching responds faster; WhatsApp call labels and keyboard profile switching fixed |
| 0.57.6 | Charger and network changes announced; WhatsApp sender names and chat activity; Kasa Assistant listens more reliably; Kasa Academy lesson controls; four progress bar announcement modes |
| 0.57.7 | WhatsApp arrows stay quiet when no message can be reached (start or end of a chat) and still recover when one is |

## Release check before going public (28 December, 0.57.8)

**Health reports.** The owner's computer sent a health summary every 15 minutes from 16:34 on 27 December to 06:13
on 28 December (0.57.1 to 0.57.7, about 60 reports): **no crash**, and the only error recorded was WhatsApp
support refusing its first UI Automation call right after Kasa started (COMError, "Unspecified error"), which
the retry fixed each time a moment later.

**The day's log (04:44 to 06:18, 0.57.7).** No traceback. Speech: 0 underruns, 0 stalls, no unexplained
interruption; request to first audio buffer median 22 to 24 ms, 95th 34 to 37 ms, 99th 40 to 42 ms, and 13 ms
median after 20 s or more of quiet. Every interruption had a named cause (navigation, typing or your stop
command). The WhatsApp helper's worker got stuck once for 8 s (05:34) and was replaced at once; round trips
otherwise median 0.3 ms, 99th 1.2 ms. A WhatsApp notification window that closes while Kasa reads it takes about
3 s to answer (three times); Kasa already detects it and asks that window less often, and keys are not delayed.
Two "WinEvent focus not usable" notes come from windows that vanished; Kasa fell back to UI Automation.

**Fixed in 0.57.8.** The first refused WhatsApp start is now a one-line note, not an error; only a failure lasting
five tries is logged with its details for problem reports.

**Still to do with the owner** (third senior review): the full ten-test acceptance run, the 24 and 72 hour runs,
audible onset by loopback, and the review keys inside a WhatsApp message, which have not been pressed live yet.

## Shortcut audit against NVDA 2026.3.3 and JAWS 2026, and two fixes (28 December, 0.57.9)

**Method.** The NVDA 2026.3.3 user guide's quick reference tables (861 rows) and Freedom Scientific's JAWS 2026
keystroke list (Keystrokes.txt, 309 keyboard rows, touch gestures left out) were compared by script with Kasa's
catalogue (src/kasa_sr/core/keyboard_catalog.py), desktop and laptop columns.

**NVDA.** Every command with a key in NVDA has a row in Kasa Navigator. Nine NVDA commands have no key in NVDA
itself (screen curtain state, two magnifier commands, six Remote Access commands), so there is nothing to map.

**JAWS: added in 0.57.9.** Windows+Insert+X reads the clipboard; Insert+Space C now opens the clipboard text in the
review viewer, as JAWS does; Insert+Shift+V virtualizes the current control (JAWS 2026's key, beside
Alt+Shift+Insert+W); Alt+Windows+K returns to the temporary PlaceMarker; Insert+Space Shift+S cycles the speech
mode; and the touch cursor keys: Page Up and Page Down choose the kind of object, Left and Right move by that
kind, Ctrl+Home and Ctrl+End go to the first and last object of the window. The catalogue has no "needs
capability" JAWS row left for the touch cursor. Everything else in the JAWS list was already a Kasa row, a key
Windows or the program handles (marked "app owned"), or a Freedom Scientific product feature (Tandem,
FSClipboard, frames corners), marked "product specific".

**Notification broke typing.** Owner's log 28 December, 06:00 and 06:04: a WhatsApp toast (FlexibleToastView)
was announced as focus (924 and 480 letters), cutting off what was being typed, and Kasa left the text box.
Kasa treated it as "you opened the notification area" because the Windows shell was in front for a moment.
Now that counts only when you pressed a key in the last 3 seconds; otherwise the toast is a pop-up: kept in
notification history, said when you pause typing, and focus stays where it was.

**Read more "breaks small".** At 06:43:02 a message said Read more but Kasa found no button in 388 parts and read
the shortened text after a 2 second search. WhatsApp drew Read more at the end of a group's text. Kasa now also
tries Read more at the end of a group, pane or document part (Invoke or the default action only, never a click).
Still to be confirmed live.

Tests: tests/test_jaws_gaps_0_57_9.py. docs/KEYBOARD_PROFILES.md regenerated.

## Diagnostic resilience — engineering candidate (2 January 2027)

Fixed four reproducible defects: a completed watchdog check could be reported as timed out while its health report was delayed; a Windows UTF-16 lone surrogate could terminate the log writer; failure to start the background log thread could escape into the caller; and one overlong diagnostic line could be discarded entirely. The watcher still registers actual timeouts and observed recoveries. Diagnostic logging remains local, bounded and asynchronous, and dropped-line accounting is now atomic.

Local regression verification on the exact 0.57.49 main source: four new tests failed before the fixes; all five new tests and five existing targeted log/watchdog cases pass after them. The five new tests passed 50 consecutive runs. Full Windows/Ubuntu CI and installer build still required; no Windows end-user acceptance is claimed. For manual acceptance, use normal navigation, then check the local watchdog status and confirm Kasa still responds after a genuine slow optional check. No updater feed, installer permission, keymap or speech-engine policy is changed by this candidate.

## Native setup-wizard speech (0.57.50 candidate, 2 January 2027)

Owner confirmed that the Alt+Y/NVDA automatic-restart regression is fixed on 0.57.49 beta. The remaining report concerns Eastward Farms' NSIS installer: Tab reaches individual controls, but their role or check state is missing and native accelerator markers may sound like "and". Native Win32/VCL button proxies now use supported LegacyIAccessible role metadata when UIA exposes text/custom controls or misclassifies a checkable button, preserve specific existing UIA semantics, and use the real toggle/legacy check state. Unsupported check state is announced as unavailable rather than guessed. Native mnemonic cleanup is scoped to button controls and preserves literal ampersands and nonnative/web labels. Windows permission-screen behavior and NVDA preferences are unchanged.

Local targeted testing: 11 new native-control cases plus 2 existing name tests passed with current main's exact source. These are simulated provider tests; full Windows CI and repeated real NSIS/installer keyboard acceptance are still required. On the trusted installer finish page, Tab/Shift+Tab across Launch, Back, Finish; verify each control has a clear role, press Space only on the checkbox to verify checked/not checked, and confirm no NVDA auto-start regression. Do not promote stable until the owner confirms live behavior. Windows access restrictions are not bypassed.
