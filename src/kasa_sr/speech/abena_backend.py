"""Abena AI (Mobobi, Ghana): online Twi, Fante, Ghanaian English and other African voices, as a Kasa synthesizer.

API (https://abena.mobobi.com/playground/sdk/docs/): POST /playground/api/v1/tts/synthesize/ with
{"text", "voice", "speed"} returns JSON with "audio_base64" (a WAV). Up to 500 characters a request. Without a
key there is a small free allowance (about 500 letters with a medium voice); with a key from a free account the
account's credits are used. Each letter costs credits, so Kasa keeps phrases it has already fetched (menu items,
buttons) and never asks twice for the same words.

If Abena stops answering, runs out of credits or the internet drops, Kasa must not go silent: ``ON_FAILURE``
(set by the runtime) switches back to your usual voice and says why."""
from __future__ import annotations

import base64
import json
import re
import threading
import urllib.error
import urllib.request
import uuid
from collections import OrderedDict
from typing import Callable, List, Optional, Sequence, Tuple

from .africa_tts_backend import _wav_to_pcm16_mono
from .backends import SpeechBackend

BASE = "https://abena.mobobi.com/playground/api/v1"
MAX_TEXT = 480  # the API takes 500 characters; keep a margin

# (voice id, name Kasa shows)
VOICES: Tuple[Tuple[str, str], ...] = (
    ("abena_twi_medium", "Abena, Twi, female"),
    ("abena_twi_high", "Abena, Twi, female, high quality"),
    ("abena_twi_lite", "Abena, Twi, female, lite"),
    ("ama_twi_medium", "Ama, Twi, female"),
    ("ama_twi_high", "Ama, Twi, female, high quality"),
    ("yaa_twi_medium", "Yaa, Twi, female"),
    ("yaa_twi_high", "Yaa, Twi, female, high quality"),
    ("kofi_twi_medium", "Kofi, Twi, male"),
    ("kofi_twi_high", "Kofi, Twi, male, high quality"),
    ("maame_fante_medium", "Maame, Fante, female"),
    ("maame_fante_high", "Maame, Fante, female, high quality"),
    ("akua_eng_medium", "Akua, Ghanaian English, female"),
    ("kwabena_eng_medium", "Kwabena, Ghanaian English, male"),
    ("kobby_gpe_medium", "Kobby, Ghanaian Pidgin, male"),
    ("mawuli_ewe", "Mawuli, Ewe"),
    ("abubakar_hau", "Abubakar, Hausa"),
)
DEFAULT_VOICE = "abena_twi_medium"
#: Called with a short reason when Abena cannot speak (no credits, no internet); set by the runtime.
ON_FAILURE: Optional[Callable[[str], None]] = None


def voice_id(name_or_id: str) -> Optional[str]:
    h = (name_or_id or "").casefold().strip()
    for vid, name in VOICES:
        if h in (vid, name.casefold()):
            return vid
    for vid, name in VOICES:
        if h and h in name.casefold():
            return vid
    return None


def voice_name(vid: str) -> str:
    return next((name for v, name in VOICES if v == vid), vid)


def rate_to_speed(rate: int) -> float:
    """Kasa's -10..10 to Abena's 0.5..2.0."""
    return round(max(0.5, min(2.0, 2.0 ** (max(-10, min(10, int(rate))) / 10))), 2)


def pieces(text: str, limit: int = MAX_TEXT) -> List[str]:
    """Text cut at sentence ends into pieces the API accepts."""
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


