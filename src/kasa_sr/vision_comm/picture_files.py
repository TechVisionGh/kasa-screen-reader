"""Pictures from files: the picture selected in File Explorer, turned into a PNG for description or text
recognition (JAWS's Picture Smart for a file, and OCR of an image into Word)."""
from __future__ import annotations

import ntpath
import os
import struct
import subprocess
import tempfile
from typing import List, Optional

PICTURE_TYPES = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff", ".webp", ".heic")


def is_picture(path: str) -> bool:
    return os.path.splitext(path or "")[1].lower() in PICTURE_TYPES


def rtf_document(title: str, lines: List[str]) -> str:
    """A small Rich Text document Word (or WordPad) opens: the title, then one paragraph per line."""
    def esc(text: str) -> str:
        out = []
        for ch in text:
            if ch in "\\{}":
                out.append("\\" + ch)
            elif ord(ch) > 127:
                # RTF uses signed UTF-16 units, not Unicode code points.
                # Supplementary characters need both surrogate units.
                for (code,) in struct.iter_unpack("<H", ch.encode("utf-16-le", "surrogatepass")):
                    out.append(f"\\u{code if code < 32768 else code - 65536}?")
            else:
                out.append(ch)
        return "".join(out)
    body = "".join(f"{esc(line)}\\par\n" for line in lines)
    return ("{\\rtf1\\ansi\\deff0{\\fonttbl{\\f0 Calibri;}}\\fs24\n"
            f"{{\\b\\fs32 {esc(title)}\\par}}\n{body}}}")


def selected_explorer_file(hwnd: int) -> Optional[str]:
    """Read exactly one unambiguous selection in the specified shell window."""
    if not hwnd:
        return None
    try:
        import comtypes.client
        shell = comtypes.client.CreateObject("Shell.Application", dynamic=True)
        windows = shell.Windows()
        matching = []
        for i in range(windows.Count):
            w = windows.Item(i)
            try:
                if w is not None and int(w.HWND) == int(hwnd):
                    matching.append(w)
            except Exception:
                continue
        # A shared top-level HWND can identify multiple views. Without a
        # verified active view, reading the first one's picture is unsafe.
        if len(matching) != 1:
            return None
        doc = matching[0].Document
        items = doc.SelectedItems()
        if items.Count != 1:
            return None
        path = items.Item(0).Path
        if not isinstance(path, str) or not path:
            return None
        # Keyboard focus and selection can differ (e.g. Ctrl+Arrow). Do not
        # guess when both are available and point to different files.
        try:
            focused = doc.FocusedItem
            focus_path = focused.Path if focused is not None else None
        except Exception:
            focus_path = None
        if isinstance(focus_path, str) and focus_path and (
                ntpath.normcase(ntpath.normpath(focus_path)) != ntpath.normcase(ntpath.normpath(path))):
            return None
        return path
    except Exception:
        return None


PNG_HEADER = b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR"
PNG_END = b"\x00\x00\x00\x00IEND\xaeB`\x82"
FAST_PNG_BYTES = 4_000_000


def _bounded_png(data: bytes, max_edge: int) -> bool:
    # Check the actual image header and end marker before returning bytes.
    # File length alone says nothing about its decoded dimensions.
    if len(data) < 45 or not data.startswith(PNG_HEADER) or not data.endswith(PNG_END):
        return False
    width, height = struct.unpack_from(">II", data, 16)
    return 0 < width <= max_edge and 0 < height <= max_edge


def picture_png(path: str, max_edge: int = 1600) -> Optional[bytes]:
    """Return a bounded PNG from one local file or a fresh Windows decoder result."""
    if type(max_edge) is not int or not 1 <= max_edge <= 4096:
        return None
    try:
        path = os.fspath(path)
        if not isinstance(path, str) or not os.path.isfile(path):
            return None
        if path.lower().endswith(".png") and os.path.getsize(path) < FAST_PNG_BYTES:
            with open(path, "rb") as fh:
                data = fh.read(FAST_PNG_BYTES + 1)
            if len(data) <= FAST_PNG_BYTES and _bounded_png(data, max_edge):
                return data
        # Unique directory per operation: no stale or overlapping outputs,
        # including a failed decoder or another picture request in this process.
        with tempfile.TemporaryDirectory(prefix="kasa-picture-") as directory:
            out = os.path.join(directory, "converted.png")
            script = (
                "$ErrorActionPreference='Stop';Add-Type -AssemblyName System.Drawing;"
                "$i=[Drawing.Image]::FromFile($env:KASA_IN);"
                f"$s=[Math]::Min(1.0,{max_edge}/[Math]::Max($i.Width,$i.Height));"
                "$w=[int][Math]::Max(1,[Math]::Floor($i.Width*$s));"
                "$h=[int][Math]::Max(1,[Math]::Floor($i.Height*$s));"
                "$b=New-Object Drawing.Bitmap($w,$h);"
                "$g=[Drawing.Graphics]::FromImage($b);$g.DrawImage($i,0,0,$w,$h);"
                "$b.Save($env:KASA_OUT,[Drawing.Imaging.ImageFormat]::Png);$g.Dispose();$b.Dispose();$i.Dispose()")
            env = dict(os.environ, KASA_IN=path, KASA_OUT=out)
            exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                               "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
            subprocess.run([exe, "-NoProfile", "-NonInteractive", "-Command", script], env=env,
                           capture_output=True, timeout=30, check=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            # Limit output bytes as well as the pixel dimensions. Allow PNG
            # overhead above a full 32-bit image at the caller's maximum edge.
            limit = max_edge * max_edge * 4 + 1_000_000
            with open(out, "rb") as fh:
                data = fh.read(limit + 1)
            return data if len(data) <= limit and _bounded_png(data, max_edge) else None
    except Exception:
        return None
