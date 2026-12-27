"""Speech continuity and health (second senior review, Batch 3A and 3C). Pure logic, no text is ever kept.

**Continuity (3A).** Every phrase is followed from request to first audio buffer to completion, and every phrase
that stops early is attributed to what stopped it: a newer announcement (by kind), typing, a navigation key, your
stop command, a time-out, a recovery. Phrases dropped from the queue before they were heard are counted apart.
Eloquence also reports *underruns*: the sound card ran out of audio while Eloquence was still producing it, which
is heard as a break in the middle of a phrase. Kasa logs a "speech continuity" line every 200 phrases with counts
and timings only. This is what tells a clipped start or a break apart: a cut has a named cause, an underrun is the
audio pipeline, and a long request-to-first-buffer after quiet is the device waking up.

First buffer is not audible onset: it is when the first audio reached the sound card's queue. The card's own
latency (usually 20 to 60 ms, more for Bluetooth) comes after it; measuring that needs a loopback recording.

**Health (3C).** ``speech_state`` names what speech is doing: idle, processing (asked, no audio yet), playing,
interrupted (paused), stalled (asked long ago, a voice that reports audio has produced none), device failure, or
crashed worker. Silence is not failure: idle with nothing to say is healthy."""
from __future__ import annotations

import time
from collections import Counter
from enum import Enum
from typing import Callable, List, Optional

REPORT_EVERY = 200
STALL_S = 4.0         # asked this long ago, no first buffer from a voice that reports one: stalled
QUIET_S = 20.0        # a phrase after this much quiet is counted apart (devices that sleep)


class SpeechState(str, Enum):
    IDLE = "idle"
    PROCESSING = "processing"
    PLAYING = "playing"
    INTERRUPTED = "interrupted"
    STALLED = "stalled"
    DEVICE_FAILURE = "device failure"
    CRASHED = "crashed worker"


#: The third senior review's nine classes of interruption.
CLASSES = ("user cancellation", "typing", "navigation", "notification", "synthesizer failure",
           "audio device failure", "buffer underrun", "recovery", "unknown")


def interruption_class(source: str) -> str:
    s = (source or "").casefold()
    if s.startswith("typing"):
        return "typing"
    if s in ("stop", "stop command", "reading cancelled", "voice change", "speech restart", "speech reset"):
        return "user cancellation"
    if s in ("navigation key", "newer keyboard nav", "focus moved", "app left", "newer continuous reading"):
        return "navigation"
    if s in ("newer background", "newer urgent alert"):
        return "notification"
    if s in ("newer direct request",):
        return "user cancellation"  # a command you gave (repeat, time, status) replaces what was said
    if s in ("timed out", "no voice"):
        return "synthesizer failure"
    if s.startswith("device"):
        return "audio device failure"
    if s.startswith("recovery"):
        return "recovery"
    return "unknown"


def _spread(values: List[float]) -> str:
    values = sorted(values)
    pick = lambda q: values[min(len(values) - 1, int(q * len(values)))] * 1000
    return f"median {pick(0.5):.0f} ms, 95th {pick(0.95):.0f} ms, 99th {pick(0.99):.0f} ms"


