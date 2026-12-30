"""Audio speech backends and a watchdog-protected worker thread.

* ``Sapi5Backend``   – Windows SAPI5 (plus OneCore voices where the registry exposes them).
* ``EspeakBackend``  – espeak-ng for Linux development hosts.
* ``ConsoleBackend`` – writes speech to a text stream (tests, CLI demo, no audio hardware).

Every backend runs inside ``BackendWorker`` so a hung synthesizer can never block
keyboard processing or the accessibility event pipeline. The worker reports a hang
when a command has been running longer than ``hang_timeout_s``; the speech engine
then restarts speech on the fallback backend.
"""

from __future__ import annotations

import math
from collections import deque
import queue
import shutil
import subprocess
import sys
import threading
import time
from typing import Callable, List, Optional, Sequence, TextIO
from xml.sax.saxutils import escape


def rate_multiplier_to_sapi(multiplier: float) -> int:
    """SAPI rate -10..10 is roughly logarithmic: +10 ~ 3x, -10 ~ 1/3x."""
    if multiplier <= 0:
        return 0
    return max(-10, min(10, round(10 * math.log(multiplier) / math.log(3))))


def pitch_hz_to_offset(base_pitch_hz: float, neutral_hz: float = 145.0) -> int:
    return max(-10, min(10, round((base_pitch_hz - neutral_hz) / 8.0)))


class SpeechBackend:
    """Interface every audio backend implements. Methods are only called on the worker thread."""

    name = "abstract"
    # Drivers that track submitted work synchronously may report completion
    # immediately, even for a very short utterance.
    immediate_completion_status = False
    scoped_audio_events = False

    def set_event_sink(self, sink) -> None:
        """Capture this sink when submitting audio; never look it up in an old callback."""
        self._event_sink = sink

    def speak(self, text: str, rate: int, pitch: int) -> None:
        raise NotImplementedError

    def cancel(self) -> None:
        raise NotImplementedError

    def pause(self) -> None:
        pass

    def resume(self) -> None:
        pass

    def is_speaking(self) -> bool:
        return False

    def set_volume(self, volume: int) -> None:
        """0..100. Optional: drivers without volume control ignore it."""

    def list_voices(self) -> List[str]:
        return []

    def voice_locales(self) -> dict[str, str]:
        """Installed voice names mapped to verified locale tags where the driver exposes them."""
        return {}

    def select_voice(self, hints: Sequence[str]) -> Optional[str]:
        return None

    def close(self) -> None:
        pass


class ConsoleBackend(SpeechBackend):
    name = "console"
    immediate_completion_status = True

    _STDOUT = object()

    def __init__(self, stream=_STDOUT, prefix: str = "[speech] ") -> None:
        self.stream = sys.stdout if stream is ConsoleBackend._STDOUT else stream
        self.prefix = prefix
        self.spoken: List[str] = []

    def speak(self, text: str, rate: int, pitch: int) -> None:
        self.spoken.append(text)
        if self.stream is not None:
            try:
                self.stream.write(f"{self.prefix}{text}\n")
                self.stream.flush()
            except Exception:
                pass

    def cancel(self) -> None:
        pass


