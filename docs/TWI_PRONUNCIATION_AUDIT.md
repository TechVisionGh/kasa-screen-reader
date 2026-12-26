# Twi pronunciation audit: AfriSpeech Africa TTS Turbo voice

26 December 2026. Kasa engineering, in answer to the owner's "Critical Engineering Report: Twi Pronunciation and
Speech Quality" and the senior engineer's response ("Build a dedicated Kasa Asante Twi phonemizer", the Kasa Twi
Phonetic Engine, KTPE).

## What was tested

- **Voice:** AfriSpeech Africa TTS Turbo, 40M, run offline with sherpa-onnx 1.13.8, the same engine Kasa ships.
  Source: AfriSpeech's own export `runtime/africa-tts-40m-sherpa.zip` from `AfriSpeech/africa-tts-40m` on Hugging
  Face (SHA-256 `45795ff9…a1d`). Twi voice prompt: `voices/twi.wav`.
- **Pronunciation layer:** `africa-g2p` 0.4.2 (rule tables), reached through the `africa_tts_runtime` frontend in
  `africa-tts-server` 0.3.2.
- **Phrases:** the 17 phrases of the owner's validation set, plus four mixed English and Twi sentences.
- **Checks at every stage:** text normalisation, the IPA produced, audio (level, clipping, silence, start), and
  intelligibility. Intelligibility was measured by feeding the audio to Kasa's own Twi speech recogniser (Whisper
  Small Akan, WAXAL, CC BY 4.0) and scoring the letters it heard, over 3 seeds per phrase.
- **Speed:** measured both on a 2-core cloud machine and on the owner's computer (Intel Core i5-8365U, 4 cores).

## Where the problem comes from

