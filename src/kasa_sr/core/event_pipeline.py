"""Bounded, isolated accessibility event pipeline with coalescing and stale-focus protection."""

from __future__ import annotations

import concurrent.futures
import time
import threading
from collections import OrderedDict, deque
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Deque, Optional

from .models import AccessibleNode


class EventType(str, Enum):
    FOCUS_CHANGED = "focus_changed"
    VALUE_CHANGED = "value_changed"
    STATE_CHANGED = "state_changed"
    ALERT = "alert"
    LIVE_REGION = "live_region"
    DOCUMENT_LOADED = "document_loaded"
    TERMINAL_OUTPUT = "terminal_output"


@dataclass
class AccessibilityEvent:
    event_type: EventType
    node: AccessibleNode
    timestamp: float = field(default_factory=time.monotonic)
    sequence_id: int = 0
    dedup_key: Optional[str] = None
    is_meaningful_repeat: bool = False


class EventPipeline:
    """
    Isolates slow accessibility providers from keyboard & speech:
    - Bounded queue (drops oldest low-priority obsolete events when flooded)
    - Coalesces rapid duplicate events within `coalesce_window_s`
    - Retains meaningful repeated alerts and distinct items with identical text (by runtime_id/sequence)
    - Cancels/ignores stale focus events when a newer focus event has already arrived
    - Runs slow provider queries in an isolated worker pool with timeout
    """

    def __init__(
        self,
        max_queue_size: int = 256,
        coalesce_window_s: float = 0.05,
        provider_timeout_s: float = 0.25,
    ) -> None:
        if max_queue_size < 1:
            raise ValueError("max_queue_size must be positive")
        self._lock = threading.Lock()
        self._provider_slots = threading.BoundedSemaphore(2)
        self._closed = False
        self.max_queue_size = max_queue_size
        self.coalesce_window_s = coalesce_window_s
        self.provider_timeout_s = provider_timeout_s
        self._queue: Deque[AccessibilityEvent] = deque()
        self._last_seen: OrderedDict[object, float] = OrderedDict()
        self._last_focus: Optional[tuple[object, float]] = None
        self._latest_focus_seq: int = 0
        self._next_seq: int = 1
        self._executor = concurrent.futures.ThreadPoolExecutor(
            max_workers=2, thread_name_prefix="kasa-a11y-provider"
        )
        self.dropped_count: int = 0
        self.coalesced_count: int = 0
        self.stale_discarded_count: int = 0
        self.provider_timeouts: int = 0

    def enqueue(self, event: AccessibilityEvent) -> bool:
        with self._lock:
            if self._closed:
                return False
            return self._enqueue_locked(event)

    def _enqueue_locked(self, event: AccessibilityEvent) -> bool:
        event.sequence_id = self._next_seq
        self._next_seq += 1

        node = event.node
        key = event.dedup_key or (
            event.event_type, node.runtime_id, node.app_name, node.window_title,
            node.role, node.states, node.name, None if node.is_protected else node.value,
        )
        focus = event.event_type == EventType.FOCUS_CHANGED
        if focus:
            previous = self._last_focus
            last_ts = previous[1] if previous and previous[0] == key else None
        else:
            last_ts = self._last_seen.get(key)
        if (not event.is_meaningful_repeat and last_ts is not None
                and 0 <= event.timestamp - last_ts < self.coalesce_window_s):
            self.coalesced_count += 1
            return False

        # Preserve current focus and alerts ahead of routine background events.
        # A flood of ordinary value/live-region changes must not evict the user's focus.
        if len(self._queue) >= self.max_queue_size:
            def rank(item: AccessibilityEvent) -> int:
                if item.event_type == EventType.FOCUS_CHANGED:
                    return 2 if item.sequence_id == (event.sequence_id if focus else self._latest_focus_seq) else 0
                return 2 if item.event_type == EventType.ALERT else 1
            victim = min(range(len(self._queue)), key=lambda i: rank(self._queue[i]))
            self.dropped_count += 1
            if rank(event) < rank(self._queue[victim]):
                return False
            del self._queue[victim]

        if focus:
            # A duplicate must not invalidate the focus event already waiting to speak.
            self._latest_focus_seq = event.sequence_id
            self._last_focus = key, event.timestamp
        else:
            self._last_seen[key] = event.timestamp
            self._last_seen.move_to_end(key)
            if len(self._last_seen) > 4096:
                self._last_seen.popitem(last=False)

        self._queue.append(event)
        return True

    def drain_ready(self, handler: Callable[[AccessibilityEvent], None], max_batch: int = 64) -> int:
        processed = 0
        while processed < max_batch:
            with self._lock:
                if not self._queue:
                    break
                event = self._queue.popleft()
                if event.event_type == EventType.FOCUS_CHANGED and event.sequence_id < self._latest_focus_seq:
                    self.stale_discarded_count += 1
                    continue
            # Do not call application code while holding the queue lock.
            handler(event)
            processed += 1
        return processed

    def query_provider_isolated(self, fn: Callable[[], AccessibleNode]) -> Optional[AccessibleNode]:
        """Bound waiting work as well as worker threads; a busy provider fails fast."""
        with self._lock:
            if self._closed or not self._provider_slots.acquire(blocking=False):
                return None
            try:
                future = self._executor.submit(fn)
            except Exception:
                self._provider_slots.release()
                return None
        future.add_done_callback(lambda _: self._provider_slots.release())
        try:
            return future.result(timeout=self.provider_timeout_s)
        except concurrent.futures.TimeoutError:
            future.cancel()
            with self._lock:
                self.provider_timeouts += 1
            return None
        except Exception:
            return None

    def shutdown(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            self._queue.clear()
        self._executor.shutdown(wait=False, cancel_futures=True)
