# Kasa Browser accessibility engineering roadmap

The goal is independent use, with choice rather than dependence on a particular product. Changes must preserve site security, native web behavior, screen reader responsiveness and low-end-device performance.

## Batch 1: browser performance and keyboard basics
- Restore saved tabs as lightweight placeholders and initialize only the selected page. Preserve selection, session privacy, pending user navigation and retry behavior.
- Offer window-local, bounded closed-tab recovery and native page zoom (50–300%, reset). Keep the existing screen reader profiles and normal web keyboard commands intact.
- Test startup, rapid tab switching, address entry while a page starts, closing a loading tab, failed renderer recovery, screen reader speech, and high-DPI/low-vision usability on Windows x64. Compare cold/warm start, time to usable address bar, time to first speech, input-to-feedback latency and memory with the previous version. Do not claim a speed win until measurements exist.

## Batch 2: page accessibility and extensions (implementation, awaiting Windows tests)
- Coalesce label-repair mutation storms and defer repeated whole-page scans in inactive tabs while preserving author-provided names.
- Search the top-document headings and landmarks through a native outline dialog; selecting an item focuses it without activating it.
- Review permissions before importing a trusted unpacked Chromium extension; manage enable/disable/remove. Keep the embedded and standalone player in an extension-free web profile. Test runtime lifecycle and dynamic label updates. Chrome/Edge store installation, Firefox add-ons and arbitrary extension APIs are not promised.

## Batch 3: browsing independence and low vision (implementation, awaiting Windows tests)
- Local bookmarks, keyboard-first search, open/remove, explicit browser HTML import/export. Reject unsupported schemes, credential-bearing URLs and internal document pages; default to removing query strings and fragments, with an explicit opt-in to preserve them. Bound storage and avoid lost updates across browser windows.
- Search and switch open tabs by title or host without opening unselected pages.
- Remember a large main-browser-controls setting, retaining Windows system colors and separate native page zoom. Validate high contrast and larger-font layout on Windows; no claim of custom website contrast.

## Batch 4: reading, search and appearance (implementation, awaiting Windows tests)
- User-initiated, bounded local text snapshot of visible top-document content. Skip hidden and interactive material; retain heading labels, offer native reading and configurable font/contrast. Do not send text to any external service or automatically persist it.
- Native WebView2 Find with keyboard-accessible dialog, explicit query and match count, case-sensitive search, next/previous and cleanup when navigating.
- Native WebView2 profile light/dark/system preference for sites that support it, plus reader contrast options. Keep website semantics and Windows accessibility intact; no forced changes on sites that ignore the preference.

## Academy maintenance
Each browser release must update the installed Academy course and user guide together. The separate Kasa Browser and accessible media course preserves existing general-web course completion and uses stable unit IDs. Teach only shipped features, distinguish browser, screen reader and player keys, include limitations and privacy guidance, and add quizzes/tests for new lesson content.

## Batch 5: multimedia access (implementation, awaiting Windows tests)
- Inspect visible top-document HTML media and available caption/subtitle/description text tracks. Explicitly show or disable an authored track; do not invent captions.
- Review up to 500 timed cues from an available track in a native transcript dialog, seek only on explicit request, restore prior track mode after review.
- Synchronize a selected website-provided interpreter video with another video of known duration, including pause, seek and playback rate. Companion mute is restored on stop. No sign recognition, no sign generation, no separate interpreter window, no camera, no cloud upload. Update Academy course with three stable new units and comprehension quizzes.

## Batch 6: privacy and browsing independence (implementation, awaiting Windows tests)
- Opt-in, bounded local browsing history; only successful active-tab regular website addresses, stripped queries/fragments and no saved title. Background best-effort recording; generation invalidation prevents queued visits recreating cleared history. Search/open/remove/clear with accessible controls.
- User-selected Bing, Google or DuckDuckGo address-bar search; direct URLs unchanged, query encoding validated.
- Native WebView2 selective data clearing with no default checked categories and explicit confirmation, separately report local and WebView2 success or failure. Not private browsing; do not clear unrelated profile settings, credentials, bookmarks or downloaded files. Update installed Academy with three new stable units.

## Batch 7: optional page visual aids (implementation, awaiting Windows tests)
- Three independent off-by-default preferences: system-color keyboard focus indicator (with a temporary active-element marker removed on focus change or disabling), visible link underlines, and shorter CSS motion with smooth scrolling disabled. Native keyboard-accessible settings, reversible application and only three local preference bits.
- Apply only to regular browser top documents and existing initialized tabs; no activation, form changes, page-content storage or Player styling. CSS may be ignored by sites; no promise of stopping video or JavaScript motion. Test persistence, independent toggles and restoration with a locally served WebView2 fixture. Three stable Academy units and updated user guide.

## Batch 8: page-operation stability (implementation, awaiting CI)
- Stamp asynchronous page access by navigation generation, selected-tab generation and source; a same-address reload, within-document navigation, tab switch, or renderer failure invalidates stale requests.
- Page outline and control/form inspector recheck the stamped page before focus, date entry, label import or save feedback. Native Find, reading view and media tools refuse stale results and avoid opening during page loading.
- Preserve native tab behavior and no automatic activation. Add same-address reload, tab-away/back and changed URL regression checks; update Academy and user guide.

