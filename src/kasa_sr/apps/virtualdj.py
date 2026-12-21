"""VirtualDJ for blind DJs.

VirtualDJ draws its whole screen itself, so no screen reader (NVDA, JAWS, Narrator or Kasa) can read its decks,
browser or settings through the normal Windows accessibility tree. Kasa therefore asks VirtualDJ directly, through
VirtualDJ's own Network Control plugin (Settings, Extensions, Effects, Other, "Network Control"; VirtualDJ Pro
licence). The plugin answers VDJScript queries such as ``deck 1 get_bpm`` on http://127.0.0.1:<port>/query and
runs commands on /execute. No pixels and no text recognition are used for live control.

Rules kept here (from the VirtualDJ accessibility brief):
* Only values VirtualDJ actually returned are spoken. A failed query says so; nothing is guessed.
* Reading never changes what the audience hears: every function in this file only queries, except
  ``VdjClient.execute`` which is used for nothing automatic.
* Answers to an older key press are dropped when a newer one arrives (the runtime keeps a generation number).

Pure logic, testable without Windows or VirtualDJ: give ``deck_summary`` and friends any ``query`` function.
"""
from __future__ import annotations

import re
import ntpath
import time
from dataclasses import dataclass
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable, List, Optional

VDJ_PROCESSES = {"virtualdj", "virtualdj8", "virtualdj_pro", "virtualdj64"}
DEFAULT_PORT = 80

Query = Callable[[str], Optional[str]]


def is_virtualdj(app_name: str) -> bool:
    name = (app_name or "").lower().removesuffix(".exe")
    return name in VDJ_PROCESSES or name.startswith("virtualdj")


class VdjClient:
    """Talks to VirtualDJ's Network Control plugin on this computer only (127.0.0.1)."""

    def __init__(self, port: int = DEFAULT_PORT, password: str = "", timeout: float = 0.8) -> None:
        self.port = int(port or DEFAULT_PORT)
        self.password = password or ""
        self.timeout = timeout
        self.last_error = ""
        self.failed_requests = 0
        self.last_failure = ""

    def _get(self, endpoint: str, script: str) -> Optional[str]:
        url = f"http://127.0.0.1:{self.port}/{endpoint}?" + urllib.parse.urlencode({"script": script})
        req = urllib.request.Request(url)
        if self.password:
            req.add_header("Authorization", "Bearer " + self.password)
        try:
            # Straight to this computer: never through a proxy or VPN set in Windows, which can refuse 127.0.0.1.
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(req, timeout=self.timeout) as r:  # noqa: S310 - fixed local address
                self.last_error = ""
                return r.read(4096).decode("utf-8", "replace").strip()
        except urllib.error.HTTPError as e:
            self.last_error = "password" if e.code in (401, 403) else f"http {e.code}"
        except Exception as e:  # refused, timed out
            self.last_error = "offline" if "refused" in str(e).lower() or "timed out" in str(e).lower() \
                else type(e).__name__
        self.failed_requests += 1
        self.last_failure = self.last_error
        return None

    def query(self, script: str) -> Optional[str]:
        return self._get("query", script)

    def execute(self, script: str) -> bool:
        return (self._get("execute", script) or "").lower() == "true"


# ------------------------------------------------------------------ parsing helpers
def as_bool(value: Optional[str]) -> Optional[bool]:
    v = (value or "").strip().lower()
    if v in ("true", "on", "yes", "1"):
        return True
    if v in ("false", "off", "no", "0"):
        return False
    return None


def as_float(value: Optional[str]) -> Optional[float]:
    m = re.search(r"-?\d+(?:[.,]\d+)?", value or "")
    return float(m.group(0).replace(",", ".")) if m else None


def say_number(x: float, places: int = 1) -> str:
    s = f"{x:.{places}f}".rstrip("0").rstrip(".")
    return s if s not in ("-0", "") else "0"


