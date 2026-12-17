# Kasa Screen Reader 0.55.10 – community testing

This build includes seven rounds of accessibility and stability repairs merged in pull request #60. We invite blind and low-vision users to test it on their own Windows computers and report problems. Automated checks and Windows packaging passed for the merged code; this does not replace real-world accessibility testing.

## Install and test

Use Kasa's update prompt, or download the installer from the GitHub Releases page once published: https://github.com/TechVisionGh/kasa-screen-reader/releases

Keep a working alternative screen reader available while testing. Save your work before installing or testing speech recovery.

Please try the following:

- Check and uncheck ordinary checkboxes with Space. Kasa should distinguish checked and not checked, and only report mixed selection when the control actually exposes a mixed state.
- Switch between programs, browser tabs and applications. Verify that the most recent focus is announced without old speech interrupting.
- Read text, select words and lines, and copy and paste. Verify that Kasa reads the selected content and accurately reflects changes.
- Open and close personal and group chats in WhatsApp, read messages, and check notifications and clipboard behavior.
- Say Hello Assistant, wait for the listening cue and try several ordinary commands in succession. Test microphone permission and recovery when possible.
- Open Windows Sound Recorder and use Tab and arrow keys to review recording, microphone and playback controls. Check dialog messages and sliders.
- Check keyboard toggles, speech interruption, idle wake and the Ctrl+Alt+K launch or restart shortcut.

## Report a bug

Open an issue at https://github.com/TechVisionGh/kasa-screen-reader/issues/new

Include Kasa's version, Windows version, the application and its version, exact keystrokes or steps, what Kasa actually said or did, what you expected, and whether the problem occurs every time. If speech stops, state whether restarting speech or changing the voice helps.

Please do not include passwords, API keys, private conversations, banking information, or other sensitive data in reports or logs. Describe the error using non-sensitive examples.

Community feedback will guide the next round of repairs.
