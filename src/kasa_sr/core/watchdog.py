"""Small, local watchdog status ledger; fixed component labels, no screen or speech content."""
from __future__ import annotations

from dataclasses import dataclass
import re
import threading
import time


@dataclass(frozen=True)
class CheckStatus:
    state: str
    reason: str
    failures: int
    recoveries: int
    logged_at: float


class WatchdogHealth:
    """Independent checks and rate-limited state transitions, safe to call from worker threads."""
    def __init__(self, log, clock=time.monotonic):
        self.log, self.clock = log, clock
        self._lock = threading.Lock()
        self._checks: dict[str, CheckStatus] = {}
        self._repairs: dict[str, int] = {}
        self._observed: dict[str, float] = {}

    def record(self, component: str, healthy: bool, reason: str = "", *, observed_at=None):
        # Only internal component/reason codes are allowed; never store raw app errors or content.
        if not re.fullmatch(r"[a-z_]{1,40}", component):
            raise ValueError("invalid component")
        if not re.fullmatch(r"[A-Za-z0-9_]{0,60}", reason):
            reason = "unknown"
        state = "ok" if healthy else "failed"
        now = self.clock() if observed_at is None else observed_at
        with self._lock:
            # A timeout snapshot must not overwrite a newer observed recovery.
            if now < self._observed.get(component, float("-inf")):
                return False
            self._observed[component] = now
            old = self._checks.get(component)
            failed = (old.failures if old else 0) + (0 if healthy else 1)
            recovered = bool(old and old.state == "failed" and healthy)
            recoveries = (old.recoveries if old else 0) + int(recovered)
            should_log = (recovered or (not healthy and
                          (not old or old.state != state or reason != old.reason or now - old.logged_at >= 60)))
            self._checks[component] = CheckStatus(state, reason, failed, recoveries,
                                                  now if should_log else old.logged_at if old else now)
        if should_log:
            self._log(f"watchdog component={component} state={'recovered' if recovered else 'failed'} "
                      f"reason={reason or 'none'} failures={failed} recoveries={recoveries}")
        return recovered

    def guard(self, component: str, check):
        """One failed check must not skip the remaining checks on this watchdog tick."""
        try:
            result = check()
        except Exception as exc:
            self.record(component, False, type(exc).__name__)
            return None
        self.record(component, True)
        return result

    def note_repair(self, component: str) -> None:
        """Count a requested/completed repair separately from observed next-check success."""
        if not re.fullmatch(r"[a-z_]{1,40}", component):
            raise ValueError("invalid component")
        with self._lock:
            count = self._repairs.get(component, 0) + 1
            self._repairs[component] = count
        self._log(f"watchdog component={component} repair_actions={count}")

    def _log(self, message):
        try:
            self.log(message)
        except Exception:
            pass  # diagnostic output must not invalidate the check itself

    def snapshot(self):
        with self._lock:
            return dict(self._checks)

    def summary(self) -> str:
        status = self.snapshot()
        if not status:
            return "Kasa watchdog is starting. No checks recorded yet."
        failed = [name.replace("_", " ") + f", {item.reason.replace('_', ' ')}"
                  for name, item in status.items() if item.state == "failed"]
        recoveries = sum(item.recoveries for item in status.values())
        with self._lock:
            repairs = sum(self._repairs.values())
        return (f"Kasa watchdog. {len(status)} checks monitored. "
                + ("Issues: " + "; ".join(failed) + ". " if failed else "No current monitored failures. ")
                + f"{repairs} repair actions and {recoveries} observed check recoveries this session. "
                "Detailed diagnostics are local. Kasa plus Control plus F12 sends a problem report only after confirmation.")


class WatchdogJobs:
    """Independent, persistent watchdog lanes. One in-flight check per component.

    A slow or hung check cannot serialize keyboard/focus/speech recovery behind it.
    A tick neither waits for a worker nor queues another request while it is busy.
    Threads remain idle between checks; shutdown wakes them without joining a hung call.
    """

    def __init__(self, health: WatchdogHealth, max_lanes: int = 12):
        self.health = health
        self.clock = health.clock
        self._max_lanes = max_lanes
        self._lock = threading.Lock()
        self._closed = threading.Event()
        self._lanes = {}

    class Lane:
        def __init__(self):
            self.wake = threading.Event()
            self.check = None
            self.started = None
            self.timed_out = False
            self.finished = False
            self.thread = None

    def schedule(self, name: str, check, timeout_s: float = 5.0) -> bool:
        timeout = False
        failed_start = False
        scheduled = False
        with self._lock:
            if self._closed.is_set():
                return False
            now = self.clock()
            lane = self._lanes.get(name)
            if lane is None:
                if len(self._lanes) >= self._max_lanes:
                    return False
                lane = self.Lane()
                self._lanes[name] = lane
                try:
                    lane.thread = threading.Thread(target=self._run, args=(name, lane),
                                                   name="kasa-watch-" + name, daemon=True)
                    lane.thread.start()
                except Exception:
                    self._lanes.pop(name, None)
                    failed_start = True
            if not failed_start:
                if lane.started is not None:
                    if (not lane.finished and not lane.timed_out
                            and now - lane.started >= timeout_s):
                        lane.timed_out = True
                        timeout = True
                else:
                    lane.check = check
                    lane.started = now
                    lane.timed_out = False
                    lane.finished = False
                    lane.wake.set()
                    scheduled = True
        if failed_start:
            self.health.record(name, False, "worker_start_failed", observed_at=now)
        elif timeout:
            self.health.record(name, False, "check_timed_out", observed_at=now)
        return scheduled

    def _run(self, name, lane):
        while not self._closed.is_set():
            lane.wake.wait()
            with self._lock:
                lane.wake.clear()
                if self._closed.is_set():
                    return
                check, lane.check = lane.check, None
            if check is None:
                continue
            try:
                check()
                healthy, reason = True, ""
            except Exception as exc:
                healthy, reason = False, type(exc).__name__
            # Publish completion before recording health. A slow diagnostic
            # sink must not turn an already-finished check into a timeout.
            # Keep the lane occupied until publication finishes (no backlog).
            with self._lock:
                finished = self.clock()
                lane.finished = True
            if not self._closed.is_set():
                self.health.record(name, healthy, reason, observed_at=finished)
            with self._lock:
                lane.started = None
                lane.timed_out = False
                lane.finished = False

    def close(self) -> None:
        self._closed.set()
        with self._lock:
            for lane in self._lanes.values():
                lane.check = None
                lane.wake.set()