def say_time(ms: Optional[float]) -> Optional[str]:
    """6 minutes 5 seconds; 45 seconds."""
    if ms is None or ms < 0:
        return None
    total = int(round(ms / 1000.0))
    m, s = divmod(total, 60)
    if m and s:
        return f"{m} minute{'s' if m != 1 else ''} {s} second{'s' if s != 1 else ''}"
    if m:
        return f"{m} minute{'s' if m != 1 else ''}"
    return f"{s} second{'s' if s != 1 else ''}"


def say_pitch(pct: Optional[float]) -> Optional[str]:
    if pct is None:
        return None
    if abs(pct) < 0.05:
        return "pitch at zero"
    return f"pitch {'plus' if pct > 0 else 'minus'} {say_number(abs(pct))} percent"


def _clean(value: Optional[str]) -> str:
    v = (value or "").strip()
    return "" if v.lower() in ("", "false", "true", "null", "none") else v


# ------------------------------------------------------------------ what Kasa says
def deck_summary(q: Query, deck: int) -> str:
    """Deck 1, playing. Asa, Jailer. 124.2 BPM, pitch plus 0.8 percent. 3 minutes 5 seconds left. Loop 4 beats."""
    d = f"deck {deck} "
    loaded = as_bool(q(d + "loaded"))
    if loaded is None:
        return f"Deck {deck}: VirtualDJ did not answer."
    if not loaded:
        return f"Deck {deck} is empty."
    parts: List[str] = []
    playing = as_bool(q(d + "play"))
    audible = as_bool(q(d + "is_audible"))
    state = {True: "playing", False: "paused"}.get(playing, "state unknown") if playing is not None else "state unknown"
    if playing and audible is not None:
        state += ", the audience hears it" if audible else ", not in the mix"
    parts.append(f"Deck {deck}, {state}.")
    title, artist = _clean(q(d + "get_title")), _clean(q(d + "get_artist"))
    if title or artist:
        parts.append(", ".join(x for x in (artist, title) if x) + ".")
    bpm = as_float(q(d + "get_bpm"))
    tempo = []
    if bpm:
        tempo.append(f"{say_number(bpm)} BPM")
    pitch = say_pitch(as_float(q(d + "get_pitch")))
    if pitch:
        tempo.append(pitch)
    if tempo:
        parts.append(", ".join(tempo) + ".")
    left = say_time(as_float(q(d + 'get_time "remain"')))
    if left:
        parts.append(f"{left} left.")
    if as_bool(q(d + "loop")):
        size = as_float(q(d + "get_loop"))
        parts.append(f"Loop {say_number(size)} beats on." if size else "Loop on.")
    if as_bool(q(d + "pfl")):
        parts.append("In headphones.")
    return " ".join(parts)


def deck_time(q: Query, deck: int) -> str:
    left = say_time(as_float(q(f'deck {deck} get_time "remain"')))
    return f"Deck {deck}, {left} left." if left else f"Deck {deck}: time not available."


def deck_tempo(q: Query, deck: int) -> str:
    bpm = as_float(q(f"deck {deck} get_bpm"))
    pitch = say_pitch(as_float(q(f"deck {deck} get_pitch")))
    if not bpm and not pitch:
        return f"Deck {deck}: tempo not available."
    return f"Deck {deck}, " + ", ".join(x for x in (f"{say_number(bpm)} BPM" if bpm else "", pitch or "") if x) + "."


def browsed_short(q: Query) -> str:
    """What the arrow keys land on: "Asa, Jailer, 96 BPM", or the folder name in the folder list."""
    if as_bool(q("browser_window 'folders'")):
        folder = _clean(q("get_browsed_folder"))
        return f"Folder {folder}" if folder else "Folder list"
    artist, title = _clean(q("get_browsed_artist")), _clean(q("get_browsed_title"))
    bpm = as_float(q("get_browsed_bpm"))
    words = [x for x in (artist, title) if x]
    if bpm:
        words.append(f"{say_number(bpm)} BPM")
    if not words:
        path = _clean(q("get_browsed_filepath"))
        if path:
            return ntpath.basename(path.replace("/", "\\")) or "Track details not available"
        return "No track details available"
    return ", ".join(words)


