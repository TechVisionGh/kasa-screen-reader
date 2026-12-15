"""vMix: live video production for blind producers.

vMix draws its inputs, preview and output as pictures, so no screen reader can read them. vMix has its own TCP API
on this computer (port 8099): it gives the whole state as XML (every input's name, which is live, which is in
preview, recording, streaming) and takes commands (Cut, Fade, PreviewInput, StartStopRecording...). It can also
send events, so Kasa says what goes live the moment it happens, even when a hardware controller did it.

Only 127.0.0.1 is used. Nothing here speaks: the runtime says what these functions return.
"""
from __future__ import annotations

import socket
import threading
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional
from urllib.parse import quote

PORT = 8099


def is_vmix(app_name: str) -> bool:
    name = (app_name or "").casefold()
    return name.startswith("vmix") and "social" not in name


@dataclass
class Input:
    number: int
    key: str
    title: str
    kind: str = ""
    state: str = ""          # Running, Paused, Completed
    duration: int = 0        # milliseconds
    position: int = 0
    muted: bool = False
    audio: bool = False      # has an audio mixer channel


@dataclass
class State:
    inputs: List[Input] = field(default_factory=list)
    active: int = 0
    preview: int = 0
    overlays: Dict[int, int] = field(default_factory=dict)  # overlay channel -> input number
    recording: bool = False
    streaming: bool = False
    external: bool = False
    fade_to_black: bool = False
    master_volume: Optional[float] = None
    master_muted: bool = False
    version: str = ""

    def title_of(self, number: int) -> str:
        for i in self.inputs:
            if i.number == number:
                return i.title or f"input {number}"
        return f"input {number}" if number else "nothing"


def _bool(text: Optional[str]) -> bool:
    return (text or "").strip().lower() == "true"


def _int(text: Optional[str], default: int = 0) -> int:
    try:
        return int(float((text or "").strip()))
    except ValueError:
        return default


def parse_state(xml_text: str) -> State:
    root = ET.fromstring(xml_text)
    st = State(version=root.findtext("version", ""))
    for el in root.iterfind("inputs/input"):
        st.inputs.append(Input(
            number=_int(el.get("number")), key=el.get("key", ""), title=(el.get("title") or el.text or "").strip(),
            kind=el.get("type", ""), state=el.get("state", ""), duration=_int(el.get("duration")),
            position=_int(el.get("position")), muted=_bool(el.get("muted")), audio=el.get("volume") is not None))
    st.active = _int(root.findtext("active"))
    st.preview = _int(root.findtext("preview"))
    for ov in root.iterfind("overlays/overlay"):
        if (ov.text or "").strip():
            st.overlays[_int(ov.get("number"))] = _int(ov.text)
    st.recording = _bool(root.findtext("recording"))
    st.streaming = _bool(root.findtext("streaming"))
    st.external = _bool(root.findtext("external"))
    st.fade_to_black = _bool(root.findtext("fadeToBlack"))
    master = root.find("audio/master")
    if master is not None:
        try:
            st.master_volume = float(master.get("volume", ""))
        except ValueError:
            st.master_volume = None
        st.master_muted = _bool(master.get("muted"))
    return st


