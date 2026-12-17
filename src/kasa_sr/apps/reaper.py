"""Kasa's REAPER application commands. No JAWS scripts or third-party binary is required.

A small ReaScript, run inside REAPER, answers bounded, on-demand requests through
a per-user local mailbox. No sockets, shell commands, or project data are uploaded.
"""
from __future__ import annotations

import os
import re
from pathlib import Path
import threading
import time
import uuid

from ..core.input_manager import canonical_gesture

HELP = ("REAPER commands. Modifier plus Tab reports the last touched track or effect parameter. "
        "Modifier plus Page Down reports project and transport status. Modifier plus Z opens a layer. "
        "Then H reads help, T lists track bookmarks, Shift plus a number saves a bookmark, "
        "a number recalls it, V reads effect parameters, M toggles compressor monitoring, Shift M reports a single reading, L lists tracks, U reports undo and redo, "
        "O opens connection setup, Escape closes. Shift Alt Home passes the next key through. "
        "Control Tab and Control Shift Tab remain REAPER's native project or dialog shortcuts. "
        "In a supported dialog, Control Windows Tab saves a named control; Windows Tab returns to it.")
LAYER = {"h": "help", "escape": "close", "t": "bookmarks", "o": "setup", "v": "fx",
         "m": "monitor", "shift+m": "compressor", "l": "tracks", "u": "undo_status", **{str(i): f"goto:{i}" for i in range(10)},
         **{f"shift+{i}": f"save:{i}" for i in range(10)}}
DIRECT = {"kasa+z": "layer", "kasa+tab": "last", "kasa+pagedown": "status",
          "alt+shift+home": "pass"}
BRIDGE_NAME = "Kasa REAPER Bridge.lua"
NOT_CONNECTED = ("REAPER is not connected to Kasa. Press the screen reader modifier plus Z, then O, "
                 "for instructions to start the REAPER bridge.")


def is_reaper(name: str) -> bool:
    return (name or "").replace("\\", "/").rsplit("/", 1)[-1].casefold() in (
        "reaper", "reaper.exe", "reaper64", "reaper64.exe")


class Router:
    """An app-only layer, independent of Kasa's global profile layers."""
    def __init__(self):
        self.window = None

    def route(self, gesture: str, hwnd: int, *, active: bool, enabled: bool, editable=False) -> str | None:
        key = canonical_gesture(gesture)
        if not active or not enabled or not hwnd:
            self.window = None
            return None
        if self.window != hwnd:
            self.window = None
        if key in ("kasa+ctrl+shift+k", "kasa+q", "kasa+ctrl+k", "kasa+3", "kasa+1"):
            self.window = None
            return None
        if self.window is not None:
            self.window = None
            key = key.removeprefix("kasa+")
            if any(mod in key.split("+") for mod in ("ctrl", "alt", "win")):
                return None  # native window switching, dialog commands and global rescue keys
            return "reaper:" + LAYER.get(key, "unknown")
        action = DIRECT.get(key)
        if editable and not key.startswith("kasa+"):
            return None  # native editing shortcuts are never taken from text fields
        if action == "layer":
            self.window = hwnd
        return "reaper:" + action if action else None


def mailbox() -> Path:
    from ..core.settings import default_config_dir
    return default_config_dir() / "reaper-bridge"


def install_script(directory: Path | None = None) -> Path:
    """Install script only, not REAPER's keymap or startup scripts."""
    from shutil import copyfile
    folder = directory or Path(os.environ["APPDATA"]) / "REAPER" / "Scripts"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / BRIDGE_NAME
    source = Path(__file__).with_name("reaper_bridge.lua")
    copyfile(source, target)
    return target


class Bridge:
    def __init__(self, root: Path | None = None, timeout: float = 1.4):
        self.root = root or mailbox()
        self.timeout = timeout
        self.lock = threading.Lock()

    def request(self, command: str, valid=lambda: True) -> str:
        """Never block the keyboard hook. Serialize requests and discard revoked replies."""
        if command not in ("status", "last", "bookmarks", "fx", "compressor", "tracks", "undo_status") and not (
                command.startswith(("save:", "goto:")) and command[-1:] in "0123456789"
                and len(command) in (6,)):
            return "Unsupported REAPER command."
        if not self.lock.acquire(blocking=False):
            return "REAPER is busy. Try again."
        req = tmp = reply = None
        try:
            if not valid():
                return ""
            self.root.mkdir(parents=True, exist_ok=True)
            request_id = uuid.uuid4().hex
            req = self.root / "request"
            tmp = self.root / ("request-" + request_id + ".tmp")
            reply = self.root / ("reply-" + request_id)
            tmp.write_text(f"{request_id}\n{command}\n{int(time.time()) + 2}\n", encoding="utf-8")
            os.replace(tmp, req)
            end = time.monotonic() + self.timeout
            while time.monotonic() < end and valid():
                if reply.exists():
                    with reply.open("rb") as f:
                        data = f.read(65537)
                    if len(data) > 65536:
                        return "REAPER response is too large."
                    return data.decode("utf-8", errors="replace").strip() if valid() else ""
                time.sleep(0.025)
            return NOT_CONNECTED if valid() else ""
        except OSError:
            return "Kasa could not communicate with REAPER."
        finally:
            for path in (tmp, reply, req):
                if path is not None:
                    try:
                        path.unlink(missing_ok=True)
                    except OSError:
                        pass
            self.lock.release()

def dialog_key(node) -> str:
    return str(getattr(node, "window_title", "") or "").strip()


def control_identity(node) -> dict | None:
    if (not node or node.is_protected or not node.automation_id or not node.name
            or not node.is_enabled()):
        return None
    return {"id": node.automation_id, "name": node.name, "role": node.role.value,
            "class": node.class_name}


def matches_control(node, saved: dict) -> bool:
    return control_identity(node) == saved


class CompressorFeedback:
    """Speak meaningful changes only; never announce every tiny meter fluctuation."""
    _line = re.compile(r"^(.+): (-?\d+(?:\.\d+)?) decibels gain reduction$")

    def __init__(self, threshold: float = 2.0, interval: float = 2.0):
        self.threshold = threshold
        self.interval = interval
        self.last = {}
        self.last_at = float("-inf")

    def update(self, report: str, now: float) -> str:
        current = {}
        for line in report.splitlines():
            match = self._line.fullmatch(line.strip())
            if match:
                current[match[1]] = float(match[2])
        if not current or now - self.last_at < self.interval:
            return ""
        if (current.keys() == self.last.keys() and
                all(abs(value - self.last[name]) < self.threshold for name, value in current.items())):
            return ""
        self.last = current
        self.last_at = now
        return ". ".join(f"{name}, {value:.1f} decibels gain reduction" for name, value in current.items())
