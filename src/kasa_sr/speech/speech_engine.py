"""Priority speech engine with interruption tracking, audio recovery, and searchable history."""

from __future__ import annotations

import sys
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import IntEnum, Enum
from pathlib import Path
from typing import Callable, Deque, Dict, List, Optional, Sequence

from .backends import BackendWorker, SpeechBackend, rate_multiplier_to_sapi
from .ghana_lexicon import GhanaSpeechLexicon, NormalizedSpeech, PunctuationLevel
from .text_cleanup import clean_for_speech
from .voice_studio import VoiceStudioManager


class SpeechPriority(IntEnum):
    BACKGROUND = 10
    CONTINUOUS_READING = 20
    DIRECT_REQUEST = 30
    KEYBOARD_NAV = 40
    URGENT_ALERT = 50


def _masked(rec):
    """A copy of a password letter's record that says only "star"."""
    from dataclasses import replace
    return replace(rec, original_text="star", spoken_text="star", secret=False)


class UtteranceStatus(str, Enum):
    SPOKEN = "spoken"
    INTERRUPTED = "interrupted"
    DEFERRED = "deferred"
    GROUPED = "grouped"
    HELD_FOR_REVIEW = "held_for_review"
    SILENCED = "silenced"  # speech mode off or on demand, or the program is in sleep mode


@dataclass
class UtteranceRecord:
    utterance_id: int
    original_text: str
    spoken_text: str
    priority: SpeechPriority
    status: UtteranceStatus
    voice_id: str
    audio_device: str
    app_name: str = ""
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    key_feedback: bool = False
    started: float = field(default_factory=time.perf_counter)  # request time; never reset when deferred speech starts
    pitch_delta: int = 0
    force: bool = False
    # SPOKEN means submitted, not finished. Track actual driver completion separately.
    completed: bool = field(default=False, compare=False, repr=False)
    # A letter typed in a password box: heard once, but kept nowhere (history, viewer, braille and remote
    # help get "star"; "repeat" and "copy what was said" cannot bring it back).
    secret: bool = field(default=False, compare=False, repr=False)
    # A notification or other speech that waits while you type and is said whole once you pause (see
    # SpeechEngine.typing_quiet_s). Never cut off mid-word by the next key.
    hold_while_typing: bool = field(default=False, compare=False, repr=False)
    #: Where a held notice came from, for summaries: "whatsapp" (a chat's own announcement), "notification" (a
    #: Windows notification), "live" (a page that changed by itself) or "" (Kasa itself). ``conversation``: the chat.
    notice_source: str = field(default="", compare=False, repr=False)
    conversation: str = field(default="", compare=False, repr=False)
    reheld: int = field(default=0, compare=False, repr=False)
    # A synthetic notice summary retains the original source ownership so
    # a retired page/chat cannot be spoken indirectly through its summary.
    summary_members: tuple[UtteranceRecord, ...] = field(default=(), compare=False, repr=False)
    #: Spoken with heard-progress (Eloquence marks each sentence); ``heard`` = sentences heard so far.
    progress: bool = field(default=False, compare=False, repr=False)
    heard: int = field(default=0, compare=False, repr=False)