def browsed_full(q: Query) -> str:
    base = browsed_short(q)
    extra = []
    key = _clean(q("get_browsed_key"))
    if key:
        extra.append(f"key {key}")
    length = say_time(as_float(q("get_browsed_song 'songlength'")) )
    if length:
        extra.append(f"length {length}")
    genre = _clean(q("get_browsed_genre"))
    if genre:
        extra.append(f"genre {genre}")
    folder = _clean(q("get_browsed_folder"))
    if folder:
        extra.append(f"in {folder}")
    return base + (". " + ", ".join(extra) + "." if extra else ".")


def mixer_summary(q: Query) -> str:
    parts = []
    xf = as_float(q("crossfader"))
    if xf is not None:
        pct = xf * 100 if xf <= 1 else xf
        if abs(pct - 50) < 2:
            parts.append("Crossfader in the middle")
        else:
            parts.append(f"Crossfader {round(pct)} percent, toward the {'right' if pct > 50 else 'left'} deck")
    master = as_float(q("master_volume"))
    if master is not None:
        parts.append(f"master volume {round(master * 100 if master <= 1 else master)} percent")
    heard, known = [], 0
    for deck in (1, 2, 3, 4):
        state = as_bool(q(f"deck {deck} is_audible"))
        if state is not None:
            known += 1
        if state:
            heard.append(str(deck))
    if heard:
        parts.append("the audience hears deck " + " and ".join(heard))
    elif known == 4:
        parts.append("no deck is audible")
    if known < 4:
        parts.append("some deck audibility states are unavailable" if known else "deck audibility is unavailable")
    return ", ".join(parts).capitalize() + "."


def recording_summary(q: Query) -> str:
    on = as_bool(q("record"))
    if on is None:
        return "Recording: VirtualDJ did not answer."
    if not on:
        return "Not recording."
    t = say_time(as_float(q("get_record_time")))
    msg = _clean(q("get_record_message"))
    return "Recording" + (f", {t}" if t else "") + (f". {msg}" if msg else "") + "."


@dataclass(frozen=True)
class LoadResult:
    code: str
    speech: str
    # Only successful verification clears an earlier failed load; safety refusals are not errors.
    healthy: Optional[bool]


def _same_path(a: str, b: str) -> bool:
    if not a or not b:
        return False
    if ntpath.isabs(a) and ntpath.isabs(b) and (ntpath.splitdrive(a)[0] or ntpath.splitdrive(b)[0]):
        return ntpath.normcase(ntpath.normpath(a)) == ntpath.normcase(ntpath.normpath(b))
    return a == b


