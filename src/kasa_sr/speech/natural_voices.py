"""Natural (neural) voices that run on this computer, downloaded only when someone asks for them.

Engine: sherpa-onnx 1.13.8 (Apache-2.0), the last release that includes the eSpeak NG front end these voices
need. Two parts, so nobody downloads more than they use:

* ``reading``: Piper "LJSpeech" (MIT model, public-domain recordings), a clear US English female voice. It
  speaks about 20 times faster than real time even on a slow processor, so it suits a screen reader.
* ``more``: seven more quick voices, all Piper so they start as fast as Linda: six US voices from
  LibriTTS R (CC BY 4.0, three women and three men chosen from its 904 speakers for natural pitch and pace)
  and Cori, a British female voice (public domain).
* ``assistant``: Kokoro v0.19 int8 (Apache-2.0) with 11 voices, among them Bella, Sarah, Nicole and Sky (US
  female) and Emma and Isabella (British female). The most natural sounding, but heavier, so Kasa speaks it
  sentence by sentence.

Nothing is sent anywhere: text is turned into speech on this computer.
"""

from __future__ import annotations

import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional

from ..core.addons import PackFile, add_site, addons_dir, install_files, installed_files, megabytes

PACK_SET = "voices-1-cp312"
_PYPI = "https://files.pythonhosted.org/packages"
_MODELS = "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models"

ENGINE = (
    PackFile("speech engine", f"{_PYPI}/24/af/33e9dcaa527bbc0c2526959713626607a46da2d7b19871b7773d8607d356/"
             "sherpa_onnx-1.13.8-cp312-cp312-win_amd64.whl",
             "566e49ad3fb2aa8ceb723a52f9809aa6c2ee0a5eb3b0946c3fd2374af807a5c6", 2_287_856, "wheel"),
    PackFile("speech engine libraries", f"{_PYPI}/94/38/64356ad97f68fffcf01fe7545407ad18a2ea86c1ffae5b0950f7fac73638/"
             "sherpa_onnx_core-1.13.8-py3-none-win_amd64.whl",
             "5579e80196d516e6dae23c8f629292ce3142ab8869925d32b94612fd86f93733", 16_903_581, "wheel"),
)
PIPER = PackFile("reading voice", f"{_MODELS}/vits-piper-en_US-ljspeech-medium.tar.bz2",
                 "3dfb4b759d8be032a4903a9538d128b0fda2a06ab1de6cbc2d93a97e2dd83dba", 67_169_893, "archive")
LIBRITTS = PackFile("more voices, United States", f"{_MODELS}/vits-piper-en_US-libritts_r-medium.tar.bz2",
                    "10dc268f3e371696d721486123e2705a9fc1faa113491979fde4d88dba1f1b1c", 82_038_311, "archive")
CORI = PackFile("more voices, British", f"{_MODELS}/vits-piper-en_GB-cori-medium.tar.bz2",
                "49c9a5361bbdd95d7ca9687c4de11e5908481f65e7c7c368960df79949fdac2b", 67_257_412, "archive")
KOKORO = PackFile("assistant voices", f"{_MODELS}/kokoro-int8-en-v0_19.tar.bz2",
                  "c9f0dd393615805b0bab050c340834d5e684e732aec91c0e860cd30e982c08bd", 103_248_205, "archive")

# Twi speech: nano-twi by the GhanaNLP community (MIT), Matcha-TTS with the Vocos vocoder. A short phrase is
# built in about a tenth of a second, so it can be a screen reader voice; English words (Desktop, Start
# button) are said with Twi sounds, as the owner wanted.
NANOTWI = PackFile("Twi voice",
                   "https://github.com/TechVisionGh/kasa-screen-reader/releases/download/models-twi-voice-1/"
                   "kasa-nano-twi.tar.bz2",
                   "22a82a9846d3a63c8b7da94b233fc83cc320fa9f9113e53a8f9abaecb3e5f24d", 121_017_533, "archive")
NANOTWI_DIR = "nano-twi"

