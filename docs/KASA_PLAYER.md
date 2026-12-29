# Kasa Player

## Open music and video

After installing Kasa 0.57.14 or later, in File Explorer select a supported audio or video file, open its context menu (Shift+F10), choose Open with, and select Kasa Player. If it is not in the short list, choose another app and look for Kasa Player. You may also launch it from the desktop or Start menu and use Add files. Windows controls the default app; Kasa never changes it on installation. Registration is for the installing Windows account. Supported extensions include MP3, WAV, FLAC, AAC, OGG, Opus, M4A, MP4, M4V, MOV and WebM; actual decoding depends on WebView2 and the file codec.

## Keyboard and captions

The player uses one now-playing field, a video area, a dedicated playlist, captions and a compact transport bar. Alt or F10 opens native File, Playback, Sound, Captions, Bookmarks and Help menus. Arrow keys navigate the menus; Enter activates a command and Escape dismisses the menu. F6 and Shift+F6 cycle now playing, playlist, caption and transport. Tab moves through the labeled controls. F1 opens player keyboard help. Space plays or pauses; Left and Right seek five seconds; Control Left/Right seek thirty seconds; Control Up/Down change volume. T reports time, Control G goes to a time, brackets change speed. Control B creates a bookmark, Control Shift B lists bookmarks. N/P switch files, R repeats, H shuffles. Standard screen reader commands stay separate.

S toggles spoken captions. The current caption/description is also a read-only text field. A sidecar SRT or VTT with the same base name is loaded automatically. Control Shift C loads any local SRT/VTT, including a timed audio-description script supplied with the video. Control Shift S extracts the first embedded text subtitle track after permission to install the media tools if necessary. Image-based subtitle tracks are not converted into text. Control T opens the transcript; Enter seeks to the selected caption. Choose Save captions or descriptions to write a new SRT without replacing an existing file.

Generate speech captions uses the explicitly selected installed Windows speech recognizer, processes the first audio stream locally, and may be inaccurate. It does not listen to the microphone, upload the media, translate speech, identify music or describe silent visual action. It needs audio of known duration up to two hours; cancel via Cancel caption task. When no desktop speech recognition language is installed, load a caption file or use Windows 11 Live Captions separately (Windows+Ctrl+L). Windows Live Captions is separate from Kasa's timed spoken captions.

Save current video frame for description pauses video and saves a local PNG. Select it in File Explorer and use the existing Kasa modifier+Alt+Shift+F picture-description command; the configured Kasa image service may require network access and consent. This is manual frame description, not continuous scene narration or automatic audio description. OCR and AI descriptions can be incomplete or incorrect.

## Media conversion

Control Shift M or Convert media opens the same batch converter from the standalone player. Select or add files, choose the conversion and the destination. Supported operations include video-to-MP3/WAV/M4A, audio format conversion, extracting audio, audio-to-MP4 with a plain black picture, compression, trimming, normalization, channels, sample rate, subtitle extraction and metadata. FFmpeg/media tools are installed only after consent. New files are staged under a unique name then moved to the chosen output without overwriting; cancellation removes only the unfinished staging file. Formats and codecs depend on the installed media-tools build.

## Windows acceptance before stable

- Install/update per user on Windows 10/11; verify the Kasa Player desktop shortcut and Explorer Open with for MP3, WAV and MP4; existing defaults must be unchanged. Uninstall should remove only Kasa-specific registrations.
- Test paths with spaces and non-ASCII names, keyboard focus, playback, seek, volume, bookmarks, previous/next and closing with Kasa, NVDA and JAWS profiles.
- Test SRT, VTT, embedded text and missing/image subtitles, caption export, cancellation, speech recognition languages with a spoken local sample, and video frame save. Verify no network transfer for local caption generation.
- Convert disposable audio to MP4; convert video to audio, cancel midway, and verify existing output and input files are never modified. Test with an unsupported codec and no media tools installed.
- Validate accessible announcements and quiet playback with an external sound card. No physical Windows or recognizer acceptance is implied by the automated build.

References: Windows application registration https://learn.microsoft.com/en-us/windows/win32/shell/app-registration ; Inno Setup file associations https://jrsoftware.org/inno-setup/faq ; Windows speech recognition https://learn.microsoft.com/en-us/dotnet/api/system.speech.recognition.speechrecognitionengine.setinputtowavefile?view=netframework-4.8 ; Windows Live Captions https://support.microsoft.com/en-us/accessibility/windows/use-live-captions-to-better-understand-audio .

## Professional sound (enhanced audio)

Press Ctrl+Shift+E or choose Sound settings. Original playback remains the default and does not use the equalizer. Enable enhanced stereo processing to use independently preserved left and right channels, three-band EQ (bass, midrange, treble, each from minus six to plus six decibels), left/right balance, or mono with both channels carrying the averaged signal. Flat, Music, Speech and Bass presets set the three EQ bands; adjust the individual values with arrow keys. Apply commits the settings for the current Player window; Cancel leaves them unchanged.

Enhanced playback reserves six decibels of headroom plus additional headroom for positive EQ gains. It may therefore be quieter; it does not promise bit-perfect output, a true-peak limiter or additional stereo information in mono recordings. The Windows default playback device is still used. Enhanced processing uses a same-origin, local-only, selected-file media response and never modifies the original file. If the source or processor fails to initialize Kasa falls back to original playback. Original mode remains available for files or WebView2 releases that do not support enhanced playback.

Before promoting this build to stable, test MP3/WAV/FLAC and MP4 with headphones and speakers, compare left/right test signals, stereo and mono, balance endpoints, all EQ presets, quiet fades, seek while playing and paused, repeat/shuffle, track changes, caption ducking and unsupported/corrupt files. Listen for pops, clipping, silence or unwanted channel mixing. Automated offline and live stereo test signals validate the processor path on CI, not physical sound-card quality, exclusive-mode playback or every codec/device.


### Window redesign acceptance

Switch Windows high contrast on and off while the application is open; verify native controls retain readable labels and focus. Resize both windows, use 100%, 150% and 200% display scaling, and verify essential transport controls and the playlist remain reachable. With Kasa, NVDA and JAWS, open Alt menus, navigate subitems, check toggles, press Escape without closing the window, and test all previous shortcuts. Verify the Player's now-playing field no longer repeats a changing time on every poll; T still reports current time and position remains visible. Check browser background tabs remain deferred and that opening the menus neither navigates nor executes actions by itself.
