"""Kasa Link: a private connection on this computer for plugins inside programs that draw their own screen.

Adobe Premiere Pro draws its timeline, clips and monitors as pictures; screen readers get almost nothing from it.
Premiere's own plugin system (UXP) lets a plugin read the project, sequences, tracks, clips and markers, and move
the playhead. A UXP plugin cannot listen on the network, but it can open a WebSocket, so the Kasa plugin for
Premiere connects here, and Kasa asks it questions.

Security: loopback only; connections from web pages are refused (browsers always send an http or https Origin,
and a web page must never make Kasa speak); a plugin must say hello as a known program first.
"""
from __future__ import annotations

import base64
import hashlib
import itertools
import json
import socket
import struct
import threading
from typing import Callable, Dict, List, Optional

FIRST_PORT = 47830  # the Premiere plugin's manifest lists 47830 to 47833
PORTS = range(FIRST_PORT, FIRST_PORT + 4)
KNOWN_APPS = {"premiere"}
_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


# ------------------------------------------------------------------------------------------- WebSocket framing
def accept_key(key: str) -> str:
    return base64.b64encode(hashlib.sha1((key + _GUID).encode()).digest()).decode()


def frame(text: str) -> bytes:
    """A server frame: text, final, never masked."""
    data = text.encode("utf-8")
    n = len(data)
    if n < 126:
        head = struct.pack("!BB", 0x81, n)
    elif n < 65536:
        head = struct.pack("!BBH", 0x81, 126, n)
    else:
        head = struct.pack("!BBQ", 0x81, 127, n)
    return head + data


def read_frame(sock: socket.socket) -> Optional[tuple]:
    """(opcode, payload) of one client frame, or None when the connection ended."""
    def exact(n):
        buf = b""
        while len(buf) < n:
            chunk = sock.recv(n - len(buf))
            if not chunk:
                return None
            buf += chunk
        return buf
    head = exact(2)
    if head is None:
        return None
    b1, b2 = head
    opcode, masked, n = b1 & 0x0F, b2 & 0x80, b2 & 0x7F
    if n == 126:
        ext = exact(2)
        if ext is None:
            return None
        n = struct.unpack("!H", ext)[0]
    elif n == 127:
        ext = exact(8)
        if ext is None:
            return None
        n = struct.unpack("!Q", ext)[0]
    if n > 8 * 1024 * 1024:
        return None
    mask = exact(4) if masked else b"\0\0\0\0"
    if mask is None:
        return None
    payload = exact(n) if n else b""
    if payload is None:
        return None
    return opcode, bytes(b ^ mask[i % 4] for i, b in enumerate(payload))


def handshake(sock: socket.socket) -> bool:
    """Answer a WebSocket upgrade; refuse anything a web page could send."""
    data = b""
    while b"\r\n\r\n" not in data and len(data) < 16384:
        chunk = sock.recv(4096)
        if not chunk:
            return False
        data += chunk
    lines = data.decode("latin-1").split("\r\n")
    headers = {}
    for line in lines[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            headers[k.strip().lower()] = v.strip()
    origin = headers.get("origin", "").lower()
    if origin.startswith(("http://", "https://")) or "sec-websocket-key" not in headers:
        sock.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n")
        return False
    sock.sendall(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                  f"Sec-WebSocket-Accept: {accept_key(headers['sec-websocket-key'])}\r\n\r\n").encode())
    return True


# ------------------------------------------------------------------------------------------- the server
class Link:
    """One plugin connection per program. ``ask`` sends a question and waits for its answer."""

    def __init__(self, sock: socket.socket, app: str, version: str) -> None:
        self.sock, self.app, self.version = sock, app, version
        self._ids = itertools.count(1)
        self._waiting: Dict[int, dict] = {}
        self._events: Dict[int, threading.Event] = {}
        self._send_lock = threading.Lock()
        self.closed = False

    def send(self, obj: dict) -> None:
        with self._send_lock:
            self.sock.sendall(frame(json.dumps(obj)))

    def ask(self, question: str, timeout: float = 2.0, **args) -> Optional[dict]:
        if self.closed:
            return None
        n = next(self._ids)
        done = threading.Event()
        self._events[n] = done
        try:
            self.send({"id": n, "ask": question, "args": args})
        except OSError:
            self.closed = True
            return None
        done.wait(timeout)
        self._events.pop(n, None)
        return self._waiting.pop(n, None)

    def answered(self, msg: dict) -> None:
        n = msg.get("id")
        if isinstance(n, int) and n in self._events:
            self._waiting[n] = msg
            self._events[n].set()