# ------------------------------------------------------------------------------------------- words
def _time(ms: int) -> str:
    s = max(0, ms // 1000)
    return f"{s // 60} minutes {s % 60} seconds" if s >= 60 else f"{s} seconds"


def live_summary(st: State) -> str:
    """Kasa+L: what is live, what is in preview, overlays, and anything on air."""
    parts = [f"Live: {st.title_of(st.active)}", f"Preview: {st.title_of(st.preview)}"]
    for channel in sorted(st.overlays):
        parts.append(f"Overlay {channel}: {st.title_of(st.overlays[channel])}")
    if st.fade_to_black:
        parts.append("Faded to black")
    on_air = [w for w, on in (("recording", st.recording), ("streaming", st.streaming),
                              ("external output", st.external)) if on]
    if on_air:
        parts.append("On air: " + ", ".join(on_air))
    return ". ".join(parts) + "."


def output_summary(st: State) -> str:
    """Kasa+R: recording, streaming and external output, and the master audio."""
    words = [f"Recording {'on' if st.recording else 'off'}", f"streaming {'on' if st.streaming else 'off'}",
             f"external output {'on' if st.external else 'off'}"]
    if st.master_volume is not None:
        words.append(f"master volume {round(st.master_volume)} percent" + (", muted" if st.master_muted else ""))
    return ", ".join(words) + "."


def input_words(st: State, inp: Input) -> str:
    """One line of the inputs list: number, name, kind, and whether it is live or in preview."""
    tags = []
    if inp.number == st.active:
        tags.append("live")
    if inp.number == st.preview:
        tags.append("preview")
    tags += [f"overlay {c}" for c, n in sorted(st.overlays.items()) if n == inp.number]
    if inp.muted and inp.audio:
        tags.append("muted")
    if inp.duration > 0:
        tags.append(f"{_time(inp.position)} of {_time(inp.duration)}" + (", playing" if inp.state == "Running" else ""))
    kind = inp.kind.replace("Blank", "colour").lower()
    return ", ".join([f"{inp.number} {inp.title}", kind] + tags).strip(", ")


# ------------------------------------------------------------------------------------------- events
def event_words(line: str, st: Optional[State]) -> Optional[str]:
    """What to say for a TCP API event line ("ACTS OK Input 3 1"), or None for nothing worth saying."""
    parts = line.strip().split()
    if len(parts) < 4 or parts[0] != "ACTS" or parts[1] != "OK":
        return None
    name, args = parts[2], parts[3:]
    on = args[-1] == "1"
    number = _int(args[0]) if len(args) > 1 else 0
    title = st.title_of(number) if st else f"input {number}"
    if name == "Input" and on:
        return f"Live: {title}."
    if name == "InputPreview" and on:
        return f"Preview: {title}."
    if name in ("Recording", "Streaming", "External") and len(args) == 1:
        what = {"Recording": "Recording", "Streaming": "Streaming", "External": "External output"}[name]
        return f"{what} {'started' if on else 'stopped'}."
    if name.startswith("Overlay") and len(args) > 1 and on:
        return f"{name[:7]} {name[7:]} on: {title}."
    if name == "FadeToBlack" and len(args) == 1:
        return "Faded to black." if on else "Back from black."
    return None


# ------------------------------------------------------------------------------------------- the TCP API
class Client:
    """One request at a time, as vMix asks ("do not send a new request until the previous one has received a
    response")."""

    def __init__(self, port: int = PORT, timeout: float = 1.0) -> None:
        self.port, self.timeout = port, timeout
        self.last_error = ""
        self._lock = threading.Lock()

    def _talk(self, request: str) -> Optional[bytes]:
        with self._lock:
            try:
                with socket.create_connection(("127.0.0.1", self.port), timeout=self.timeout) as s:
                    s.sendall(request.encode("utf-8") + b"\r\n")
                    data = b""
                    while b"\r\n" not in data:
                        chunk = s.recv(65536)
                        if not chunk:
                            break
                        data += chunk
                    head, _, rest = data.partition(b"\r\n")
                    parts = head.decode("utf-8", "replace").split(" ", 2)
                    if len(parts) >= 2 and parts[0] == "XML" and parts[1].isdigit():
                        need = int(parts[1])
                        while len(rest) < need:
                            chunk = s.recv(65536)
                            if not chunk:
                                break
                            rest += chunk
                        self.last_error = ""
                        return rest[:need]
                    self.last_error = "" if len(parts) > 1 and parts[1] == "OK" else head.decode("utf-8", "replace")
                    return head
            except OSError as exc:
                self.last_error = "offline"
                return None

    def state(self) -> Optional[State]:
        raw = self._talk("XML")
        if raw is None or self.last_error:
            return None
        try:
            return parse_state(raw.decode("utf-8-sig", "replace"))
        except ET.ParseError:
            self.last_error = "bad answer"
            return None

    def function(self, name: str, **params) -> bool:
        query = "&".join(f"{k}={quote(str(v), safe='')}" for k, v in params.items())
        raw = self._talk(f"FUNCTION {name} {query}".strip())
        return raw is not None and not self.last_error


def watch(on_line: Callable[[str], None], stop: threading.Event, port: int = PORT) -> None:
    """Listen to vMix's events (SUBSCRIBE ACTS) until ``stop``; reconnects every few seconds while vMix is closed."""
    while not stop.is_set():
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=2.0) as s:
                s.sendall(b"SUBSCRIBE ACTS\r\n")
                s.settimeout(1.0)
                buf = b""
                while not stop.is_set():
                    try:
                        chunk = s.recv(4096)
                    except socket.timeout:
                        continue
                    if not chunk:
                        break
                    buf += chunk
                    while b"\r\n" in buf:
                        line, buf = buf.split(b"\r\n", 1)
                        on_line(line.decode("utf-8", "replace"))
        except OSError:
            pass
        stop.wait(5.0)


NOT_CONNECTED = ("Kasa cannot reach vMix. vMix must be running. If it is, open vMix Settings, the Web Controller "
                 "page, and make sure the TCP API is on. Kasa uses it only on this computer.")

# Keys while vMix is in front; elsewhere the usual Kasa keys apply.
KEYS = {
    "Kasa+L": ("live", 0), "Kasa+I": ("inputs", 0), "Kasa+R": ("outputs", 0), "Kasa+J": ("help", 0),
    "Kasa+C": ("cut", 0), "Kasa+F": ("fade", 0), "Kasa+Alt+R": ("record", 0), "Kasa+Alt+S": ("stream", 0),
    "Kasa+Alt+B": ("black", 0),
}

HELP = ("vMix keys. Kasa plus L says what is live and in preview. Kasa plus I lists the inputs: Up and Down to "
        "choose, Enter puts it in preview, C cuts it live, F fades it live. Kasa plus C cuts preview to live, Kasa "
        "plus F fades. Kasa plus R says recording, streaming and the master audio. Kasa plus Alt plus R starts or "
        "stops recording, Kasa plus Alt plus S starts or stops streaming after you confirm, Kasa plus Alt plus B "
        "fades to black or back. Kasa also says what goes live as it happens.")