def load_selected(client, deck: int, valid=lambda: True, wait=time.sleep, *, verify_valid=None) -> LoadResult:
    """One explicitly requested deck load, verified against VirtualDJ's resulting filepath.

    No action is sent if the song list, selection or playback/audibility state cannot be confirmed.
    After execution, verification can be retried, never execution. A playing partner deck is
    checked for continuity without sending it commands. No filepath is emitted to diagnostics.
    A separate verification guard lets the user navigate after the load was sent.
    """
    def result(code, speech, healthy=None):
        return LoadResult(code, speech, healthy)

    if deck not in (1, 2, 3, 4) or not valid():
        return result("cancelled", "Load cancelled.")
    q, prefix = client.query, f"deck {deck} "
    verify_valid = verify_valid or valid
    if as_bool(q("browser_window 'songs'")) is not True:
        return result("song_list_unknown", "Kasa could not confirm the Songs list. Use Tab to reach Songs, "
                      "select a track and try again.", False)
    path = _clean(q("get_browsed_filepath"))
    if not path:
        return result("no_selection", "Kasa could not identify a selected song. Select one first.", False)
    title = _clean(q("get_browsed_title"))
    artist = _clean(q("get_browsed_artist"))
    label = ", ".join(x for x in (artist, title) if x) or ntpath.basename(path.replace("/", "\\")) or "selected song"
    loaded = as_bool(q(prefix + "loaded"))
    playing = as_bool(q(prefix + "play"))
    audible = as_bool(q(prefix + "is_audible"))
    if playing is True or audible is True:
        return result("deck_busy", f"Deck {deck} is playing or audible. Kasa will not replace it.")
    if loaded is None or playing is None or audible is None:
        return result("deck_state_unknown", f"Could not verify that deck {deck} is safe to load. Nothing was sent.", False)
    # Observe the other deck before loading; never use an active/default-deck command.
    other = 3 - deck if deck in (1, 2) else None
    other_playing = as_bool(q(f"deck {other} play")) if other else None
    other_path = _clean(q(f"deck {other} get_filepath")) if other_playing is True else ""
    other_audible = as_bool(q(f"deck {other} is_audible")) if other_playing is True else None

    def check_partner(outcome):
        if not other or not verify_valid():
            return outcome
        if other_playing is None:
            return result("partner_unverified", outcome.speech + f" Deck {other}'s playback was not available to check.", False)
        if other_playing is not True:
            return outcome
        after_play = as_bool(q(f"deck {other} play"))
        after_path = _clean(q(f"deck {other} get_filepath")) if other_path else ""
        after_audible = as_bool(q(f"deck {other} is_audible")) if other_audible is True else None
        if not verify_valid():
            return outcome
        changed = (after_play is False or (other_path and after_path and not _same_path(other_path, after_path))
                   or (other_audible is True and after_audible is False))
        if changed:
            return result("partner_changed", outcome.speech + f" Attention: deck {other}'s playback, track or audibility "
                          "changed during the load. Check it now. Kasa will not restart it automatically.", False)
        if after_play is None or not other_path or not after_path or (other_audible is True and after_audible is None):
            return result("partner_unverified", outcome.speech + f" Kasa could not verify that deck {other} continued "
                          "playing. Check it.", False)
        if after_play is True:
            words = f" Deck {other} is still playing."
            if other_audible is True and after_audible is True:
                words += " It is still audible."
            return result(outcome.code, outcome.speech + words, outcome.healthy)
        return outcome

    # Recheck the song and the deck immediately before issuing the single explicit command.
    if (not valid() or as_bool(q("browser_window 'songs'")) is not True
            or not _same_path(path, _clean(q("get_browsed_filepath")))):
        return result("selection_changed", "Song selection changed. Nothing was loaded.")
    # A same-track reload could reset its cue point. Leave an already loaded selection alone.
    if loaded and _same_path(path, _clean(q(prefix + "get_filepath"))):
        if valid():
            return result("already_loaded", f"{label} is already loaded on deck {deck}. Nothing was changed.", True)
        return result("cancelled", "Load cancelled.")
    if as_bool(q(prefix + "play")) is not False or as_bool(q(prefix + "is_audible")) is not False:
        return result("deck_changed", f"Deck {deck} is no longer confirmed safe. Nothing was sent.")
    if not valid():
        return result("cancelled", "Load cancelled.")
    accepted = client.execute(prefix + "load")
    # A lost response does not prove the command failed. Read back the deck; never send it again.
    for delay in (0.10, 0.25, 0.50, 0.80):
        if not verify_valid():
            return result("verification_cancelled", "Load was requested; verification was cancelled.", False)
        wait(delay)
        if not verify_valid():
            return result("verification_cancelled", "Load was requested; verification was cancelled.", False)
        if (as_bool(q(prefix + "loaded")) is True
                and _same_path(path, _clean(q(prefix + "get_filepath")))):
            if not verify_valid():
                return result("verification_cancelled", "Load was requested; verification was cancelled.", False)
            return check_partner(result("verified", f"{label} is loaded on deck {deck}.", True))
    if accepted:
        return check_partner(result("load_unverified", f"VirtualDJ accepted the load for deck {deck}, but Kasa could not verify it. "
                                    "Check the deck before retrying.", False))
    return check_partner(result("load_unconfirmed", f"Kasa could not confirm the load on deck {deck}. "
                                "Check the deck before retrying.", False))


