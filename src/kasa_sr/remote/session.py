"""Remote help sessions (NVDA Remote's idea, Kasa's own relay at kasa.netwavesolution.net/remote).

* The person who wants help starts it: Kasa makes a ten-digit key, says it and copies it. Starting it is their
  consent; ending it (or closing Kasa) ends it at once, and the helper can never start or keep it alone.
* The helper types the key: they hear everything Kasa says on that computer, and with "control" on, their keys go
  to it (Kasa's own commands too), until they switch control off.

Messages are small JSON texts: {"t": "speak", "text"}, {"t": "key", "vk", "scan", "down", "ext"},
{"t": "peer", "joined"}."""
from __future__ import annotations

import json
import secrets
import threading
from typing import Callable, Optional

RELAY = "wss://kasa.netwavesolution.net/remote/"
WEB_HELP = "https://kasa.netwavesolution.net/remote/help/"  # the helper's web page: see, hear, send tips only
MAX_SCREEN = 850000  # the relay drops anything bigger


def help_link(key: str) -> str:
    return WEB_HELP + key


def screen_message(jpeg: bytes) -> str:
    """A picture of the screen for a web helper, or "" when it is too big to send."""
    import base64
    text = json.dumps({"t": "screen", "jpg": base64.b64encode(jpeg or b"").decode("ascii")})
    return text if jpeg and len(text) <= MAX_SCREEN else ""


def focus_message(text: str) -> str:
    return json.dumps({"t": "focus", "text": " ".join((text or "").split())[:300]})
MAX_TEXT = 4000


def new_key() -> str:
    return "".join(secrets.choice("0123456789") for _ in range(10))


def clean_key(text: str) -> Optional[str]:
    digits = "".join(ch for ch in (text or "") if ch.isdigit())
    return digits if len(digits) == 10 else None


def spoken_key(key: str) -> str:
    """Read in groups, as you would say a phone number: 482 913, 507 1."""
    return " ".join(key[i:i + 3] for i in range(0, len(key), 3))


def speak_message(text: str) -> str:
    return json.dumps({"t": "speak", "text": (text or "")[:MAX_TEXT]})


MAX_NOTE = 500


def note_message(text: str) -> str:
    """A spoken note from the helper (a teacher: "now press Tab twice"), heard on the student's computer."""
    return json.dumps({"t": "note", "text": " ".join((text or "").split())[:MAX_NOTE]})


def key_message(vk: int, scan: int, down: bool, ext: bool) -> str:
    return json.dumps({"t": "key", "vk": int(vk), "scan": int(scan), "down": bool(down), "ext": bool(ext)})


def parse(message: str) -> dict:
    """A message from the other side, checked: anything unexpected is dropped, never acted on."""
    try:
        data = json.loads(message)
    except ValueError:
        return {}
    if not isinstance(data, dict):
        return {}
    kind = data.get("t")
    if kind == "speak" and isinstance(data.get("text"), str):
        return {"t": "speak", "text": data["text"][:MAX_TEXT]}
    if kind == "key" and all(isinstance(data.get(k), int) for k in ("vk", "scan")):
        vk = data["vk"]
        if 1 <= vk <= 254:
            return {"t": "key", "vk": vk, "scan": data["scan"] & 0xFF, "down": bool(data.get("down")),
                    "ext": bool(data.get("ext"))}
        return {}
    if kind == "peer":
        who = data.get("who")
        return {"t": "peer", "joined": bool(data.get("joined")),
                "who": who if who in ("viewer", "controller") else ""}
    if kind == "note" and isinstance(data.get("text"), str) and data["text"].strip():
        return {"t": "note", "text": " ".join(data["text"].split())[:MAX_NOTE]}
    return {}


class RemoteSession:
    """One side of a session. ``role`` is "controlled" (gets help) or "controller" (helps)."""

    def __init__(self, role: str, key: str, on_message: Callable[[dict], None], on_end: Callable[[str], None],
                 connect=None) -> None:
        self.role, self.key = role, key
        self.on_message, self.on_end = on_message, on_end
        self._connect = connect
        self.ws = None
        self.ended = False

    def start(self) -> None:
        from .websocket import WebSocket
        connect = self._connect or (lambda url: WebSocket(url))
        self.ws = connect(f"{RELAY}{self.key}?role={self.role}")
        threading.Thread(target=self._loop, name="kasa-remote", daemon=True).start()

    def _loop(self) -> None:
        reason = "The remote session ended."
        try:
            while not self.ended:
                message = self.ws.recv()
                if message is None:
                    break
                data = parse(message)
                if data:
                    self.on_message(data)
        except Exception:
            reason = "The remote session was disconnected."
        if not self.ended:
            self.ended = True
            self.on_end(reason)

    def send(self, message: str) -> None:
        if self.ended or self.ws is None:
            return
        try:
            self.ws.send(message)
        except Exception:
            pass

    def stop(self) -> None:
        self.ended = True
        if self.ws is not None:
            self.ws.close()