## Batch 9: accessible status and notification review (implementation, awaiting CI)
- Native, keyboard-accessible review of the current browser status without needing to hear speech. Optional bounded window-local history of app notices only, off by default; no persistence, upload, or page-text collection.
- Newest-first history refresh, duplicate suppression, message and list limits, explicit clearing and automatic erase on opt-out or close. Warn that notices may contain file names or addresses.
- Keep the existing speech and visual status bar; no new modal interruptions or focus changes for incoming notices. Test history limits and opt-in/privacy behavior. Add an Academy unit and user guide.

## Batch 10: browser command discovery (implementation, awaiting CI)
- Searchable keyboard-first read-only guide of browser-specific shortcuts, with plain-language explanations and a toolbar fallback. No command activation or profile remapping from the guide.
- Use Ctrl+Shift+F8 for activity rather than Ctrl+Alt+N, which can be NVDA startup. Test exact search, multiple terms, empty results and uniqueness; add Academy lesson and update keymap. Test keyboard delivery with each screen reader and page focus on Windows.

## Batch 11: searchable dynamic form controls (implementation, awaiting CI)
- Search the native F9/Control+F9 inspector by names, roles, context and error guidance. Move focus only after explicit selection; distinguish editable and read-only fields and report more precise native input types.
- Discover visible form controls inside bounded open shadow roots and same-origin frames; verify composed focus and reject disconnected, hidden, protected or changed targets. Exclude password, one-time-code and payment-card autocomplete tokens, including section-prefixed variants. Do not collect field values, override read-only states, change form behavior, bypass closed roots or activate payments.
- Add a local WebView2 dynamic payment-form fixture, including protected inputs, read-only reporting, stale replacement, explicit focus and search; maintain Academy and guide. Real site and assistive-technology profile acceptance remains required.

## Batch 12: dynamic naming and focus responsiveness (implementation, awaiting CI)
- Revalidate automatic labels as field type, autocomplete tokens, native label association and content editability change; preserve author-supplied labels. Consider the focused eligible control immediately without waiting for the next coalesced scan; cap the number of candidates examined per scheduled scan and the number repaired.
- Withdraw saved labels when a target becomes protected, hidden, ambiguous or changes identity/type. Preserve newer author names on the same element rather than reapplying stale labels. No form values or actions are accessed and no web security boundary is bypassed.
- Add WebView2 tests for focus-time repair, native label changes, sensitive fields, and author label preservation; Academy kb-20 and guide updates. Measure latency and test real sites with each screen reader profile before claiming performance or accessibility parity.

## Batch 13: browser focus order and release acceptance (implementation, awaiting CI)
- Align toolbar Tab order with the displayed control insertion order; eliminate duplicate tab indices and keep status out of the Tab cycle. F6 and Shift+F6 traverse available address/toolbar, tab strip and selected-page regions with bounded fallback. The explicit Focus page command gives status feedback when unavailable.
- Verify forward/reverse wrap, skipped unavailable regions and unique toolbar indices. Do not hook global keyboard commands, load dormant tabs or alter screen-reader keyboard profiles; physical F6 delivery inside WebView2 with each profile still requires live testing.
- Academy kb-21 and guide updated. Before closing the browser milestone, exercise keyboard region cycling, Ctrl+L, Ctrl+Tab/Shift+Tab, F9/Ctrl+F9 form search, dynamic label changes, page reload/tab switch races, rapid typing and long-session speech on real Windows; verify low-vision scaling, bookmarks/history, site privacy, captions and downloads using authorized local test files. Record observed failures rather than declaring universal website accessibility.

## Next batches
1. Accessible browser navigation, bookmarks and history; test shortcuts both in the browser chrome and inside WebView2. Improve incremental label repair and stale-navigation cancellation. Test with Kasa Classic, Standard and native profiles, NVDA, JAWS and Windows accessibility settings.
2. Low-vision essentials: high contrast/system themes, scalable browser UI, focus visibility and reduced motion without breaking websites; offer reversible per-site preferences.
3. Extension manager: verify WebView2 runtime support, import compatible unpacked Chromium extensions with explicit permission review and enable/disable/remove controls. Never copy entire Chrome/Edge profiles, authentication tokens, passwords or cookies. Keep shared browser/player engine options consistent; test compatibility and startup cost.
4. Deaf and hard-of-hearing access: opt-in speech-to-text captions and transcripts, caption appearance and keyboard controls, visual alerts alongside sound, and text-based Kasa Assistant interaction. Preserve existing author captions and label generated captions.
5. Sign-language access: support selectable author-provided interpreter video tracks or an accessible resizable interpreter window, with synchronized play/pause/seek and language labels. Partner with Deaf sign-language users, including Ghanaian Sign Language users, to validate functionality. Different sign languages are not interchangeable. AI sign translation or recognition is research, not a substitute for accurate interpretation; never claim reliable automated interpretation without language-specific validation. Camera use must be voluntary, permission-gated, and off by default.
6. Accessible documents, OCR, image description and on-demand AI assistance; do not auto-submit forms, payments or share sensitive content without explicit confirmation. Protect downloads and isolate expensive processing.

Release only an exact-tested x64 installer. Run automated Windows CI and real Windows acceptance tests. Keep this work separate from the in-flight Kasa Player release; no stable promotion without its existing verification process.