class Server:
    def __init__(self, on_event: Optional[Callable[[str, dict], None]] = None,
                 ports=PORTS) -> None:
        self.on_event = on_event or (lambda app, msg: None)
        self.links: Dict[str, Link] = {}
        self.port = 0
        self._ports = ports
        self._sock: Optional[socket.socket] = None
        self._stop = threading.Event()

    def start(self) -> bool:
        """Listen on this computer only: 127.0.0.1, and ::1 too, because Windows often turns "localhost" into
        ::1 first and the plugin connects to "localhost"."""
        for p in self._ports:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                s.bind(("127.0.0.1", p))
                s.listen(4)
            except OSError:
                s.close()
                continue
            self._sock, self.port = s, s.getsockname()[1]
            self._socks = [s]
            try:
                s6 = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
                s6.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
                s6.bind(("::1", self.port))
                s6.listen(4)
                self._socks.append(s6)
            except (OSError, AttributeError):
                pass  # no IPv6 here: 127.0.0.1 is enough
            for listener in self._socks:
                threading.Thread(target=self._accept, args=(listener,), name="kasa-link", daemon=True).start()
            return True
        return False

    def stop(self) -> None:
        self._stop.set()
        for listener in getattr(self, "_socks", []):
            listener.close()

    def link(self, app: str) -> Optional[Link]:
        link = self.links.get(app)
        return None if link is None or link.closed else link

    def _accept(self, listener: socket.socket) -> None:
        while not self._stop.is_set():
            try:
                conn, addr = listener.accept()
            except OSError:
                return
            if addr[0] not in ("127.0.0.1", "::1"):
                conn.close()
                continue
            threading.Thread(target=self._serve, args=(conn,), name="kasa-link-conn", daemon=True).start()

    def _serve(self, conn: socket.socket) -> None:
        link = None
        try:
            conn.settimeout(10)
            if not handshake(conn):
                return
            conn.settimeout(None)
            while True:
                got = read_frame(conn)
                if got is None:
                    return
                opcode, payload = got
                if opcode == 0x8:
                    return
                if opcode == 0x9:  # ping
                    conn.sendall(struct.pack("!BB", 0x8A, 0))
                    continue
                if opcode != 0x1:
                    continue
                try:
                    msg = json.loads(payload.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    continue
                if not isinstance(msg, dict):
                    continue
                if link is None:
                    app = str(msg.get("hello", ""))
                    if app not in KNOWN_APPS:
                        return
                    link = Link(conn, app, str(msg.get("version", "")))
                    self.links[app] = link
                    self.on_event(app, {"event": "connected", "version": link.version})
                elif "id" in msg:
                    link.answered(msg)
                elif "event" in msg:
                    self.on_event(link.app, msg)
        except OSError:
            pass
        finally:
            if link is not None:
                link.closed = True
                if self.links.get(link.app) is link:
                    del self.links[link.app]
                self.on_event(link.app, {"event": "disconnected"})
            conn.close()


# ------------------------------------------------------------------------------------------- Premiere words
TICKS_PER_SECOND = 254016000000


def is_premiere(app_name: str) -> bool:
    return "premiere" in (app_name or "").casefold()


def fps_of(timebase) -> float:
    """Premiere's timebase is ticks per frame, as a string."""
    try:
        ticks = int(str(timebase))
        return TICKS_PER_SECOND / ticks if ticks > 0 else 0.0
    except ValueError:
        return 0.0


def timecode(seconds: float, fps: float) -> str:
    """Hours, minutes, seconds and frames, said the way editors say them."""
    seconds = max(0.0, float(seconds or 0))
    whole = int(seconds)
    h, m, s = whole // 3600, whole % 3600 // 60, whole % 60
    parts = []
    if h:
        parts.append(f"{h} hour" + ("s" if h != 1 else ""))
    if h or m:
        parts.append(f"{m} minute" + ("s" if m != 1 else ""))
    parts.append(f"{s} second" + ("s" if s != 1 else ""))
    if fps > 0:
        f = int(round((seconds - whole) * fps))
        f = min(f, int(round(fps)) - 1)
        parts.append(f"frame {f}")
    return ", ".join(parts)


def status_words(st: dict) -> str:
    """Kasa+T: the playhead time in the sequence, and the sequence's length."""
    if not st.get("sequence"):
        return "No sequence is open in Premiere."
    fps = fps_of(st.get("timebase"))
    words = f"{timecode(st.get('position', 0), fps)}, of {timecode(st.get('end', 0), 0)}"
    return words + "."


def location_words(st: dict, clips: List[dict]) -> str:
    """Kasa+L: sequence, time, and what is under the playhead on each track."""
    if not st.get("sequence"):
        return "No sequence is open in Premiere."
    fps = fps_of(st.get("timebase"))
    parts = [f"{st['sequence']}, at {timecode(st.get('position', 0), fps)}"]
    if not clips:
        parts.append("no clip under the playhead")
    for c in clips:
        parts.append(f"{c.get('track', '')}: {c.get('name') or 'clip'}" + (", disabled" if c.get("disabled") else ""))
    return ". ".join(parts) + "."


def clip_words(c: dict, fps: float) -> str:
    return (f"{c.get('track', '')} {c.get('name') or 'clip'}, from {timecode(c.get('start', 0), fps)} "
            f"to {timecode(c.get('end', 0), fps)}").strip()


def selection_words(st: dict, clips: List[dict]) -> str:
    if not clips:
        return "No clip selected."
    fps = fps_of(st.get("timebase"))
    head = f"{len(clips)} clips selected. " if len(clips) > 1 else ""
    return head + ". ".join(clip_words(c, fps) for c in clips[:10]) + "."


def marker_words(m: dict, fps: float) -> str:
    words = f"{m.get('name') or 'Marker'}, at {timecode(m.get('start', 0), fps)}"
    if m.get("comments"):
        words += f". {m['comments']}"
    return words


def track_words(t: dict) -> str:
    words = f"{t.get('kind', '')} {t.get('index', 0) + 1}" + (f", {t['name']}" if t.get("name") else "")
    words += f", {t.get('clips', 0)} clip" + ("s" if t.get("clips", 0) != 1 else "")
    if t.get("muted"):
        words += ", muted"
    return words


NOT_CONNECTED = ("Premiere has not connected to Kasa. Install the Kasa plugin with Kasa plus Alt plus I, then in "
                 "Premiere open the Window menu, UXP Plugins, Kasa Bridge, once. Premiere 25.6 or later is needed.")

KEYS = {"Kasa+L": ("location", 0), "Kasa+T": ("time", 0), "Kasa+S": ("selection", 0), "Kasa+M": ("markers", 0),
        "Kasa+K": ("tracks", 0), "Kasa+Alt+I": ("install", 0), "Kasa+J": ("help", 0)}

HELP = ("Premiere keys. Kasa plus L says the sequence, the playhead time and the clip on each track there. Kasa plus "
        "T says only the time. Kasa plus S says the selected clips. Kasa plus M lists the markers: Enter moves the "
        "playhead there. Kasa plus K lists the tracks. Kasa plus Alt plus I installs the Kasa plugin for Premiere. "
        "Premiere's own keys still work: Space plays, J K L shuttle, Up and Down arrow move between edits, I and O "
        "set in and out, C is the razor, V the selection tool.")
