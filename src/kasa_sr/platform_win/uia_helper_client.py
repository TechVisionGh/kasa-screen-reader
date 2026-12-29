"""Kasa's side of the UI Automation helper (uia_helper.py): starts it once, sends requests without waiting,
delivers answers to callbacks, checks the helper is alive, and restarts it when it is not.

Requests use a bounded writer queue; a blocked pipe cannot stall callers. Answers arrive on a reader thread.

Safeguards (senior engineering decision 1):
* one helper, kept running; a request id on every message; a deadline on every search
* stale answers dropped: a newer search cancels the older one, and the caller checks its own token too
* a heartbeat every 2 seconds; no answer to pings for 4 seconds, or a search 12 seconds past its deadline, ends the
  helper (pings are answered even while WhatsApp keeps a search waiting, so a slow search alone is not a hang)
* at most 3 restarts in 10 minutes, then the helper stays off and Kasa uses its own bounded search
* round-trip time of pings is measured, so the cost of the extra process is known (``stats``)
"""
from __future__ import annotations

import itertools
import json
import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

PING_EVERY_S = 2.0
PING_LIMIT_S = 4.0
DEADLINE_SLACK_S = 12.0  # kept as a last resort; the worker check below acts first
#: The search worker is judged separately from the process (senior review, concern C): when one search has kept the
#: worker busy this long AND a newer request is waiting behind it, the helper is replaced. Measured on the owner's
#: computer, 26 December: WhatsApp kept single searches waiting 5 to 6 s, then answered; 8 s is past that.
WORKER_STUCK_S = 8.0
OUTBOX_SIZE = 64
MAX_RESTARTS = 3
RESTART_WINDOW_S = 600.0


def helper_command(executable: str = sys.executable, frozen: bool = bool(getattr(sys, "frozen", False))) -> List[str]:
    """How to start the helper: the console build beside Kasa when frozen, else this Python."""
    if frozen:
        here = Path(executable).parent
        console = here / "KasaConsole.exe"
        return [str(console if console.exists() else Path(executable)), "--uia-helper"]
    return [executable, "-m", "kasa_sr.platform_win.uia_helper"]


