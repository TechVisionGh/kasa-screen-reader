"""A short, spoken summary of what changed, said once after Kasa updates itself. Keep each entry to one or two
plain sentences: it is heard, not read."""

WHATS_NEW = {
    "0.55.14": "Classic now uses the Virtual PC Cursor toggle and desktop Numpad Plus to leave forms. Navigator keeps manually selected Focus Mode until you toggle it off.",
    "0.55.13": "Improved focus recovery and speech timing when switching windows, with labels for identifiable WhatsApp call controls. REAPER users can now preview and confirm supported effect parameter changes.",
    "0.55.12": "Classic now reports battery and network status, and opens settings with Kasa plus V, 6 or 8. Unwanted row and column numbers are removed from ordinary controls, and the REAPER companion adds accessible mixer, effects and recording review.",
    "0.55.11": "JAWS-style and NVDA-style keyboard profiles now support both Insert and Caps Lock, direct settings access, speech speed adjustments, battery status, and time and date. Navigation and first-start profile selection have also been improved.",
    "0.55.10": "Community testing update: improved checkbox announcements, speech recovery, keyboard navigation, text selection, WhatsApp, browser, microphone and Sound Recorder accessibility. Please report any remaining bugs on the Kasa GitHub issue tracker.",
    "0.55.8": "WhatsApp Read more: Kasa now also finds the Read more button next to a long message, not only inside it, so the whole message opens and is read.",
    "0.55.7": "Arrows, Home, End and Tab sent by the on-screen keyboard, Voice Access, AnyDesk or TeamViewer now move Kasa's reading too, so you hear where the cursor went. They are never taken as Kasa commands. Excel no longer reads an empty pane when you start a formula. Links no longer read their web address on focus.",
    "0.55.6": "WhatsApp Read more works again: long messages open and Kasa reads the rest, even when WhatsApp hides how a message is marked. In the classic PowerShell and Command Prompt window, Kasa now reads new output as it appears.",
    "0.55.5": "Faster focus in WhatsApp and File Explorer: when Windows reports focus on a list item, Kasa now reads that item straight away instead of falling back to a slower search.",
    "0.55.4": "When you leave a Kasa box, such as the update question, Kasa brings you back at most three times. After that it reads the window you are in and tells you once that the box is still open, instead of pulling you back every second.",
    "0.55.3": "Kasa Assistant understands you better: open settings opens Windows Settings, what app is this works, say no or goodbye to finish, search or google anything, close an app by name, and scroll up or down. Questions it cannot answer now point you to web search.",
    "0.55.2": "New keys: caret line and column, Comma to leave a list or table, and describe a copied picture. Kasa Link now also answers on IPv6, so the Premiere plugin connects on every PC.",
    "0.55.1": "Steadier keyboard: Kasa no longer mistakes mouse clicks and scrolling for a lost keyboard, so keys are not dropped or handled twice. After Tab, Kasa no longer repeats the item you just left before the new one.",
    "0.55.0": "Adobe Premiere Pro: with the Kasa plugin, Kasa plus L says the playhead time and the clips under it, Kasa plus M lists markers, Kasa plus S the selection. In Premiere, press Kasa plus Alt plus I to install the plugin. Telegram's Unigram app is now recognised.",
    "0.54.0": "vMix support: Kasa says what goes live and into preview as it happens. Kasa plus L for live and preview, Kasa plus I for the inputs, Kasa plus C to cut, Kasa plus F to fade, Kasa plus J for all the vMix keys.",
    "0.53.2": "VirtualDJ free edition: Kasa Bridge now loads as a master effect, so Kasa reads VirtualDJ after you open it again. Copying a WhatsApp reply copies only the reply, and Kasa Browser opens a pasted link even with words around it.",
    "0.53.1": "Keyboard profiles are now chosen like NVDA settings: Kasa plus Control plus Shift plus K opens the Keyboard page. Arrows choose the profile, Tab moves to layout and screen reader key, and Enter saves all at once.",
    "0.53.0": "VirtualDJ fixed: Kasa now finds VirtualDJ in its newer folder and installs Kasa Bridge; press Kasa plus Alt plus I to install it yourself. Kasa Classic and Navigator gain about forty working JAWS and NVDA keys, and a stuck program no longer slows Kasa down.",
    "0.52.1": "Keyboard profiles now cover the full JAWS and NVDA key lists. Kasa Classic and Kasa Navigator read lines, words and characters, the clipboard and whole windows, review objects on the number pad, and click from the keyboard. Keys Kasa cannot do yet say so.",
    "0.52.0": "Keyboard profiles: press Kasa plus Control plus Shift plus K to use keys you know. Kasa Classic has JAWS-style keys and Kasa Navigator NVDA-style keys, each for desktop or laptop keyboards. This first stage covers reading, help, layers, lists, search and cursors.",
    "0.51.2": "Kasa Assistant does everyday computer tasks: volume, music, windows, browser tabs, screenshots, Wi-Fi and Bluetooth settings, battery and speech speed. Say what can you do to hear them. It asks before closing a window or locking the computer.",
    "0.51.1": "VirtualDJ for everyone: Kasa now reads VirtualDJ in the free edition too, through Kasa Bridge, a small helper Kasa puts in VirtualDJ's plugins folder. Close VirtualDJ and open it again once. The VirtualDJ keys are in the user guide.",
    "0.51.0": "Kasa Player now has its own desktop and Start menu shortcut. Kasa Browser blocks adverts the AdGuard way, with the AdGuard and EasyList filter lists: ad servers are never contacted and ad boxes are hidden.",
    "0.50.9": "WhatsApp says who is typing or recording only in the chat you have open, not in other chats and groups.",
    "0.50.8": "Preparing Telegram, Messenger, Facebook, Instagram, X and TikTok support: with the problem log on, Kasa notes the layout of their screens, never their words, so their messages can be read like WhatsApp's.",
    "0.50.7": "Adverts are left out: posts marked Sponsored, Promoted or Ad on Facebook, Instagram, X, TikTok and other sites are skipped in browse mode. WhatsApp Read more now opens every shortened message you stop on and reads the rest.",
    "0.50.6": "Web pages read more cleanly: a button inside a link is read once as one link, such as Log in on netwavesolution.net, and words styled inside a heading are no longer read twice.",
    "0.50.5": "A new, clear user guide: every Kasa key from start to finish with a short note on what it does, grouped by task. Open it from the Start menu, Kasa Screen Reader, Keyboard Reference and User Guide. Kasa+1 and Kasa+F1 use the same plain words.",
    "0.50.4": "Backspace says what it deletes in more places, including text you did not just type and Backspace held down: Kasa compares the text before and after.",
    "0.50.3": "Fewer \"Could not activate\": when a page refuses the usual press, Kasa reads the page again and presses the fresh item, or clicks it with the mouse, as NVDA does.",
    "0.50.2": "Document camera: the box stays full screen, Windows camera prompts are no longer covered, and what is read opens in Notepad, saved in Documents, Kasa Scans, and is read from the top, instead of the page behind.",
    "0.50.1": "The document camera opens full screen with the live picture, the page outlined in green, and finds pages more easily. WhatsApp typing and recording are found in more places in the chat header.",
    "0.50.0": "Calmer WhatsApp groups: senders not in your contacts are read by name only, without their phone number (Kasa+Shift+U turns numbers back on). Rows of emoji are counted, such as 4 smiling face, and long mixed rows are shortened. Skin tones are no longer read.",
    "0.49.9": "Document camera: the camera opens and Kasa tells you how the page sits, then beeps when it is ready. Press Enter on Capture to take the picture. Nothing is captured before you choose.",
    "0.49.8": "Ctrl+C on a WhatsApp message copies only the message: no sender, phone number, time or options hint, also in groups and with the newer WhatsApp wording.",
    "0.49.7": "While Kasa reads a big page, after a restart above all, your keys work in the page as usual instead of hearing that the page is still loading. If you are already busy when it finishes, Kasa joins you quietly.",
    "0.49.6": "WhatsApp stays quiet while you scroll: old messages that come back into view are no longer read out as new. Only messages that just arrived are announced.",
    "0.49.5": "When you press a button on a web page, Kasa reads what the page showed in answer, such as a new API key, a saved message or an error, even when the site does not announce it. You are placed on it, so Down Arrow reads on.",
    "0.49.4": "Faster: big pages like Claude conversations refresh in the background, so keys, tab switches and new messages no longer wait. Windows+D says Desktop. A new page says its title and waits for you. WhatsApp stickers and GIFs are described.",
    "0.49.3": "Collapsed buttons, like Claude's command details, open with Enter or Space even when the page ignores the usual press. Home and End in WhatsApp go to the first and last chat or message.",
    "0.49.2": "Kasa Assistant can edit what you type: delete the last word or line, undo, select all, copy, paste, new line and save. Backspace says what it deletes after the assistant types. Pasting a picture no longer gives a wrong warning.",
    "0.49.1": "Web pages read line by line like NVDA: text and its links on one line, and Enter follows the link. Buttons say collapsed or expanded, and pressing one says the change, as on Claude's command details.",
    "0.49.0": "Kasa Browser opens Word, Excel, EPUB and other documents as pages you read with H and T, on Control O, and has a file manager on Control Shift E with undo. Speech now stops at once even while Kasa is busy.",
    "0.48.0": "Kasa Browser has a media player on Control Shift P, with bookmarks, speed and subtitles, and warns you about fake bank and mobile money sites. Ask the assistant what a form needs, or what is stopping it from submitting.",
    "0.47.0": "Kasa Browser has its own downloads list on Control J, with pause, resume and history, and a media converter on Control Shift M: MP3, WAV, trimming, compressing, normalizing, subtitles and more. Focus in web apps like Claude is faster.",
    "0.46.0": "Settings now have categories like NVDA; Control Tab moves between them. Back in a window, Kasa returns to where you were. Arrow keys no longer wait on changing pages. Space on a check box says checked or not checked. Kasa speaks only when you act or ask.",
    "0.45.9": "Kasa Assistant listens at once: press Kasa plus A, wait for the short tone, then speak. It no longer hears its own voice through your speakers, so short commands are understood.",
    "0.45.8": "Kasa Assistant keeps the conversation going after it answers: a pause with nothing said no longer stops it. When it cannot hear you, it checks your microphone again each time.",
    "0.45.7": "With a Gemini key saved, asking about a screen Kasa cannot read now asks whether to send it, this time or always for that app, instead of saying no AI is available. Unlabelled buttons are named by Gemini from a small picture of the button.",
    "0.45.6": "Lists like notification history close when you switch windows or press their key again, and an empty list no longer takes your arrow keys. When the assistant hears no sound, it tells you why: Windows privacy, no device, or a silent microphone.",
    "0.45.5": "Keyboard mouse. Kasa plus left bracket clicks, right bracket right clicks, backslash moves the pointer to the focus. In object navigation, C clicks, R right clicks, D double clicks. You can also ask the assistant to left click or right click.",
    "0.45.4": "Arrow keys in an empty text box say blank, like NVDA. Kasa Assistant listens more reliably; if its accurate recognizer cannot hear the microphone, Windows recognition takes over.",
    "0.45.3": "Typing sounds like NVDA: the word is not repeated after space, capitals say cap, Backspace says what "
              "it deleted, and symbols have NVDA's names. Each of these can be changed in Kasa settings.",
    "0.45.2": "Press Kasa A to talk to Kasa Assistant; the first time, Kasa offers its accurate speech recognizer. "
              "Browse mode lines are now at most 100 characters, like NVDA, and selecting text says what was "
              "selected or unselected. Updates are quieter, and Kasa tells you when it has been updated.",
    "0.45.1": "Kasa Assistant can open apps, files and websites by name, type for you, and run Kasa commands.",
    "0.45.0": "Kasa is much smaller, no longer freezes when WhatsApp is busy, and offers natural voices in Kasa "
              "settings.",
}


def summary(version: str) -> str:
    return WHATS_NEW.get(version, "")
