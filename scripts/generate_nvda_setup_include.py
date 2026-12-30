"""Embed exactly the shared NVDA repair script in Inno Setup at build time.

The installer never elevates a user-writable Python executable or a temporary
script. It uses Windows PowerShell with this fixed encoded command after consent.
"""
from __future__ import annotations

import base64
from pathlib import Path
import sys
import textwrap

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kasa_sr.platform_win.nvda_restart import repair_script


def render() -> str:
    encoded = base64.b64encode(repair_script().encode("utf-16-le")).decode("ascii")
    # Keep literal lengths small for Pascal Script's compiler.
    chunks = textwrap.wrap(encoded, 96)
    return (
        "// Generated from kasa_sr.platform_win.nvda_restart; do not edit.\n"
        "function NvdaRepairEncodedCommand(): String;\n"
        "begin\n  Result := "
        + " +\n    ".join("'" + chunk + "'" for chunk in chunks)
        + ";\nend;\n"
    )


if __name__ == "__main__":
    destination = ROOT / "build" / "nvda-repair.inc"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(render(), encoding="ascii")
