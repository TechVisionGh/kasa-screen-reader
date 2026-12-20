"""Pictures from files: the picture selected in File Explorer, turned into a PNG for description or text
recognition (JAWS's Picture Smart for a file, and OCR of an image into Word)."""
from __future__ import annotations

import os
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
                code = ord(ch)
                out.append(f"\\u{code if code < 32768 else code - 65536}?")
            else:
                out.append(ch)
        return "".join(out)
    body = "".join(f"{esc(line)}\\par\n" for line in lines)
    return ("{\\rtf1\\ansi\\deff0{\\fonttbl{\\f0 Calibri;}}\\fs24\n"
            f"{{\\b\\fs32 {esc(title)}\\par}}\n{body}}}")


def selected_explorer_file(hwnd: int) -> Optional[str]:  # pragma: no cover - Windows only
    """The file selected in the File Explorer window ``hwnd`` (or the focused one), through the Windows shell."""
    try:
        import comtypes.client
        shell = comtypes.client.CreateObject("Shell.Application", dynamic=True)
        windows = shell.Windows()
        for i in range(windows.Count):
            w = windows.Item(i)
            try:
                if w is None or int(w.HWND) != int(hwnd):
                    continue
                items = w.Document.SelectedItems()
                if items.Count:
                    return str(items.Item(0).Path)
                focused = w.Document.FocusedItem
                return str(focused.Path) if focused is not None else None
            except Exception:
                continue
    except Exception:
        return None
    return None


def picture_png(path: str, max_edge: int = 1600) -> Optional[bytes]:  # pragma: no cover - Windows only
    """The picture as PNG, no larger than ``max_edge`` (Windows' own image decoder; no extra packages)."""
    if path.lower().endswith(".png") and os.path.getsize(path) < 4_000_000:
        with open(path, "rb") as fh:
            return fh.read()
    out = os.path.join(tempfile.gettempdir(), f"kasa-picture-{os.getpid()}.png")
    script = (
        "Add-Type -AssemblyName System.Drawing;"
        "$i=[Drawing.Image]::FromFile($env:KASA_IN);"
        f"$s=[Math]::Min(1.0,{max_edge}/[Math]::Max($i.Width,$i.Height));"
        "$b=New-Object Drawing.Bitmap([int]($i.Width*$s),[int]($i.Height*$s));"
        "$g=[Drawing.Graphics]::FromImage($b);$g.DrawImage($i,0,0,$b.Width,$b.Height);"
        "$b.Save($env:KASA_OUT,[Drawing.Imaging.ImageFormat]::Png);$g.Dispose();$b.Dispose();$i.Dispose()")
    env = dict(os.environ, KASA_IN=path, KASA_OUT=out)
    try:
        subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script], env=env,
                       capture_output=True, timeout=30, creationflags=0x08000000)
        with open(out, "rb") as fh:
            return fh.read()
    except Exception:
        return None
    finally:
        try:
            os.remove(out)
        except OSError:
            pass
