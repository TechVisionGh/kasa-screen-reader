"""Notice when Kasa's focus tracking is stuck, as NVDA's watchdog does for its core.

20 December 2026: in WhatsApp, after Right Arrow onto the button beside a message, Kasa's focus thread stopped
inside one look at the window and never came back. Keys were still heard and Kasa+U still spoke, but arrows read
nothing, so it sounded as if speech had died. Ctrl+Alt+K restarted only the voice, so only quitting Kasa helped.
Now the watchdog sees the focus thread stuck while you press keys, writes where it stuck to the log, and starts
a fresh one.
"""

from __future__ import annotations

import sys
import traceback
from typing import Optional

STUCK_AFTER_S = 5.0     # one look at a window never takes this long: UI Automation gives up after about 3 s
RESTART_GAP_S = 10.0    # a window that keeps hanging is not restarted for again and again


def focus_stuck(busy_since: Optional[float], last_key: float, now: float, last_restart: float = 0.0,
                limit: float = STUCK_AFTER_S) -> bool:
    """True when the focus thread has been inside one step for `limit` seconds and you pressed a key meanwhile."""
    if busy_since is None:
        return False
    if now - busy_since < limit:
        return False
    if last_key <= busy_since:
        return False  # nobody is waiting on it: a slow window in the background is left alone
    return now - last_restart >= RESTART_GAP_S


def thread_stack(thread_id: Optional[int], limit: int = 25) -> str:
    """Where a thread is right now, for the log."""
    if not thread_id:
        return "(unknown thread)"
    frame = sys._current_frames().get(thread_id)
    if frame is None:
        return "(thread has ended)"
    return "".join(traceback.format_stack(frame, limit=limit))
