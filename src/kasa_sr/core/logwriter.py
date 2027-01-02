"""Diagnostic log writer that never makes Kasa wait for the disk.

Kasa logs a line for many key presses and focus changes. Opening the file for every line made the key and
focus threads wait on the disk (and on antivirus scanning), and the log grew without limit (650 KB in one
day of use). This writer takes lines from any thread, writes them on its own thread, keeps the file under
``max_bytes`` by moving it to ``kasa.old.log``, and flushes what is left when Kasa closes.
Only errors and timings are logged, never screen content.
"""
from __future__ import annotations

import queue
import threading
from datetime import datetime
from pathlib import Path
from typing import Optional


class LogWriter:
    def __init__(self, path: Path, max_bytes: int = 1_000_000, max_queue: int = 5000) -> None:
        self.path = Path(path)
        self.old_path = self.path.with_name(self.path.stem + ".old" + self.path.suffix)
        self.max_bytes = max_bytes
        self.dropped = 0
        self._q: "queue.Queue[Optional[str]]" = queue.Queue(maxsize=max_queue)
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.RLock()
        self._closing = threading.Event()

    def write(self, msg: str) -> None:
        """Queue one line. Never blocks: if the disk is far behind, the line is counted and dropped."""
        line = f"{datetime.now().isoformat(timespec='milliseconds')} {msg}\n"
        with self._lock:
            if self._ensure_thread() is False:
                self.dropped += 1
                return
            try:
                self._q.put_nowait(line)
            except queue.Full:
                self.dropped += 1

    def close(self, timeout: float = 2.0) -> None:
        """Drain what we can within the deadline, never create a second writer."""
        with self._lock:
            t = self._thread
            if t is None or not t.is_alive():
                return
            if not self._closing.is_set():
                self._closing.set()
                try:
                    self._q.put_nowait(None)
                except queue.Full:
                    pass  # the worker exits when the already-full queue drains
        if t is not threading.current_thread():
            t.join(max(0.0, timeout))
        # Keep the reference if the disk remains blocked; reopening must wait for it to exit.

    def _ensure_thread(self) -> bool:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return not self._closing.is_set()
            self._closing.clear()
            try:
                self._thread = threading.Thread(target=self._run, name="kasa-log", daemon=True)
                self._thread.start()
            except (RuntimeError, OSError):
                # A diagnostic must never fail the caller if the OS cannot
                # allocate another thread. Try again on a later write.
                self._thread = None
                return False
            return True

    def _run(self) -> None:
        while True:
            try:
                line = self._q.get(timeout=0.2)
            except queue.Empty:
                if self._closing.is_set():
                    return
                continue
            if line is None:
                return
            batch = [line]
            stop = False
            while len(batch) < 500:  # write whatever has piled up in one go
                try:
                    more = self._q.get_nowait()
                except queue.Empty:
                    break
                if more is None:
                    stop = True
                    break
                batch.append(more)
            with self._lock:
                dropped, self.dropped = self.dropped, 0
            if dropped:
                batch.append(f"{datetime.now().isoformat(timespec='seconds')} log: {dropped} lines dropped "
                             f"while the disk was busy\n")
            self._append("".join(batch))
            if stop:
                return

    def _append(self, text: str) -> None:
        # Measure real bytes on disk: Windows line ends are two bytes and letters can be several in UTF-8.
        # Native Windows strings can contain unpaired UTF-16 surrogates.
        # Escape those code units instead of losing a complete log batch.
        data = text.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8", errors="backslashreplace")
        if len(data) > self.max_bytes:  # a burst bigger than the whole log: keep its newest lines only
            start = len(data) - self.max_bytes
            if data[start - 1:start] != b"\n":
                # Prefer complete lines, but do not discard the only line
                # merely because its terminating newline is the last byte.
                cut = data.find(b"\n", start, len(data) - 1)
                if cut != -1:
                    start = cut + 1
            # A truncated line may begin in the middle of a UTF-8 code point.
            while start < len(data) and data[start] & 0xC0 == 0x80:
                start += 1
            data = data[start:]
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            try:
                if self.path.stat().st_size + len(data) > self.max_bytes:
                    self.old_path.unlink(missing_ok=True)
                    self.path.replace(self.old_path)
            except FileNotFoundError:
                pass
            with self.path.open("ab") as fh:
                fh.write(data)
        except OSError:
            pass  # logging must never stop the screen reader
