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
