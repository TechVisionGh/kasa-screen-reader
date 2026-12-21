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

    def record(self, component: str, healthy: bool, reason: str = ""):
        # Only internal component/reason codes are allowed; never store raw app errors or content.
        if not re.fullmatch(r"[a-z_]{1,40}", component):
            raise ValueError("invalid component")
        if not re.fullmatch(r"[A-Za-z0-9_]{0,60}", reason):
            reason = "unknown"
        state = "ok" if healthy else "failed"
        now = self.clock()
        with self._lock:
            old = self._checks.get(component)
            failed = (old.failures if old else 0) + (0 if healthy else 1)
            recovered = bool(old and old.state == "failed" and healthy)
            recoveries = (old.recoveries if old else 0) + int(recovered)
            should_log = (recovered or (not healthy and
                          (not old or old.state != state or reason != old.reason or now - old.logged_at >= 60)))
            self._checks[component] = CheckStatus(state, reason, failed, recoveries,
                                                  now if should_log else old.logged_at if old else now)
        if should_log:
            self.log(f"watchdog component={component} state={'recovered' if recovered else 'failed'} "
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
        self.log(f"watchdog component={component} repair_actions={count}")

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
