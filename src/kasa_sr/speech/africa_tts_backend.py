"""Africa-TTS: Ghanaian-language speech (Twi and others) through the local Africa-TTS Server.

Tech Vision GH Digital Solutions holds an unlimited commercial licence for AfriSpeech's Africa-TTS models
(licence ATCL-2026-D11CD3D3, under CC-BY-4.0: credit AfriSpeech, https://www.afrispeech.org). The models are
GGUF builds that the Africa-TTS Server runs; Kasa does not ship or run them. Instead Kasa talks to that server
over its local HTTP API (http://127.0.0.1:8766 by default). Kasa asks the server which languages and voices it
has, so Akuapem Twi, Asante Twi and any other voices the server offers appear by themselves, with nothing to
hard-code here. The user installs and starts the server, and ticks "Enable API listener" in its settings.

API used (from the Africa-TTS Server docs):
  GET  /health                 reachability (no auth)
  GET  /v1/voices              the voices the server has
  GET  /v1/languages           the languages the server has
  POST /v1/tts  {text, lang, voice}   returns WAV audio
Auth, when the server's mode is "token", is an Authorization: Bearer header.
"""

import array
import io
import json
import sys
import threading
import urllib.error
import urllib.request
import wave
from typing import List, Optional, Sequence, Tuple

from .backends import SpeechBackend

DEFAULT_URL = "http://127.0.0.1:8766"
_BIG_ENDIAN = sys.byteorder == "big"


def _headers(token: str) -> dict:
    h = {"Content-Type": "application/json"}
    if token:
        h["Authorization"] = "Bearer " + token
    return h


