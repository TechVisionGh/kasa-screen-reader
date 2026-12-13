"""Bounded, isolated accessibility event pipeline with coalescing and stale-focus protection."""

from __future__ import annotations

import concurrent.futures
import time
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

        if focus:
            # A duplicate must not invalidate the focus event already waiting to speak.
            self._latest_focus_seq = event.sequence_id
            self._last_focus = key, event.timestamp
        else:
            self._last_seen[key] = event.timestamp
            self._last_seen.move_to_end(key)
            if len(self._last_seen) > 4096:
                self._last_seen.popitem(last=False)

        # Bounded queue: drop oldest non-alert event if full
        if len(self._queue) >= self.max_queue_size:
            dropped = False
            for idx, item in enumerate(self._queue):
                if item.event_type != EventType.ALERT:
                    del self._queue[idx]
                    dropped = True
                    break
            if not dropped:
                self._queue.popleft()
            self.dropped_count += 1

        self._queue.append(event)
        return True

    def drain_ready(self, handler: Callable[[AccessibilityEvent], None], max_batch: int = 64) -> int:
        processed = 0
        while self._queue and processed < max_batch:
            event = self._queue.popleft()
            if event.event_type == EventType.FOCUS_CHANGED and event.sequence_id < self._latest_focus_seq:
                self.stale_discarded_count += 1
                continue
            handler(event)
            processed += 1
        return processed

    def query_provider_isolated(self, fn: Callable[[], AccessibleNode]) -> Optional[AccessibleNode]:
        """Execute a potentially slow COM/UIA provider call without blocking keyboard/speech."""
        future = self._executor.submit(fn)
        try:
            return future.result(timeout=self.provider_timeout_s)
        except concurrent.futures.TimeoutError:
            future.cancel()
            self.provider_timeouts += 1
            return None
        except Exception:
            return None

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)