| Stage | Finding | Verdict |
| --- | --- | --- |
| Audio playback | Level 0.17 to 0.33 of full scale, no clipping, no gaps over 0.1 s, 24 kHz as the model expects | Not the cause. The voice is quiet and needs the same loudness step as our other Twi voice. |
| Text normalisation | ɛ and ɔ kept throughout; nothing is folded to e or o | Not the cause |
| **Pronunciation (G2P)** | Twi rules are one sound per letter or letter pair, read letter by letter, with **no tone at all** | **Main cause** |
| **Mixed English** | Without language switching, English goes through the Twi rules: "Microsoft" becomes `mit͡ʃɾosoft`, "Screen" `st͡ʃɾeen`, "document" `dot͡ʃument`. With AfriSpeech's switching, "document" is read as French (`dokymɑ̃`) | **Cause** for mixed text |
| Voice model | Speaks the IPA it is given; trained Twi error rate is about 18% of letters (AfriSpeech's own figures) | Limits the best possible result |
| Randomness | sherpa-onnx defaults to temperature 0.7; the model's config says 0.3 | Not a cause of errors (28% at both settings), but 0.3 makes the voice more consistent from run to run |

### What the Twi rule table says about itself

`africa_g2p/languages/twi.json` was built from Omniglot's Akan chart, "corrected… proposed by gemini-pro-latest,
reviewed 2026-11-01; **not yet verified by a native speaker**". Its notes state that vowel sequences, doubled
vowels and context-dependent spellings are read letter by letter, and its `tones` entry is empty.

### Errors heard by the recogniser (temperature 0.3, 3 runs each)

| Written | Heard | Pattern |
| --- | --- | --- |
| Mepa wo kyɛw | ne pɔwkyew / nipa kyɛw / nnipa kyɛw | the first "m" heard as "n" |
| Me ho yɛ | ne ho yɛ (2 of 3) | the first "m" heard as "n" |
| Maaha | mmeha (2 of 3) | doubled vowel |
| Akwaaba, Maakye | akwaba, makye | long vowel shortened (the recogniser may also be writing it short) |
| Bue | wei (2 of 3) | vowel pair |
| To mu | toma | final vowel |
| Wo ho te sɛn? | ɔhɔ te sɛ | the first "w" lost |
| Kasa, Tie, Kenkan, Bra ha, San yɛ, Gyae | correct or nearly | |

A lead-in pause before the phrase did not help (33% errors). Marking doubled vowels with the IPA length mark made
no measurable difference, but the recogniser cannot judge vowel length reliably. That is why native listening is
required, as the senior engineer says.

## Answers to the senior engineer's eight questions

1. **Exact phonemizer and version:** `africa-g2p` 0.4.2 (Apache-2.0), rule table `twi.json` as quoted above,
   called through the `africa_tts_runtime` frontend in `africa-tts-server` 0.3.2. English and French loanwords go
   through espeak-ng lexicons.
2. **The model's phoneme inventory:** IPA, through a SentencePiece tokenizer of 4,000 tokens. It includes ɛ ɔ, the
   affricates t͡ɕ d͡ʑ, labialisation (kʷ, d͡ʑʷ), the length mark ː, 22 nasalised-vowel tokens and 7 tone-letter
   tokens (˥ ˧ ˩ and contours). The input is IPA, not spelling, and `capitalize_first_letter` is false.
3. **Was it trained with tone?** **Not for Twi.** The tone-letter tokens come from the 393 languages whose rule
   tables include tones. Twi's table has none, so every Twi training transcript was toneless. The model may be able
   to carry tone over from other tonal languages, but that is unproven: it is an experiment, not a fix.
4. **Can it pronounce corrected sequences without retraining?** Yes, if the corrections use symbols from its
   inventory, which it already applies across 113 training languages. Kasa can therefore change *which* sounds are
   asked for: vowel quality, nasal assimilation, length, consonant clusters. Natural Twi tone, and sounds that
   Twi-trained audio never covered, may need fine-tuning on native recordings.
5. **Can the phonemizer be replaced independently?** Yes. The model takes IPA, so Kasa can produce that IPA
   itself (KTPE) and keep the voice unchanged. Caution: the voice learnt Twi from `africa-g2p`'s conventions, so
   KTPE should start from those conventions and change them only where native listening proves it better. Each
   change gets a regression test.
6. **Resources we may legally use:**
   - `africa-g2p`: Apache-2.0. We may use and modify it, including its Twi table as a starting point.
   - The model weights: free commercial licence ATCL-2026-D11CD3D3 under CC-BY-4.0, with credit to AfriSpeech.
   - sherpa-onnx: Apache-2.0.
   - Kasa's Twi recogniser: WAXAL, CC BY 4.0.
   - **Not usable:** the `africa-tts-server` package, including the `africa_tts_runtime` frontend used for these
     tests. Its licence is proprietary ("All rights reserved… no permission… except under a written agreement").
     Kasa must not ship it, so KTPE is our own code.
   - Each university, Bureau of Ghana Languages or dictionary resource will be checked for licence and dialect
     before use.
7. **How corrections improve the rules, not only words:** every correction is stored with the letter pattern
   around it. When several corrections share a pattern (for example "aa" between consonants, or "m" at the start of
   a phrase), the pattern becomes a KTPE rule. The rule is checked against all earlier test words, so new words gain
   from it. The dictionary keeps only true exceptions. Every correction also becomes a regression test, and unseen
   words are tested separately to show whether the rules generalise.
8. **Performance:** the pronunciation step takes about **0.9 ms per sentence** on the cloud machine, so it is
   negligible and is also cached. Synthesis dominates. On the owner's computer, with 2 threads and warmed up:

   | Phrase | Time to make | Playing time |
   | --- | --- | --- |
   | "Akwaaba." | 0.96 s | 0.69 s |
   | "Mepa wo kyɛw, bue krataa no." | 1.81 s | 1.86 s |
   | A long sentence | 3.69 s | 3.89 s |

   4 threads were slower. Audio arrives only when a phrase is finished, not in pieces. So the voice keeps up with
   continuous reading if the next sentence is made while the current one plays, but it is **too slow for typing
   echo**. Typing feedback stays on the user's usual voice.

## Plan

| Batch | Work |
| --- | --- |
| 1 | KTPE core in Kasa: longest-match Twi graphemes (ky gy hy ny kw gw tw dw nw hw), vowel pairs and doubled vowels, nasal assimilation, syllables, and English words routed to the English voice. Starts from `africa-g2p`'s Apache-licensed conventions. The regression suite is the 17 phrases, the mixed sentences and unseen words. |
| 2 | An accessible pronunciation tool for native speakers: listen to a word or sentence, mark it right or wrong, record the right pronunciation, try a respelling, compare the two, and submit. A structured pronunciation database with verification status, so unverified entries never overwrite approved ones. Tone experiments using the model's tone tokens, judged by ear. |
| 3 | The voice in Kasa as an optional download, with the next sentence made while the current one plays. The current Twi voice stays as the fallback until native speakers approve the benchmark. |

The release rule from the owner's report stands: the voice is not offered as production-ready until greetings,
everyday words and mixed sentences pass native-speaker review.

## Batch 1 done (0.56.77, beta)

**KTPE, the Kasa Twi Phonetic Engine** (`src/kasa_sr/speech/twi_phonetic.py`), Kasa's own code:

- Longest-match Twi spelling (ky, gy, hy, ny, kw, hw, tw, dw, nw, ng), with symbols in africa-g2p's style, because
  the voice learned Twi from symbols written that way.
- Nasal assimilation: n before p, b or m is said m; before k, g or w it is said ŋ ("Kenkan" is now keŋkan).
- Tone marks typed by the user are taken off (the voice has no Twi tone yet). ɛ and ɔ are kept.
- **English words are said in English.** Each word is judged Twi or English: ɛ or ɔ means Twi; c, j, q, v, x or z
  means English; common Twi words stay Twi; words that are both ("me", "no", "to") follow their neighbours.
  English pronunciations come from the CMU Pronouncing Dictionary (BSD), 124,895 words, shipped with Kasa.
  "Mepa wo kyɛw, open Microsoft Word" is now `mepa wo t͡ɕɛw, oʊpən maɪkɹoʊsɔːft wɜːd`, not `mit͡ʃɾosoft`.
- Numbers and short capitals are written out in English ("5" is five, "PDF" is P D F).
- Symbols the voice does not know are dropped instead of being sent as noise.
- About 0.06 ms per sentence.
- Regression suite: `tests/test_twi_phonetic.py`, starting with the owner's 17 phrases. Any change to their
  expected symbols must first be heard and approved by a native speaker.

**The voice in Kasa**, as a preview download (Kasa settings, Speech, Download natural voices, Africa-TTS):

- AfriSpeech's own sherpa-onnx export is downloaded unchanged from their Hugging Face repository at a fixed
  revision, checked against its SHA-256. Kasa ships none of AfriSpeech's proprietary server code.
- Temperature 0.3 and a fixed seed, so a word sounds the same every time.
- A ceiling on each phrase's length. With some speakers the model kept talking after a short word: "Kasa" became
  3 seconds of babble with the Fante speaker.
- Kasa's speech rate works: the model has no speed control, so Kasa stretches the audio without changing the
  pitch.
- The quiet output is brought up to Kasa's normal level.
- The first clause is said on its own and the next sentence is made while the current one plays.

**Choosing the speakers.** The model copies the voice of a short recording, and the pack has 95. I had 14 West
African speakers read the 17 phrases twice each, and Kasa's Twi recogniser scored them (letters wrong per 100):

| Speaker | Wrong | Pitch | Offered |
| --- | --- | --- | --- |
| Frafra (gur) | 21.5 | 96 Hz | yes, male |
| Ewe (ewe) | 25.4 | 109 Hz | yes, male |
| Hausa (hau) | 25.6 | 163 Hz | yes, female |
| Krio (kri) | 26.7 | 108 Hz | yes, male |
| Dangme (ada) | 27.4 | 125 Hz | yes, male |
| Asante Twi (twi) | 28.8 | 162 Hz | yes, female (listed first) |
| Dagaare (dga) | 37.8 | 93 Hz | no |
| Nzema (nzi) | 40.5 | 95 Hz | no |
| Yoruba (yor) | 57.3 | 162 Hz | no |
| Baoulé (bci) | 58.4 | 107 Hz | no |
| African English (eng) | 88.8 | 172 Hz | no |
| Ga (gaa) | 98.2 | 93 Hz | no |
| Ahanta (aha) | 155.8 | 104 Hz | no |
| Fante (fat) | 239.0 | 100 Hz | no |

Scores above 100 mean the voice said much more than the text. Every speaker still reads Twi through KTPE, so
"Ewe speaker" means a Twi reading in that speaker's voice, not Ewe. The recogniser cannot judge tone or long
vowels, so a native speaker's ear decides whether these are good enough.

**Still to do:** typing echo on the usual voice (Batch 3), the native-speaker tool and pronunciation database
(Batch 2), and the start of each phrase, where "Mepa" is still often heard as "nnipa".

## Batch 2 done (0.56.78, beta): the native-speaker review tool and the pronunciation database

**Kasa menu, Preferences, Twi pronunciation review** (keyboard only, every step read aloud):

1. **Review the test phrases.** This is the benchmark (45 items, 50 from 0.56.81 with numbers): your 17 phrases, 21 everyday words and 7 mixed
   Twi and English sentences. Items marked wrong come first.
2. For each item the Africa-TTS voice says it, and you choose:
   - **Right**: approved.
   - **Wrong: I will type how it should sound**: you type a respelling in Twi letters, hear it at once, and keep it,
     try another, or undo it.
   - **Wrong: I will say it myself**: Kasa records 4 seconds after a beep and keeps the recording beside the entry.
   - **Wrong, no fix for now**, **Hear it again**, **Skip**, **Stop reviewing**.
3. **Check any word or sentence**: type anything and judge it the same way.
4. **Change the speaker**: review with any of the six voices.
5. **Export my corrections to send**: writes a folder in Documents, Kasa Twi corrections, with the entries and
   recordings. Nothing is sent by itself.
6. **How far we are**: approved, wrong and not yet checked. When every benchmark item is approved, the voice has
   passed the native-speaker test, the gate in your report for calling it production-ready.

**The database** (`speech/twi_pronunciations.py`, twi_pronunciations.json in Kasa's settings folder):

- Each entry has a status: approved, unverified or wrong.
- **Only approved entries change the voice.**
- Suggestions (from Gemini or rule experiments) are stored as unverified and can never replace an approved entry.
- A fix that is later marked wrong stops being used, but is kept on record (`rejected_fix`).
- KTPE applies approved fixes before every rule, for a whole phrase or a single word. A fix is a Twi respelling or
  `ipa:` symbols for experts.
- Gemini's Twi spellings of English words ("desktop" written "dɛskitɔp") are no longer used for the Africa-TTS
  voices, because they say English words in English. They still serve the older Twi voice.

**How corrections become rules (next):** once a few approved fixes share a pattern (for example a doubled vowel
between consonants, or a phrase-initial m), the pattern becomes a KTPE rule. The rule is checked against every
approved item, and the item-only fix is then removed.

### Fix 0.56.79 (owner's first try, 26 December, 10:09)

The owner downloaded the voices and chose them, but Kasa kept reading in English. His log showed three problems:

1. After "Use it now?", Kasa crashed on a log line that sliced a deque (`recovery_events[-2:]`). The natural driver
   had started with its first voice, Linda, and the chosen speaker was never set. The older Twi voice switch had
   the same crash.
2. "Default" for the natural voices meant the first downloaded voice, which was Linda. Twi voices now come first
   once they are downloaded.
3. The owner then chose "Africa-TTS Server" in the Synthesizer list. That is AfriSpeech's separate program, so
   Kasa fell back to Eloquence. With the Africa voices downloaded, that choice now uses them, and its label says
   where the downloaded voices are.

Also: the hang check now allows the Africa voices 0.25 seconds per letter, so their slower start is not taken for a
stuck voice.

## Kasa's own words in Twi (0.56.80)

The owner tried the Asante speaker: "the voice is actually nice", but everything was read in English, because
Kasa's own words and the screen are English. His choice was to have Kasa's words in Twi while screen text stays as
written.

- `speech/twi_interface.py` has about 100 of Kasa's words and short sayings in Twi: control types, states, "3 of
  12", "heading level 2", "Kasa ready", "top", "bottom" and others.
- Only a piece of an announcement that is wholly one of those words changes, for example "button" in "Save,
  button, Alt S". A file name or message that contains "button" or "list" is left exactly as written.
- **The Twi is a first draft and has not been checked by a native speaker.** Where Twi has no settled word, the
  English loan is written in Twi letters ("bɔtɔn", "mɛnu", "linki").
- Kasa menu, Twi pronunciation review, "Kasa's words in Twi" plays each one. The owner marks it right, types the
  correct Twi, or records it.
- Corrections are kept as `ui:<word>` entries and always win over the draft. They never change screen text.

## Numbers in Twi (0.56.81)

The owner asked for numbers in Twi ("1 is baako, 2 is mmienu"). KTPE now says numbers in Twi for the Africa-TTS
voices. The rules agree across learnakan.com, Omniglot, Boston University's 200 Word Project, Harvard's ELIAS
Akan course and Wikivoyage:

- 1 to 10: baako, mmienu, mmiɛnsa, ɛnan, enum, nsia, nson, nwɔtwe, nkron, edu.
- 11 to 19: dubaako to dunkron.
- The tens: aduonu, aduasa, aduanan, aduonum, aduosia, aduɔson, aduɔwɔtwe, aduɔkron.
- The hundreds: ɔha, ahanu, ahasa and so on.
- The large numbers: apem (1,000), mpem mmienu (2,000), ɔpepem (a million), ɔpepepem (a billion).
- After a ten, a hundred, "ne" or "mpem", four, five and ten are said nan, num and du: 24 is aduonu nan, 104 is ɔha
  ne nan, 10,000 is mpem du.
- Parts are joined with "ne": 132 is ɔha ne aduasa mmienu, 2026 is mpem mmienu ne aduonu nsia.
- A number that starts with 0, or has 7 or more digits with no commas, such as a phone number, is read digit by
  digit.
- A decimal uses "pɔint".

Five numbers (5, 12, 25, 132 and 2026) have been added to the review benchmark, which now has 50 items.
