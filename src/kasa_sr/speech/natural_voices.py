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
                           "twi_voice": ENGINE + (NANOTWI,)}
PIPER_DIR = "vits-piper-en_US-ljspeech-medium"
#: Every Piper model: (folder, model file) by Kasa's model name.
PIPER_MODELS = {"piper": (PIPER_DIR, "en_US-ljspeech-medium.onnx"),
                "libritts": ("vits-piper-en_US-libritts_r-medium", "en_US-libritts_r-medium.onnx"),
                "cori": ("vits-piper-en_GB-cori-medium", "en_GB-cori-medium.onnx")}
#: Which download a model comes in.
MODEL_PART = {"piper": "reading", "libritts": "more", "cori": "more", "kokoro": "assistant", "nanotwi": "twi_voice"}
KOKORO_DIR = "kokoro-int8-en-v0_19"


@dataclass(frozen=True)
class Voice:
    name: str       # what Kasa shows and says
    model: str      # "piper", "libritts", "cori" or "kokoro"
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
             "twi": "Twi speech recognition", "twi_voice": "the Twi voice"}[part]
    install_files(pack_dir(), PARTS[part], progress, canceled, downloader, label)
    progress({"listening": "Speech recognition is ready.", "twi": "Twi speech recognition is ready."}.get(
        part, "The natural voice is ready."))


def part_for(voice_name: str) -> str:
    """The download a voice needs ("reading" for Default or an unknown name)."""
    voice = find_voice(voice_name) if voice_name and voice_name != "Default" else None
    return MODEL_PART.get(voice.model, "reading") if voice else "reading"


def voices_installed() -> List[Voice]:
    return [v for v in VOICES if installed(MODEL_PART[v.model])]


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


def to_pcm16(samples, volume: int = 100) -> bytes:
    """Float samples (-1..1) to 16-bit little-endian PCM, scaled by Kasa's volume (0..100)."""
    import array
    scale = 32767 * max(0, min(100, int(volume))) / 100
    pcm = array.array("h", (int(max(-1.0, min(1.0, s)) * scale) for s in samples))
    if sys.byteorder != "little":
        pcm.byteswap()
    return pcm.tobytes()
