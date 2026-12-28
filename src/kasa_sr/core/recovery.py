"""Adaptive recovery timing (second senior review, items 5 and 6).

A part of Kasa that failed (the UI Automation helper, a voice) is tried again soon, then less and less often:
5 seconds, 15, 30, 60, then every 60 seconds doubling up to 5 minutes, so a short hiccup is fixed within seconds
and a part that keeps failing never becomes a restart loop. A success resets the schedule. Pure logic.

``Deadlines`` keeps the four time limits apart: how long you wait for an answer before Kasa gives up on it (the
user-facing deadline), how long one accessibility request may take, when a busy worker counts as stuck, and when
the process is restarted."""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable, Optional, Sequence

STEPS = (5.0, 15.0, 30.0, 60.0)
CAP_S = 300.0


class Backoff:
    def __init__(self, steps: Sequence[float] = STEPS, cap: float = CAP_S,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.steps, self.cap, self.clock = tuple(steps), cap, clock
        self.failures = 0
        self.failed_at: Optional[float] = None

    def wait(self) -> float:
        """How long after the last failure the next try is due."""
        if self.failures <= 0:
            return 0.0
        if self.failures <= len(self.steps):
            return self.steps[self.failures - 1]
        # Saturate before exponentiation: a persistently absent device can keep
        # failing for days, and converting an enormous integer to float overflows.
        delay = self.steps[-1]
        remaining = self.failures - len(self.steps)
        while remaining > 0 and 0 < delay < self.cap:
            delay = min(self.cap, delay * 2)
            remaining -= 1
        return min(self.cap, delay)

    def failed(self) -> None:
        self.failures += 1
        self.failed_at = self.clock()

    def due(self) -> bool:
        return self.failed_at is None or self.clock() - self.failed_at >= self.wait()

    def next_in(self) -> float:
        if self.failed_at is None:
            return 0.0
        return max(0.0, self.wait() - (self.clock() - self.failed_at))

    def succeeded(self) -> None:
        self.failures = 0
        self.failed_at = None


@dataclass(frozen=True)
class Deadlines:
    user_response_s: float = 2.5     # an answer later than this is not used: it loses focus and speech permission
    request_s: float = 2.5           # one accessibility request (helper search) may take this long
    worker_stuck_s: float = 8.0      # a worker busy this long with newer requests waiting is stuck
    process_restart_s: float = 12.0  # past the request deadline by this much, the helper process is restarted


DEADLINES = Deadlines()
