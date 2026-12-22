"""Which kind of Kasa this is (32-bit x86, 64-bit x64 or ARM64) and where Windows keeps programs of each kind.

platform.machine() names the computer's processor, not Kasa's: a 32-bit Kasa on 64-bit Windows still sees
"AMD64". Anything that loads native code (downloaded packs, Java bridge, the Eloquence helper) asks here instead.
"""
from __future__ import annotations

import os
import platform
import struct


def process_bits() -> int:
    return 8 * struct.calcsize("P")


def build_arch() -> str:
    """'x86', 'x64' or 'ARM64': the Kasa installer that matches this running Kasa."""
    if process_bits() == 32:
        return "x86"
    return "ARM64" if platform.machine().upper() in ("ARM64", "AARCH64") else "x64"


def windows_folder(target: str, bits: int | None = None, windir: str | None = None) -> str:
    """The Windows system folder that holds ``target`` ('x86' or 'x64') programs, seen from this Kasa.

    64-bit Kasa: 32-bit programs are in SysWOW64, 64-bit ones in System32. 32-bit Kasa: Windows shows it its own
    32-bit System32 (on 64-bit Windows that is really SysWOW64), and 64-bit programs only through Sysnative."""
    bits = bits or process_bits()
    win = windir or os.environ.get("WINDIR", r"C:\Windows")
    if bits == 64:
        return os.path.join(win, "SysWOW64" if target == "x86" else "System32")
    return os.path.join(win, "System32" if target == "x86" else "Sysnative")


def can_use_amd64_packs() -> bool:
    """Downloadable packs (vision, natural voices) ship 64-bit Intel/AMD wheels only."""
    return process_bits() == 64 and platform.machine().upper() in ("AMD64", "X86_64")