def _http_get(url: str, token: str, timeout: float) -> bytes:
    req = urllib.request.Request(url, headers=_headers(token), method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # nosec - localhost service the user runs
        return resp.read()


def list_server_voices(url: str = DEFAULT_URL, token: str = "", timeout: float = 3.0) -> List[str]:
    """The names of the voices the running server offers, or [] if it cannot be reached or has none."""
    try:
        raw = _http_get((url or DEFAULT_URL).rstrip("/") + "/v1/voices", token, timeout)
        data = json.loads(raw.decode("utf-8"))
    except Exception:
        return []
    items = data.get("voices", data) if isinstance(data, dict) else data
    names: List[str] = []
    if isinstance(items, list):
        for v in items:
            if isinstance(v, str):
                names.append(v)
            elif isinstance(v, dict):
                name = v.get("name") or v.get("id") or v.get("voice") or v.get("voice_id")
                if name:
                    names.append(str(name))
    return names


def _to_int16_samples(frames: bytes, width: int) -> "array.array":
    """Interleaved samples of any common width as signed 16-bit, pure Python so no audioop is needed."""
    if width == 2:
        out = array.array("h")
        out.frombytes(frames[: len(frames) - len(frames) % 2])
        if _BIG_ENDIAN:
            out.byteswap()
        return out
    if width == 1:  # WAV 8-bit is unsigned, centred on 128
        return array.array("h", ((b - 128) << 8 for b in frames))
    if width == 3:  # 24-bit little-endian: keep the top two bytes of each sample
        out = array.array("h")
        for i in range(0, len(frames) - 2, 3):
            out.append(int.from_bytes(frames[i + 1:i + 3], "little", signed=True))
        return out
    if width == 4:
        src = array.array("i")
        src.frombytes(frames[: len(frames) - len(frames) % 4])
        if _BIG_ENDIAN:
            src.byteswap()
        return array.array("h", (s >> 16 for s in src))
    raise RuntimeError(f"Africa-TTS returned {width * 8}-bit audio Kasa does not handle")


def _wav_to_pcm16_mono(wav_bytes: bytes) -> Tuple[bytes, int]:
    """Turn the server's WAV answer into the 16-bit mono PCM and sample rate that wave_out plays."""
    with wave.open(io.BytesIO(wav_bytes), "rb") as w:
        channels = w.getnchannels()
        width = w.getsampwidth()
        rate = w.getframerate()
        frames = w.readframes(w.getnframes())
    if width == 2 and channels == 1:
        return frames, rate
    samples = _to_int16_samples(frames, width)
    if channels > 1:
        mono = array.array("h", [0]) * (len(samples) // channels)
        for i in range(len(mono)):
            base = i * channels
            mono[i] = sum(samples[base:base + channels]) // channels
        samples = mono
    if _BIG_ENDIAN:
        samples.byteswap()
    return samples.tobytes(), rate


class AfricaTTSBackend(SpeechBackend):
    """Speaks through the Africa-TTS Server. Built only when the server answers, so a stopped server falls
    back to the ordinary voice instead of leaving a blind user in silence."""

    name = "africa_tts"

    def __init__(self, url: str = DEFAULT_URL, token: str = "", lang: str = "twi", voice: str = "",
                 *, health_timeout: float = 1.5, output_factory=None) -> None:
        self.url = (url or DEFAULT_URL).rstrip("/")
        self.token = token or ""
        self.lang = lang or "twi"
        self.voice = voice or ""
        self._lock = threading.Lock()
        self._out = None
        self._out_rate = 0
        self._gen = 0
        self._working = False
        if output_factory is None:
            from ..platform_win.wave_out import open_output
            output_factory = open_output
        self._open_output = output_factory
        # Fail fast: if the server is not reachable, raise so the driver chain falls back to a working voice.
        _http_get(self.url + "/health", self.token, health_timeout)

    # -- voice selection -------------------------------------------------
    def list_voices(self) -> List[str]:
        return list_server_voices(self.url, self.token)

    def select_voice(self, hints: Sequence[str]) -> Optional[str]:
        # Kasa passes the name picked with Kasa+Shift+V; match it against the server's voices.
        names = self.list_voices()
        for hint in hints or []:
            h = (hint or "").casefold()
            if not h:
                continue
            for name in names:
                if name.casefold() == h or h in name.casefold():
                    self.voice = name
                    return name
        return self.voice or None

    # -- speaking --------------------------------------------------------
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
        # Synthesis happens on a helper thread so this returns at once; the worker's hang check then never
        # trips while the server is building a long sentence. is_speaking covers the build and the playback.
        self.cancel()
        with self._lock:
            self._gen += 1
            gen = self._gen
            self._working = True
        threading.Thread(target=self._run, args=(gen, text, rate), name="kasa-africa-tts",
                         daemon=True).start()

    def _run(self, gen: int, text: str, rate: int) -> None:
        try:
            body = {"text": text, "lang": self.lang}
            if self.voice:
                body["voice"] = self.voice
            data = json.dumps(body).encode("utf-8")
            req = urllib.request.Request(self.url + "/v1/tts", data=data,
                                         headers=_headers(self.token), method="POST")
            with urllib.request.urlopen(req, timeout=30.0) as resp:  # nosec - localhost service
                wav = resp.read()
            if self._gen != gen:
                return
            pcm, sr = _wav_to_pcm16_mono(wav)
            with self._lock:
                if self._gen != gen:
                    return
                out = self._output(sr)
            out.play(pcm)
        except Exception:
            # A dead or erroring server: stay silent for this phrase. The user restarts their server; Kasa's
            # own watchdog and the driver fallback handle a backend that stops answering.
            pass
        finally:
            with self._lock:
                if self._gen == gen:
                    self._working = False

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
        with self._lock:
            out = self._out
        if out is not None:
            try:
                out.pause()
            except Exception:
                pass

    def resume(self) -> None:
        with self._lock:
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
        # The server builds GGUF audio before it plays, so give it generous time per letter in the stuck check.
        return 0.1

    def close(self) -> None:
        self.cancel()
        with self._lock:
            out = self._out
            self._out = None
        if out is not None:
            try:
                out.close()
            except Exception:
                pass
