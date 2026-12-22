# Kasa completion roadmap (source audit, 0.55.103)

This is a planning baseline, not a claim that any untested application is fully accessible.
The shipped features and automated checks are distinct from Windows, device and user acceptance.
The keyboard catalogue as of this release has 791 entries: 693 implemented, 62 app-owned,
30 product-specific, and 6 marked "alternative key" across desktop and laptop layouts.
The six entries represent three functions with alternative Kasa commands: verified visible pointer drag (not full ARIA parity), live-region filtering and installed Windows voice language selection. No rows remain marked "needs capability"; that is catalogue disposition, not comprehensive feature completion.
Touch-style keyboard review and structured equation navigation are implemented for exposed UIA objects; physical touch gestures, richer math structures, and live acceptance remain open.
Classic review can be restricted to the foreground window. Automatic document-language switching, additional synthesizer language support, and live acceptance remain open.
Classic mouse-over activation now has a verified-pointer implementation in both layouts; live web acceptance remains.
The app-owned and competing-product-specific rows are not missing Kasa features.

## Nine active completion workstreams and one deferred

| Workstream | Remaining scope and acceptance criterion |
| --- | --- |
| Speech and responsiveness | Verify short and long utterances, typing echo, focus handoffs, interrupts, audio device recovery and low-resource operation on actual Windows hardware. |
| Ghanaian pronunciation and Asante Twi (deferred at owner request) | Validate local Twi model training and voice quality, integrate with the synthesizer picker and offline fallback, test mixed-language text and names with native speakers. |
| Keyboard profiles | Verify alternative mappings and unsupported behavior on actual Windows systems; verify desktop and laptop workflows and keyboard help rather than merely mapping a shortcut. |
| Voice assistant | Check wake, microphone and subsequent commands, offline/online fallback, explicit confirmation and safe handling of protected input. |
| OCR and paper | Verify printed and handwritten documents, real camera capture and recognition correction, fully custom interfaces, privacy and cancellation. |
| Workplace accessibility | Subject to vendor access, test legitimate bank, telecom, SQL and Access workflows and studio tools. Add a native EHLLAPI mainframe adapter where supported, retain read-only fallback elsewhere. |
| Office and mathematics | Extend Word revision/spelling and Outlook message metadata where exposed; add structured interactive mathematics and verify keyboard/table navigation in live documents. |
| Braille and low vision | Verify supported HID displays and cursor routing on actual hardware, expand additional drivers where necessary, and test magnifier tracking, region pinning and screen curtain. |
| Browser, communications and remote apps | Exercise the embedded browser, WhatsApp, terminal and remote desktop workflows; verify media and downloads, control labels and stale-result rejection. |
| Release and security | Complete signed installer and uiAccess acceptance, secure desktop testing, update rollback/recovery, privacy and user acceptance. Do not assert all applications are usable without evidence. |

A runnable automated suite is necessary but not sufficient. Each workstream can contain multiple
tasks and new vendor-specific gaps may emerge. Final release readiness requires live acceptance
results, not a fixed percentage inferred from the number of shortcuts.

For the current release cycle, language training is deferred; it is not a release blocker. Existing language support remains enabled. The nine other workstreams remain open until their acceptance criteria are met; no numerical feature completion percentage is inferred.

Round 1 source stabilization (0.55.101): paused-reading notification isolation, cancellation of deferred voice actions when the target or keyboard activity changes, and consistent held-shortcut routing. Automated regression coverage is not a substitute for Windows microphone, audio-device, focus latency and physical keyboard acceptance. Round 2 will focus on OCR, workplace and Office; round 3 on browser/communication, Braille/low vision and release security.

Round 2 source stabilization (0.55.102): PDF helper protocol and timeout, Access grid layout revalidation, and Office table selection verification. Printed and handwritten recognition, live workplace programs and Office remain subject to Windows and hardware acceptance.

Round 3 source stabilization (0.55.103): current-tab permission and safety checks, session sanitization, Braille output/routing guards, retryable screen curtain restoration, official update feed asset validation, and native compilation of selected speech/command modules with protected-stage and frozen regression gates. The three planned development rounds are complete at source level. Windows CI, device acceptance, signed release identity, and any defects uncovered by final testing are still open. The project remains public MIT; native compilation only raises the effort of inspecting distributed binaries. It cannot conceal the existing public source or guarantee crack resistance. No license, visibility or access policy has been changed.