class AbenaError(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


def failure_words(code: int) -> str:
    if code in (401, 402):
        return "Abena AI has no credits left. Kasa is back on your usual voice. Add credits or a key, then choose Abena again."
    if code == 429:
        return "Abena AI says too many requests. Kasa is back on your usual voice for now."
    return "Abena AI could not be reached. Kasa is back on your usual voice. Check the internet."


def default_http(url: str, body: Optional[bytes], headers: dict, timeout: float) -> dict:  # pragma: no cover
    req = urllib.request.Request(url, data=body, headers=headers, method="POST" if body is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - fixed https URL
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            message = json.loads(exc.read().decode("utf-8")).get("message", "")
        except Exception:
            message = ""
        raise AbenaError(exc.code, message or str(exc))


class AbenaBackend(SpeechBackend):
    name = "abena"

    CACHE_PHRASES = 400
    CACHE_BYTES = 40 * 1024 * 1024

    def __init__(self, key: str = "", voice: str = DEFAULT_VOICE, *, http=None, output_factory=None,
                 check: bool = True) -> None:
        self.key = key or ""
        self.voice = voice_id(voice) or DEFAULT_VOICE
        self._http = http or default_http
        self._lock = threading.Lock()
        self._out = None
        self._out_rate = 0
        self._gen = 0
        self._working = False
        self._cache: "OrderedDict[tuple, tuple]" = OrderedDict()
        self._cache_bytes = 0
        self.failed = 0
        if output_factory is None:
            from ..platform_win.wave_out import open_output
            output_factory = open_output
        self._open_output = output_factory
        if check:
            # Fail fast without internet, so the driver chain falls back to a working voice.
            self._http(BASE + "/tts/voices.json", None, {"Accept": "application/json"}, 5.0)

    # -- voices ------------------------------------------------------------
    def list_voices(self) -> List[str]:
        return [name for _, name in VOICES]

    def select_voice(self, hints: Sequence[str]) -> Optional[str]:
        for hint in hints or []:
            vid = voice_id(hint)
            if vid:
                self.voice = vid
                return voice_name(vid)
        return voice_name(self.voice)

    # -- fetching ------------------------------------------------------------
    def _headers(self) -> dict:
        h = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.key:
            h["Authorization"] = "Bearer " + self.key
            h["Idempotency-Key"] = "kasa-" + uuid.uuid4().hex
        return h

    def fetch(self, text: str, speed: float) -> Tuple[bytes, int]:
        """16-bit mono PCM and its rate for one piece: from the cache when these words were fetched before."""
        key = (self.voice, speed, text)
        with self._lock:
            hit = self._cache.get(key)
            if hit is not None:
                self._cache.move_to_end(key)
                return hit
        body = json.dumps({"text": text, "voice": self.voice, "speed": speed}).encode("utf-8")
        data = self._http(BASE + "/tts/synthesize/", body, self._headers(), 30.0)
        audio = data.get("audio_base64") if isinstance(data, dict) else None
        if not audio:
            raise AbenaError(500, (data or {}).get("message", "no audio") if isinstance(data, dict) else "no audio")
        pcm, rate = _wav_to_pcm16_mono(base64.b64decode(audio))
        with self._lock:
            self._cache[key] = (pcm, rate)
            self._cache_bytes += len(pcm)
            while len(self._cache) > self.CACHE_PHRASES or self._cache_bytes > self.CACHE_BYTES:
                _, (old, _) = self._cache.popitem(last=False)
                self._cache_bytes -= len(old)
        return pcm, rate

    # -- speaking ------------------------------------------------------------
    def _output(self, rate: int):
        if self._out is None or self._out_rate != rate:
            if self._out is not None:
                try:
                    self._out.close()
                except Exception:
                    pass
            self._out = self._open_output(rate)
            self._out_rate = rate
        return self._out

    def speak(self, text: str, rate: int, pitch: int) -> None:
        self.cancel()
        with self._lock:
            self._gen += 1
            gen = self._gen
            self._working = True
        threading.Thread(target=self._run, args=(gen, text, rate), name="kasa-abena", daemon=True).start()

    def _run(self, gen: int, text: str, rate: int) -> None:
        speed = rate_to_speed(rate)
        try:
            for piece in pieces(text):
                if self._gen != gen:
                    return
                pcm, sr = self.fetch(piece, speed)
                with self._lock:
                    if self._gen != gen:
                        return
                    out = self._output(sr)
                out.play(pcm)
                while out.busy() and self._gen == gen:
                    threading.Event().wait(0.02)
            self.failed = 0
        except AbenaError as exc:
            self._fail(exc.code)
        except Exception:
            self._fail(0)
        finally:
            with self._lock:
                if self._gen == gen:
                    self._working = False

    def _fail(self, code: int) -> None:
        self.failed += 1
        # One network hiccup is forgiven; credits gone, or a second failure in a row, goes back to your voice.
        if (code in (401, 402) or self.failed >= 2) and ON_FAILURE is not None:
            try:
                ON_FAILURE(failure_words(code))
            except Exception:
                pass

    def cancel(self) -> None:
        with self._lock:
            self._gen += 1
            self._working = False
            out = self._out
        if out is not None:
            try:
                out.stop()
            except Exception:
                pass

    def pause(self) -> None:
        out = self._out
        if out is not None:
            try:
                out.pause()
            except Exception:
                pass

    def resume(self) -> None:
        out = self._out
        if out is not None:
            try:
                out.resume()
            except Exception:
                pass

    def is_speaking(self) -> bool:
        with self._lock:
            if self._working:
                return True
            return self._out is not None and self._out.busy()

    @property
    def build_seconds_per_char(self) -> float:
        return 0.1  # fetched over the internet before it plays

    def close(self) -> None:
        self.cancel()
        out, self._out = self._out, None
        if out is not None:
            try:
                out.close()
            except Exception:
                pass
