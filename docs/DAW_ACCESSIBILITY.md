# DAW accessibility and keyboard profiles

Kasa Classic uses JAWS-familiar shortcuts, Kasa Navigator uses NVDA-familiar shortcuts, and Kasa Standard uses Kasa's own shortcuts. These are Kasa implementations, not proprietary scripts.

## REAPER

- Normal modifier+Tab and modifier+T commands in Classic and Navigator report the focused control and window title. Desktop and laptop layouts retain their own pass-through commands (Classic modifier+3, Navigator modifier+F2).
- Use modifier+Alt+Shift+Z, then H for the REAPER bridge commands in any profile. Classic also supports modifier+Z. The layer consumes one command; ordinary modifier chords cancel it and retain their usual meaning.
- The old Classic modifier+Tab and modifier+PageDown project-report aliases have moved to the bridge layer: J for last touched, K for project and transport. This preserves ordinary screen reader shortcuts.
- Use O in the layer to learn how to connect the existing local ReaScript bridge. The bridge is not an OSARA replacement. When using OSARA with its keymap, normal REAPER actions (track arrows, Ctrl+Left/Right, Ctrl+Shift+Space) remain native.
- Modifier+Alt+Shift+J reviews currently exposed controls; modifier+Alt+Shift+E recognizes visible text. OCR does not establish a control's state or make it safe to activate.

## Cakewalk SONAR

The same foreground control and visible-text review is available. Use Track view (Alt+1) or the Inspector (I) to expose controls. Kasa does not send adjustment or activation shortcuts to SONAR on its own. Custom, older, and plugin-specific keyboard maps can differ.

## Windows acceptance (required before claiming full DAW accessibility)

With a disposable project and playback initially stopped, test all three profiles, both layouts where applicable. Verify track and item selection, dialog focus and value reporting, native shortcuts, transport and mixer feedback, FX/plugin controls, and silence between utterances (including a USB audio interface and different Eloquence gain/sample-rate settings). Verify OSARA with its installed keymap and REAPER without OSARA using the Kasa bridge. Repeat foreground review in SONAR and other DAWs (Cubase/Nuendo, Ableton, FL Studio, Pro Tools, Studio One). Report inaccessible controls by application/version, task, key and actual speech; do not record copyrighted project audio or confidential project names.

## References

- NV Access: https://api.nvaccess.org/releases/2026.1.1/documentation/userGuide.html
- Freedom Scientific: https://www.freedomscientific.com/training/jaws/hotkeys/
- REAPER Accessibility Wiki: https://reaperaccessibility.com/wiki/Editing and https://www.reaperaccessibility.com/wiki/Keyboard_Shortcuts
- Cakewalk SONAR: https://gaga.cakewalk.com/Documentation?help=KeyboardShortcuts.html&language=3&product=CakewalkSonar

## Studio workflows and plug-ins (0.57.13)

The same on-demand control review works in all three keyboard profiles: modifier+Alt+Shift+J for exposed controls, E instead of J for visible text. Use Up or Down to move through the snapshot and the spoken category keys to jump. F returns to the focused native control where available; reopen to refresh. Ordinary profile-specific screen reader keys and DAW keys remain distinct. Kasa+J opens application help only where the chosen profile has not assigned that shortcut.

Kasa now reads a parameter's explicitly linked UI Automation label when the native control has no name, but only when the label is uniquely identified, visible and in the same foreground snapshot. Such a control is review only: it cannot be focused, toggled or adjusted using that borrowed label. Unknown, hidden, foreign, ambiguous or credential labels are rejected. Plugin panel classification is a navigation aid, not a claim that a value or control is functional.

| Application | Native workflow to test | Kasa fallback |
| --- | --- | --- |
| Cubase / Nuendo | MixConsole F3, Tab through enabled sections; track and transport commands | Tracks, mixer, instruments, media and plugin labels |
| FL Studio | F5 playlist, F6 channel rack, F7 piano roll, F9 mixer; typing keyboard as MIDI changes some letter keys | Channel, pattern, piano roll, plugin and browser review |
| Ableton Live 12 | Enable Tab moves focus; test Control Bar, Session, Arrangement, Clip, Device views and Accessibility settings | Scene, browser, mixer and device review; not all modulation, automation or third-party controls are accessible |
| Pro Tools | Ctrl+Equals Edit/Mix, Ctrl+numpad 1 Transport, Ctrl+numpad 3 Big Counter | Track, clip, mixer, routing and automation control review |
| Studio One | Open arrangement and console; check version-specific key map | Tracks, mixer, inserts and transport labels |
| REAPER and SONAR | Native track and editing shortcuts | Existing bridge for REAPER, foreground review for both |
| VirtualDJ | Existing Kasa deck bridge; opt-in two-deck workflow and custom native mappings | Deck, mixer and browser control review plus visible text; no mixer writes through the fallback |
| VST/VST3/AAX plug-ins | Open a plug-in in the foreground and verify names, values and units separately | Same-window native control review; linked labels read-only, OCR for visible labels only. Separate unrecognized plugin processes may use universal foreground control review and the selected profile’s ordinary OCR command. |

Never infer a meter, playback, mute, bypass, or clipping state from OCR or ambiguous labels. A live bridge or explicit native provider must confirm state. Do not send automatic DAW commands from review.

Manual acceptance: with a disposable project, test routing and audio device isolation, browse and focus, transport, mixer values, switching profiles, plug-in controls, keyboard pass-through, and keyboard shortcuts for each DAW. Use no copyrighted project audio in bug reports. Record application version and exact workflow only. This is a code-based review, not a certification on installed Windows DAWs.

Additional references:

- Steinberg Cubase 15 MixConsole keyboard focus: https://www.steinberg.help/r/cubase-pro/15.0/en/cubase_nuendo/topics/mixconsole/mixconsole_activating_a_section_for_keyboard_navigation_t.html
- Image-Line shortcuts: https://www.image-line.com/fl-studio-learning/fl-studio-online-manual/html/basics_shortcuts.htm
- Ableton Live 12 accessibility: https://www.ableton.com/en/live-manual/12/accessibility-and-keyboard-navigation/
- Avid Windows shortcuts: https://apps.avid.com/ProToolsHelp/versioncurrent/enu/Content/Pro%20Tools%20Shortcuts/Window_Menu.htm
- PreSonus Studio One 4 shortcut reference (check version-specific key map): https://pae-web.presonusmusic.com/downloads/products/pdf/presonus-studio_one_4-key_commands.pdf
- VirtualDJ Network Control: https://virtualdj.com/wiki/NetworkControlPlugin