# ------------------------------------------------------------------ Kasa Bridge (every VirtualDJ edition)
BRIDGE_NAME = "Kasa Bridge.dll"  # the same as its master effect name, which VirtualDJ may look up by file name
OLD_BRIDGE_NAMES = ("KasaBridge.dll",)  # before 0.55.59: removed so VirtualDJ never loads two copies


def bridge_info(local_appdata: str) -> Optional[tuple]:
    """(port, password) that Kasa Bridge wrote when VirtualDJ loaded it, or None when it is not running."""
    import os
    path = os.path.join(local_appdata or "", "KasaScreenReader", "vdj-bridge.txt")
    try:
        with open(path, encoding="utf-8") as f:
            values = dict(line.strip().split("=", 1) for line in f if "=" in line)
        port, token = int(values.get("port", "0")), values.get("token", "")
        return (port, token) if port and len(token) == 48 else None
    except (OSError, ValueError):
        return None


def virtualdj_folders(documents: str, onedrive: str = "", local_appdata: str = "") -> List[str]:
    """VirtualDJ's home folders on this computer (it keeps its plugins there), found by its settings or database.
    VirtualDJ 2021 and later keep it in AppData\\Local\\VirtualDJ; older versions and some setups in Documents."""
    import os
    found = []
    bases = [local_appdata, documents, os.path.join(onedrive, "Documents") if onedrive else ""]
    for base in bases:
        folder = os.path.join(base, "VirtualDJ") if base else ""
        if not folder or folder in found:
            continue
        if any(os.path.isfile(os.path.join(folder, name)) for name in ("settings.xml", "database.xml")):
            found.append(folder)
    return found


#: Where Kasa Bridge goes: SoundEffect works in every edition (the free one loads plugins only from there);
#: AutoStart is kept for VirtualDJ Pro.
BRIDGE_FOLDERS = ("SoundEffect", "AutoStart")
BRIDGE_EFFECT = "Kasa Bridge"  # the name VirtualDJ shows and keeps in its master effect list


def add_master_effect(settings_path: str) -> str:
    """Put Kasa Bridge in VirtualDJ's master effect slots, which VirtualDJ loads every time it starts (free and Pro).
    Only while VirtualDJ is closed: it rewrites settings.xml when it quits. A copy of the file is kept first.
    Returns 'added', 'present', 'full' (three effects already), or 'failed'."""
    import os
    import re
    import shutil
    try:
        with open(settings_path, "r", encoding="utf-8-sig") as f:
            text = f.read()
    except OSError:
        return "failed"
    match = re.search(r"<masterEffects\s*/>|<masterEffects>(.*?)</masterEffects>", text, re.S)
    effects = [e.strip() for e in (match.group(1) or "").split(",") if e.strip()] if match else []
    if BRIDGE_EFFECT in effects:
        return "present"
    if len(effects) >= 3:
        return "full"
    line = "<masterEffects>" + ",".join(effects + [BRIDGE_EFFECT]) + "</masterEffects>"
    if match:
        text = text[:match.start()] + line + text[match.end():]
    elif "</settings>" in text:
        text = text.replace("</settings>", "\t" + line + "\n</settings>", 1)
    else:
        return "failed"
    try:
        backup = settings_path + ".kasa-backup"
        if not os.path.exists(backup):
            shutil.copyfile(settings_path, backup)
        with open(settings_path, "w", encoding="utf-8", newline="") as f:
            f.write(text)
    except OSError:
        return "failed"
    return "added"