class Continuity:
    def __init__(self, clock: Callable[[], float] = time.perf_counter) -> None:
        self.clock = clock
        self.reset()

    def reset(self) -> None:
        self.started = 0
        self.completed = 0
        self.cut: Counter = Counter()
        self.dropped: Counter = Counter()
        self.underruns = 0
        self.underrun_phrases = 0
        self.first_buffer: List[float] = []
        self.first_buffer_after_quiet: List[float] = []
        self.stalls = 0
        self._current = None
        self._asked_at: Optional[float] = None
        self._paused_at: Optional[float] = None
        self._onset_seen = False
        self._underrun_in_phrase = False
        self._quiet_since: Optional[float] = None
        self._after_quiet = False

    # ------------------------------------------------------------- events
    def phrase_started(self, token) -> None:
        now = self.clock()
        self._finish_phrase()
        self.started += 1
        self._after_quiet = self._quiet_since is not None and now - self._quiet_since >= QUIET_S
        self._current, self._asked_at, self._onset_seen = token, now, False
        self._paused_at = None
        self._underrun_in_phrase = False

    def first_audio(self, at: Optional[float] = None) -> None:
        if self._current is None or self._onset_seen or self._asked_at is None:
            return
        self._onset_seen = True
        onset = at if at is not None else self.clock()
        took = max(0.0, min(onset, self._paused_at if self._paused_at is not None else onset) - self._asked_at)
        if took < 10:
            (self.first_buffer_after_quiet if self._after_quiet else self.first_buffer).append(took)
            del self.first_buffer[:-2000]

    def underrun(self) -> None:
        self.underruns += 1
        if not self._underrun_in_phrase:
            self._underrun_in_phrase = True
            self.underrun_phrases += 1

    def phrase_completed(self, token) -> None:
        if token is self._current:
            self.completed += 1
            self._end()

    def phrase_cut(self, token, source: str) -> None:
        if token is not None and token is self._current:
            self.cut[source or "unknown"] += 1
            self._end()

    def phrases_dropped(self, n: int, source: str) -> None:
        if n > 0:
            self.dropped[source or "unknown"] += n

    def stalled(self) -> None:
        self.stalls += 1

    def _end(self) -> None:
        self._current = None
        self._asked_at = None
        self._paused_at = None
        self._quiet_since = self.clock()

    def _finish_phrase(self) -> None:
        if self._current is not None:
            self.cut["replaced"] += 1  # a new phrase began without the old one being marked: counted, never lost
            self._end()

    # ------------------------------------------------------------- state
    def pause(self) -> None:
        if self._current is not None and self._paused_at is None:
            self._paused_at = self.clock()

    def resume(self) -> None:
        if self._paused_at is not None:
            if self._asked_at is not None and not self._onset_seen:
                self._asked_at += max(0.0, self.clock() - self._paused_at)
            self._paused_at = None

    def waiting_for_audio(self) -> Optional[float]:
        """Seconds since the current phrase was asked for, while no audio has come yet; else None."""
        if self._current is None or self._onset_seen or self._asked_at is None:
            return None
        return max(0.0, (self._paused_at if self._paused_at is not None else self.clock()) - self._asked_at)

    def playing(self) -> bool:
        return self._current is not None and self._onset_seen

    def report_due(self) -> bool:
        return self.started >= REPORT_EVERY

    def report(self) -> str:
        cut = ", ".join(f"{name} {n}" for name, n in self.cut.most_common()) or "none"
        dropped = ", ".join(f"{name} {n}" for name, n in self.dropped.most_common()) or "none"
        classes = Counter()
        for name, n in self.cut.items():
            classes[interruption_class(name)] += n
        if self.underrun_phrases:
            classes["buffer underrun"] += self.underrun_phrases
        by_class = ", ".join(f"{c} {classes[c]}" for c in CLASSES if classes[c]) or "none"
        line = (f"speech continuity: {self.started} phrases, {self.completed} finished; interruptions by class: "
                f"{by_class}; stopped early by: {cut}; "
                f"dropped before heard: {dropped}; underruns {self.underruns} in {self.underrun_phrases} phrases; "
                f"stalls {self.stalls}")
        if self.first_buffer:
            line += f"; request to first buffer {_spread(self.first_buffer)}"
        if self.first_buffer_after_quiet:
            line += f"; after {QUIET_S:.0f}+ s quiet {_spread(self.first_buffer_after_quiet)}"
        return line

    def take_report(self) -> str:
        line = self.report()
        current = (self._current, self._asked_at, self._onset_seen, self._quiet_since,
                   self._paused_at, self._after_quiet, self._underrun_in_phrase)
        self.reset()
        (self._current, self._asked_at, self._onset_seen, self._quiet_since,
         self._paused_at, self._after_quiet, self._underrun_in_phrase) = current
        return line


def speech_state(engine, continuity: Continuity) -> SpeechState:
    """What speech is doing now (Speech Health Monitor)."""
    worker = getattr(engine, "worker", None)
    if worker is None:
        return SpeechState.CRASHED if getattr(engine, "_backend_factories", None) else SpeechState.IDLE
    thread = getattr(worker, "_thread", None)
    if getattr(worker, "start_error", None) or (thread is not None and not thread.is_alive()):
        return SpeechState.CRASHED
    backend = getattr(worker, "backend", None)
    if getattr(backend, "device_error", None):
        return SpeechState.DEVICE_FAILURE
    if getattr(engine, "paused", False):
        return SpeechState.INTERRUPTED
    if getattr(engine, "current_utterance", None) is None:
        return SpeechState.IDLE
    waited = continuity.waiting_for_audio()
    if waited is not None:
        build = getattr(backend, "build_seconds_per_char", 0.0)
        build = float(build) if isinstance(build, (int, float)) else 0.0
        letters = len(getattr(engine.current_utterance, "spoken_text", "") or "")
        if waited > STALL_S + letters * build and getattr(backend, "reports_first_audio", False) is True:
            return SpeechState.STALLED
        return SpeechState.PROCESSING
    return SpeechState.PLAYING if continuity.playing() else SpeechState.PROCESSING

