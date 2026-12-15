"""How quickly Kasa's threads get their turn.

Kasa does slow work on background threads (reading a large page, OCR, building a browse copy). Python lets one
thread run at a time and, by default, switches every 5 ms; with busy threads around, the speech thread could wait
several turns before stopping the voice: measured 50 ms at the 95th percentile against the 30 ms target.

Two settings fix it:
- Python switches threads every millisecond.
- On Windows the system timer ticks every 15.6 ms unless a program asks for 1 ms (timeBeginPeriod, as media
  players and browsers do while playing). Without it, waits and thread switches round up to 15.6 ms: the build
  machine measured 45 ms at the 95th percentile even with Python's 1 ms. Since Windows 10 version 2004 the request
  affects only Kasa's own process."""
import sys

SWITCH_INTERVAL_S = 0.001
_timer_raised = False


def apply() -> None:
    global _timer_raised
    sys.setswitchinterval(SWITCH_INTERVAL_S)
    if sys.platform == "win32" and not _timer_raised:
        try:
            import ctypes
            _timer_raised = ctypes.WinDLL("winmm").timeBeginPeriod(1) == 0  # TIMERR_NOERROR
        except Exception:
            pass
