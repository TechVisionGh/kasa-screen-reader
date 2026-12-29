# Kasa Screen Reader

A free, open-source screen reader for Windows 10 and 11, made in Ghana by **Tech Vision GH** for blind and
low-vision people at home and at work. *Kasa* means "speak" in Twi.

## Download
**[Download the latest Kasa installer](https://github.com/TechVisionGh/kasa-screen-reader/releases/latest)**:
`KasaSetup-<version>-x64.exe` for x64 Windows 10 and 11. New 32-bit Kasa releases and automatic updates are
discontinued. On an x64 Windows computer with an older 32-bit Kasa installation, install the x64 edition over it.
The same files, guides and earlier versions are on the
[Kasa Screen Reader page at techvisiongh.com](https://techvisiongh.com/downloads/kasa-screen-reader).

Step by step, including checking the download and the SmartScreen warning: **[docs/INSTALL.md](docs/INSTALL.md)**.

Each release lists the SHA-256 checksum of each installer. Check it before running: in PowerShell,
`Get-FileHash` followed by the installer's path. If it does not match, do not run the file and tell us.

The installers are not code-signed yet, so Windows SmartScreen may say it cannot confirm the publisher. Kasa is
applying for free open-source code signing from SignPath Foundation; see
[docs/CODE_SIGNING_POLICY.md](docs/CODE_SIGNING_POLICY.md).

Then press **Ctrl+Alt+K** to start Kasa. The Kasa key is **CapsLock** or **Insert**, and **Kasa+K** opens the
Kasa menu. Kasa tells you when an update is ready and asks before installing it (your settings are kept).

Eloquent (powered by the third-party ETI Eloquence engine) is the default synthesizer for new Windows installations. The official installer includes the owner-authorized engine and supported dialect data; NVDA is not required. Windows voices remain a fallback if the engine cannot start. Existing choices of other synthesizers are preserved. See [installation instructions](docs/INSTALL.md#eloquence-on-first-start).

## What Kasa does
- Speech with Windows voices (SAPI5 / OneCore) and Eloquent (bundled with the official Windows installer), with
  Ghanaian names and places in the pronunciation dictionary, and the AltIBMTTSDictionaries word fixes by
  Mohamed00 built in
- Focus reading in Windows, File Explorer, Office, Chrome, Edge and apps built on web views
- Browse mode for web pages with quick navigation (H, K, B, E, F and more); fields only take keys when you
  press Enter, like NVDA
- WhatsApp Desktop: new messages, messages you send, "typing" and "recording", voice notes, media,
  chat inbox (built on the Chat Media Access NVDA add-on by Tech Vision GH)
- PowerShell, Command Prompt and Windows Terminal output
- Typing echo, speech history, amount verification for money fields, web alerts and live regions
- Notifications read without losing your place, your place remembered on each page, progress beeps,
  battery news and your own names for unlabelled buttons (Kasa+Ctrl+L), ideas from the Talkative screen reader by Elikem Yaw Attipoe
- OCR (Kasa+O) and optional AI descriptions of images and screens, local (Ollama) or cloud with your own key

Full key list: [docs/USER_GUIDE_AND_KEYMAP.md](docs/USER_GUIDE_AND_KEYMAP.md).
- Braille displays that follow the USB HID braille standard, Windows Magnifier keys and a screen curtain
- Kasa Academy (Kasa+F1): eight courses, from the Kasa key to typing, Windows, the web, Word, WhatsApp, Kasa AI and staying safe online, with practice Kasa checks, typing drills, questions, saved progress and certificates
- Remote help for teachers, and safe data-only app add-ons

What changed in every version, oldest to newest: [docs/CHANGELOG.md](docs/CHANGELOG.md), or Kasa+Alt+U inside Kasa.
- Lives beside NVDA, JAWS and Narrator: while one of them runs, Kasa sleeps so you never hear two voices

## Download size
The installer is small because the large, rarely used parts are fetched only when you first need them, with
your permission, and checked against fixed fingerprints:
- **Vision pack** (about 140 MB, 64-bit Windows): camera page capture and handwriting reading. Kasa offers it
  the first time you choose one of these in the Document Reader (Kasa+Shift+P). Printed photos and PDFs do not
  need it, and everything is still read on your computer.
- **Media tools** (about 150 MB): yt-dlp, Deno and FFmpeg for saving YouTube videos or converting audio in
  Kasa Browser. Saving a file in its original format does not need them.

- **Natural voices** (offline neural voices that run on your computer, nothing is sent anywhere):
  - *Reading voice* (about 86 MB): "Natural Linda", a clear US English female voice, fast enough for everyday
    screen reading. Choose **Natural voices** as the synthesizer in Kasa settings (Kasa+K); Kasa then
    offers the download. Eloquent and Windows voices stay available.
  - *Assistant voices* (about 122 MB): Bella, Sarah, Nicole and Sky (US) and Emma and Isabella (British), plus
    four male voices. Turn on "Kasa Assistant speaks with a natural female voice" in Kasa settings and pick one.
  - *Accurate listening* (about 125 MB, shared engine counted once): Kasa Assistant recognizes your requests
    and dictated messages with Moonshine, a modern speech recognizer that runs on your computer, instead of
    the old Windows desktop recognizer. Turn on "Kasa Assistant understands speech with an accurate offline
    recognizer" in Kasa settings.
  Without the download, the assistant now uses a female Windows voice where one is installed.
- **Kasa Assistant does everyday tasks by voice**: open any folder, app, website or file by name ("open Music",
  "open WhatsApp", "go to YouTube", "open my budget file"; it asks when several match and never starts program
  files found on disk); type for you into the focused text box with spoken punctuation ("type hello comma how
  are you question mark"; never into password fields); and run Kasa's own commands, such as read from here,
  read the selection, describe this picture, read a document, read my notifications, what did I copy, start
  recording and restart speech. Say "what can you do" to hear the list.
- **Kasa Assistant understands natural phrasing**: "Hey Kasa, what's the time now please" works like "what time
  is it", and small recognition slips are forgiven. Requests that add words like delete, send or pay are never
  matched to a different command, and commands that act need a close match.

Kasa Browser and the Ctrl+Alt+K launcher use the .NET Framework 4.8 that is part of Windows 10 and 11.
Kasa updates keep these downloads; uninstalling Kasa removes them.

## Privacy
What Kasa reads and what you type stay on your computer. Kasa checks GitHub for updates (you can turn that off);
everything else it sends, such as a picture you ask it to describe or a problem report, goes only when you ask.
Password fields are never sent or logged. Details: [docs/PRIVACY.md](docs/PRIVACY.md).

## Building from source
Python 3.11+ on Windows: `scripts\build_windows.ps1` builds the program and, with Inno Setup 6 installed,
the installer. Tests run anywhere: `python -m pytest tests`.

## Licence and authorship
MIT. Kasa is free and open source: anyone may read the code, build their own add-ons and tools, and reuse the
code as long as they keep the copyright notice. The bundled proprietary Eloquence runtime is not covered by Kasa's MIT code license; see packaging/eloquence_runtime/NOTICE.md.

Kasa Screen Reader is made by Benjamin Ofori, [Tech Vision GH Digital Solution](https://techvisiongh.com),
Accra, Ghana. Authorship is built into the program: **About Kasa** (Kasa menu, Help) and
`KasaScreenReader --about` read out the author, licence and the exact build, so the genuine Kasa is always
provable. See [docs/CODE_SIGNING_POLICY.md](docs/CODE_SIGNING_POLICY.md) for how released builds are verified.

---

Kasa Screen Reader is made by [Tech Vision GH Digital Solution](https://techvisiongh.com), Accra, Ghana.

## Natural voice credits

Kasa's natural voices are downloaded only when you choose them, and run on your computer with
[sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) (Apache 2.0).

* Natural Linda: Piper voice trained on LJSpeech (public domain recordings).
* Natural Grace, Ruth, Hannah, David, Samuel and Daniel: speakers 234, 794, 96, 399, 569 and 855 of the
  Piper LibriTTS R voice, trained on [LibriTTS R](https://www.openslr.org/141/) (CC BY 4.0), which is built
  from LibriVox public domain audiobooks.
* Natural Cori: Piper voice "cori" (public domain).
* Natural Bella, Sarah, Nicole, Sky, Emma, Isabella, Adam, Michael, George and Lewis: Kokoro v0.19
  (Apache 2.0).