def install_bridge(source: str, vdj_folders: List[str], vdj_running: bool = False) -> str:
    """Put Kasa Bridge in each VirtualDJ's Plugins64\\SoundEffect and AutoStart folders, and in its master effects.
    'installed': something was added or updated (VirtualDJ loads it at its next start); 'current': all in place;
    'close virtualdj': an update or master effect change must wait until VirtualDJ is closed;
    'full': VirtualDJ's three master effect slots are taken; 'not found': no VirtualDJ folder;
    'missing': Kasa's own copy of the bridge is missing; 'failed': could not copy (VirtualDJ holds the old copy,
    or the folder is read-only)."""
    import os
    import shutil
    if not os.path.isfile(source):
        return "missing"
    with open(source, "rb") as f:
        wanted = f.read()

    def same(target: str) -> bool:
        # Compare the bytes: filecmp caches by size and time, so a new bridge of the same size could look current.
        try:
            with open(target, "rb") as f:
                return f.read() == wanted
        except OSError:
            return False
    if not vdj_folders:
        return "not found"
    result, failed, waiting, full = "current", 0, False, False
    for folder in vdj_folders:
        for sub in BRIDGE_FOLDERS:
            target_dir = os.path.join(folder, "Plugins64", sub)
            target = os.path.join(target_dir, BRIDGE_NAME)
            if vdj_running:
                waiting = waiting or not same(target) or any(
                    os.path.exists(os.path.join(target_dir, old)) for old in OLD_BRIDGE_NAMES)
                continue  # never replace or remove a loaded plug-in
            for old in OLD_BRIDGE_NAMES:
                try:
                    os.remove(os.path.join(target_dir, old))
                    result = "installed"
                except OSError:
                    pass  # not there, or the user lacks access
            try:
                if os.path.isfile(target) and same(target):
                    continue
                os.makedirs(target_dir, exist_ok=True)
                shutil.copyfile(source, target)
                result = "installed"
            except OSError:
                failed += 1
        settings = os.path.join(folder, "settings.xml")
        if os.path.isfile(settings):
            if vdj_running:
                waiting = waiting or not _has_master_effect(settings)
            else:
                state = add_master_effect(settings)
                if state == "added":
                    result = "installed"
                full = full or state == "full"
    if failed and result != "installed":
        return "failed"
    if waiting:
        return "close virtualdj"
    if full:
        return "full"
    return result


def _has_master_effect(settings_path: str) -> bool:
    try:
        with open(settings_path, "r", encoding="utf-8-sig") as f:
            text = f.read()
    except OSError:
        return False
    import re
    match = re.search(r"<masterEffects>(.*?)</masterEffects>", text, re.S)
    return bool(match) and BRIDGE_EFFECT in [e.strip() for e in match.group(1).split(",")]


def install_message(result: str) -> str:
    """What Kasa says after installing Kasa Bridge on request."""
    return {
        "installed": "Kasa Bridge is installed and added to VirtualDJ's master effects. Open VirtualDJ, and Kasa "
                     "will read it.",
        "current": "Kasa Bridge is already installed. If VirtualDJ is still silent, close it and open it again.",
        "close virtualdj": "Kasa Bridge installation or update is waiting. Close VirtualDJ, then press Kasa plus Alt plus I "
                           "again, so Kasa can update it without disturbing your decks.",
        "full": "Kasa Bridge is copied, but VirtualDJ's three master effect slots are full. Remove one master "
                "effect in VirtualDJ, close it, then press Kasa plus Alt plus I again.",
        "not found": "Kasa did not find VirtualDJ on this computer. Open VirtualDJ once, close it, then try again.",
        "missing": "Kasa Bridge is missing from Kasa's own folder. Reinstall Kasa, then try again.",
        "failed": "Kasa could not copy Kasa Bridge into VirtualDJ's plugins folder. Close VirtualDJ, then press "
                  "Kasa plus Alt plus I again.",
    }.get(result, "Kasa Bridge could not be installed.")


