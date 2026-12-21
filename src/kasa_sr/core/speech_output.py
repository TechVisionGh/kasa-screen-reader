"""Bounded, independent workers for optional speech-following devices.

Never run device or network writes on the speech coordination thread. Slow
consumers keep only a bounded backlog. Closing discards work not yet started.
"""
from __future__ import annotations

from collections import deque
from threading import Condition, Thread
from typing import Callable


class SpeechOutput:
    def __init__(self, deliver: Callable, *, capacity: int, name: str,
                 on_error: Callable[[str], None] = lambda _: None):
        self._deliver = deliver
        self._pending = deque(maxlen=max(1, capacity))
        self._cv = Condition()
        self._closed = False
        self._name = name
        self._on_error = on_error
        self._thread = None

    def offer(self, *job) -> bool:
        """Queue immediately, replacing the oldest unsent job when full."""
        with self._cv:
            if self._closed:
                return False
            self._pending.append(job)
            if self._thread is None:
                self._thread = Thread(target=self._run, name=self._name, daemon=True)
                self._thread.start()
            self._cv.notify()
            return True

    def discard(self) -> None:
        with self._cv:
            self._pending.clear()

    def close(self) -> None:
        with self._cv:
            self._closed = True
            self._pending.clear()
            self._cv.notify_all()

    def _run(self):
        while True:
            with self._cv:
                self._cv.wait_for(lambda: self._closed or self._pending)
                if self._closed:
                    return
                job = self._pending.popleft()
            try:
                self._deliver(*job)
            except Exception as exc:
                try:
                    self._on_error(f"{self._name}: {type(exc).__name__}")
                except Exception:
                    pass