class SpeechEngine:
    """
    Core speech coordinator:
    - Priorities (Urgent Alert > Keyboard Nav > Direct Request > Continuous Reading > Background).
      Equal or higher priority interrupts. Lower priority never silently replaces what is
      speaking: it waits (default) or is held for review, per ``lower_priority_policy``.
    - Distinct operations: stop, pause/resume, repeat_last, repeat_interrupted, reset_speech.
    - Optional audio backend on a watchdog thread; synth hang / device loss -> fallback backend.
    - Searchable history preserving original text, with a review cursor.
    Thread-safe: keyboard, accessibility-event and backend threads may all call in.
    """

    def __init__(
        self,
        studio: Optional[VoiceStudioManager] = None,
        lexicon: Optional[GhanaSpeechLexicon] = None,
        history_retention: int = 200,
    ) -> None:
        self.studio = studio or VoiceStudioManager()
        self.lexicon = lexicon or GhanaSpeechLexicon()
        self.history_retention = history_retention
        self.history: Deque[UtteranceRecord] = deque(maxlen=history_retention)
        self.deferred_queue: Deque[UtteranceRecord] = deque(maxlen=100)
        self._lock = threading.RLock()
        self._completion_changed = threading.Condition(self._lock)
        self._viewer_path: Optional[Path] = None
        self.on_spoken = None  # called with the text of each phrase as it starts (the braille display follows)

        self.current_utterance: Optional[UtteranceRecord] = None
        self.last_spoken: Optional[UtteranceRecord] = None
        self.last_interrupted: Optional[UtteranceRecord] = None
        self.paused: bool = False
        self.punctuation: PunctuationLevel = PunctuationLevel.SOME
        self.cap_cues: bool = False
        self.audio_ducking: bool = True
        self.lower_priority_policy: str = "wait"  # "wait" | "review"
        self.rate_multiplier: Optional[float] = None  # None = use the active preset's rate
        self.system_voice_override: Optional[str] = None  # exact installed voice chosen by the user
        self.user_pitch: int = 0    # -10..10 added to the voice's natural pitch
        self.capital_pitch: int = 4  # raise pitch for single capital letters (0 = off)
        self.long_numbers_as_digits: bool = True
        self.speak_emoji: bool = True
        self.volume: int = 100      # 0..100
        # Speech modes, as in NVDA: "talk" says everything, "on demand" only what you ask for with a command,
        # "off" nothing. "asleep" is set while a program you put to sleep is in front: Kasa stays quiet there.
        self.speech_mode: str = "talk"
        self.asleep: bool = False
        self.assistant_listening: bool = False

        self.primary_audio_device: str = "Default Audio Output"
        self.fallback_audio_device: str = "Internal Speakers (Realtek / Windows Default)"
        self.active_audio_device: str = self.primary_audio_device
        self.synth_healthy: bool = True
        self._next_id: int = 1
        self.recovery_events: Deque[str] = deque(maxlen=50)
        self.repeat_hang_window_s = 30.0   # the same voice hanging twice this close together: use the next one
        self.retry_preferred_after_s = 60.0
        self._last_hang_index: Optional[int] = None
        self._last_hang_at = 0.0
        self._left_preferred_at: Optional[float] = None
        self._preferred_index = 0
        self.history_review_index: Optional[int] = None

        # A native driver call cannot be killed safely inside a Python thread.
        # Keep outstanding starts/retired workers bounded, even across voice switches.
        self._worker_registry_lock = threading.Lock()
        self._worker_registry = {}
        self._backend_factories: List[Callable[[], SpeechBackend]] = []
        self._backend_index: int = 0
        self.worker: Optional[BackendWorker] = None
        self._recovery_token: Optional[object] = None
        # True while the token belongs to a user-requested restart or voice change, not an automatic recovery
        # from a fault. The watchdog uses it so a restart on request is not logged or reported as a failure.
        self._explicit_change: bool = False
        self._next_recovery_at = 0.0
        self._unsent: Optional[tuple[UtteranceRecord, int]] = None
        # The driver may finish just as Pause acquires the engine lock.
        self._paused_completion: Optional[tuple[BackendWorker, int, UtteranceRecord]] = None

        # Typing: notifications wait until you pause instead of starting between two letters and being cut off by
        # the next one (heard as speech "breaking and coming back while typing", owner, 25 December; engineering
        # directive section 3). 0 turns the wait off.
        self.typing_quiet_s: float = 0.8   # senior engineering decision 3: 800 ms default, 250 ms to 5 s
        #: Typing over continuous reading: "stop" (stop it, like NVDA; you resume with Say all) or "keep" (reading
        #: goes on and typed letters are not echoed over it). Urgent alerts always finish.
        self.typing_over_reading: str = "stop"
        self._last_user_speech = 0.0  # when navigation or a command last spoke: notices wait 300 ms after it
        self._last_typing = 0.0
        self._typing_held: List[UtteranceRecord] = []
        self._release_timer: Optional[threading.Timer] = None
        self.typing_stats: Dict[str, int] = {}
        self._typing_latencies: List[float] = []
        self._sound_latencies: List[float] = []
        self._key_waiting_sound: Optional[float] = None
        # Navigation keys (arrows, Tab) and stopping speech, measured like typing (directive section 12).
        self._nav_request: List[float] = []
        self._nav_sound: List[float] = []
        self._nav_waiting: Optional[float] = None
        self._cancel_latencies: List[float] = []
        self.on_navigation_report: Optional[Callable[[str], None]] = None
        self.NAV_REPORT_EVERY = 60
        from . import backends as _backends
        _backends.AUDIO_ONSET = self._on_audio_onset
        _backends.CANCEL_DONE = self._on_cancel_done
        _backends.SPEECH_PROGRESS = self._on_speech_progress
        _backends.UNDERRUN = self._on_underrun
        from .continuity import Continuity
        self.continuity = Continuity()
        self.on_continuity_report: Optional[Callable[[str], None]] = None
        self.fallback_notice: Optional[str] = None  # said once by the runtime when Kasa had to use another voice
        self._fallback_said: set = set()
        from ..core.recovery import Backoff
        self._recovery_backoff = Backoff(steps=(5.0, 15.0, 30.0, 60.0), cap=300.0)
        self._stall_backoff = Backoff(steps=(5.0, 15.0, 30.0, 60.0), cap=300.0)
        self._stall_next = 0.0
        self.on_typing_report: Optional[Callable[[str], None]] = None

    # ------------------------------------------------------------- typing
    def _typing_recent(self, *, notice: bool = False) -> bool:
        """You are typing or using the computer: any key in the last pause (owner, 26 December: like NVDA and JAWS,
        a notification waits until you stop typing or using the PC, not the other way round)."""
        last = max(self._last_typing, getattr(self, "_last_activity", 0.0))
        window = self.typing_quiet_s or (self.REPORT_PAUSE_S if notice else 0.0)
        return window > 0 and time.perf_counter() - last < window

    @staticmethod
    def _ordinary_notice(source: str, priority: SpeechPriority, force: bool = False) -> bool:
        return bool(source) and priority < SpeechPriority.URGENT_ALERT and not force

    def _waits_for_keys(self, rec: UtteranceRecord) -> bool:
        return rec.hold_while_typing and not rec.force and (self.typing_quiet_s > 0 or
            self._ordinary_notice(rec.notice_source, rec.priority, rec.force))

    def mark_input_activity(self) -> None:
        """Hook-side timestamp only: no speech lock, timers or driver work."""
        self._last_activity = time.perf_counter()

    def note_activity(self) -> None:
        """Any key you press (navigation, commands): notices keep waiting while you work."""
        with self._lock:
            self._last_activity = time.perf_counter()
            if self._typing_held:
                self._schedule_release()

    def typing_or_active(self) -> bool:
        with self._lock:
            return self._typing_recent()

    def _count(self, name: str, n: int = 1) -> None:
        self.typing_stats[name] = self.typing_stats.get(name, 0) + n

    def note_key_latency(self, seconds: float, key_at: Optional[float] = None) -> None:
        """How long a typed letter took from the keyboard to the synthesizer (for the typing report). ``key_at``
        (time.perf_counter() of the key) lets the sound's real start be measured too."""
        with self._lock:
            if len(self._typing_latencies) < 2000:
                self._typing_latencies.append(max(0.0, seconds))
            if key_at is not None:
                self._key_waiting_sound = key_at

    def _on_backend_event(self, worker, generation, kind, value) -> None:
        """Only the live worker's current request owns telemetry and progress."""
        with self._lock:
            if worker is not self.worker or not worker.is_current_event(generation):
                return
            if kind == "cancel":
                self._on_cancel_done(value)
            elif self.current_utterance is not None:
                if kind == "onset" and not self.continuity.playing():
                    self._on_audio_onset(value)
                elif kind == "progress":
                    self._on_speech_progress(value)
                elif kind == "underrun":
                    self._on_underrun()

    def _on_audio_onset(self, at: float) -> None:
        report = None
        with self._lock:
            self.continuity.first_audio(at)
            if self._stall_backoff.failures:
                self._stall_backoff.succeeded()  # audio plays again: the stall schedule starts afresh
            key_at = getattr(self, "_key_waiting_sound", None)
            self._key_waiting_sound = None
            if key_at is not None and 0 <= at - key_at < 5.0 and len(self._sound_latencies) < 2000:
                self._sound_latencies.append(at - key_at)
                self._nav_waiting = None
            elif self._nav_waiting is not None:
                if 0 <= at - self._nav_waiting < 5.0:
                    self._nav_sound.append(at - self._nav_waiting)
                self._nav_waiting = None
                if len(self._nav_sound) >= self.NAV_REPORT_EVERY:
                    report = self._navigation_report_locked()
        if report and self.on_navigation_report is not None:
            try:
                self.on_navigation_report(report)
            except Exception:
                pass

    def _on_underrun(self) -> None:
        with self._lock:
            self.continuity.underrun()

    def _cut(self, rec, source: str) -> None:  # caller holds the lock
        """Record what stopped a phrase that was being heard (Batch 3A: every interruption has a named cause)."""
        rec.status = UtteranceStatus.INTERRUPTED
        self.continuity.phrase_cut(rec, source)

    def _continuity_report(self) -> None:  # caller holds the lock
        if self.continuity.report_due() and self.on_continuity_report is not None:
            line = self.continuity.take_report()
            try:
                self.on_continuity_report(line)
            except Exception:
                pass

    def _on_speech_progress(self, index: int) -> None:
        """Sentence ``index`` of the phrase sounding now has been heard."""
        with self._lock:
            cur = self.current_utterance
            if cur is not None and cur.progress:
                from ..reading.reading_tools import sentences
                if isinstance(index, int) and 0 <= index < len(sentences(cur.spoken_text)):
                    cur.heard = max(cur.heard, index + 1)

    def note_nav_key(self, key_perf: float) -> None:
        """A navigation key's announcement is being requested now: key to request, and (when its first audio
        buffer reaches the card) key to first audio, for the navigation report."""
        with self._lock:
            if len(self._nav_request) < 2000:
                self._nav_request.append(max(0.0, time.perf_counter() - key_perf))
            self._nav_waiting = key_perf

    def _on_cancel_done(self, seconds: float) -> None:
        with self._lock:
            if 0 <= seconds < 5.0 and len(self._cancel_latencies) < 2000:
                self._cancel_latencies.append(seconds)

    def _navigation_report_locked(self) -> Optional[str]:
        req, sound, stop = sorted(self._nav_request), sorted(self._nav_sound), sorted(self._cancel_latencies)
        self._nav_request, self._nav_sound, self._cancel_latencies = [], [], []
        if not sound:
            return None

        def spread(values: List[float]) -> str:
            pick = lambda q: values[min(len(values) - 1, int(q * len(values)))] * 1000
            return f"median {pick(0.5):.0f} ms, 95th {pick(0.95):.0f} ms, 99th {pick(0.99):.0f} ms"
        line = f"navigation report: {len(sound)} keys, key to first audio {spread(sound)}"
        if req:
            line += f", key to request {spread(req)}"
        if stop:
            line += f"; speech stopped {spread(stop)} after the stop ({len(stop)} stops)"
        return line

    MAX_HELD_NOTICES = 20

    def _hold(self, rec: UtteranceRecord) -> None:  # caller holds the lock
        if any(r is rec for r in self._typing_held):
            return
        # Identical text in different chats/apps is not the same notice.
        key = lambda r: (r.app_name, r.notice_source, r.conversation, r.priority, r.original_text)
        if not rec.summary_members and any(not r.summary_members and key(r) == key(rec)
                                          for r in self._typing_held):
            rec.status = UtteranceStatus.INTERRUPTED
            self._completion_changed.notify_all()
            return
        rec.status = UtteranceStatus.DEFERRED
        self._typing_held.append(rec)
        overflow = self._typing_held[:-self.MAX_HELD_NOTICES]
        for old in overflow:
            old.status = UtteranceStatus.HELD_FOR_REVIEW
        del self._typing_held[:-self.MAX_HELD_NOTICES]
        if overflow:
            self._completion_changed.notify_all()
        self._count("held")
        self._schedule_release()

    REPORT_PAUSE_S = 0.8     # a pause this long ends a burst of typing (for the typing report)
    AFTER_USER_SPEECH_S = 0.3
    NOTICE_STALE_S = 120.0   # a notice held this long is no longer read out (it stays in notification history)

    def _schedule_release(self, wait: Optional[float] = None) -> None:  # caller holds the lock
        if self._release_timer is not None:
            return
        pause = self.typing_quiet_s if self.typing_quiet_s > 0 else self.REPORT_PAUSE_S
        if wait is None:
            last = max(self._last_typing, getattr(self, "_last_activity", 0.0))
            wait = max(0.05, pause - (time.perf_counter() - last))
        timer = threading.Timer(wait, self._release_held)
        timer.daemon = True
        self._release_timer = timer
        try:
            timer.start()
        except (RuntimeError, OSError):
            # A failed thread start must not leave the held-notice lane permanently armed.
            self._release_timer = None
            self._count("release_timer_failed")

    def _release_held(self) -> None:
        """When typing pauses: say what waited (senior engineering decision 3). Released only once you have
        stopped typing for the pause, nothing you asked for spoke in the last 300 ms, and no navigation speech is
        waiting. Several notices at once become one short summary; very old ones are left to the history."""
        report = None
        with self._lock:
            self._release_timer = None
            now = time.perf_counter()
            pause = self.typing_quiet_s if self.typing_quiet_s > 0 else self.REPORT_PAUSE_S
            last = max(self._last_typing, getattr(self, "_last_activity", 0.0) if self._typing_held else 0.0)
            if now - last < pause:
                self._schedule_release()  # still typing or using the computer: look again after the pause
                return
            reading = self.reading_session_active or (
                self.current_utterance is not None
                and self.current_utterance.priority == SpeechPriority.CONTINUOUS_READING)
            if self._typing_held and reading and not any(r.force for r in self._typing_held):
                self._schedule_release(1.0)  # Say all is protected: notices wait until it ends
                return
            if self._typing_held and (now - self._last_user_speech < self.AFTER_USER_SPEECH_S
                    or (self.current_utterance is not None and self.current_utterance.key_feedback) or any(
                    r.priority >= SpeechPriority.KEYBOARD_NAV and not r.hold_while_typing for r in self.deferred_queue)):
                self._schedule_release(self.AFTER_USER_SPEECH_S)  # let what you asked for be heard first
                return
            held, self._typing_held = self._typing_held, []
            fresh = []
            for rec in held:
                if not rec.force and self.silenced(rec.priority):
                    rec.status = UtteranceStatus.SILENCED
                elif time.perf_counter() - rec.started > self.NOTICE_STALE_S:
                    rec.status = UtteranceStatus.HELD_FOR_REVIEW
                    self._count("stale")
                else:
                    fresh.append(rec)
            notices = [r for r in fresh if r.notice_source or r.priority == SpeechPriority.DIRECT_REQUEST]
            if self.summarize_at and len(notices) >= self.summarize_at:
                for rec in notices:
                    rec.status = UtteranceStatus.HELD_FOR_REVIEW
                    fresh.remove(rec)
                # A summary that was itself reheld remains a collection of
                # original notices, not one extra anonymous notification.
                members = sorted((m for r in notices for m in (r.summary_members or (r,))),
                                 key=lambda r: r.utterance_id)[-self.MAX_HELD_NOTICES:]
                summary = self._new_notice_summary(members)
                fresh.insert(0, summary)
                self._count("summarized", len(members))
            for rec in fresh:
                self._count("released")
                rec.status = UtteranceStatus.DEFERRED
                if self.current_utterance is None:
                    self._start_record(rec)
                else:
                    self._enqueue_deferred(rec)
            self._completion_changed.notify_all()
            report = self._typing_report_locked()
        if report and self.on_typing_report is not None:
            try:
                self.on_typing_report(report)
            except Exception:
                pass

    #: True while Say all reads (set by the runtime): held notices wait until it ends.
    reading_session_active: bool = False
    #: Read the newest notice's words in a summary ("sender and message"); False keeps them private.
    summary_includes_message: bool = True

    #: Held notices at once that become one summary (0: never). 3 by default; 2 with the "summarize" policy.
    summarize_at: int = 3
    summary_hint: str = "Kasa plus Shift plus N for all of them."

    def _set_notice_summary(self, rec: UtteranceRecord, members: Sequence[UtteranceRecord],
                            norm: Optional[NormalizedSpeech] = None) -> None:
        rec.summary_members = tuple(members)
        if norm is None:
            norm = self._normalize(self.notice_summary(members), "")
        rec.original_text, rec.spoken_text = norm.original_text, norm.spoken_text
        rec.pitch_delta = members[-1].pitch_delta
        rec.hold_while_typing = True
        rec.notice_source = "summary" if any(r.notice_source for r in members) else ""

    def _new_notice_summary(self, members: Sequence[UtteranceRecord]) -> UtteranceRecord:
        norm = self._normalize(self.notice_summary(members), "")
        rec = self._record(norm, SpeechPriority.DIRECT_REQUEST, UtteranceStatus.DEFERRED, "")
        self._set_notice_summary(rec, members, norm)
        return rec

    def notice_summary(self, notices: Sequence[UtteranceRecord]) -> str:
        """One short line for several held notices (senior review, decision 2): says where they came from when
        Kasa knows (a WhatsApp chat, Windows notifications), never guesses a sender, and says the newest notice's
        words only when the user allows it."""
        words = {1: "One", 2: "Two", 3: "Three", 4: "Four", 5: "Five", 6: "Six", 7: "Seven", 8: "Eight", 9: "Nine"}

        def count(n: int, one: str, many: str) -> str:
            return f"{words.get(n, str(n))} {one if n == 1 else many}"
        chats = [r for r in notices if r.notice_source == "whatsapp"]
        others = [r for r in notices if r.notice_source != "whatsapp"]
        rooms = {r.conversation for r in chats if r.conversation}
        if chats and not others:
            if len(rooms) == 1 and all(r.conversation for r in chats):
                head = f"{count(len(chats), 'new message', 'new messages')} in {next(iter(rooms))}"
            elif len(rooms) > 1:
                head = (f"{count(len(chats), 'new message', 'new messages')} from "
                        f"{words.get(len(rooms), str(len(rooms))).lower()} conversations")
            else:
                head = count(len(chats), "new WhatsApp message", "new WhatsApp messages")
        elif chats and others:
            head = (f"{count(len(chats), 'WhatsApp message', 'WhatsApp messages')} and "
                    f"{count(len(others), 'other notification', 'other notifications').lower()}")
        else:
            head = count(len(notices), "new notification", "new notifications")
        line = f"{head}."
        if self.summary_includes_message:
            line += f" Latest: {notices[-1].original_text}."
        return f"{line} {self.summary_hint}"

    def _typing_report_locked(self) -> Optional[str]:
        """One line of counts for the log, when a burst of typing ends: no letters, only how many and how fast.
        Times are median, 95th and 99th percentile, from the key (QueryPerformanceCounter, in the keyboard hook):
        "key to request" = to the speech request (Kasa's own work); "key to first audio" = to the first audio buffer
        handed to the sound card. Audible sound follows that by the card's buffering, which Kasa cannot measure."""
        stats = self.typing_stats
        if not stats.get("keys"):
            return None
        lat, sound = sorted(self._typing_latencies), sorted(self._sound_latencies)
        self.typing_stats, self._typing_latencies, self._sound_latencies = {}, [], []

        def spread(values: List[float]) -> str:
            pick = lambda q: values[min(len(values) - 1, int(q * len(values)))] * 1000
            return f"median {pick(0.5):.0f} ms, 95th {pick(0.95):.0f} ms, 99th {pick(0.99):.0f} ms"
        timing = ""
        if lat:
            timing += f" key to request {spread(lat)}, over 150 ms {sum(1 for x in lat if x > 0.15)},"
        if sound:
            timing += f" key to first audio {spread(sound)} ({len(sound)} measured),"
        extra = "".join(f", {name} {stats[name]}" for name in ("alert kept", "reading kept", "summarized", "stale")
                        if stats.get(name))
        return (f"typing report: keys {stats.get('keys', 0)}, cut speech {stats.get('cut', 0)}, cancels sent "
                f"{stats.get('cancels', 0)}, notices held {stats.get('held', 0)}, notices kept whole "
                f"{stats.get('rehold', 0)}, released {stats.get('released', 0)}{extra},{timing}").rstrip(",")

    def attach_backends(self, factories: Sequence[Callable[[], SpeechBackend]]) -> str:
        """Start the first working backend in ``factories``; later entries are fallbacks."""
        return self._replace_backends(factories, clear_override=False)

    def _replace_backends(self, factories, *, clear_override: bool) -> str:
        with self._lock:
            if clear_override:
                self.system_voice_override = None
            self._backend_factories = list(factories)
            self._backend_index = 0
            job = self._prepare_explicit_change_locked(0)
        return self._finish_explicit_change(job) or self.backend_name

    MAX_LIVE_BACKEND_WORKERS = 8
    MAX_WORKERS_PER_FACTORY = 2

    def _new_backend_worker(self, factory):
        """Reserve a worker slot without holding the speech coordinator lock.
        Skip a factory if native startup is already stuck. Allow one replacement
        after a playback failure (the new instance may recover the device), but
        never let permanently hung threads multiply indefinitely.
        """
        # Rapid normal voice changes can leave a healthy close briefly in flight.
        # Give retiring workers a short opportunity to release their slots, never
        # wait for a known stuck native driver, and never hold the engine lock.
        deadline = time.monotonic() + 0.05
        while True:
            with self._worker_registry_lock:
                self._worker_registry = {
                    token: entry for token, entry in self._worker_registry.items()
                    if entry[1] is None or entry[1].thread_alive
                }
                same = [worker for fn, worker in self._worker_registry.values() if fn is factory]
                if any(worker is None or worker.startup_blocked for worker in same):
                    return None
                if (len(self._worker_registry) < self.MAX_LIVE_BACKEND_WORKERS
                        and len(same) < self.MAX_WORKERS_PER_FACTORY):
                    reservation = object()
                    self._worker_registry[reservation] = (factory, None)
                    break
                pool = same if len(same) >= self.MAX_WORKERS_PER_FACTORY else [
                    worker for _, worker in self._worker_registry.values()]
                retiring = next((worker for worker in pool if worker is not None
                                 and worker.retiring and not worker.blocked_in_driver), None)
            remaining = deadline - time.monotonic()
            if retiring is None or remaining <= 0:
                return None
            retiring.wait_closed(remaining)
        try:
            worker = BackendWorker(factory, on_idle=self._on_backend_idle, on_event=self._on_backend_event)
        except BaseException:
            with self._worker_registry_lock:
                self._worker_registry.pop(reservation, None)
            raise
        with self._worker_registry_lock:
            self._worker_registry[reservation] = (factory, worker)
        return worker

    def _make_backend(self, factories, start):
        """Start a driver candidate; no speech-engine lock is required."""
        for index in (*range(start, len(factories)), *range(0, start)):
            try:
                worker = self._new_backend_worker(factories[index])
            except Exception as exc:
                self.recovery_events.append(f"Backend worker could not start: {type(exc).__name__}")
                continue
            if worker is None:
                self.recovery_events.append("Backend start deferred: previous native worker still busy or limit reached.")
                continue
            if worker.start_error is None and worker.is_healthy():
                return worker, index
            error = worker.start_error
            self.recovery_events.append("Backend failed to start." + (f" {str(error)[:200]}" if error else ""))
            worker.close()
        return None, start

    def _install_backend(self, worker, index) -> str:
        self.worker = worker
        self._backend_index = index
        if worker is None:
            return "none"
        self._apply_voice_to_backend()
        worker.set_volume(self.volume)
        return worker.backend_name

    def _prepare_explicit_change_locked(self, start):
        """Retire the old worker and reserve this change before releasing the lock."""
        self._stop_current("voice change")
        self._preferred_index = 0
        self._left_preferred_at = None
        self._last_hang_index, self._last_hang_at = None, 0.0
        self._next_recovery_at = 0.0
        self.synth_healthy = True
        old, self.worker = self.worker, None
        if old is not None:
            old.close()
        self._explicit_change = True
        token = self._recovery_token = object()
        return token, tuple(self._backend_factories), start

    def _finish_explicit_change(self, job) -> Optional[str]:
        token, factories, start = job
        worker, index = self._make_backend(factories, start)
        with self._lock:
            if self._recovery_token is not token:
                if worker is not None:
                    worker.close()
                return None
            self._recovery_token = None
            self._explicit_change = False
            name = self._install_backend(worker, index)
            if worker is None and factories:
                self._next_recovery_at = time.monotonic() + 5.0
            elif worker is not None:
                if index != self._preferred_index:
                    self._left_preferred_at = time.monotonic()
                self._resume_unsent_locked()
            return name

    def _apply_voice_to_backend(self) -> None:
        if self.worker is not None:
            hints = ((self.system_voice_override,) if self.system_voice_override
                     else self.studio.get_active_voice().system_voice_hints)
            if hints:
                self.worker.select_voice(hints)

    def installed_voice_names(self) -> List[str]:
        return list(self.worker.voice_names) if self.worker is not None else []

    def language_voice_choices(self) -> list[tuple[str, str]]:
        worker = self.worker
        tags = getattr(worker, "voice_locale_tags", {})
        if not isinstance(tags, dict):
            return []
        names = {"en": "English", "fr": "French", "es": "Spanish", "de": "German",
                 "ar": "Arabic", "pt": "Portuguese", "it": "Italian", "zh": "Chinese",
                 "ja": "Japanese", "ko": "Korean", "hi": "Hindi", "ru": "Russian", "tw": "Twi", "ak": "Akan"}
        choices = [(f"{names.get(tag.split('-')[0].lower(), tag)} ({tag})", voice)
                   for voice, tag in tags.items() if voice in worker.voice_names]
        return sorted(choices)

    def select_language_voice(self, voice: str, expected_worker) -> str:
        with self._lock:
            worker = self.worker
            tags = getattr(worker, "voice_locale_tags", {})
            if worker is None or worker is not expected_worker or not isinstance(tags, dict) or voice not in tags or voice not in worker.voice_names:
                return "The available speech voices changed. Choose the language again."
            self._stop_current("voice change")
            self.system_voice_override = voice
            self._apply_voice_to_backend()
            return f"Speech voice requested: {voice}."

    def _voice_locale(self) -> str:
        worker = self.worker
        tags = getattr(worker, "voice_locale_tags", {})
        if isinstance(tags, dict):
            name = getattr(worker, "selected_voice", None)
            return tags.get(name, "") if isinstance(name, str) else ""
        return ""

    def _slot_available(self, voice) -> bool:
        names = self.installed_voice_names()
        if not names or not voice.system_voice_hints:
            return True
        primary = voice.system_voice_hints[0].lower()
        return any(primary in n.lower() for n in names)

    @property
    def backend_name(self) -> str:
        return self.worker.backend_name if self.worker is not None else "none"

    def _effective_pitch(self) -> int:
        return max(-10, min(10, self.studio.get_active_voice().pitch_offset + self.user_pitch))

    def adjust_pitch(self, step: int) -> str:
        with self._lock:
            self.user_pitch = max(-10, min(10, self.user_pitch + (1 if step > 0 else -1)))
            return f"Pitch {(self._effective_pitch() + 10) * 5} percent."

    def adjust_volume(self, step: int) -> str:
        with self._lock:
            self.volume = max(0, min(100, self.volume + (5 if step > 0 else -5)))
            if self.worker is not None:
                self.worker.set_volume(self.volume)
            return f"Volume {self.volume} percent."

    def switch_backends(self, factories) -> str:
        """Change speech driver (e.g. Windows voices -> Eloquence). Falls back if it fails to start."""
        return self._replace_backends(factories, clear_override=True)

    def _effective_rate(self) -> int:
        mult = self.rate_multiplier or self.studio.get_active_voice().default_rate
        return rate_multiplier_to_sapi(mult)

    def _emit(self, rec: UtteranceRecord, pitch_delta: int = 0, after: bool = False) -> None:
        if self.worker is None or not self.worker.is_healthy():
            if self._backend_factories:
                self._unsent = rec, pitch_delta
                self._schedule_recovery_locked("Synthesizer unavailable before speaking", preserve_current=True)
            return
        self._unsent = None
        pitch = max(-10, min(10, self._effective_pitch() + pitch_delta))
        if rec.progress:
            self.worker.speak(rec.spoken_text, self._effective_rate(), pitch, after=after, progress=True)
        else:
            self.worker.speak(rec.spoken_text, self._effective_rate(), pitch, after=after)

    def _on_backend_idle(self, worker=None, generation=None, *, expected_record=None) -> None:
        with self._lock:
            # A retired worker, or a completion from just before a new utterance, cannot clear it.
            if worker is not None and (worker is not self.worker or not worker.is_current_idle(generation)):
                return
            if expected_record is not None and self.current_utterance is not expected_record:
                return
            if self.paused:
                if worker is not None and generation is not None and self.current_utterance is not None:
                    self._paused_completion = (worker, generation, self.current_utterance)
                return
            self._paused_completion = None
            if self.current_utterance is not None:
                timed_out = (worker is not None and generation is not None
                             and getattr(worker, "timed_out_generation", None) == generation)
                silent_fallback = (worker is not None and sys.platform == "win32"
                                   and worker.backend_name == "console")
                if timed_out or silent_fallback:
                    self._cut(self.current_utterance, "timed out" if timed_out else "no voice")
                    self.last_interrupted = self.current_utterance
                else:
                    self.current_utterance.completed = True
                    self.continuity.phrase_completed(self.current_utterance)
                self._completion_changed.notify_all()
            self.current_utterance = None
            self._unsent = None
            while (nxt := self._pop_deferred()) is not None:
                if not nxt.force and self.silenced(nxt.priority):
                    nxt.status = UtteranceStatus.SILENCED
                    continue
                # Promote the original request, not a new one. In particular a delayed key
                # name still protects its feedback from the following focus announcement,
                # and a late navigation stop can still tell when this reading was requested.
                self._start_record(nxt)
                break

    def _discard_deferred(self, records, source: str = "superseded") -> int:
        """Cancel waiting records and wake readers immediately. Caller holds the lock."""
        records = list(records)
        self.continuity.phrases_dropped(len(records), source)
        for rec in records:
            self.deferred_queue.remove(rec)
            rec.status = UtteranceStatus.INTERRUPTED
        if records:
            self._completion_changed.notify_all()
        return len(records)

    def _enqueue_deferred(self, rec: UtteranceRecord) -> None:
        """Bound the queue without silently evicting a more important message."""
        queue = self.deferred_queue
        if queue.maxlen is not None and len(queue) >= queue.maxlen:
            if not queue:
                rec.status = UtteranceStatus.HELD_FOR_REVIEW
                self._completion_changed.notify_all()
                return
            # Forced announcements (e.g. speech mode changes) survive ordinary traffic.
            rank = lambda r: (bool(r.force), r.priority)
            victim = min(queue, key=rank)
            if rank(rec) < rank(victim):
                rec.status = UtteranceStatus.HELD_FOR_REVIEW
                self._completion_changed.notify_all()
                return
            queue.remove(victim)
            victim.status = UtteranceStatus.HELD_FOR_REVIEW
            self._completion_changed.notify_all()
        queue.append(rec)

    def _pop_deferred(self) -> Optional[UtteranceRecord]:
        # Completion can race ahead of the keyboard dispatcher.
        for rec in list(self.deferred_queue):
            if self._waits_for_keys(rec) and self._typing_recent(notice=self._ordinary_notice(
                    rec.notice_source, rec.priority, rec.force)):
                self.deferred_queue.remove(rec)
                self._hold(rec)
        if not self.deferred_queue:
            return None
        best = max(self.deferred_queue, key=lambda r: (r.priority, -r.utterance_id))
        self.deferred_queue.remove(best)
        return best

    def check_health(self) -> Optional[str]:
        """Watchdog tick: restart a hung or absent configured backend without blocking new speech requests."""
        with self._lock:
            if self._typing_held and self._release_timer is None:
                self._schedule_release()
            if self._recovery_token is not None:
                return None
            worker = self.worker
            failed = worker is not None and not worker.is_healthy()
            absent = worker is None and bool(self._backend_factories)
            job = self._begin_recovery_locked("Synthesizer hang detected by watchdog",
                                               preserve_current=absent) if failed or absent else None
        if job is not None:
            return self._complete_recovery(job)
        if failed or absent:
            return None
        stalled = self.check_stall()
        if stalled:
            return stalled
        return self.try_preferred_backend()

    def speech_state(self):
        """Speech Health Monitor (Batch 3C): idle, processing, playing, interrupted, stalled, device failure or
        crashed worker. Silence with nothing to say is idle, never a failure."""
        from .continuity import speech_state
        with self._lock:
            return speech_state(self, self.continuity)

    def check_stall(self) -> Optional[str]:
        """A voice that reports its audio was asked to speak and produced none: restart that voice only (settings,
        profiles, rate and volume are kept) and say the phrase again, since none of it was heard. Paced by the
        recovery schedule, so a voice that keeps stalling never loops."""
        from .continuity import SpeechState, speech_state
        with self._lock:
            if self._recovery_token is not None or speech_state(self, self.continuity) != SpeechState.STALLED:
                return None
            if time.monotonic() < self._next_recovery_at or time.monotonic() < self._stall_next:
                return None
            cur = self.current_utterance
            waited = self.continuity.waiting_for_audio() or 0.0
            self.continuity.stalled()
            # The request and last user interaction must use the same high-resolution clock.
            # Windows Python 3.12 exposes different epochs for monotonic and perf_counter.
            asked_at = cur.started if cur is not None else time.perf_counter()
            acted = max(getattr(self, "_last_activity", 0.0) or 0.0, getattr(self, "_last_typing", 0.0) or 0.0)
            if cur is not None and acted < asked_at and not cur.key_feedback and not cur.secret:
                # Nothing was heard and you have not moved on since it was asked for: said again once the voice
                # is back. After any key, or for a typed letter, it is not replayed: it would be old by then
                # (third senior review). A stop you pressed already cleared it, so it never comes back.
                self._unsent = (cur, cur.pitch_delta)
            elif cur is not None:
                self.continuity.phrase_cut(cur, "recovery (not replayed: you had moved on)")
                cur.status = UtteranceStatus.INTERRUPTED
                self.current_utterance = None
                self._completion_changed.notify_all()
            job = self._begin_recovery_locked(f"Speech stalled: no audio {waited:.1f} s after asking",
                                              preserve_current=True)
            if job is None:
                return None
            # Stalls are paced on their own schedule, reset only once audio really plays again: a voice that
            # restarts fine but stalls every time is never restarted in a loop.
            self._stall_backoff.failed()
            self._stall_next = time.monotonic() + self._stall_backoff.wait()
        return self._complete_recovery(job)

    # ---------------------------------------------------------------- speak
    def silenced(self, priority: SpeechPriority) -> bool:
        if self.assistant_listening and priority in (SpeechPriority.KEYBOARD_NAV, SpeechPriority.CONTINUOUS_READING,
                                                     SpeechPriority.BACKGROUND):
            return True  # do not feed automatic screen narration into the assistant's microphone
        if self.asleep or self.speech_mode == "off":
            return True
        return self.speech_mode == "on demand" and priority not in (SpeechPriority.DIRECT_REQUEST,
                                                                     SpeechPriority.URGENT_ALERT)

    def cycle_speech_mode(self) -> str:
        order = ["talk", "on demand", "off"]
        self.speech_mode = order[(order.index(self.speech_mode) + 1) % 3] if self.speech_mode in order else "talk"
        return self.speech_mode

    def _record(self, norm, priority: SpeechPriority, status: UtteranceStatus, app_name: str) -> UtteranceRecord:
        rec = UtteranceRecord(
            utterance_id=self._next_id,
            original_text=norm.original_text,
            spoken_text=norm.spoken_text,
            priority=priority,
            status=status,
            voice_id=self.studio.active_voice_id,
            audio_device=self.active_audio_device,
            app_name=app_name,
        )
        rec.progress = bool(getattr(self, "_next_progress", False) or
                            (priority == SpeechPriority.CONTINUOUS_READING and len(norm.spoken_text) > 400))
        self._next_progress = False
        self._next_id += 1
        if getattr(self, "_recording_secret", False):
            rec.secret = True
            self.history.append(_masked(rec))
            return rec
        self.history.append(rec)
        return rec

    def _normalize(self, text: str, app_name: str) -> NormalizedSpeech:
        locale = self._voice_locale()
        norm = self.lexicon.normalize(text, app_name=app_name, punctuation=self.punctuation,
                                      cap_cues=self.cap_cues, engine=self.backend_name, voice_locale=locale)
        if locale and locale.split("-")[0].casefold() != "en":
            # SAPI accepts Unicode. The English CP1252 cleanup would spell out Arabic,
            # Cyrillic and Asian scripts as Unicode character names.
            return norm
        return NormalizedSpeech(norm.original_text,
                                clean_for_speech(norm.spoken_text, long_numbers_as_digits=self.long_numbers_as_digits,
                                                 emoji=self.speak_emoji, preserve_akan=self.backend_name == "sapi5"),
                                norm.substitutions_applied)

    def toggle_speech_viewer(self, path: Path) -> str:
        with self._lock:
            if self._viewer_path is not None:
                self._viewer_path = None
                return "Speech viewer off. The transcript is still in Kasa's settings folder."
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("", encoding="utf-8")
            except OSError:
                return "Could not open the speech viewer file."
            self._viewer_path = path
        return "Speech viewer on. Spoken text is saved to speech viewer dot T X T in Kasa's settings folder."

    def _write_speech_viewer(self, text: str) -> None:
        path = self._viewer_path
        if path is None:
            return
        stamp = datetime.now().strftime("%H:%M:%S")
        line = f"{stamp} {' '.join(text.split())}\n".encode("utf-8", errors="replace")
        try:
            if path.stat().st_size + len(line) > 1_000_000:
                # Keep the same file and begin a fresh log at the size limit.
                path.write_bytes(b"")
            if len(line) <= 1_000_000:
                with path.open("ab") as output:
                    output.write(line)
        except OSError:
            self._viewer_path = None

    def _start_record(self, rec: UtteranceRecord, *, after: bool = False) -> None:
        """Play a recorded request once, preserving its identity and key feedback."""
        if rec.status == UtteranceStatus.DEFERRED:
            # Voice or punctuation settings may have changed while this waited.
            rec.spoken_text = self._normalize(rec.original_text, rec.app_name).spoken_text
        rec.status = UtteranceStatus.SPOKEN
        rec.voice_id = self.studio.active_voice_id
        rec.audio_device = self.active_audio_device
        self._paused_completion = None
        self.current_utterance = self.last_spoken = rec
        self.continuity.phrase_started(rec)
        self._continuity_report()
        if rec.secret:
            self.last_spoken = _masked(rec)
        self.paused = False
        self.history_review_index = None
        self._emit(rec, rec.pitch_delta, after)
        self._write_speech_viewer("star" if rec.secret else rec.spoken_text)
        if self.on_spoken is not None:
            try:
                self.on_spoken("star" if rec.secret else rec.original_text)
            except Exception:
                pass

    def speak(
        self,
        text: str,
        priority: SpeechPriority = SpeechPriority.DIRECT_REQUEST,
        app_name: str = "",
        defer_if_busy: bool = False,
        pitch_delta: int = 0,
        after: bool = False,
        force: bool = False,
        key_feedback: bool = False,
        secret: bool = False,
        hold_while_typing: bool = False,
        notice_source: str = "",
        conversation: str = "",
        progress: bool = False,
    ) -> UtteranceRecord:
        """``after``: play once what is sounding now has finished, never cutting it off (usage hints).
        ``force``: speak even in speech mode off or sleep mode (the words that say the mode changed).
        ``secret``: a password letter: spoken, but recorded everywhere as "star".
        ``hold_while_typing``: a notification: while you are typing it waits, and is said whole when you pause."""
        # Background speech (update progress, tips, what is new) always waits for a pause in typing.
        hold_while_typing = hold_while_typing or (priority == SpeechPriority.BACKGROUND and not key_feedback)
        ordinary = self._ordinary_notice(notice_source, priority, force)
        # Even immediate-notice mode must not cut off typing or keyboard feedback.
        hold_while_typing = hold_while_typing or ordinary
        after = after or ordinary
        with self._lock:
            self._next_progress = progress
            if not hold_while_typing and priority >= SpeechPriority.DIRECT_REQUEST:
                self._last_user_speech = time.perf_counter()
            if hold_while_typing and not force and (self.typing_quiet_s > 0 or ordinary) and (
                    self._typing_recent(notice=ordinary) or (self.current_utterance is not None
                                             and self.current_utterance.key_feedback)):
                if self.silenced(priority):
                    return self._record(NormalizedSpeech(text, text, []), priority, UtteranceStatus.SILENCED,
                                        app_name)
                rec = self._record(self._normalize(text, app_name), priority, UtteranceStatus.DEFERRED, app_name)
                rec.pitch_delta, rec.hold_while_typing = pitch_delta, True
                rec.notice_source, rec.conversation = notice_source, conversation
                self._hold(rec)
                return rec
            if (key_feedback and self.current_utterance is not None
                    and self._waits_for_keys(self.current_utterance)):
                self._rehold_current_notice()
            self._recording_secret = secret
            try:
                rec = self._speak_locked(text, priority, app_name, defer_if_busy, pitch_delta, after, force,
                                         key_feedback)
                rec.hold_while_typing = hold_while_typing
                rec.notice_source, rec.conversation = notice_source, conversation
                return rec
            finally:
                self._recording_secret = False

    def _speak_locked(self, text, priority, app_name, defer_if_busy, pitch_delta, after, force,
                      key_feedback) -> UtteranceRecord:
        if True:
            # Check after acquiring the lock, not before waiting behind another speech request.
            if not force and self.silenced(priority):
                return self._record(NormalizedSpeech(text, text, []), priority, UtteranceStatus.SILENCED, app_name)
            if not self.synth_healthy or (self.worker is not None and not self.worker.is_healthy()):
                self._schedule_recovery_locked("Synthesizer unresponsive before utterance")

            norm = self._normalize(text, app_name)
            # Background notification audio must not unpause a reading the user paused.
            # Explicit commands, new navigation and urgent alerts can still interrupt it.
            if self.paused and self.current_utterance is not None and not force and priority == SpeechPriority.BACKGROUND:
                rec = self._record(norm, priority, UtteranceStatus.DEFERRED, app_name)
                rec.pitch_delta = pitch_delta
                self._enqueue_deferred(rec)
                return rec
            busy = self.current_utterance is not None and (not self.paused or after)
            if busy:
                current = self.current_utterance
                lower = priority < current.priority
                # Finish the short key name before the resulting focus/state announcement.
                # A new key name or urgent alert may still interrupt it.
                after = after or (current.key_feedback and not key_feedback and priority <= SpeechPriority.KEYBOARD_NAV)
                if after or lower or (defer_if_busy and priority == current.priority):
                    if self.lower_priority_policy == "review" and lower and not after:
                        return self._record(norm, priority, UtteranceStatus.HELD_FOR_REVIEW, app_name)
                    rec = self._record(norm, priority, UtteranceStatus.DEFERRED, app_name)
                    rec.key_feedback, rec.pitch_delta, rec.force = key_feedback, pitch_delta, force
                    self._enqueue_deferred(rec)
                    return rec
                self._cut(current, f"newer {priority.name.lower().replace('_', ' ')}")
                self.last_interrupted = current
                self._completion_changed.notify_all()

            if self.paused and self.current_utterance is not None:
                self.current_utterance.status = UtteranceStatus.INTERRUPTED
                self.last_interrupted = self.current_utterance
                self._completion_changed.notify_all()
            rec = self._record(norm, priority, UtteranceStatus.SPOKEN, app_name)
            rec.key_feedback, rec.pitch_delta, rec.force = key_feedback, pitch_delta, force
            self._start_record(rec, after=after)
            return rec

    def speak_if_idle(self, text: str, app_name: str = "") -> bool:
        """Ephemeral monitor feedback: never interrupt or accumulate a speech backlog."""
        with self._lock:
            if self.current_utterance is not None or self.deferred_queue:
                return False
            if self._backend_factories and (self.worker is None or not self.worker.is_healthy()
                                            or self._recovery_token is not None):
                return False  # monitor readings are ephemeral, not requests to replay after recovery
            if self.silenced(SpeechPriority.BACKGROUND):
                return False
            self.speak(text, priority=SpeechPriority.BACKGROUND, app_name=app_name)
            return True

    def finish_current(self) -> None:
        with self._lock:
            if self.current_utterance is not None:
                self.current_utterance.completed = True
                self._completion_changed.notify_all()
            self.current_utterance = None
            self._unsent = None
            self._paused_completion = None

    def wait_for_utterance(self, rec: UtteranceRecord, timeout: float = 0.05) -> Optional[bool]:
        """True when this record finished, False when discarded, None if still pending."""
        def outcome():
            if rec.completed:
                return True
            if (self.current_utterance is rec or any(r is rec for r in self.deferred_queue)
                    or any(r is rec for r in self._typing_held)):
                return None
            return False
        with self._completion_changed:
            result = outcome()
            if result is None:
                self._completion_changed.wait(max(0.0, timeout))
                result = outcome()
            return result

    def cancel_utterance(self, rec: UtteranceRecord) -> None:
        """Cancel this reading only; never interrupt a newer command or another alert."""
        with self._lock:
            if self.current_utterance is rec:
                self._stop_current("reading cancelled")
                self._on_backend_idle()
            else:
                for pending in self.deferred_queue:
                    if pending is rec:
                        self.deferred_queue.remove(pending)
                        pending.status = UtteranceStatus.INTERRUPTED
                        self._completion_changed.notify_all()
                        return
                for pending in self._typing_held:
                    if pending is rec:
                        self._typing_held.remove(pending)
                        pending.status = UtteranceStatus.INTERRUPTED
                        self._completion_changed.notify_all()
                        return

    def stop(self, *, clear_pending: bool = False) -> None:
        # Signal cancellation before waiting for the speech lock.
        worker = self.worker
        stop_generation = worker.cancel() if worker is not None else None
        with self._lock:
            if clear_pending:
                self._discard_deferred(self.deferred_queue, "stop command")
                # Stop speech (Ctrl) also silences notices waiting for a pause, urgent ones included; they stay in
                # the notification history (Kasa+Shift+N).
                for rec in self._typing_held:
                    rec.status = UtteranceStatus.HELD_FOR_REVIEW
                self._typing_held = []
            # If no new speech or replacement driver has appeared, the first
            # cancellation is sufficient. Avoid resetting audio twice.
            already_cancelled = (worker is not None and worker is self.worker
                                 and isinstance(stop_generation, int)
                                 and worker.is_current_event(stop_generation))
            self._stop_current("stop command" if clear_pending else "stop",
                               cancel_worker=not already_cancelled)

    def _rehold_current_notice(self) -> None:
        """Retry interrupted passive speech once after quiet."""
        cur = self.current_utterance
        if cur is None:
            return
        self.continuity.phrase_cut(cur, "typing (notice kept for later)")
        self._paused_completion = None
        self.current_utterance = None
        self._unsent = None
        self.paused = False
        if self.worker is not None:
            self._count("cancels")
            self.worker.cancel()
        if cur.reheld < 1:
            cur.reheld += 1
            self._count("rehold")
            self._hold(cur)  # said again from the start, whole, when you pause
        else:
            # Cut off twice: not restarted again and again (senior review); it stays in the history.
            cur.status = UtteranceStatus.HELD_FOR_REVIEW
            self._count("left to history")
        self._completion_changed.notify_all()

    def stop_for_typing(self, *, resume_pending: bool = False) -> bool:
        """Cancel existing audio and old navigation/reading queued before typing.

        Unlike repeated generic stop(), send only one cancellation and preserve
        queued alerts and background messages. A notification being said, or waiting, is kept whole for when
        you pause typing instead of being cut off. Nothing is sent to the synthesizer when it is already quiet:
        a cancellation for every letter made some voices click and lose the start of the next letter.
        """
        with self._lock:
            self._last_typing = time.perf_counter()
            self._count("keys")
            for rec in [r for r in self.deferred_queue if self._waits_for_keys(r)]:
                self.deferred_queue.remove(rec)
                self._hold(rec)
            cur = self.current_utterance
            if (cur is not None and cur.priority >= SpeechPriority.URGENT_ALERT
                    and not self._waits_for_keys(cur)):
                # An urgent alert finishes; the newest typed letter waits behind it (older ones are dropped, so
                # speech never runs seconds behind your typing).
                self._discard_deferred(source="typing", records=[r for r in self.deferred_queue if r.key_feedback or r.priority in (
                    SpeechPriority.KEYBOARD_NAV, SpeechPriority.CONTINUOUS_READING)])
                self._count("alert kept")
                self._schedule_release()
                return True
            if (cur is not None and cur.priority == SpeechPriority.CONTINUOUS_READING
                    and self.typing_over_reading == "keep"):
                self._count("reading kept")
                self._schedule_release()
                return False  # reading goes on; the letter is not said over it
            stale = [r for r in self.deferred_queue
                     if r.priority in (SpeechPriority.KEYBOARD_NAV, SpeechPriority.CONTINUOUS_READING)]
            self._discard_deferred(stale, "typing")
            cur = self.current_utterance
            if cur is not None and self._waits_for_keys(cur):
                self._rehold_current_notice()
            elif cur is not None or self.paused:
                if cur is not None and not cur.key_feedback:
                    self._count("cut")
                self._count("cancels")
                self._stop_current("typing")
            self._schedule_release()  # also writes the typing report when you pause
            if resume_pending:
                self._on_backend_idle()
            return True

    def _stop_current(self, source: str = "stop", *, cancel_worker: bool = True) -> None:
        """Stop audio and update the active record while holding the speech lock."""
        if self.current_utterance is not None:
            self._cut(self.current_utterance, source)
            self.last_interrupted = self.current_utterance
            self.current_utterance = None
        self._completion_changed.notify_all()
        self.paused = False
        self._unsent = None
        self._paused_completion = None
        if cancel_worker and self.worker is not None:
            self.worker.cancel()

    def drop_stale(self, priority: "SpeechPriority", *, keep_key_feedback: bool = False) -> int:
        """Forget speech still waiting for an item you have already left (Talkative's "cut off stale speech"):
        when focus moves, older waiting readings of the same kind (``priority``, the focus lane) would otherwise
        play after the new item. "Kasa ready", answers to your commands, messages and alerts are kept."""
        with self._lock:
            old = [r for r in self.deferred_queue if r.priority == priority and not r.force
                   and not (keep_key_feedback and r.key_feedback)]
            return self._discard_deferred(old, "focus moved")

    def drop_from(self, app_name: str) -> int:
        """Retire a source in active, queued and typing-held speech, including summaries."""
        def invalidated(rec):
            if rec.summary_members:
                remaining = tuple(m for m in rec.summary_members if m.app_name != app_name)
                return len(rec.summary_members) - len(remaining), remaining
            return (1, ()) if rec.app_name == app_name else (0, ())

        with self._lock:
            count = 0
            old = []
            for rec in list(self.deferred_queue):
                removed, remaining = invalidated(rec)
                count += removed
                if removed:
                    if remaining:
                        self._set_notice_summary(rec, remaining)
                    else:
                        old.append(rec)
            self._discard_deferred(old, "app left")
            for rec in list(self._typing_held):
                removed, remaining = invalidated(rec)
                count += removed
                if removed:
                    if remaining:
                        self._set_notice_summary(rec, remaining)
                    else:
                        self._typing_held.remove(rec)
                        rec.status = UtteranceStatus.HELD_FOR_REVIEW
            speaking = self.current_utterance
            if speaking is not None:
                removed, remaining = invalidated(speaking)
                count += removed
                if removed:
                    self._stop_current("app left")
                    # Already-started audio cannot be edited. Replace only the
                    # still-relevant summary members; unrelated speech survives.
                    if remaining:
                        self._enqueue_deferred(self._new_notice_summary(remaining))
                    self._on_backend_idle()
            if count:
                self._completion_changed.notify_all()
            return count

    def stop_if_older(self, cutoff: float) -> bool:
        """Stop speech that began before ``cutoff`` (time.perf_counter() when a key was pressed), like NVDA: an arrow key
        always silences what was being read, even at the top or bottom where focus cannot move. Speech that
        began after the key (the new item's announcement) is kept."""
        with self._lock:
            for rec in list(self.deferred_queue):
                if self._waits_for_keys(rec) and self._typing_recent(notice=self._ordinary_notice(
                        rec.notice_source, rec.priority, rec.force)):
                    self.deferred_queue.remove(rec)
                    self._hold(rec)
            # An arrow at a boundary is still navigation: old queued focus readings should not
            # reappear after the user has already moved on. Keep alerts and newer focus speech.
            stale = [rec for rec in self.deferred_queue
                     if rec.priority in (SpeechPriority.KEYBOARD_NAV, SpeechPriority.CONTINUOUS_READING)
                     and rec.started < cutoff and not rec.force]
            self._discard_deferred(stale, "navigation key")
            cur = self.current_utterance
            if cur is not None and self._waits_for_keys(cur) and self._typing_recent(notice=self._ordinary_notice(
                    cur.notice_source, cur.priority, cur.force)):
                self._rehold_current_notice()
                cur = None
            if cur is not None and (cur.started >= cutoff or cur.force):
                return False
            # On an idle voice a navigation key needs no driver reset.
            if cur is not None or self.paused or self._unsent is not None:
                self._stop_current("navigation key")
            # Worker cancellation bypasses the idle callback. Retained alerts and
            # newer speech should start now, even if navigation hit a boundary.
            self._on_backend_idle()
            return True

    def pause_or_resume(self) -> str:
        with self._lock:
            if self.current_utterance is None and not self.paused:
                return "Nothing is currently speaking."
            self.paused = not self.paused
            (self.continuity.pause if self.paused else self.continuity.resume)()
            if self.worker is not None:
                (self.worker.pause if self.paused else self.worker.resume)()
            if not self.paused:
                completion, self._paused_completion = self._paused_completion, None
                if completion is not None:
                    worker, generation, record = completion
                    self._on_backend_idle(worker, generation, expected_record=record)
                if self._unsent is not None:
                    self._resume_unsent_locked()
            return "Speech paused." if self.paused else "Speech resumed."

    def repeat_last_spoken(self) -> Optional[UtteranceRecord]:
        last = self.last_spoken
        if last is None:
            return None
        return self.speak(last.original_text, priority=SpeechPriority.DIRECT_REQUEST, app_name=last.app_name)

    def repeat_interrupted(self) -> Optional[UtteranceRecord]:
        last = self.last_interrupted
        if last is None:
            return None
        return self.speak(last.original_text, priority=SpeechPriority.DIRECT_REQUEST, app_name=last.app_name)

    # -------------------------------------------------------------- recovery
    def restart_speech(self) -> str:
        """Restart the chosen voice without holding the speech lock during driver startup."""
        with self._lock:
            self._discard_deferred(self.deferred_queue, "speech restart")
            # Your emergency restart (Kasa+Ctrl+K) starts every recovery schedule afresh.
            self._recovery_backoff.succeeded()
            self._stall_backoff.succeeded()
            self._stall_next = 0.0
            self._fallback_said.clear()
            job = self._prepare_explicit_change_locked(0)
        name = self._finish_explicit_change(job)
        if name is not None:
            self.recovery_events.append(f"Speech restarted on request ({name}).")
        return name or self.backend_name

    def reset_speech(self, preserve_state_cb: Optional[Callable[[], Dict[str, object]]] = None) -> Dict[str, object]:
        """Reset speech engine and audio routing while preserving active task, caret, and draft."""
        preserved = preserve_state_cb() if preserve_state_cb else {}
        with self._lock:
            self._discard_deferred(self.deferred_queue, "speech reset")
            self.active_audio_device = self.fallback_audio_device
            self.studio.select_voice(self.studio.fallback_voice_id)
            self.system_voice_override = None
            job = self._prepare_explicit_change_locked(0)
            next_id = self._next_id
        name = self._finish_explicit_change(job)
        with self._lock:
            if name is not None:
                self.recovery_events.append(f"Speech engine reset ({name}); fallback voice requested.")
                # A confirmation must not interrupt focus requested during driver startup.
                if (self._next_id == next_id and self._recovery_token is None
                        and (name != "none" or not job[1])
                        and not (sys.platform == "win32" and name == "console")):
                    self.speak("Speech reset. Task and cursor preserved.", priority=SpeechPriority.URGENT_ALERT)
            return {
                "status": ("superseded" if name is None else
                           "recovery_pending" if name == "none" and job[1] else "reset_complete"),
                "voice_id": self.studio.active_voice_id,
                "audio_device": self.active_audio_device,
                "preserved_state": preserved,
            }

    def handle_audio_device_drop(self, dropped_device: str) -> str:
        """Recreate audio output on device loss without blocking speech requests."""
        with self._lock:
            self.active_audio_device = self.fallback_audio_device
            self.studio.select_voice(self.studio.fallback_voice_id)
            self.system_voice_override = None
            job = self._prepare_explicit_change_locked(self._backend_index)
        name = self._finish_explicit_change(job)
        with self._lock:
            msg = (f"Audio device '{dropped_device}' disconnected. "
                   f"Requested {self.fallback_audio_device}. "
                   f"Speech backend: {name or 'superseded'}.")
            self.recovery_events.append(msg)
            return msg

    def _begin_recovery_locked(self, reason: str, preserve_current: bool = False):
        if (self._recovery_token is not None or not self._backend_factories
                or time.monotonic() < self._next_recovery_at):
            return None
        now = time.monotonic()
        self._paused_completion = None
        old, self.worker = self.worker, None
        if old is not None:
            old.close()
        if not preserve_current:
            if self.current_utterance is not None:
                self._cut(self.current_utterance, "recovery")
                self.last_interrupted = self.current_utterance
                self.current_utterance = None
                self._completion_changed.notify_all()
            self._unsent = None
            self.paused = False
        self.synth_healthy = True
        self.active_audio_device = self.fallback_audio_device
        hung_index = self._backend_index
        again = (self._last_hang_index == hung_index
                 and now - self._last_hang_at < self.repeat_hang_window_s)
        self._last_hang_index, self._last_hang_at = hung_index, now
        start = (hung_index + 1) % len(self._backend_factories) if again else hung_index
        self._explicit_change = False
        token = self._recovery_token = object()
        return token, tuple(self._backend_factories), start, reason

    def _schedule_recovery_locked(self, reason: str, preserve_current: bool = False) -> None:
        job = self._begin_recovery_locked(reason, preserve_current)
        if job is not None:
            try:
                threading.Thread(target=self._complete_recovery, args=(job,),
                                 name="kasa-speech-recovery", daemon=True).start()
            except Exception as exc:
                # A process under memory/thread pressure must be able to retry, not
                # remain permanently in the recovering state with an orphaned reservation.
                if self._recovery_token is job[0]:
                    self._recovery_token = None
                    self._next_recovery_at = time.monotonic() + 2.0
                self.recovery_events.append(f"Recovery worker could not start: {type(exc).__name__}")

    def _resume_unsent_locked(self) -> None:
        """Recheck current speech policy before playing text held during startup."""
        if self._unsent is not None:
            rec, pitch_delta = self._unsent
            if self.current_utterance is rec:
                if not rec.force and self.silenced(rec.priority):
                    rec.status = UtteranceStatus.SILENCED
                    self._unsent = None
                    self.current_utterance = None
                    self._completion_changed.notify_all()
                    self.paused = False
                    self._on_backend_idle()
                elif not self.paused:
                    rec.spoken_text = self._normalize(rec.original_text, rec.app_name).spoken_text
                    rec.audio_device = self.active_audio_device
                    self.continuity.phrase_started(rec)
                    self._emit(rec, pitch_delta)
            else:
                self._unsent = None
        elif self.current_utterance is None:
            self._on_backend_idle()

    def _complete_recovery(self, job) -> Optional[str]:
        token, factories, start, reason = job
        # Driver startup can take seconds; keyboard/navigation remains free to update the latest
        # pending announcement and Ctrl can discard it while we wait.
        worker, index = self._make_backend(factories, start)
        with self._lock:
            if self._recovery_token is not token:
                if worker is not None:
                    worker.close()
                return None
            self._recovery_token = None
            self._install_backend(worker, index)
            if worker is None:
                self._backend_index = 0
                # Tried again after 5, 15, 30, 60 s, then less often (Batch 3C): never a restart loop.
                self._recovery_backoff.failed()
                self._next_recovery_at = time.monotonic() + self._recovery_backoff.wait()
                self.recovery_events.append(f"No speech backend recovered from '{reason}'; will retry in "
                                            f"{self._recovery_backoff.wait():.0f} s.")
                return None
            self._next_recovery_at = 0.0
            self._recovery_backoff.succeeded()
            if index != self._preferred_index:
                self._left_preferred_at = time.monotonic()
                if worker.backend_name not in self._fallback_said:
                    self._fallback_said.add(worker.backend_name)  # said once, not at every recovery
                    self.fallback_notice = f"Speech switched to {worker.backend_name} while your voice recovers."
            else:
                self._left_preferred_at = None
                self._fallback_said.clear()
            self._resume_unsent_locked()
            msg = f"Recovered from '{reason}' using {self.fallback_audio_device} ({worker.backend_name})."
            self.recovery_events.append(msg)
            return msg

    def recover_audio_or_synth(self, reason: str) -> Optional[str]:
        """Restart the chosen voice first, then fallback if it hangs repeatedly. Preserve its settings."""
        with self._lock:
            job = self._begin_recovery_locked(reason)
        return self._complete_recovery(job) if job is not None else None

    def try_preferred_backend(self) -> Optional[str]:
        """Try the chosen voice while idle without discarding speech requested during its startup."""
        with self._lock:
            if (self._left_preferred_at is None or self._backend_index == self._preferred_index
                    or self._recovery_token is not None or self.current_utterance is not None
                    or self.deferred_queue or self.worker is None):
                return None
            if time.monotonic() - self._left_preferred_at < self.retry_preferred_after_s:
                return None
            self._left_preferred_at = time.monotonic()
            old, factories, index = self.worker, self._backend_factories, self._preferred_index
            factory = factories[index]
        try:
            worker = self._new_backend_worker(factory)
        except Exception as exc:
            self.recovery_events.append(f"Preferred worker could not start: {type(exc).__name__}")
            return None
        if worker is None:
            return None
        if worker.start_error is not None or not worker.is_healthy():
            worker.close()
            return None
        with self._lock:
            if (self.worker is not old or self._backend_factories is not factories
                    or self._recovery_token is not None or self.current_utterance is not None
                    or self.deferred_queue):
                worker.close()
                return None
            self._install_backend(worker, index)
            self._left_preferred_at = None
            old.close()
            msg = f"Back on the chosen voice ({worker.backend_name})."
            self.recovery_events.append(msg)
            return msg

    # --------------------------------------------------------------- settings
    def adjust_rate(self, step: float) -> str:
        """step > 0 faster, < 0 slower; each call moves exactly one SAPI rate step (-10..10)."""
        with self._lock:
            current = self._effective_rate()
            new = max(-10, min(10, current + (1 if step > 0 else -1)))
            self.rate_multiplier = round(3 ** (new / 10.0), 3)
            return f"Rate {(new + 10) * 5} percent." + (" Maximum." if new == 10 else "")

    def select_preset(self, voice_id: str) -> str:
        with self._lock:
            v = self.studio.select_voice(voice_id)
            self.rate_multiplier = None
            self._apply_voice_to_backend()
            return v.display_name

    def cycle_preset(self) -> str:
        with self._lock:
            v = self.studio.cycle_voice(available=self._slot_available)
            self.rate_multiplier = None
            self.system_voice_override = None
            self._apply_voice_to_backend()
            return v.display_name

    def cycle_system_voice(self) -> str:
        """Step through every installed Windows voice, including ones no slot names."""
        with self._lock:
            names = self.installed_voice_names()
            if not names:
                return "No installed voices found."
            try:
                i = names.index(self.system_voice_override) + 1 if self.system_voice_override else 0
            except ValueError:
                i = 0
            self.system_voice_override = names[i % len(names)]
            self._apply_voice_to_backend()
            return f"{self.system_voice_override}. Voice {i % len(names) + 1} of {len(names)}."

    # ---------------------------------------------------------------- history
    def search_history(self, query: str) -> List[UtteranceRecord]:
        q = query.strip().lower()
        items = list(self.history)
        if not q:
            return items
        return [r for r in items if q in r.original_text.lower() or q in r.spoken_text.lower()]

    def review_history(self, step: int) -> str:
        """Step through past utterances (-1 = older, +1 = newer) without adding them to history."""
        with self._lock:
            items = [r for r in self.history if r.status != UtteranceStatus.DEFERRED]
            if not items:
                return "Speech history is empty."
            if self.history_review_index is None:
                self.history_review_index = len(items)
            self.history_review_index = max(0, min(len(items) - 1, self.history_review_index + step))
            rec = items[self.history_review_index]
            pos = self.history_review_index + 1
            text = f"{rec.original_text}. History {pos} of {len(items)}."
            if self.worker is not None:
                self.worker.speak(text, self._effective_rate(), self._effective_pitch())
            return text

    def drain_deferred(self) -> List[UtteranceRecord]:
        with self._lock:
            items = list(self.deferred_queue)
            self.deferred_queue.clear()
            return items