class EspeakBackend(SpeechBackend):
    name = "espeak-ng"
    immediate_completion_status = True

    def __init__(self) -> None:
        self.exe = shutil.which("espeak-ng") or shutil.which("espeak")
        if not self.exe:
            raise RuntimeError("espeak-ng not installed")
        self._proc: Optional[subprocess.Popen] = None

    def speak(self, text: str, rate: int, pitch: int) -> None:
        self.cancel()
        wpm = int(175 * (3 ** (rate / 10.0)))
        self._proc = subprocess.Popen(
            [self.exe, "-s", str(wpm), "-p", str(50 + pitch * 4), "--", text],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

    def cancel(self) -> None:
        if self._proc and self._proc.poll() is None:
            self._proc.kill()
            try:
                self._proc.wait(timeout=0.25)
            except subprocess.TimeoutExpired:
                pass
        self._proc = None

    def is_speaking(self) -> bool:
        return bool(self._proc and self._proc.poll() is None)

    def close(self) -> None:
        self.cancel()


class Sapi5Backend(SpeechBackend):  # pragma: no cover - Windows only
    """Windows SAPI5 through late-bound COM (pywin32), which freezes cleanly with PyInstaller."""

    name = "sapi5"
    SVSF_ASYNC, SVSF_PURGE, SVSF_XML = 1, 2, 8
    ONECORE_KEY = r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech_OneCore\Voices"

    def __init__(self) -> None:
        import pythoncom  # type: ignore
        import win32com.client  # type: ignore

        pythoncom.CoInitialize()
        self._client = win32com.client
        self.voice = win32com.client.Dispatch("SAPI.SpVoice")
        self._tokens = self._enumerate_tokens()

    def _enumerate_tokens(self) -> list:
        tokens = []
        try:
            for t in self.voice.GetVoices():
                tokens.append(t)
        except Exception:
            pass
        try:  # OneCore voices (the ones Narrator uses) are often usable through SAPI tokens.
            cat = self._client.Dispatch("SAPI.SpObjectTokenCategory")
            cat.SetId(self.ONECORE_KEY, False)
            for t in cat.EnumerateTokens():
                tokens.append(t)
        except Exception:
            pass
        return tokens

    def speak(self, text: str, rate: int, pitch: int) -> None:
        self.voice.Rate = rate
        if pitch:
            xml = f'<pitch absmiddle="{pitch}">{escape(text)}</pitch>'
            self.voice.Speak(xml, self.SVSF_ASYNC | self.SVSF_PURGE | self.SVSF_XML)
        else:  # plain text: no XML parsing, fastest start
            self.voice.Speak(text, self.SVSF_ASYNC | self.SVSF_PURGE | 16)  # 16 = SVSFIsNotXML

    def cancel(self) -> None:
        self.voice.Speak("", self.SVSF_ASYNC | self.SVSF_PURGE)

    def set_volume(self, volume: int) -> None:
        self.voice.Volume = max(0, min(100, int(volume)))

    def close(self) -> None:
        # Release audio and COM on the worker that created them, including after a recovery.
        import pythoncom  # type: ignore
        try:
            self.cancel()
        finally:
            self._tokens = []
            self.voice = None
            pythoncom.CoUninitialize()

    def pause(self) -> None:
        self.voice.Pause()

    def resume(self) -> None:
        self.voice.Resume()

    def is_speaking(self) -> bool:
        return self.voice.Status.RunningState == 2  # SRSEIsSpeaking

    def list_voices(self) -> List[str]:
        names = []
        for t in self._tokens:
            try:
                names.append(t.GetDescription())
            except Exception:
                pass
        return names

    def voice_locales(self) -> dict[str, str]:
        from locale import windows_locale
        import re
        result = {}
        for token in self._tokens:
            try:
                name = token.GetDescription()
                # SAPI Language is a semicolon-separated list of hexadecimal LCIDs.
                ids = str(token.GetAttribute("Language")).split(";")
                for value in ids:
                    value = value.strip()
                    tag = None
                    if re.fullmatch(r"[0-9a-fA-F]{3,8}", value):
                        tag = windows_locale.get(int(value, 16))
                    elif re.fullmatch(r"[a-zA-Z]{2}[-_][a-zA-Z0-9]{2,8}(?:[-_][a-zA-Z0-9]{2,8})*", value):
                        # Third-party voices may declare an explicit locale rather than a Windows LCID.
                        tag = value
                    elif value.casefold() in ("ak", "tw"):
                        tag = value.lower()
                    if tag:
                        result.setdefault(name, tag.replace("_", "-"))
                        break
            except Exception:
                continue
        return result

    def select_voice(self, hints: Sequence[str]) -> Optional[str]:
        for hint in hints:
            for t in self._tokens:
                try:
                    if hint.casefold() == t.GetDescription().casefold():
                        self.voice.Voice = t
                        return t.GetDescription()
                except Exception:
                    continue
        for hint in hints:
            for t in self._tokens:
                try:
                    desc = t.GetDescription()
                    if hint.lower() in desc.lower():
                        self.voice.Voice = t
                        return desc
                except Exception:
                    continue
        return None


def default_backend_factories() -> List[Callable[[], SpeechBackend]]:
    """Preferred backend order for this platform; the last entry never fails."""
    factories: List[Callable[[], SpeechBackend]] = []
    if sys.platform == "win32":
        factories.append(Sapi5Backend)
    elif shutil.which("espeak-ng") or shutil.which("espeak"):
        factories.append(EspeakBackend)
    factories.append(ConsoleBackend)
    return factories


TRACE = None  # set by Kasa to its log when debug logging is on: how long each phrase really took


#: Called with time.perf_counter() when a phrase's FIRST AUDIO BUFFER is handed to the sound card (Eloquence:
#: waveOutWrite of its first buffer; natural voices: their first play). What you hear starts later by the sound
#: card's own buffering (on WinMM typically tens of milliseconds), which Kasa cannot see.
AUDIO_ONSET = None


#: Called with the seconds from a stop being sent to the sound really stopping (Eloquence: its helper's "D stop",
#: sent after eciStop and waveOutReset have silenced the card).
CANCEL_DONE = None


def cancel_done(seconds: float) -> None:
    hook = CANCEL_DONE
    if hook is not None:
        try:
            hook(seconds)
        except Exception:
            pass


#: Called when the sound card ran out of audio in the middle of a phrase (Eloquence "UR").
UNDERRUN = None


def underrun() -> None:
    hook = UNDERRUN
    if hook is not None:
        try:
            hook()
        except Exception:
            pass


#: Called with n when sentence n of a phrase spoken with progress has been HEARD (Eloquence's played-buffer check).
SPEECH_PROGRESS = None


def speech_progress(index: int) -> None:
    hook = SPEECH_PROGRESS
    if hook is not None:
        try:
            hook(index)
        except Exception:
            pass


def audio_onset(at: float) -> None:
    hook = AUDIO_ONSET
    if hook is not None:
        try:
            hook(at)
        except Exception:
            pass


def _trace(msg: str) -> None:
    if TRACE is not None:
        try:
            TRACE(msg)
        except Exception:
            pass


class _CommandMailbox:
    """Atomic FIFO with last-write-wins settings between speech/control barriers.

    Settings are idempotent requests, not audio. Avoid making a slow driver
    process thousands of obsolete changes, while keeping commands on either
    side of a real speech/pause/resume request in their original order.
    """

    _SETTINGS = frozenset(("select_voice", "volume", "boost"))

    def __init__(self) -> None:
        self._items = deque()
        self._lock = threading.Lock()

    def put(self, cmd: tuple) -> None:
        with self._lock:
            if cmd[0] in self._SETTINGS:
                # The suffix contains at most one of each setting. Never
                # move a new value across an ordered speech/control barrier.
                for index in range(len(self._items) - 1, -1, -1):
                    name = self._items[index][0]
                    if name not in self._SETTINGS:
                        break
                    if name == cmd[0]:
                        del self._items[index]
                        break
            self._items.append(cmd)

    def get_nowait(self) -> tuple:
        with self._lock:
            if not self._items:
                raise queue.Empty
            return self._items.popleft()

    def qsize(self) -> int:
        with self._lock:
            return len(self._items)

    def empty(self) -> bool:
        return self.qsize() == 0

    def discard_audio(self) -> None:
        """Interrupt atomically, retaining only the latest settings in order."""
        with self._lock:
            settings = {}
            for cmd in self._items:
                if cmd[0] in self._SETTINGS:
                    settings.pop(cmd[0], None)
                    settings[cmd[0]] = cmd
            self._items.clear()
            self._items.extend(settings.values())

    def clear(self) -> None:
        with self._lock:
            self._items.clear()


class BackendWorker:
    """Owns one backend on a dedicated thread; detects hangs; discards obsolete commands."""

    STARTUP_TIMEOUT_S = 5.0
    MAX_DRIVER_EVENTS = 256
    _CRITICAL_EVENTS = frozenset(("onset", "failure", "cancel", "done"))

    def __init__(
        self,
        factory: Callable[[], SpeechBackend],
        on_idle: Optional[Callable[["BackendWorker", int], None]] = None,
        hang_timeout_s: float = 2.0,
        poll_s: float = 0.04,
        on_event: Optional[Callable] = None,
    ) -> None:
        self.factory = factory
        self.on_idle = on_idle
        self.on_event = on_event
        self._events = deque()
        self._events_lock = threading.Lock()
        self.dropped_driver_events = 0
        self._startup_timed_out = False
        self._dispatch_id = 0
        self._chunks = []
        self._chunk_index = 0
        self._onset_seen = False
        self._progress_deadline = float("inf")
        self._progress_parts = []
        self._progress_index = -1
        # The longest a phrase may count as "speaking": 3 s plus 1/8 s a letter (slower than any voice reads).
        self.max_extra_s = 3.0
        self.max_s_per_char = 0.125
        self.hang_timeout_s = hang_timeout_s
        self.poll_s = poll_s
        self._q = _CommandMailbox()
        self._wake = threading.Event()
        self._submit_lock = threading.Lock()
        self._generation = 0
        self._discard_before_generation = 0
        self._active_generation = 0
        self._busy_since: Optional[float] = None
        self._speaking = False
        self._paused = False
        self._seen_speaking = False
        self._speak_started = 0.0
        self.start_grace_s = 0.6
        self.timed_out_generation = None
        self._stop = threading.Event()
        self._ready = threading.Event()
        self.backend: Optional[SpeechBackend] = None
        self.backend_name = "starting"
        self.start_error: Optional[str] = None
        self.voice_names: List[str] = []
        self.voice_locale_tags: dict[str, str] = {}
        self.selected_voice: Optional[str] = None
        self._thread = threading.Thread(target=self._run, name="kasa-speech", daemon=True)
        self._thread.start()
        # Built-in engines may declare a longer bounded native startup budget.
        # Other engines keep the usual short deadline; invalid/unbounded values are ignored.
        budget = self.STARTUP_TIMEOUT_S
        requested = getattr(factory, "startup_timeout_s", None)
        if type(requested) in (int, float) and math.isfinite(requested) and requested > 0:
            budget = max(budget, min(float(requested), 30.0))
        if not self._ready.wait(timeout=budget):
            self._startup_timed_out = True
            self.start_error = f"Speech backend did not finish starting within {budget:g} seconds."
            self._stop.set()
            self._wake.set()

    # ---------------------------------------------------------------- public API
    def speak(self, text: str, rate: int = 0, pitch: int = 0, interrupt: bool = True, after: bool = False,
              progress: bool = False) -> None:
        with self._submit_lock:
            if self._stop.is_set():
                return
            self._generation += 1
            if interrupt and not after:
                self._discard_before_generation = self._generation
                self._drain_pending()
            queued_at = time.perf_counter() if TRACE is not None else None
            self._q.put(("speak", text, rate, pitch, after, self._generation, queued_at, progress))
            self._wake.set()

    def cancel(self) -> Optional[int]:
        """Queue a stop and return its generation so callers can avoid a duplicate stop."""
        with self._submit_lock:
            if self._stop.is_set():
                return
            self._generation += 1
            self._discard_before_generation = self._generation
            self._drain_pending()
            self._q.put(("cancel", time.perf_counter() if TRACE is not None else None, self._generation))
            self._wake.set()
            return self._generation

    def _submit(self, cmd: tuple) -> None:
        with self._submit_lock:
            if not self._stop.is_set():
                self._q.put(cmd)
                self._wake.set()

    def pause(self) -> None:
        self._submit(("pause",))

    def resume(self) -> None:
        self._submit(("resume",))

    def select_voice(self, hints: Sequence[str]) -> None:
        self._submit(("select_voice", list(hints)))

    def set_volume(self, volume: int) -> None:
        self._submit(("volume", int(volume)))

    def set_boost(self, percent: int) -> None:
        self._submit(("boost", int(percent)))

    def is_current_event(self, generation: int) -> bool:
        with self._submit_lock:
            return not self._stop.is_set() and generation == self._generation

    def _may_dispatch(self, generation: int) -> bool:
        with self._submit_lock:
            return not self._stop.is_set() and generation >= self._discard_before_generation

    def _bind_events(self, generation: int) -> None:
        with self._events_lock:
            self._dispatch_id += 1
            dispatch = self._dispatch_id
            self._events.clear()
        bind = getattr(self.backend, "set_event_sink", None)
        if callable(bind):
            def emit(kind, value=None):
                self._post_event(generation, dispatch, kind, value)
            bind(emit)
        self._onset_seen = False

    def _post_event(self, generation, dispatch, kind, value) -> None:
        # Native callback threads may outlive the utterance or even the worker.
        # No stale callback has permission to fill the active driver's mailbox.
        if not self.is_current_event(generation):
            return
        with self._events_lock:
            if self._stop.is_set() or dispatch != self._dispatch_id:
                return
            event = (generation, dispatch, kind, value)
            if len(self._events) >= self.MAX_DRIVER_EVENTS:
                self.dropped_driver_events += 1
                # Keep essential lifecycle signals. Under pressure replace old telemetry
                # with the newest sample; a progress flood cannot evict first audio/failure.
                victim = next((i for i, item in enumerate(self._events)
                               if item[2] not in self._CRITICAL_EVENTS), None)
                if victim is None:
                    if kind not in self._CRITICAL_EVENTS:
                        return
                    # Coalesce repeated critical signals; the first onset remains accurate.
                    if any(item[2] == kind for item in self._events):
                        return
                    # All slots are critical duplicates. Replace a duplicate, not a unique signal.
                    seen = set()
                    for i, item in enumerate(self._events):
                        if item[2] in seen:
                            victim = i
                            break
                        seen.add(item[2])
                    if victim is None:
                        return
                del self._events[victim]
            self._events.append(event)
        self._wake.set()

    def _events_empty(self) -> bool:
        with self._events_lock:
            return not self._events

    def _notify_event(self, generation, kind, value) -> None:
        if self.on_event:
            try:
                self.on_event(self, generation, kind, value)
            except Exception:
                # Optional diagnostics cannot terminate the audio worker.
                pass

    def _drain_events(self) -> None:
        # Return to commands and device-status polling even during a callback flood.
        for _ in range(128):
            with self._events_lock:
                if not self._events:
                    return
                generation, dispatch, kind, value = self._events.popleft()
            if dispatch != self._dispatch_id or not self.is_current_event(generation):
                continue
            if kind == "onset":
                self._onset_seen = True
            elif kind == "progress" and self._progress_parts:
                if not isinstance(value, int) or not self._progress_index < value < len(self._progress_parts):
                    continue
                self._progress_index = value
                if value + 1 < len(self._progress_parts):
                    self._progress_deadline = time.monotonic() + self._max_segment_seconds(
                        self._progress_parts[value + 1], self._chunk_params[0])
                else:
                    self._progress_deadline = time.monotonic() + self.max_extra_s
            elif kind == "failure":
                self.start_error = "Speech driver reported audio failure"
            self._notify_event(generation, kind, value)

    @property
    def thread_alive(self) -> bool:
        return self._thread.is_alive()

    @property
    def retiring(self) -> bool:
        return self._stop.is_set()

    def wait_closed(self, timeout: float) -> None:
        if self._thread is not threading.current_thread():
            self._thread.join(timeout)

    @property
    def startup_blocked(self) -> bool:
        return self.thread_alive and self._startup_timed_out and not self._ready.is_set()

    @property
    def blocked_in_driver(self) -> bool:
        busy = self._busy_since
        return self.startup_blocked or (self.thread_alive and busy is not None
                                        and time.monotonic() - busy >= self.hang_timeout_s)

    def is_current_idle(self, generation: int) -> bool:
        # Called under the engine lock, the same lock used to submit announcements.
        with self._submit_lock:
            return not self._stop.is_set() and generation == self._generation and not self._speaking

    def is_healthy(self) -> bool:
        if self._stop.is_set() or self.start_error is not None or not self._thread.is_alive():
            return False
        busy = self._busy_since
        return busy is None or (time.monotonic() - busy) < self.hang_timeout_s

    @property
    def speaking_now(self) -> bool:
        """Sound is coming out now (used by audio ducking)."""
        return self._speaking and not self._paused

    def close(self) -> None:
        with self._submit_lock:
            self._stop.set()
            self._generation += 1
            # A hung native driver may take a long time to return. Release all
            # retired pending requests and callbacks immediately, without
            # calling into the driver from the submitting thread.
            self._q.clear()
            with self._events_lock:
                self._events.clear()
            self._wake.set()

    # ------------------------------------------------------------------- worker
    def _drain_pending(self) -> None:
        """Discard obsolete audio, not voice/volume/boost changes. Called with submission lock held."""
        self._q.discard_audio()

    def _run(self) -> None:
        try:
            self.backend = self.factory()
            if self._stop.is_set():
                # Startup timed out. Do not make additional calls into that driver.
                self._ready.set()
                self._close_backend()
                return
            self.backend_name = self.backend.name
            if getattr(self.backend, "immediate_completion_status", False) is True:
                self.start_grace_s = 0.0
            self.voice_names = self.backend.list_voices()
            try:
                tags = self.backend.voice_locales()
                if isinstance(tags, dict):
                    self.voice_locale_tags = {name: tag for name, tag in tags.items()
                                              if name in self.voice_names and isinstance(tag, str) and tag}
            except Exception:
                pass  # optional voice metadata must not prevent speech from starting
        except Exception as exc:
            self.start_error = f"{type(exc).__name__}: {exc}"
            self._ready.set()
            self._close_backend()
            return
        self._ready.set()
        while not self._stop.is_set():
            # Audio callbacks and commands wake the owner directly. Only active,
            # unpaused playback needs periodic device-status checks.
            if self._q.empty() and self._events_empty():
                self._wake.wait(self.poll_s if self._speaking and not self._paused else None)
            self._wake.clear()
            try:
                cmd = self._q.get_nowait()
            except queue.Empty:
                cmd = None
            if self._stop.is_set():
                break
            if cmd is not None:
                self._busy_since = time.monotonic()
                try:
                    self._execute(cmd)
                except Exception as exc:
                    if cmd[0] in ("speak", "cancel", "pause", "resume"):
                        self.start_error = f"{cmd[0]} failed: {type(exc).__name__}"
                        break
                finally:
                    self._busy_since = None
                if cmd[0] == "close":
                    break
            self._drain_events()
            if self.start_error:
                break
            if self._speaking and not self._paused and self._q.empty():
                # Do not query a slow driver for status while newer speech/control commands already wait.
                # This call is also driver code (e.g. SAPI COM). A hung status query must
                # be visible to the watchdog just like a hung speak() or cancel().
                self._busy_since = time.monotonic()
                try:
                    still = self.backend.is_speaking()
                except Exception as exc:
                    self.start_error = f"status check failed: {type(exc).__name__}"
                    break
                finally:
                    self._busy_since = None
                if self._stop.is_set():
                    break
                self._drain_events()
                if self.start_error:
                    break
                if not self._q.empty():
                    continue
                missing_audio = (getattr(self.backend, "scoped_audio_events", False) is True
                                 and getattr(self.backend, "reports_first_audio", False) is True
                                 and not self._onset_seen)
                if not self.is_current_event(self._active_generation):
                    continue
                deadline = min(getattr(self, "_speak_deadline", float("inf")), self._progress_deadline)
                if (still or missing_audio) and time.monotonic() > deadline:
                    self.timed_out_generation = self._active_generation
                    # Merely marking idle leaves some engines speaking forever. Cancel on the owning
                    # worker; a blocked cancel is visible to the same watchdog as a blocked speak.
                    self._busy_since = time.monotonic()
                    try:
                        self.backend.cancel()
                    except Exception as exc:
                        self.start_error = f"timeout cancellation failed: {type(exc).__name__}"
                        break
                    finally:
                        self._busy_since = None
                    tracked = bool(self._chunks or self._progress_parts)
                    self._chunks = []
                    self._speaking = False
                    if getattr(self.backend, "scoped_audio_events", False) is True or tracked:
                        self.start_error = "Speech playback timed out"
                    if self.on_idle:
                        try:
                            self.on_idle(self, self._active_generation)
                        except Exception:
                            pass
                    if self.start_error:
                        break
                    continue
                if still and not self._seen_speaking:
                    self._seen_speaking = True
                    submitted_at = getattr(self, "_speech_submitted_at", None)
                    if submitted_at is not None:
                        elapsed = (time.perf_counter() - submitted_at) * 1000
                        _trace(f"speech timing: driver reported speaking after {elapsed:.0f} ms")
                # Async engines may report "not speaking" for a moment before audio starts.
                started_long_ago = time.monotonic() - self._speak_started > self.start_grace_s
                if not still and not missing_audio and self._q.empty() and (self._seen_speaking or started_long_ago):
                    if self._chunks and self.is_current_event(self._active_generation):
                        self._notify_event(self._active_generation, "progress", self._chunk_index)
                        if self._chunk_index + 1 < len(self._chunks):
                            if not self.is_current_event(self._active_generation):
                                continue
                            self._chunk_index += 1
                            self._busy_since = time.monotonic()
                            try:
                                self._speak_segment(self._chunks[self._chunk_index], *self._chunk_params)
                            except Exception as exc:
                                self.start_error = f"segment failed: {type(exc).__name__}"
                                break
                            finally:
                                self._busy_since = None
                            continue
                    self._chunks = []
                    self._speaking = False
                    self._idle_since = time.monotonic()
                    took = time.monotonic() - self._speak_started
                    if took > 4 or getattr(self, "_trace_next", False):
                        _trace(f"speech: phrase of {getattr(self, '_last_len', 0)} letters took {took:.1f}s")
                    self._trace_next = False
                    if self.on_idle:
                        try:
                            self.on_idle(self, self._active_generation)
                        except Exception:
                            pass
        self._close_backend()

    def _close_backend(self) -> None:
        if self.backend is None:
            return
        self._busy_since = time.monotonic()
        try:
            self.backend.close()
        except Exception:
            pass
        finally:
            self._busy_since = None

    def _execute(self, cmd: tuple) -> None:
        b = self.backend
        name = cmd[0]
        if name == "speak":
            # A newer focus announcement or Ctrl may arrive after the thread
            # dequeued this request but before it entered the driver.
            if len(cmd) > 5 and not self._may_dispatch(cmd[5]):
                return
            if len(cmd) > 5:
                self._active_generation = cmd[5]
            self._speech_submitted_at = cmd[6] if len(cmd) > 6 else None
            if self._paused:
                # A new utterance means speech has resumed, even if a queued
                # resume command was superseded by this newer utterance.
                b.resume()
                self._paused = False
                self._pause_started = None
            idle = time.monotonic() - getattr(self, "_idle_since", time.monotonic())
            if not self._speaking and idle > 20:
                _trace(f"speech: first phrase after {idle:.0f}s quiet")
                self._trace_next = True
            # Counted from the last phrase too: speech that was cut off never reached "idle", so every phrase after
            # it was logged as "first phrase after 500 s quiet".
            self._idle_since = time.monotonic()
            self._chunks = []
            self._progress_parts = []
            self._progress_deadline = float("inf")
            self._progress_index = -1
            self._chunk_index = 0
            if len(cmd) > 7 and cmd[7] and not hasattr(b, "speak_progress") and not cmd[4]:
                from ..reading.reading_tools import sentences
                self._chunks = sentences(cmd[1])
            if len(cmd) > 7 and cmd[7] and hasattr(b, "speak_progress") and not cmd[4]:
                from ..reading.reading_tools import sentences
                self._progress_parts = sentences(cmd[1])
            self._chunk_params = (cmd[2], cmd[3])
            text = self._chunks[0] if self._chunks else cmd[1]
            # Recheck after sentence splitting or resuming a paused driver.
            if not self._may_dispatch(self._active_generation):
                return
            self._speak_segment(text, cmd[2], cmd[3], after=cmd[4],
                                progress=bool(len(cmd) > 7 and cmd[7] and not self._chunks))
        elif name == "cancel":
            self._chunks = []
            self._bind_events(cmd[2])
            b.cancel()
            if len(cmd) > 1 and cmd[1] is not None:
                elapsed = (time.perf_counter() - cmd[1]) * 1000
                _trace(f"speech timing: driver cancellation returned after {elapsed:.0f} ms")
            if self._paused:
                b.resume()
                self._paused = False
            self._speaking = False
            self._pause_started = None
        elif name == "pause":
            if not self._paused:
                b.pause()
                self._paused = True
                self._pause_started = time.monotonic()
        elif name == "resume":
            if self._paused:
                b.resume()
                paused_at = getattr(self, "_pause_started", None)
                if self._speaking and paused_at is not None:
                    elapsed = max(0.0, time.monotonic() - paused_at)
                    self._speak_deadline += elapsed
                    self._progress_deadline += elapsed
                    self._speak_started += elapsed
                self._pause_started = None
                self._paused = False
        elif name == "select_voice":
            self.selected_voice = b.select_voice(cmd[1])
        elif name == "volume":
            b.set_volume(cmd[1])
        elif name == "boost":
            setter = getattr(b, "set_boost", None)
            if callable(setter):
                setter(cmd[1])



    def _max_segment_seconds(self, text, rate):
        slow_rate_factor = max(1.0, 3 ** (-rate / 10.0))
        build_s = getattr(self.backend, "build_seconds_per_char", 0.0)
        build_s = float(build_s) if isinstance(build_s, (int, float)) else 0.0
        return self.max_extra_s + len(text or "") * (self.max_s_per_char * slow_rate_factor + build_s)

    def _speak_segment(self, text, rate, pitch, *, after=False, progress=False) -> None:
        b = self.backend
        self._bind_events(self._active_generation)
        self._last_len = len(text or "")
        dispatch_at = time.perf_counter() if self._speech_submitted_at is not None else None
        if after and hasattr(b, "speak_after"):
            b.speak_after(text, rate, pitch)
        elif progress and hasattr(b, "speak_progress"):
            b.speak_progress(text, rate, pitch)
        else:
            b.speak(text, rate, pitch)
        self._speaking = True
        self._seen_speaking = False
        self._speak_started = time.monotonic()
        self._speak_deadline = self._speak_started + self._max_segment_seconds(text, rate)
        if dispatch_at is not None:
            _trace(f"speech timing: driver dispatch after {(dispatch_at - self._speech_submitted_at) * 1000:.0f} ms")
