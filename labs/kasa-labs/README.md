# Kasa Labs speech engine

Kasa's own text-to-speech engine, written from scratch. It is a rules-based **formant synthesizer**, the
same family as Eloquence, DECtalk and eSpeak: no recordings, no neural network, no internet. It is built for a
screen reader: instant response, clear at high speed, and small.

Status: **first working draft (29 December 2026)**. US English, one male voice. Not yet in Kasa.

## How it works

1. **Text** (`text.py`): numbers, symbols and punctuation become words and phrases.
2. **Pronunciation** (`text.py`, `lts.py`): the CMU Pronouncing Dictionary (126,052 words, BSD licence, shipped
   in `data/`), then for unknown words: split into known words, else letter rules, else spell (abbreviations).
3. **Sounds** (`phonemes.py`): targets for each of the 39 English sounds: formant frequencies, bandwidths,
   noise for fricatives, closure and release for stops, from the formant-synthesis literature.
4. **Timing** (`engine.py`): Klatt's duration rules (stress, phrase-final lengthening, clusters, the voicing of
   the next sound). Faster speech shortens vowels most and keeps consonants audible.
5. **Movement**: Holmes-style transitions. At each boundary the stronger sound sets the formant value and the
   movement happens inside the weaker one, so short sounds still reach their targets.
6. **Melody**: a falling line per phrase, accents on stressed syllables, a fall at a full stop, a rise for a
   question.
7. **Synthesizer** (`synth.c`): a cascade/parallel formant synthesizer after Klatt (1980) and Klatt and Klatt
   (1990), from the published equations: a glottal pulse source (KLGLOTT88), aspiration and frication noise,
   five cascade formants with a nasal pole and zero, six parallel formants for noise. 22,050 Hz, 16-bit mono.

## Measured (29 December 2026)

| | |
|---|---|
| Time to make "Enter." | 2 ms |
| Speed | about 300 times faster than real time on one CPU core |
| Words understood by a speech recognizer (Whisper base.en, 60 test sentences: Harvard sentences and screen-reader phrases), normal speed | 77% |
| Same at twice the speed | 64% |

The recognizer stands in for a listener during tuning (`tools/score.py` gives the recognizer's probability of
the right words; `tools/tune.py` tunes the engine against it). It is not a human listener: the owner's ears
decide.

## Use

```
python -m kasa_labs.build                      # compile synth.c once
python -m kasa_labs "Hello from Kasa Labs." -o hello.wav --rate 1.5
```

```python
from kasa_labs.engine import Voice, synthesize, save_wav
pcm = synthesize("You have three new messages.", Voice(rate=1.5, pitch=118))
```

## Next

- Sound by sound tuning (velar stops k and g, r, the start of "the"), then a brighter, crisper voice.
- More voices (female, child) by formant scaling and source changes; settings like Eloquence's head size,
  roughness and breathiness.
- Ghanaian English and Twi: Twi's sounds and tones need their own targets and a tone-based melody.
- A Kasa speech backend: Windows build of `synth.c`, streaming sentence by sentence, index marks, stop at once.
