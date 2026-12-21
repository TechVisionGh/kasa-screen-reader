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
        "Modifier plus Page Down reports project and transport status. In Classic, modifier plus Z opens a layer. In every profile, modifier plus Alt plus Shift plus Z opens it. "
        "Then H reads help, T lists track bookmarks, Shift plus a number saves a bookmark, "
        "a number recalls it, V reads effect parameters, M toggles compressor monitoring, Shift M reports a single reading, L lists tracks, U reports undo and redo, "
        "B reads mixer and permits a single adjustment, Control Up or Down changes volume, Control Left or Right changes pan. F begins parameter review, Left and Right move between parameters, P repeats the current parameter. Shift P prepares an edit, Control Shift Up or Down previews a one percent step, Shift Up or Down previews a fine step, Shift Enter applies, Shift Escape cancels. R toggles transport announcements, C reads cursor and play position, S reads time and loop selection, I reviews selected items, A reads record armed tracks, N reviews markers and song regions, G reads tempo and time signature, D reviews selected track routing. O opens connection setup, Escape closes. Shift Alt Home passes the next key through. "
        "Control Tab and Control Shift Tab remain REAPER's native project or dialog shortcuts. "
        "In Classic, in a supported dialog, Control Windows Tab saves a named control; Windows Tab returns to it. "
        "In Classic, in the layer, Shift Home saves a monitor control, and Control Home reads it without moving focus.")
LAYER = {"h": "help", "escape": "close", "t": "bookmarks", "o": "setup", "v": "fx",
         "shift+home": "monitor_save", "ctrl+home": "monitor_read", "m": "monitor", "shift+m": "compressor", "l": "tracks", "u": "undo_status", "b": "mixer", "ctrl+up": "volume_up", "ctrl+down": "volume_down",
         "ctrl+left": "pan_left", "ctrl+right": "pan_right", "f": "param_first",
         "left": "param_prev", "right": "param_next", "p": "param_read", "shift+p": "param_prepare",
         "ctrl+shift+up": "param_preview_up", "ctrl+shift+down": "param_preview_down",
         "shift+up": "param_fine_up", "shift+down": "param_fine_down",
         "shift+enter": "param_apply", "shift+escape": "param_cancel", "r": "transport_monitor", "c": "position",
         "s": "selection", "i": "items", "a": "armed", "n": "markers", "g": "tempo", "d": "routing", **{str(i): f"goto:{i}" for i in range(10)},
         **{f"shift+{i}": f"save:{i}" for i in range(10)}}
UNIVERSAL_LAYER = "kasa+alt+shift+z"
DIRECT = {"kasa+z": "layer", UNIVERSAL_LAYER: "layer", "kasa+tab": "last", "kasa+pagedown": "status",
          "alt+shift+home": "pass"}
BRIDGE_NAME = "Kasa REAPER Bridge.lua"
NOT_CONNECTED = ("REAPER is not connected to Kasa. Press the screen reader modifier plus Alt plus Shift plus Z, then O, "
                 "for instructions to start the REAPER bridge.")


def bridge_health(report: str):
    """Metadata only for watchdog: no project names, routing labels or values."""
    if not report or report == "REAPER is busy. Try again.":
        return None
    codes = {
        NOT_CONNECTED: "not_connected",
        "Kasa could not communicate with REAPER.": "mailbox_error",
        "Unsupported REAPER command.": "unsupported_command",
        "The REAPER command could not be completed.": "command_failed",
        "REAPER response is too large.": "response_limit",
    }
    code = codes.get(report)
    return (False, code) if code else (True, "")


def is_reaper(name: str) -> bool:
    return (name or "").replace("\\", "/").rsplit("/", 1)[-1].casefold() in (
        "reaper", "reaper.exe", "reaper64", "reaper64.exe")


class Router:
    """An app-only layer, independent of Kasa's global profile layers."""
    def __init__(self):
        self.window = None

    def route(self, gesture: str, hwnd: int, *, active: bool, enabled: bool, editable=False, classic=True) -> str | None:
        key = canonical_gesture(gesture)
        if not active or not enabled or not hwnd:
            self.window = None
            return None
        if self.window != hwnd:
            self.window = None
        if not classic and key.startswith("kasa+") and key != UNIVERSAL_LAYER:
            self.window = None
            return None  # preserve ordinary modifier gestures in other profiles
        if key == UNIVERSAL_LAYER:
            self.window = hwnd
            return "reaper:layer"
        if not classic and self.window is None:
            return None
        if key in ("kasa+ctrl+shift+k", "kasa+q", "kasa+ctrl+k", "kasa+3", "kasa+1"):
            self.window = None
            return None
        if self.window is not None:
            self.window = None
            key = key.removeprefix("kasa+")
            if key not in LAYER and any(mod in key.split("+") for mod in ("ctrl", "alt", "win")):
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

    def request(self, command: str, valid=lambda: True, *, background: bool = False) -> str:
        """Never block the keyboard hook. Serialize requests and discard revoked replies."""
        if command not in ("status", "last", "bookmarks", "fx", "compressor", "tracks", "undo_status", "mixer", "volume_up", "volume_down", "pan_left", "pan_right",
                            "param_first", "param_prev", "param_next", "param_read",
                            "param_prepare", "param_preview_up", "param_preview_down",
                            "param_fine_up", "param_fine_down", "param_apply", "param_cancel",
                            "transport", "position", "selection", "items", "armed", "markers", "tempo", "routing") and not (
                command.startswith(("save:", "goto:")) and command[-1:] in "0123456789"
                and len(command) in (6,)):
            return "Unsupported REAPER command."
        # A background sample must never keep an explicit request waiting for
        # the normal bridge timeout. Both paths run outside the keyboard hook.
        if background and command not in ("transport", "compressor"):
            return "Unsupported REAPER background command."
        if not self.lock.acquire(timeout=0 if background else 0.3):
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
            end = time.monotonic() + (min(self.timeout, 0.25) if background else self.timeout)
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