# Africa-TTS Turbo (40M) by AfriSpeech: AfriSpeech's own sherpa-onnx export, downloaded unchanged from their
# Hugging Face repository at a fixed revision; licensed to Tech Vision GH (ATCL-2026-D11CD3D3, CC BY 4.0: credit
# AfriSpeech, https://www.afrispeech.org). It clones the voice of a short recording, so one model gives several
# speakers. Kasa's own pronunciation engine (twi_phonetic.py, KTPE) turns the text into the symbols it reads;
# English words come from the CMU dictionary shipped with Kasa (english_ipa.tsv.gz). Slower than nano-twi
# (about as long to build as it takes to hear), so Kasa says the first clause on its own.
AFRITTS = PackFile("Africa-TTS voices",
                   "https://huggingface.co/AfriSpeech/africa-tts-40m/resolve/0a8fe39d316b5cd5d0205aeada0e7a7174447156/"
                   "runtime/africa-tts-40m-sherpa.zip",
                   "45795ff983dc3fb750504e15220de98aa7c12838277ae4502c32fa5701fdea1d", 111_443_459, "archive")
AFRITTS_DIR = "sherpa-onnx"  # the folder inside AfriSpeech's zip
#: The speakers offered, as (recording in the pack's voices folder, what Kasa calls the voice). Chosen from the
#: pack's 95 recordings by how well Kasa's Twi recogniser understood each one reading the owner's 17 Twi
#: phrases (26 December 2026: 22 to 29 letters in 100 wrong). Fante, Ga, Nzema, Ahanta and English speakers
#: were left out: with them the model often talks on past the words or says something else.
AFRITTS_SPEAKERS = (
    ("twi", "Africa Twi, Asante speaker, female"),
    ("gur", "Africa Twi, Frafra speaker, male"),
    ("ewe", "Africa Twi, Ewe speaker, male"),
    ("hau", "Africa Twi, Hausa speaker, female"),
    ("kri", "Africa Twi, Krio speaker, male"),
    ("ada", "Africa Twi, Dangme speaker, male"),
)

# Listening: Moonshine tiny (MIT, Useful Sensors) recognizes English speech on this computer in well under a
# second, and Silero VAD (MIT) finds where speech starts and stops.
_ASR = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models"
MOONSHINE = PackFile("speech recognition", f"{_ASR}/sherpa-onnx-moonshine-tiny-en-int8.tar.bz2",
                     "d5fe6ec4334fef36255b2a4010412cad4c007e33103fec62fb5d17cad88086f2", 107_600_538, "archive")
VAD = PackFile("silero_vad.onnx", f"{_ASR}/silero_vad.onnx",
               "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6", 643_854, "model")
MOONSHINE_DIR = "sherpa-onnx-moonshine-tiny-en-int8"

# Akan (Twi) listening: Whisper Small fine-tuned for Akan by the WAXAL benchmark (CC BY 4.0), converted for
# sherpa-onnx and quantized to int8 for Kasa. About 31.7% word errors on its test set: good enough to follow a
# voice message or dictate, and it runs on this computer with no internet.
AKAN = PackFile("Twi speech recognition",
                "https://github.com/TechVisionGh/kasa-screen-reader/releases/download/models-akan-1/"
                "kasa-whisper-small-akan-int8.tar.bz2",
                "774c08a64d86df0a2617e9f3f18a6eda1d216e9636ec0a1c833df4a12d266116", 298_337_793, "archive")
AKAN_DIR = "kasa-whisper-small-akan-int8"

PARTS: Dict[str, tuple] = {"reading": ENGINE + (PIPER,), "more": ENGINE + (LIBRITTS, CORI),
                           "assistant": ENGINE + (KOKORO,),
                           "listening": ENGINE + (MOONSHINE, VAD),
                           "twi": ENGINE + (VAD, AKAN),
                           "twi_voice": ENGINE + (NANOTWI,),
                           "africa_voice": ENGINE + (AFRITTS,)}
