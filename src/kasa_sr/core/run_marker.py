"""Notice when Kasa did not close properly last time.

Kasa writes a small marker file when it starts and removes it when it closes normally. If the marker is still
there at the next start, Kasa was ended by a crash, a power cut, Task Manager or a frozen computer. Kasa then
says so once, so the user knows why it went silent and that it is running again.
"""
from __future__ import annotations

import os
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

MARKER_NAME = "running.txt"


def system_boot_time() -> Optional[datetime]:
    """When Windows last started (None where it cannot be told)."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        f = ctypes.windll.kernel32.GetTickCount64
        f.restype = ctypes.c_ulonglong
        return datetime.now() - timedelta(milliseconds=f())
    except Exception:
        return None


def was_normal_stop(previous: str, version: str, boot_time: Optional[datetime]) -> bool:
    """A marker left behind for an ordinary reason, so there is nothing to tell the user:
    the computer was shut down or restarted while Kasa ran, or an update replaced Kasa (another version)."""
    m = re.match(r"(\S+) started (\S+)", previous or "")
    if not m:
        return False
    if m.group(1) != version:
        return True  # an update closed the old Kasa and started this one
    try:
        started = datetime.fromisoformat(m.group(2))
    except ValueError:
        return False
    try:
        return boot_time is not None and started < boot_time  # Windows restarted after that run began
    except TypeError:
        return False  # malformed or timezone-incompatible prior record


def begin(folder: Path, version: str, boot_time: Optional[datetime] = None) -> Optional[str]:
    """Record that Kasa is running. Returns the previous run's start line if it ended unexpectedly, else None.
    ``boot_time`` defaults to when Windows started, so a shutdown or restart is not reported as a crash."""
    marker = Path(folder) / MARKER_NAME
    previous = None
    try:
        if marker.is_file():
            with marker.open("r", encoding="utf-8", errors="replace") as file:
                previous = file.read(512).strip() or "unknown"
    except OSError:
        previous = "unknown"
    if previous and was_normal_stop(previous, version, boot_time if boot_time is not None else system_boot_time()):
        previous = None
    try:
        marker.parent.mkdir(parents=True, exist_ok=True)
        temporary = marker.with_suffix(".tmp")
        temporary.write_text(f"{version} started {datetime.now().isoformat(timespec='seconds')}\n", encoding="utf-8")
        os.replace(temporary, marker)
    except OSError:
        pass
    return previous


def end(folder: Path) -> None:
    """Kasa closed normally: remove the marker."""
    try:
        (Path(folder) / MARKER_NAME).unlink(missing_ok=True)
    except OSError:
        pass


def notice(previous: Optional[str]) -> str:
    """What Kasa says at start after an unexpected stop ('' when the last run closed normally)."""
    if not previous:
        return ""
    return "Kasa did not close properly last time. It is running again."
