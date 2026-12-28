"""Audio ducking and sound split: how Kasa sets other programs' volume while it speaks.

Like NVDA, Kasa works through each program's own volume in the Windows volume mixer (one audio session per
program), so it never touches the main volume and never needs special rights:

* Audio ducking lowers every other program while Kasa speaks, then puts each one back. "Always" keeps them low
  while Kasa runs (NVDA's "always duck"; JAWS's "duck always").
* Sound split puts Kasa's speech in one ear and every other program in the other (NVDA's sound split).

The decisions are made here, on plain session objects, so they are tested on any computer. The Windows sessions
come from platform_win/audio_sessions.py.
"""
from __future__ import annotations

import time
from typing import Callable, Dict, Iterable, List, Optional, Protocol, Set, Tuple

DUCK_MODES = ("off", "speech", "always")
DUCK_WORDS = {"off": "Audio ducking off.",
              "speech": "Audio ducking on: other sounds are lowered while Kasa speaks.",
              "always": "Audio ducking always: other sounds stay lowered while Kasa runs."}
SPLIT_MODES = ("off", "speech_left", "speech_right")
SPLIT_WORDS = {"off": "Sound split off: everything in both ears.",
               "speech_left": "Sound split: Kasa on the left, other programs on the right.",
               "speech_right": "Sound split: Kasa on the right, other programs on the left."}
#: (Kasa's left and right, other programs' left and right)
SPLIT_LEVELS = {"off": ((1.0, 1.0), (1.0, 1.0)),
                "speech_left": ((1.0, 0.0), (0.0, 1.0)),
                "speech_right": ((0.0, 1.0), (1.0, 0.0))}

DUCK_LEVEL = 0.25        # other programs at a quarter of their own volume while ducked
RELEASE_S = 0.6          # stay ducked this long after speech stops, so phrases next to each other don't pump
RESCAN_S = 1.0           # look for newly started programs this often while ducked or split


def next_mode(modes: Tuple[str, ...], current: str) -> str:
    return modes[(modes.index(current) + 1) % len(modes)] if current in modes else modes[1]


class Session(Protocol):
    key: str           # stable identity of the session (Windows: its instance identifier)
    pid: int
    system: bool       # Windows' own system sounds

    def get_volume(self) -> float: ...
    def set_volume(self, value: float) -> None: ...
    def channel_count(self) -> int: ...
    def set_channels(self, left: float, right: float) -> None: ...


class AudioMixer:
    """Drive ducking and sound split from a single thread: call tick() often with whether Kasa is speaking."""

    def __init__(self, sessions: Callable[[], Iterable[Session]], own_pids: Callable[[], Set[int]],
                 clock: Callable[[], float] = time.monotonic, duck_level: float = DUCK_LEVEL) -> None:
        self._sessions = sessions
        self._own_pids = own_pids
        self._clock = clock
        self.duck_level = duck_level
        self.duck_mode = "off"
        self.split_mode = "off"
        self._ducked = False
        self._last_speech = -1e9
        self._last_scan = -1e9
        self._scan_failed = False
        self._saved: Dict[str, Tuple[float, float]] = {}    # key -> (own volume, the ducked value we set)
        self._split_applied: Dict[str, str] = {}             # key -> split mode applied to it

    # ------------------------------------------------------------------ settings
    def set_duck_mode(self, mode: str) -> None:
        self.duck_mode = mode if mode in DUCK_MODES else "off"
        self._last_scan = -1e9

    def set_split_mode(self, mode: str) -> None:
        self.split_mode = mode if mode in SPLIT_MODES else "off"
        self._last_scan = -1e9

    @property
    def ducked(self) -> bool:
        return self._ducked

    # ------------------------------------------------------------------ the loop
    def tick(self, speaking: bool) -> None:
        now = self._clock()
        if speaking:
            self._last_speech = now
        want = self.duck_mode == "always" or (self.duck_mode == "speech" and now - self._last_speech < RELEASE_S)
        changed = want != self._ducked
        split_pending = any(m != self.split_mode for m in self._split_applied.values()) or (
            self.split_mode != "off" and not self._split_applied)
        active = want or self.split_mode != "off"
        due = now - self._last_scan >= RESCAN_S
        # A setting change or a normal speech transition is immediate. A failed scan,
        # empty device list, or unsuccessful channel update must not spin at 10 Hz.
        if not ((changed and not self._scan_failed)
                or (due and (changed or split_pending or active or self._saved))):
            return
        self._last_scan = now
        sessions = self._safe_sessions()
        self._scan_failed = sessions is None
        if sessions is None:
            return  # enumeration failure is not proof that a session closed
        own = self._own_pids()
        if want:
            self._duck(sessions, own)
        elif self._ducked or self._saved:
            self._restore(sessions)
        self._ducked = want
        self._split(sessions, own)

    def close(self) -> None:
        """Put every program back as it was: Kasa is closing."""
        sessions = self._safe_sessions()
        if sessions is None:
            return
        self._restore(sessions)
        self._ducked = False
        mode, self.split_mode = self.split_mode, "off"
        self._split(sessions, self._own_pids())
        self.split_mode = mode

    # ------------------------------------------------------------------ work
    def _safe_sessions(self) -> Optional[List[Session]]:
        try:
            return list(self._sessions())
        except Exception:
            return None

    @staticmethod
    def _call(fn, *args):
        try:
            return fn(*args)
        except Exception:
            return None

    @staticmethod
    def _set(fn, *args) -> bool:
        try:
            return fn(*args) is not False
        except Exception:
            return False

    def _duck(self, sessions: List[Session], own: Set[int]) -> None:
        live = set()
        for s in sessions:
            if s.pid in own or s.system or not s.pid or getattr(s, "live_mix", False):
                continue
            live.add(s.key)
            if s.key in self._saved:
                continue  # already lowered by us
            volume = self._call(s.get_volume)
            if volume is None:
                continue
            ducked = round(volume * self.duck_level, 4)
            if self._set(s.set_volume, ducked):
                self._saved[s.key] = (volume, ducked)
        for key in [k for k in self._saved if k not in live]:
            del self._saved[key]  # that program has closed

    def _restore(self, sessions: List[Session]) -> None:
        by_key = {s.key: s for s in sessions}
        for key, (volume, ducked) in list(self._saved.items()):
            s = by_key.get(key)
            if s is not None:
                now = self._call(s.get_volume)
                # Only put it back if nobody changed it meanwhile: your own change in the mixer wins.
                if now is None:
                    continue  # temporary read failure: retry rather than forget the original volume
                if abs(now - ducked) < 0.02 and not self._set(s.set_volume, volume):
                    continue  # volume restore failed; keep the original for the next rescan
            del self._saved[key]

    def _split(self, sessions: List[Session], own: Set[int]) -> None:
        mine, theirs = SPLIT_LEVELS[self.split_mode]
        live = set()
        for s in sessions:
            if s.system or not s.pid or getattr(s, "live_mix", False):
                continue
            live.add(s.key)
            if self._split_applied.get(s.key, "off") == self.split_mode:
                continue
            if (self._call(s.channel_count) or 0) < 2:
                continue  # a mono stream has no ears to choose
            left, right = mine if s.pid in own else theirs
            if self._set(s.set_channels, left, right):
                self._split_applied[s.key] = self.split_mode
        for key in [k for k in self._split_applied if k not in live]:
            del self._split_applied[key]
        if self.split_mode == "off":
            self._split_applied = {k: m for k, m in self._split_applied.items() if m != "off"}
