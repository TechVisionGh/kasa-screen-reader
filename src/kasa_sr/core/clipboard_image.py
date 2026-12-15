"""The picture on the clipboard, as PNG bytes, for describing it (JAWS Picture Smart, clipboard image).

Windows keeps a copied picture as a DIB (a bitmap without its file header). This turns the common kinds (24 and
32 bits per pixel, uncompressed or with bit fields) into PNG with the standard library only.
"""
from __future__ import annotations

import struct
import zlib
from typing import Optional

MAX_PIXELS = 4096 * 4096


def dib_to_png(dib: bytes) -> Optional[bytes]:
    if len(dib) < 40:
        return None
    header_size, width, height, planes, bits, compression = struct.unpack_from("<IiiHHI", dib, 0)
    if width <= 0 or height == 0 or bits not in (24, 32) or compression not in (0, 3) or header_size < 40:
        return None
    top_down = height < 0
    height = abs(height)
    if width * height > MAX_PIXELS:
        return None
    offset = header_size + (12 if compression == 3 and header_size == 40 else 0)  # BI_BITFIELDS masks
    stride = ((width * bits + 31) // 32) * 4
    if len(dib) < offset + stride * height:
        return None
    step = bits // 8
    rows = []
    for y in range(height):
        src_y = y if top_down else height - 1 - y
        row = dib[offset + src_y * stride: offset + src_y * stride + width * step]
        out = bytearray(b"\x00")  # filter: none
        for x in range(0, width * step, step):
            b, g, r = row[x], row[x + 1], row[x + 2]
            out += bytes((r, g, b))
        rows.append(bytes(out))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack("!I", len(data)) + kind + data + struct.pack("!I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack("!IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(rows), 6)) + chunk(b"IEND", b""))


def clipboard_png() -> Optional[bytes]:  # pragma: no cover - Windows only
    """PNG of the picture on the clipboard, or None when there is none."""
    import ctypes
    from ctypes import wintypes
    u32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
    k32.GlobalLock.restype = ctypes.c_void_p
    k32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    k32.GlobalSize.argtypes = [wintypes.HGLOBAL]
    k32.GlobalSize.restype = ctypes.c_size_t
    u32.GetClipboardData.restype = wintypes.HANDLE
    CF_DIB = 8
    if not u32.IsClipboardFormatAvailable(CF_DIB) or not u32.OpenClipboard(None):
        return None
    try:
        handle = u32.GetClipboardData(CF_DIB)
        if not handle:
            return None
        ptr = k32.GlobalLock(handle)
        if not ptr:
            return None
        try:
            data = ctypes.string_at(ptr, k32.GlobalSize(handle))
        finally:
            k32.GlobalUnlock(handle)
    finally:
        u32.CloseClipboard()
    return dib_to_png(data)
