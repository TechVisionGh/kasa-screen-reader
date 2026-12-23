# Kasa Screen Reader privacy statement

Kasa reads your screen on your own computer. What it reads and what you type stay on your computer, except in
the cases below. Password fields are never read aloud, sent or written to the log (unless you choose to hear
the letters you type, which are spoken once and kept nowhere).

## What Kasa sends, and when

| What | When | Where it goes | What is sent |
| --- | --- | --- | --- |
| Update check | On start and every few hours. On by default; turn off "Look for updates" in Kasa settings. | GitHub | Nothing about you; Kasa downloads a small version file. |
| Health summary | Only if you turn on "Share a health summary with the Kasa team" (off by default). | kasa.netwavesolution.net | Kasa version, Windows version, voice in use, whether Kasa crashed, counts and code locations of errors. No screen text, names or typing. |
| Problem report | Only when you choose "Send a problem report" (Kasa+Ctrl+F12) and say yes. | kasa.netwavesolution.net | Your description if you give one, a computer summary and Kasa's recent log with names, text, addresses and long numbers removed. |
| Picture or screen description | Only when you ask Kasa to describe a picture or screen. | Kasa's description service (kasa-ai.netwavesolution.net), or the AI service whose key you entered, or Ollama on your own computer | The picture you asked about. |
| Remote help | Only when you start or join a remote help session. | Kasa's relay (kasa.netwavesolution.net) | What the session shares between the two computers, while it lasts. |
| Optional downloads | Only when you choose a voice, the vision pack or media tools, and say yes. | GitHub, Hugging Face and the tools' own sites | A normal download request. |

## The log on your computer

Kasa keeps a diagnostic log in `%APPDATA%\KasaScreenReader`. It records control types, timings and errors, not
what is on your screen or what you type. It never leaves your computer unless you send a problem report.

## Questions

Tech Vision GH Digital Solutions, Accra, Ghana. Email benoforikeys@gmail.com, or open an issue at
<https://github.com/TechVisionGh/kasa-screen-reader/issues>.