def not_connected_message(error: str, port: int, bridge_state: str = "") -> str:
    if error == "password":
        return ("VirtualDJ refused Kasa's password. Press Kasa plus K, choose VirtualDJ connection, "
                "and type the password you set in the Network Control plugin.")
    if bridge_state in ("not found", "missing", "failed", "close virtualdj", "full"):
        return "Kasa cannot reach VirtualDJ yet. " + install_message(bridge_state)
    return ("Kasa cannot reach VirtualDJ yet. VirtualDJ draws its own screen, so Kasa reads it through Kasa Bridge, "
            "a small helper in VirtualDJ's plugins folder. Close VirtualDJ and open it again once, so it loads "
            "Kasa Bridge. To install it again, press Kasa plus Alt plus I. This works in the free and Pro editions.")


def guarded_load_key(gesture: str, *, native_enabled: bool, editable: bool) -> Optional[int]:
    """Fixed two-deck destinations, independent of VirtualDJ's active custom mapper."""
    from ..core.input_manager import canonical_gesture
    key = canonical_gesture(gesture)
    explicit = {canonical_gesture("Kasa+Alt+Shift+1"): 1, canonical_gesture("Kasa+Alt+Shift+2"): 2}
    if key in explicit:
        return explicit[key]
    if native_enabled and not editable:
        return {"ctrl+left": 1, "ctrl+right": 2}.get(key)
    return None


# Keys in the VirtualDJ layer: work only while VirtualDJ is in front; elsewhere the usual Kasa keys apply.
KEYS = {
    "Kasa+1": ("deck", 1), "Kasa+2": ("deck", 2), "Kasa+3": ("deck", 3), "Kasa+4": ("deck", 4),
    "Kasa+Alt+1": ("time", 1), "Kasa+Alt+2": ("time", 2),
    "Kasa+Ctrl+1": ("tempo", 1), "Kasa+Ctrl+2": ("tempo", 2),
    "Kasa+B": ("browsed", 0), "Kasa+X": ("mixer", 0), "Kasa+E": ("recording", 0),
    "Kasa+Alt+K": ("mapper", 0), "Kasa+J": ("help", 0), "Kasa+Alt+I": ("install", 0),
}

HELP = ("VirtualDJ keys. Arrows and Tab move as usual and Kasa reads the track or folder. "
        "Kasa plus 1 to 4 reads a deck. Kasa plus Alt plus 1 or 2 is time left. Kasa plus Control plus 1 or 2 is "
        "tempo and pitch. Kasa plus B is the full details of the selected track. Kasa plus X is the mixer. "
        "Kasa plus E is recording. Kasa plus Alt plus K opens your keyboard mappings. Kasa plus Alt plus I installs "
        "Kasa Bridge again. Select a song in the Songs list. Kasa plus Alt plus Shift plus 1 loads deck 1, "
        "and 2 loads deck 2, regardless of the active deck. With guarded load keys on, Control Left and "
        "Control Right do the same outside text fields. Kasa refuses to replace a playing deck and checks "
        "the other playing deck afterward. In VirtualDJ's factory default mapping, Alt 1 plays or pauses "
        "the left deck, Alt 7 the right deck; these play the loaded song, not the highlighted song. "
        "Alt Left and Alt Right move the crossfader. After switching the audio to the other deck, pause "
        "the old deck, select and load the next song, and play it. Custom mappings may differ. Kasa plus Alt plus Shift plus V "
        "repeats this help in every profile. Kasa plus Alt plus Shift plus H reports watchdog status.")

#: keys after which Kasa reads the browser (never swallowed: VirtualDJ still gets them)
BROWSE_VKS = {0x26, 0x28, 0x25, 0x27, 0x21, 0x22, 0x24, 0x23, 0x09}


def bridge_log_tail(local_appdata: str, lines: int = 8) -> str:
    """The last lines Kasa Bridge wrote about what VirtualDJ did with it, for Kasa's log ('' when none)."""
    import os
    path = os.path.join(local_appdata or "", "KasaScreenReader", "vdj-bridge-log.txt")
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            kept = [line.strip() for line in f.read().splitlines() if line.strip()]
            return " | ".join(kept[-lines:])
    except OSError:
        return ""
