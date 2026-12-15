"""How often Python lets another thread run.

Kasa does slow work on background threads (reading a large page, OCR, building a browse copy). Python lets one
thread run at a time and, by default, switches every 5 ms. With busy threads around, the speech thread could wait
several turns before stopping the voice: measured 50 ms at the 95th percentile against the 30 ms target. Switching
every millisecond brings that to about 8 ms, at a cost too small to notice in throughput."""
import sys

SWITCH_INTERVAL_S = 0.001


def apply() -> None:
    sys.setswitchinterval(SWITCH_INTERVAL_S)
