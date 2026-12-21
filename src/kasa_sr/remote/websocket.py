"""A small WebSocket client (RFC 6455) with the standard library only, as all of Kasa's core: text frames, ping,
close. Used for remote help through Kasa's relay."""
from __future__ import annotations

import base64
import os
import socket
import ssl
import struct
import threading
from typing import Optional, Tuple
from urllib.parse import urlparse


class WebSocketClosed(Exception):
    pass


def encode_frame(payload: bytes, opcode: int = 1, mask: bool = True) -> bytes:
    head = bytes([0x80 | opcode])
    n = len(payload)
    m = 0x80 if mask else 0
    if n < 126:
        head += bytes([m | n])
    elif n < 65536:
        head += bytes([m | 126]) + struct.pack(">H", n)
    else:
        head += bytes([m | 127]) + struct.pack(">Q", n)
    if not mask:
        return head + payload
    key = os.urandom(4)
    return head + key + bytes(b ^ key[i % 4] for i, b in enumerate(payload))


def decode_frame(read) -> Tuple[int, bytes]:
    """(opcode, payload) of the next frame; ``read(n)`` returns exactly n bytes."""
    b1, b2 = read(2)
    opcode, masked, n = b1 & 0x0F, b2 & 0x80, b2 & 0x7F
    if n == 126:
        n = struct.unpack(">H", read(2))[0]
    elif n == 127:
        n = struct.unpack(">Q", read(8))[0]
    if n > 1_000_000:
        raise WebSocketClosed("frame too large")
    key = read(4) if masked else b""
    data = read(n) if n else b""
    if masked:
        data = bytes(b ^ key[i % 4] for i, b in enumerate(data))
    return opcode, data


class WebSocket:
    def __init__(self, url: str, timeout: float = 15.0) -> None:
        u = urlparse(url)
        secure = u.scheme == "wss"
        port = u.port or (443 if secure else 80)
        raw = socket.create_connection((u.hostname, port), timeout=timeout)
        self.sock = ssl.create_default_context().wrap_socket(raw, server_hostname=u.hostname) if secure else raw
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        path = (u.path or "/") + (f"?{u.query}" if u.query else "")
        self.sock.sendall((f"GET {path} HTTP/1.1\r\nHost: {u.hostname}\r\nUpgrade: websocket\r\n"
                           f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n"
                           "User-Agent: KasaScreenReader\r\n\r\n").encode("ascii"))
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = self.sock.recv(1)
            if not chunk:
                raise WebSocketClosed("no answer")
            head += chunk
            if len(head) > 8192:
                raise WebSocketClosed("bad answer")
        status = head.split(b"\r\n", 1)[0].decode("latin-1")
        if " 101 " not in status + " ":
            code = status.split(" ")[1] if " " in status else "?"
            raise WebSocketClosed(code)
        self.sock.settimeout(None)
        self._send_lock = threading.Lock()
        self.closed = False

    def _read(self, n: int) -> bytes:
        out = b""
        while len(out) < n:
            chunk = self.sock.recv(n - len(out))
            if not chunk:
                raise WebSocketClosed("connection closed")
            out += chunk
        return out

    def send(self, text: str) -> None:
        self._send_raw(text.encode("utf-8"), 1)

    def _send_raw(self, payload: bytes, opcode: int) -> None:
        if self.closed:
            raise WebSocketClosed("closed")
        with self._send_lock:
            if self.closed:
                raise WebSocketClosed("closed")
            self.sock.sendall(encode_frame(payload, opcode))

    def recv(self) -> Optional[str]:
        """The next text message; None when the other side closed."""
        while True:
            opcode, data = decode_frame(self._read)
            if opcode == 1:
                return data.decode("utf-8", "replace")
            if opcode == 9:
                self._send_raw(data, 10)  # pong
            elif opcode == 8:
                self.close()
                return None

    def close(self) -> None:
        if self.closed:
            return
        # A blocked sendall must never prevent withdrawing remote consent.
        # Close transport immediately rather than waiting for a close frame.
        self.closed = True
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except Exception:
            pass
        try:
            self.sock.close()
        except Exception:
            pass