class UiaHelperClient:
    def __init__(self, log: Callable[[str], None] = lambda message: None,
                 spawn: Optional[Callable[[], "subprocess.Popen"]] = None,
                 clock: Callable[[], float] = time.perf_counter) -> None:
        # perf_counter: Windows' monotonic clock ticks in 16 ms steps, so every round trip read 0 or 16 ms.
        self.log = log
        self._spawn = spawn or self._default_spawn
        self._clock = clock
        self._lock = threading.Lock()
        self._proc = None
        self._ids = itertools.count(1)
        self._pending: Dict[int, Tuple[float, float, Callable[[dict], None]]] = {}  # id -> (sent, deadline, cb)
        self._restarts: List[float] = []
        self.disabled = False
        self.ready = threading.Event()
        self._last_pong = 0.0
        self._ping_sent: Dict[int, float] = {}
        self.round_trips_ms: List[float] = []
        #: How long each answered request waited (queued behind another, or in the pipes) beyond its own work:
        #: round trip minus the helper's own search time (second senior review, item 6).
        self.waits_ms: List[float] = []
        self.blocked_waits = 0  # requests that waited more than 250 ms behind a busy one
        # Queue health (third senior review): a healthy pipe must not hide a blocked worker.
        self.expired = 0       # answered "too slow" to you: past the deadline
        self.cancelled = 0     # superseded by a newer press
        self.max_queue = 0     # most requests waiting at once
        self.max_pending_age_ms = 0.0
        self._stop = threading.Event()
        self._monitor: Optional[threading.Thread] = None
        # Everything to the helper goes through this queue and one writer thread (concern D): a helper that stops
        # reading its pipe can block only that thread, never the caller (the keyboard, focus or speech threads).
        self._outboxes: Dict[int, "queue.Queue"] = {}
        self.worker_busy_ms = 0
        self.worker_busy_id = None
        self.queued = 0

    # ------------------------------------------------------------------ process
    @staticmethod
    def _default_spawn():  # pragma: no cover - Windows only
        flags = 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        # Its errors go to uia_helper_errors.txt in Kasa's settings folder (the helper writes them itself), so a
        # helper that closes is never a mystery again.
        return subprocess.Popen(helper_command(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, creationflags=flags, env=env, bufsize=1,
                                encoding="utf-8", text=True)

    def start(self) -> bool:
        with self._lock:
            if self.disabled or self._stop.is_set():
                return False
            if self._proc is not None:
                # The monitor owns the recovery of a dead process and its pending requests.
                return self._proc.poll() is None
            try:
                proc = self._spawn()
            except Exception as exc:
                self.log(f"uia helper: could not start ({type(exc).__name__}); Kasa searches by itself")
                self.disabled = True
                return False
            self.ready.clear()
            self._last_pong = self._started_at = self._clock()
            self._ping_sent.clear()
            self.worker_busy_ms, self.worker_busy_id, self.queued = 0, None, 0
            outbox: "queue.Queue" = queue.Queue(maxsize=OUTBOX_SIZE)
            self._outboxes = {} if getattr(proc, "direct_writes", False) else {id(proc): outbox}
            self._proc = proc
            # Publish the process and its writer together. No production caller may write a pipe directly.
            threading.Thread(target=self._read, args=(proc,), name="kasa-uia-helper-read", daemon=True).start()
            if not getattr(proc, "direct_writes", False):
                threading.Thread(target=self._send_loop, args=(proc, outbox), name="kasa-uia-helper-write",
                                 daemon=True).start()
            if self._monitor is None or not self._monitor.is_alive():
                self._monitor = threading.Thread(target=self._watch, name="kasa-uia-helper-watch", daemon=True)
                self._monitor.start()
        return True

    def close(self) -> None:
        self._stop.set()
        with self._lock:
            proc, self._proc = self._proc, None
            self._pending.clear()
            self._outboxes.clear()
            self._ping_sent.clear()
            self.ready.clear()
        if proc is not None:
            # A graceful pipe write can block indefinitely when the child stops reading.
            # Terminating this disposable helper needs no cooperation from its worker.
            try:
                proc.kill()
            except Exception:
                pass

    def _restart(self, why: str, expected_proc=None) -> None:
        now = self._clock()
        with self._lock:
            proc = self._proc
            if proc is None or self._stop.is_set() or (expected_proc is not None and proc is not expected_proc):
                return
            code = proc.poll()
            self._proc = None
            self.ready.clear()
            self._outboxes.clear()
            self._ping_sent.clear()
            failed = list(self._pending.values())
            self._pending.clear()
            self._restarts = [t for t in self._restarts if now - t < RESTART_WINDOW_S] + [now]
            give_up = len(self._restarts) > MAX_RESTARTS
            if give_up:
                self.disabled = True
        if code is not None:
            why += f" (exit code {code}; details in uia_helper_errors.txt)"
        try:
            proc.kill()
        except Exception:
            pass
        for _, _, callback in failed:
            if not self._stop.is_set():
                self._deliver(callback, {"ok": False, "error": "helper restarted"})
        if give_up:
            self.log(f"uia helper: {why}; restarted {MAX_RESTARTS} times in 10 minutes, so it stays off and Kasa "
                     "searches by itself (with its time limit)")
            return
        self.log(f"uia helper: {why}; starting a new one")
        self.start()

    # ------------------------------------------------------------------ messages
    def request(self, op: str, payload: dict, callback: Callable[[dict], None], deadline_s: float = 2.5) -> Optional[int]:
        """Send without waiting. ``callback`` gets the answer (or {"ok": False, ...}) on a helper thread.
        None when the helper is off: the caller then does the work itself."""
        if self.disabled or not self.start():
            return None
        rid = next(self._ids)
        message = {"id": rid, "op": op, "deadline_ms": int(deadline_s * 1000), **payload}
        now = self._clock()
        with self._lock:
            proc = self._proc
            if proc is None or self._stop.is_set() or len(self._pending) >= OUTBOX_SIZE:
                return None
            # A newer search makes the older ones stale: they are answered "superseded" by the helper.
            self._pending[rid] = (now, now + deadline_s, callback)
            self.max_queue = max(self.max_queue, len(self._pending))
        if not self._write(proc, message):
            with self._lock:
                self._pending.pop(rid, None)
            self._restart("could not send a request", proc)
            return None
        return rid

    def cancel(self, rid: Optional[int]) -> None:
        if rid is None:
            return
        with self._lock:
            self.cancelled += 1
            proc = self._proc
            # Superseded requests have no permission to call back.
            self._pending.pop(rid, None)
        self._write(proc, {"id": 0, "op": "cancel", "target": rid})

    def _write(self, proc, message: dict) -> bool:
        """Queue a message for the writer thread: never blocks. False when the helper is gone or not reading (its
        queue is full), so the caller does not wait for it."""
        if proc is None:
            return False
        with self._lock:
            if self._stop.is_set() or self._proc is not proc:
                return False
            outbox = self._outboxes.get(id(proc))
        if outbox is None:
            return self.write_now(proc, message) if getattr(proc, "direct_writes", False) else False
        try:
            outbox.put_nowait(json.dumps(message, ensure_ascii=False) + "\n")
            return True
        except queue.Full:
            return False

    def _send_loop(self, proc, outbox) -> None:
        """The one thread that writes to this helper's pipe. If the helper stops reading, only this thread waits."""
        while not self._stop.is_set() and self._proc is proc:
            try:
                line = outbox.get(timeout=1.0)
            except queue.Empty:
                if proc.poll() is not None or self._proc is not proc:
                    return
                continue
            if self._stop.is_set() or self._proc is not proc:
                return
            try:
                proc.stdin.write(line)
                proc.stdin.flush()
            except Exception:
                return

    def write_now(self, proc, message: dict) -> bool:
        """Tests: write straight away (as the writer thread would)."""
        try:
            proc.stdin.write(json.dumps(message, ensure_ascii=False) + "\n")
            proc.stdin.flush()
            return True
        except Exception:
            return False

    def _read(self, proc) -> None:
        try:
            for line in proc.stdout:
                try:
                    answer = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(answer, dict):
                    continue  # one malformed helper line must not disable the pipe reader
                try:
                    self._on_answer(answer, proc)
                except (TypeError, ValueError, OverflowError):
                    continue
        except Exception:
            pass

    def _on_answer(self, answer: dict, proc=None) -> None:
        rid = answer.get("id")
        now = self._clock()
        with self._lock:
            # A buffered ready/pong/result from a retired process must not alter the replacement.
            if self._stop.is_set() or (proc is not None and proc is not self._proc):
                return
            if answer.get("ready"):
                self.ready.set()
                self._last_pong = now
                self.log("uia helper: ready")
                return
            if rid == 0 and not answer.get("ok"):
                self.log("uia helper: could not start its UI Automation")
                return
            if answer.get("pong"):
                sent = self._ping_sent.pop(rid, None)
                self._last_pong = now
                self.worker_busy_ms = int(answer.get("busy_ms") or 0)
                self.worker_busy_id = answer.get("busy_id")
                self.queued = int(answer.get("queued") or 0)
                if sent is not None:
                    self.round_trips_ms.append((now - sent) * 1000)
                    del self.round_trips_ms[:-200]
                return
            entry = self._pending.pop(rid, None)
            if entry is None:
                return
            if now > entry[1]:
                self.expired += 1
                self.max_pending_age_ms = max(self.max_pending_age_ms, (now - entry[0]) * 1000)
                answer = {"ok": True, "moved": False, "reason": "too slow"}
            else:
                work = answer.get("ms")
                if isinstance(work, (int, float)):
                    waited = max(0.0, (now - entry[0]) * 1000 - work)
                    self.waits_ms.append(waited)
                    del self.waits_ms[:-200]
                    if waited > 250:
                        self.blocked_waits += 1
        if not self._stop.is_set():
            self._deliver(entry[2], answer)

    def revive(self) -> None:
        """Try once more after a rest (Kasa's adaptive recovery, or your command Kasa+Ctrl+Alt+H). One failure
        turns it off again at once, so retries are paced by Kasa's schedule, never a restart loop."""
        now = self._clock()
        with self._lock:
            self.disabled = False
            self._restarts = [now] * MAX_RESTARTS
            self._stop.clear()
            if self._monitor is not None and not self._monitor.is_alive():
                self._monitor = None

    @staticmethod
    def _deliver(callback, answer: dict) -> None:
        try:
            callback(answer)
        except Exception:
            pass

    # ------------------------------------------------------------------ heartbeat
    def check(self) -> None:
        """One heartbeat step (the watch thread calls it every 2 s; tests call it directly)."""
        now = self._clock()
        with self._lock:
            proc = self._proc
            if proc is None or self._stop.is_set():
                return
            overdue = any(now > deadline + DEADLINE_SLACK_S for _, deadline, _ in self._pending.values())
            # Check the busy worker before expiring callers; otherwise every waiting request can
            # disappear and a permanently stuck worker appears healthy because its pipe still answers.
            stuck = (self.worker_busy_ms > WORKER_STUCK_S * 1000 and self.worker_busy_id is not None
                     and any(rid > self.worker_busy_id for rid in self._pending))
            # Also recover a permanently stuck worker when the user has stopped pressing keys.
            # Give isolated searches more time than the interactive deadline before doing so.
            wedged = self.worker_busy_ms > (WORKER_STUCK_S + DEADLINE_SLACK_S) * 1000
            silent = now - self._last_pong > PING_LIMIT_S and self.ready.is_set()
            unready = not self.ready.is_set() and now - getattr(self, "_started_at", now) > 20.0
        reason = None
        if proc.poll() is not None:
            reason = "the helper closed"
        elif overdue:
            reason = f"a search ran {DEADLINE_SLACK_S:.0f} s past its time limit"
        elif silent:
            reason = f"no answer for {PING_LIMIT_S:.0f} s"
        elif stuck or wedged:
            reason = f"its search worker was stuck {WORKER_STUCK_S:.0f} s with newer requests waiting" if stuck else "its search worker stopped making progress"
        elif unready:
            reason = "it did not get ready in 20 s"
        if reason:
            self._restart(reason, proc)
            return
        with self._lock:
            if self._proc is not proc or self._stop.is_set():
                return
            late = [rid for rid, (_, deadline, _) in self._pending.items() if now > deadline + 1.0]
            expired = [self._pending.pop(rid) for rid in late]
            for entry in expired:
                self.expired += 1
                self.max_pending_age_ms = max(self.max_pending_age_ms, (now - entry[0]) * 1000)
            rid = next(self._ids)
            self._pings = getattr(self, "_pings", 0) + 1
            self._ping_sent[rid] = now
            if len(self._ping_sent) > 20:
                for old in sorted(self._ping_sent)[:-20]:
                    self._ping_sent.pop(old, None)
        for entry in expired:
            if not self._stop.is_set():
                self._deliver(entry[2], {"ok": True, "moved": False, "reason": "too slow"})
        if self._pings % 150 == 0:
            self.log(self.stats())
        self._write(proc, {"id": rid, "op": "ping"})

    def _watch(self) -> None:
        while not self._stop.wait(PING_EVERY_S):
            if self.disabled:
                return
            try:
                self.check()
            except Exception:
                pass

    def stats(self) -> str:
        trips = sorted(self.round_trips_ms)
        if not trips:
            return "uia helper: no round trips yet"
        pick = lambda q: trips[min(len(trips) - 1, int(q * len(trips)))]
        text = (f"uia helper round trip: median {pick(0.5):.1f} ms, 95th {pick(0.95):.1f} ms, "
                f"99th {pick(0.99):.1f} ms over {len(trips)} pings; restarts {len(self._restarts)}")
        waits = sorted(self.waits_ms)
        if waits:
            at = lambda q: waits[min(len(waits) - 1, int(q * len(waits)))]
            text += (f"; requests waited median {at(0.5):.0f} ms, 99th {at(0.99):.0f} ms, max {waits[-1]:.0f} ms, "
                     f"{self.blocked_waits} behind a busy one")
        text += (f"; queue: most waiting {self.max_queue}, expired {self.expired}, cancelled {self.cancelled}, "
                 f"oldest expired {self.max_pending_age_ms:.0f} ms, worker busy now {self.worker_busy_ms or 0:.0f} ms")
        return text
