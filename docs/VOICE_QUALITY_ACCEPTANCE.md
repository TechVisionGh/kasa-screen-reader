# Voice quality acceptance — English Eloquence and natural voices

This is the Windows listening gate in addition to automated regressions and the installer smoke check. Do not claim acoustic quality improved on the basis of source tests alone.

1. Use the same PC, headset, output device, volume, speech rate and test text in the previous beta and this candidate. Compare Reed in US and British English, then the installed Piper and Kokoro male/female voices. Retain individual user preferences.
2. Read short focus labels and individual letters at normal, high and maximum comfortable rates; then read a long Office/WhatsApp paragraph, numbers, URLs, abbreviations and text pasted from a PDF containing ligatures or embedded control characters. Listen for missing or duplicated words, clipped initial consonants, odd pauses and harsh peaks.
3. Type rapidly while a message notification arrives; interrupt long reading with Ctrl, then navigate. Switch headphones during speech and after silence. Confirm the next keyboard action speaks, without replaying a partly submitted phrase.
4. Compare first audible onset (not simply request submission) and time until silence after Ctrl using the same hardware. Record median and 95th percentile across repeated short requests, plus CPU use on long reading. Keep measurements local and never capture private user text.
5. Report the actual Eloquence sample rate visible in settings; a runtime that produces 11 kHz audio cannot be made genuinely 22 kHz by relabeling or resampling. Do not call it a newly trained model.

No new Ghanaian-language work is included in this batch. Training an independent Kasa voice remains a separate later project.