PIPER_DIR = "vits-piper-en_US-ljspeech-medium"
#: Every Piper model: (folder, model file) by Kasa's model name.
PIPER_MODELS = {"piper": (PIPER_DIR, "en_US-ljspeech-medium.onnx"),
                "libritts": ("vits-piper-en_US-libritts_r-medium", "en_US-libritts_r-medium.onnx"),
                "cori": ("vits-piper-en_GB-cori-medium", "en_GB-cori-medium.onnx")}
#: Which download a model comes in.
MODEL_PART = {"piper": "reading", "libritts": "more", "cori": "more", "kokoro": "assistant", "nanotwi": "twi_voice",
              "afritts": "africa_voice"}
KOKORO_DIR = "kokoro-int8-en-v0_19"


@dataclass(frozen=True)
class Voice:
    name: str       # what Kasa shows and says
    model: str      # "piper", "libritts", "cori", "kokoro", "nanotwi" or "afritts"
    speaker: int


VOICES = (
    Voice("Natural Linda, US female, fast", "piper", 0),
    # Quick voices first: they start in about a tenth of a second, so they suit moving around.
    Voice("Natural Grace, US female, fast", "libritts", 234),
    Voice("Natural Ruth, US female, fast", "libritts", 794),
    Voice("Natural Hannah, US female, fast", "libritts", 96),
    Voice("Natural David, US male, fast", "libritts", 399),
    Voice("Natural Samuel, US male, fast", "libritts", 569),
    Voice("Natural Daniel, US male, fast", "libritts", 855),
    Voice("Natural Cori, British female, fast", "cori", 0),
    Voice("Natural Twi, Asante Twi, fast", "nanotwi", 0),
    # Kokoro: the most natural, but a short phrase takes one to three seconds to build on a laptop.
    Voice("Natural Bella, US female", "kokoro", 1),
    Voice("Natural Sarah, US female", "kokoro", 3),
    Voice("Natural Nicole, US female", "kokoro", 2),
    Voice("Natural Sky, US female", "kokoro", 4),
    Voice("Natural Emma, British female", "kokoro", 7),
    Voice("Natural Isabella, British female", "kokoro", 8),
    Voice("Natural Adam, US male", "kokoro", 5),
    Voice("Natural Michael, US male", "kokoro", 6),
    Voice("Natural George, British male", "kokoro", 9),
    Voice("Natural Lewis, British male", "kokoro", 10),
    # Africa-TTS (last, as it is slow): clearer Twi and proper English words, but each phrase takes about a second to start.
    *(Voice(name, "afritts", index) for index, (_, name) in enumerate(AFRITTS_SPEAKERS)),
)
DEFAULT_READING = VOICES[0].name
DEFAULT_ASSISTANT = "Natural Bella, US female"


def pack_dir() -> Path:
    return addons_dir() / PACK_SET


def unsupported_reason() -> str:
    if sys.platform != "win32":
        return "Natural voices are only available on Windows."
    from ..core.arch import can_use_amd64_packs, process_bits
    if process_bits() == 32:
        return "Natural voices need the 64-bit Kasa."
    if not can_use_amd64_packs():
        return "Natural voices are not yet available on this kind of processor."
    if tuple(sys.version_info[:2]) != (3, 12):
        return "This build of Kasa cannot use natural voices."
    return ""


def installed(part: str) -> bool:
    return installed_files(pack_dir(), PARTS[part])


def download_megabytes(part: str) -> int:
    missing = [f for f in PARTS[part] if not installed_files(pack_dir(), (f,))]
    return megabytes(missing)


def install(part: str, progress: Callable[[str], None] = lambda message: None,
            canceled: Callable[[], bool] = lambda: False, downloader=None) -> None:
    reason = unsupported_reason()
    if reason and downloader is None:
        raise RuntimeError(reason)
    label = {"reading": "the natural reading voice", "more": "more natural voices",
             "assistant": "the natural assistant voices", "listening": "speech recognition",
             "twi": "Twi speech recognition", "twi_voice": "the Twi voice",
             "africa_voice": "the Africa-TTS voices"}[part]
    install_files(pack_dir(), PARTS[part], progress, canceled, downloader, label)
    progress({"listening": "Speech recognition is ready.", "twi": "Twi speech recognition is ready."}.get(
        part, "The natural voice is ready."))