class TransportFeedback:
    """Keep only the latest observed state, retrying when speech becomes idle."""
    def __init__(self):
        self.spoken = None

    def pending(self, report: str) -> str:
        if not re.fullmatch(r"Transport: (?:Stopped|Playing|Paused|Recording|Recording paused)\. Repeat (?:on|off)\.", report):
            return ""
        return report if report != self.spoken else ""

    def mark_spoken(self, report: str) -> None:
        self.spoken = report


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


def dialog_kind(title: str) -> str:
    """Only known English REAPER dialog titles; no substring matches in project titles."""
    title = " ".join((title or "").casefold().strip().split())
    if title in ("actions", "actions list", "action list") or title.startswith("actions:"):
        return "actions"
    if title == "add fx" or title.startswith(("add fx to:", "add fx to ", "add fx:")):
        return "effects"
    for prefix, kind in (("track manager", "tracks"), ("render queue", "render"),
                         ("undo history", "undo"), ("media explorer", "media")):
        if title == prefix or title.startswith(prefix + ":"):
            return kind
    return ""


def dialog_command(gesture: str, node) -> str | None:
    from ..core.models import Role
    if not node or node.is_protected or not is_reaper(node.app_name):
        return None
    kind = dialog_kind(dialog_key(node))
    if not kind:
        return None
    key = canonical_gesture(gesture)
    if key == "kasa+h":
        return "dialog_help"
    if kind in ("actions", "effects") and key in ("ctrl+shift+f", "ctrl+shift+l", "ctrl+shift+c"):
        return {"ctrl+shift+f": "dialog_filter", "ctrl+shift+l": "dialog_results",
                "ctrl+shift+c": "dialog_close"}[key]
    if (kind in ("actions", "tracks", "render", "undo", "media") and
            node.role in (Role.LIST_ITEM, Role.ROW, Role.CELL)):
        match = re.fullmatch(r"kasa\+ctrl\+([0-9])", key)
        if match:
            return "dialog_column:" + str(int(match[1]) or 10)
    return None


def dialog_target_score(kind: str, node) -> int:
    """Recognize only explicit labels and roles. Missing/ambiguous targets fail closed."""
    from ..core.models import Role, State
    if not node or node.is_protected or not node.is_enabled() or node.states & State.OFFSCREEN:
        return 0
    label = " ".join((node.name or "").casefold().replace("&", "").split())
    if kind == "dialog_filter" and node.role == Role.EDIT:
        if label in ("filter", "filter:", "search", "search:", "filter actions", "filter fx"):
            return 2
        if label.startswith(("filter ", "search ")) or label in ("", "edit", "edit field"):
            return 1  # a unique unlabeled edit in a known dialog may receive focus, never text
    if kind == "dialog_results" and node.role in (Role.TABLE, Role.LIST):
        if label in ("actions", "action list", "actions list", "results", "effects", "fx list", "plug-ins", "plugins"):
            return 2
        if label == "":
            return 1
    if kind == "dialog_close" and node.role == Role.BUTTON and label in ("close", "cancel"):
        return 2 if label == "close" else 1
    return 0


def monitored_words(node) -> str:
    if not node or node.is_protected:
        return ""
    return node.to_summary()


def column_words(row, cells, column: int) -> str:
    """Read explicit provider columns or TAB-delimited row text; never split arbitrary punctuation."""
    from ..core.models import Role
    if not row or row.is_protected or not 1 <= column <= 10:
        return ""
    explicit = [(n.table_cell.column, n) for n in cells if n.table_cell is not None]
    if row.table_cell is not None:
        explicit.append((row.table_cell.column, row))
    if explicit:
        # Normalized TableCellInfo is one-based.
        matches = [n for index, n in explicit if index == column]
        if len(matches) == 1:
            return monitored_words(matches[0])
        return ""
    if cells and all(n.role in (Role.CELL, Role.TEXT, Role.EDIT) for n in cells):
        if len(cells) >= column:
            return monitored_words(cells[column - 1])
        return ""
    if "\t" in (row.name or ""):
        values = row.name.split("\t")
        if column <= len(values):
            return f"Column {column}, {values[column - 1].strip() or 'blank'}"
    return ""
