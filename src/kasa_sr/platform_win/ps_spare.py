"""A PowerShell kept ready for Kasa's windows (boxes, settings). Starting PowerShell and loading Windows Forms
took about 1.6 seconds every time (owner's log, 20 December: 99 slow announcements, nearly all Kasa's own boxes).
One is started ahead, with Windows Forms loaded, waiting for the script of the next window; when it is used,
the next one starts in the background."""
from __future__ import annotations

import base64
import subprocess
import threading
from typing import Callable, Optional

BOOT = ("Add-Type -AssemblyName System.Windows.Forms; Add-Type -AssemblyName System.Drawing; "
        "$k = [Console]::In.ReadLine(); "
        "if ($k) { . ([ScriptBlock]::Create([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($k)))) }")


def _default_start():  # pragma: no cover - Windows only
    return subprocess.Popen(["powershell.exe", "-NoProfile", "-STA", "-NonInteractive", "-Command", BOOT],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))


class SparePowerShell:
    def __init__(self, start: Callable[[], object] = _default_start) -> None:
        self._start = start
        self._lock = threading.Lock()
        self._spare = None
        self._closed = False
        self._warming = False

    @staticmethod
    def _kill(proc) -> None:
        if proc is not None:
            try:
                proc.kill()
            except Exception:
                pass

    def warm(self) -> None:
        with self._lock:
            if self._closed or self._warming or (self._spare is not None and self._spare.poll() is None):
                return
            self._warming = True
        proc = None
        try:
            proc = self._start()  # process launch can be slow; never hold the lifecycle lock
        except Exception:
            pass
        finally:
            with self._lock:
                self._warming = False
                if not self._closed:
                    self._spare, proc = proc, None
            self._kill(proc)  # a process that finished launching after close must not survive

    def run(self, script: str):
        """A PowerShell running ``script``: its stdin stays open for the script's own input."""
        with self._lock:
            if self._closed:
                raise RuntimeError("PowerShell helper is closed")
            proc, self._spare = self._spare, None
        if proc is None or proc.poll() is not None:
            proc = self._start()
        with self._lock:
            closed = self._closed
        if closed:
            self._kill(proc)
            raise RuntimeError("PowerShell helper is closed")
        proc.stdin.write(base64.b64encode(script.encode("utf-8")) + b"\n")
        proc.stdin.flush()
        threading.Thread(target=self.warm, name="kasa-ps-spare", daemon=True).start()
        return proc

    def close(self) -> None:
        with self._lock:
            self._closed = True
            proc, self._spare = self._spare, None
        self._kill(proc)


SPARE: Optional[SparePowerShell] = None


def spare() -> SparePowerShell:
    global SPARE
    if SPARE is None:
        SPARE = SparePowerShell()
    return SPARE