def part_for(voice_name: str) -> str:
    """The download a voice needs ("reading" for Default or an unknown name)."""
    voice = find_voice(voice_name) if voice_name and voice_name != "Default" else None
    return MODEL_PART.get(voice.model, "reading") if voice else "reading"


def voices_installed() -> List[Voice]:
    """Downloaded voices, Twi first: Kasa is made for Ghana, so once a Twi voice is downloaded, "Default" and the
    top of the voice list are Twi, not Linda (owner, 26 December: the Africa-TTS voices were downloaded and
    chosen, but Default still meant Linda and everything was read in English)."""
    have = [v for v in VOICES if installed(MODEL_PART[v.model])]
    rank = {"afritts": 0, "nanotwi": 1}
    return sorted(have, key=lambda v: rank.get(v.model, 2))


def find_voice(name_or_hint: str) -> Optional[Voice]:
    hint = (name_or_hint or "").casefold()
    for voice in VOICES:
        if voice.name.casefold() == hint:
            return voice
    for voice in VOICES:
        if hint and hint in voice.name.casefold():
            return voice
    return None


def rate_to_speed(rate: int) -> float:
    """Kasa's -10..10 rate (as for Windows voices) to a speed factor: 0 is normal, 10 is three times faster."""
    return max(0.33, min(3.0, 3.0 ** (max(-10, min(10, int(rate))) / 10)))


_engines: Dict[str, object] = {}
_engine_lock = threading.Lock()


def engine_threads(cpu_count: Optional[int] = None) -> int:
    """Threads for building speech: half the logical processors, between 2 and 4. A 4 core laptop with 8
    threads (such as an Intel Core i5 8365U) gets 4, which makes each phrase noticeably quicker to start."""
    import os
    count = cpu_count if cpu_count is not None else (os.cpu_count() or 2)
    return max(2, min(4, count // 2))


def engine(model: str):
    """A loaded sherpa-onnx voice model (kept for the session; loading takes about a second)."""
    with _engine_lock:
        tts = _engines.get(model)
        if tts is not None:
            return tts
        add_site(pack_dir() / "site", ("sherpa_onnx/lib",))
        import sherpa_onnx  # noqa: E402 - from the downloaded pack

        root = pack_dir()
        if model in PIPER_MODELS:
            folder, onnx = PIPER_MODELS[model]
            d = root / folder
            config = sherpa_onnx.OfflineTtsModelConfig(
                vits=sherpa_onnx.OfflineTtsVitsModelConfig(
                    model=str(d / onnx), tokens=str(d / "tokens.txt"),
                    data_dir=str(d / "espeak-ng-data")),
                num_threads=engine_threads())
        elif model == "nanotwi":
            d = root / NANOTWI_DIR
            config = sherpa_onnx.OfflineTtsModelConfig(
                matcha=sherpa_onnx.OfflineTtsMatchaModelConfig(
                    acoustic_model=str(d / "model.onnx"), vocoder=str(d / "vocos-22khz-univ.onnx"),
                    tokens=str(d / "tokens.txt"), data_dir=str(d / "espeak-ng-data"),
                    noise_scale=0.667, length_scale=1.0),  # the model's own "good defaults": a steadier voice
                num_threads=engine_threads())
        elif model == "afritts":
            d = root / AFRITTS_DIR
            config = sherpa_onnx.OfflineTtsModelConfig(
                pocket=sherpa_onnx.OfflineTtsPocketModelConfig(
                    lm_flow=str(d / "lm_flow.int8.onnx"), lm_main=str(d / "lm_main.int8.onnx"),
                    encoder=str(d / "encoder.onnx"), decoder=str(d / "decoder.int8.onnx"),
                    text_conditioner=str(d / "text_conditioner.onnx"), vocab_json=str(d / "vocab.json"),
                    token_scores_json=str(d / "token_scores.json")),
                num_threads=2)  # measured on an i5-8365U: 4 threads were slower than 2 for this model
        else:
            d = root / KOKORO_DIR
            config = sherpa_onnx.OfflineTtsModelConfig(
                kokoro=sherpa_onnx.OfflineTtsKokoroModelConfig(
                    model=str(d / "model.int8.onnx"), voices=str(d / "voices.bin"), tokens=str(d / "tokens.txt"),
                    data_dir=str(d / "espeak-ng-data")),
                num_threads=engine_threads())
        tts = sherpa_onnx.OfflineTts(sherpa_onnx.OfflineTtsConfig(model=config, max_num_sentences=1))
        _engines[model] = tts
        return tts


_references: Dict[int, tuple] = {}
_phonetic = None
#: The native speakers' approved fixes (twi_pronunciations.TwiPronunciations), set by the runtime.
PRONUNCIATIONS = None


def afritts_reference(speaker: int):
    """The recording an Africa-TTS speaker is cloned from: (samples as floats, sample rate), kept once loaded."""
    with _engine_lock:
        hit = _references.get(speaker)
        if hit is None:
            import array
            import wave
            file = pack_dir() / AFRITTS_DIR / "voices" / f"{AFRITTS_SPEAKERS[speaker][0]}.wav"
            with wave.open(str(file), "rb") as source:
                rate, raw = source.getframerate(), source.readframes(source.getnframes())
                channels = source.getnchannels()
            pcm = array.array("h", raw)
            if sys.byteorder != "little":
                pcm.byteswap()
            samples = [x / 32768.0 for x in pcm[::channels]]
            hit = _references[speaker] = (samples, rate)
        return hit


def afritts_phonetic():
    """Kasa's Twi phonetic engine for the downloaded Africa-TTS voice (vocab and English words from the pack)."""
    global _phonetic
    with _engine_lock:
        if _phonetic is None:
            from .twi_interface import twi_words
            from .twi_phonetic import for_voice_folder
            _phonetic = for_voice_folder(pack_dir() / AFRITTS_DIR, english=Path(__file__).with_name(
                "english_ipa.tsv.gz"), extra_twi=twi_words())
        return _phonetic


def afritts_max_frames(ipa: str) -> int:
    """A ceiling on how long a phrase may run. Some speakers' recordings make the model carry on talking after a
    short word ("Kasa" became three seconds of babble with the Fante speaker); speech runs about 15 symbols a
    second, so this allows a little over twice that, plus a second, and never cuts real speech."""
    letters = sum(1 for ch in ipa if ch.isalpha())
    return max(20, int(12.5 * (letters / 7 + 1.2)))


def afritts_generate(voice: "Voice", text: str, speed: float):
    """One phrase with an Africa-TTS speaker: KTPE symbols in, louder samples out (the voice is quiet)."""
    import sherpa_onnx  # noqa: F401 - already on the path once the engine is loaded
    tts = engine("afritts")
    samples, rate = afritts_reference(voice.speaker)
    config = sherpa_onnx.GenerationConfig()
    config.reference_audio = samples
    config.reference_sample_rate = rate
    # 0.3 is the model's own default and gave steadier Twi than sherpa's 0.7; a fixed seed makes a word sound
    # the same every time it is read.
    from .twi_interface import translate
    phonetic = afritts_phonetic()
    fixes = PRONUNCIATIONS.fixes() if PRONUNCIATIONS is not None else {}
    phonetic.fixes = fixes
    # Kasa's own words (button, checked, heading...) in Twi; screen text stays as written.
    ipa = phonetic.to_ipa(translate(text, fixes))
    config.extra = {"temperature": "0.3", "seed": "7", "max_frames": str(afritts_max_frames(ipa))}
    audio = tts.generate(ipa, config)
    # The model has no speed control of its own, so Kasa's rate is applied afterwards, keeping the pitch.
    return louder(stretch(list(audio.samples), audio.sample_rate, speed)), audio.sample_rate


def stretch(samples, rate: int, speed: float):
    """Faster or slower speech at the same pitch (WSOLA: 40 ms pieces, each laid where it best continues the
    last one). Pure Python, about 50 ms per second of speech, so it needs no extra libraries."""
    if abs(speed - 1.0) < 0.04 or len(samples) < rate // 10:
        return samples
    import math
    size = int(rate * 0.04)
    half = size // 2
    out_hop = half
    in_hop = out_hop * speed
    tolerance = int(rate * 0.008)
    window = [0.5 - 0.5 * math.cos(2 * math.pi * i / size) for i in range(size)]
    out = [0.0] * (int(len(samples) / speed) + size * 2)
    previous = 0  # where the last piece was taken from
    position = 0.0
    write = 0
    n = len(samples)
    while True:
        target = int(position)
        if target + size + tolerance >= n:
            break
        best = target
        if write:
            natural = previous + half  # what would follow the last piece seamlessly
            best_score = -1e30
            for offset in range(-tolerance, tolerance + 1, max(1, rate // 1000)):
                start = target + offset
                if start < 0:
                    continue
                score = 0.0
                for i in range(0, half, 4):
                    score += samples[start + i] * samples[natural + i]
                if score > best_score:
                    best_score, best = score, start
        for i in range(size):
            out[write + i] += samples[best + i] * window[i]
        previous = best
        write += out_hop
        position += in_hop
    return out[:write + half]


def sentences(text: str, limit: int = 220) -> List[str]:
    """Split text into short pieces, so the first one is heard quickly and a stop never waits long."""
    import re
    out: List[str] = []
    for part in re.split(r"(?<=[.!?;:])\s+|\n+", text or ""):
        part = part.strip()
        while len(part) > limit:
            cut = part.rfind(" ", 0, limit)
            cut = cut if cut > limit // 3 else limit
            out.append(part[:cut].strip())
            part = part[cut:].strip()
        if part:
            out.append(part)
    return out


def first_clause_apart(pieces: List[str], min_len: int = 20) -> List[str]:
    """For slow voices (Kokoro takes one to three seconds to build a phrase on a laptop): say the first clause on
    its own, so the first words are heard about twice as soon ("Natural Emma", then "British female, combo box"),
    while the rest is built as it plays."""
    if not pieces or len(pieces[0]) < min_len or ", " not in pieces[0]:
        return pieces
    head, rest = pieces[0].split(", ", 1)
    if len(head) < 3 or not rest.strip():
        return pieces
    return [head, rest] + pieces[1:]


def louder(samples, peak: float = 0.9, most: float = 6.0):
    """Bring a quiet voice up to a normal level: the Twi voice speaks at about a fifth of full scale, which
    sounded faded next to Kasa's other voices (owner, 25 December). Never more than ``most`` times louder."""
    top = max((abs(x) for x in samples), default=0.0)
    if top <= 1e-4:
        return samples
    gain = min(most, peak / top)
    if gain <= 1.05:
        return samples
    return [x * gain for x in samples]


def trim_initial_silence(samples, sample_rate: int):
    """Remove excess model padding, not speech; retain 40 ms before the first quiet phoneme.

    Only used for the first English neural segment. A whole-silent or already
    short-leading segment is left untouched, as are later sentence pauses.
    """
    if sample_rate <= 0:
        raise ValueError("Invalid speech sample rate")
    # Inspect at most half a second; never scan through an ambiguous long pause.
    guard = round(sample_rate * 0.04)
    minimum = round(sample_rate * 0.12)
    for index in range(min(len(samples), round(sample_rate * 0.5))):
        if abs(samples[index]) > 0.0001:
            return samples[index - guard:] if index >= minimum and index > guard else samples
    return samples


def to_pcm16(samples, volume: int = 100) -> bytes:
    """Float samples (-1..1) to 16-bit little-endian PCM, scaled by Kasa's volume (0..100)."""
    import array
    import math
    scale = 32767 * max(0, min(100, int(volume))) / 100
    def encode(sample):
        if not math.isfinite(sample):
            raise ValueError("Natural voice returned invalid PCM")
        return int(max(-1.0, min(1.0, sample)) * scale)
    pcm = array.array("h", (encode(s) for s in samples))
    if sys.byteorder != "little":
        pcm.byteswap()
    return pcm.tobytes()
