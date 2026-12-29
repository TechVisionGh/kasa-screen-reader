"""Kasa's UI Automation helper: a separate process for searches that can be slow (senior engineering decision 1,
26 December).

Why: on 26 December the WhatsApp arrow safety net froze Kasa's focus tracking 31 times, for 5 to 10 seconds, while
it searched a long chat's accessibility tree. Even with a time limit, one slow call into WhatsApp can block the
thread that makes it. Here, that call happens in another process: if WhatsApp stops answering, only the helper
waits, and Kasa goes on reading keys, speaking, stopping speech and switching programs. If the helper itself
stops answering, Kasa ends it and starts a new one (at most three times in ten minutes).

Protocol: one JSON object per line on stdin and stdout, UTF-8.

    → {"id": 7, "op": "ping"}                       ← {"id": 7, "ok": true, "pong": true}
    → {"id": 8, "op": "wa_move", "up": true, "last_key": "42.1234.4.17", "probe": "first 60 letters",
       "kinds": [50025], "deadline_ms": 2500}
    ← {"id": 8, "ok": true, "moved": true, "row": 28, "of": 135, "ms": 412, "levels": 6}
    → {"id": 9, "op": "cancel", "target": 8}

Only serializable data crosses: never a COM object. Message text is used to find the message and is never written
anywhere. The helper uses its own UI Automation object in a multithreaded apartment, and sets UI Automation's own
transaction time limit, so even a single call into a frozen program gives up.

Started as ``KasaConsole.exe --uia-helper`` (or ``python -m kasa_sr.platform_win.uia_helper`` from source).
"""
from __future__ import annotations

import json
import queue
import sys
import threading
import time
from typing import Callable, Iterable, List, Optional

WINDOW = 50032
#: UI Automation property ids
RUNTIME_ID, CONTROL_TYPE, NAME, CLASS_NAME, KEYBOARD_FOCUSABLE = 30000, 30003, 30005, 30012, 30009
TREE_DESCENDANTS = 4


def _text(value) -> str:
    return " ".join((value or "").split())


def _key(rid) -> str:
    try:
        return ".".join(str(x) for x in rid) if rid else ""
    except TypeError:
        return ""


# --------------------------------------------------------------------------------------------- the search
# Search and focus are separate operations (senior engineering review, concern B): a search only FINDS the message
# to go to and remembers it here; focus moves only when Kasa then sends "wa_focus", after checking that the key,
# the window, the conversation and the navigation generation are all still the ones the search was for.

def _row_info(el):
    try:
        return el.CurrentClassName or "", _text(el.CurrentName)
    except Exception:
        return None


def sibling_find(uia, start, up: bool, steps: int, probe: str, is_message_row, deadline: float,
                 cancelled, last_key: str = "", strict_anchor: bool = False) -> Optional[dict]:
    """The quick way: from the message you are stuck on, step to the message beside it ``steps`` times, asking
    WhatsApp only for neighbours: a handful of calls instead of a search of the whole chat (5 to 14 seconds on
    26 December). None when it cannot tell (focus is not inside a message): then the full search runs."""
    walker = uia.ControlViewWalker
    focusable = uia.CreatePropertyCondition(KEYBOARD_FOCUSABLE, True)

    def is_row(el) -> bool:
        info = _row_info(el)
        return info is not None and is_message_row(info[0], "region", info[1])

    row = start
    for _ in range(4):  # focus may be on the message or on something inside it (WhatsApp's box around it)
        if row and is_row(row):
            break
        try:
            row = walker.GetParentElement(row)
        except Exception:
            row = None
    if not row or not is_row(row):
        return None
    # A different focused message is not the requested anchor. The cached search below must
    # locate the original row first; otherwise a native jump to the newest row is reinforced.
    if last_key:
        try:
            info = _row_info(row)
            if _key(row.GetRuntimeId()) != last_key:
                if strict_anchor or len(probe) < 20 or not info or not info[1].startswith(probe):
                    return None
            elif strict_anchor and len(probe) >= 20 and (not info or not info[1].startswith(probe)):
                return None  # the provider reused the id for a different message
        except Exception:
            return None

    def target_in(el):
        if is_row(el):
            return el
        try:
            inner = el.FindFirst(TREE_DESCENDANTS, focusable)  # a message inside a wrapper or a day group
        except Exception:
            return None
        return inner if inner and is_row(inner) else None

    def next_from(origin):
        here = (_row_info(origin) or ("", ""))[1][:60] or probe
        calls, cur = 0, origin
        for _level in range(6):  # the message, its wrapper, a day group...
            sib = cur
            ended = False
            for _hop in range(15):
                if cancelled():
                    return "cancelled", calls
                if time.monotonic() > deadline:
                    return "time limit", calls
                try:
                    sib = walker.GetPreviousSiblingElement(sib) if up else walker.GetNextSiblingElement(sib)
                except Exception:
                    # A failed call is not "no neighbour": it never proves a boundary (second senior review).
                    return "unreadable", calls + 1
                calls += 1
                if not sib:
                    ended = True
                    break
                target = target_in(sib)
                if target is None:
                    continue  # a date line, "unread messages", an empty spacer
                name = (_row_info(target) or ("", ""))[1]
                if not name or (len(here) >= 20 and name.startswith(here)):
                    continue  # a copy of this message left by Read more
                return target, calls
            if not ended:
                return "too far", calls  # 15 things that are not messages: no evidence either way
            try:
                parent = walker.GetParentElement(cur)
            except Exception:
                return "unreadable", calls
            if not parent or parent.CurrentControlType == WINDOW:
                break
            cur = parent
        return "edge", calls

    target, total, moved = row, 0, 0
    for _ in range(max(1, steps)):
        found, calls = next_from(target)
        total += calls
        if isinstance(found, str):
            if moved and found == "edge":
                break  # as far as it goes: the last message that way
            return {"found": False, "reason": found, "quick": True, "calls": total}
        target, moved = found, moved + 1
    return {"found": True, "quick": True, "calls": total, "steps_done": moved, "_el": target}


def wa_find(uia, up: bool, last_key: str, probe: str, kinds: Iterable[int], deadline: float,
            cancelled: Callable[[], bool], is_message_row: Callable[[str, str, str], bool], steps: int = 1,
            verify_up: bool = False) -> dict:
    """Find the WhatsApp message ``steps`` above or below the one focus is stuck on. Nothing is focused here."""
    started = time.monotonic()
    kinds = set(kinds or ())
    seen = {"levels": 0, "focusable": 0, "rows": 0}
    probe = _text(probe)[:60]

    def ms() -> int:
        return int((time.monotonic() - started) * 1000)

    try:
        start = uia.GetFocusedElement()
        start_key = _key(start.GetRuntimeId())
    except Exception:
        return {"found": False, "reason": "no focus", "ms": ms()}
    start_info = _row_info(start)
    if (verify_up and last_key and start_key != last_key and start_info and start_info[1]
            and is_message_row(start_info[0], "region", start_info[1])
            and not (probe and start_info[1].startswith(probe))):
        # Most native arrows already worked. One reverse-neighbour check avoids searching
        # the whole conversation when the row immediately below the current focus is the anchor.
        reverse = sibling_find(uia, start, not up, 1, "", is_message_row, deadline, cancelled)
        if reverse and reverse.get("found"):
            try:
                neighbour = reverse["_el"]
                if (_key(neighbour.GetRuntimeId()) == last_key and
                        (not probe or _text(neighbour.CurrentName).startswith(probe))):
                    return {"found": True, "quick": True, "steps_done": 1, "start_key": start_key,
                            "_el": start, "ms": ms()}
            except Exception:
                pass
    quick = sibling_find(uia, start, up, steps, probe, is_message_row, deadline, cancelled,
                         last_key=last_key, strict_anchor=verify_up)
    if quick is not None and (quick["found"] or quick["reason"] == "cancelled" or
                              (quick["reason"] == "edge" and not (verify_up and start_key != last_key))):
        quick.update(ms=ms(), start_key=start_key)
        return quick
    condition = uia.CreatePropertyCondition(KEYBOARD_FOCUSABLE, True)
    cache = uia.CreateCacheRequest()
    for pid in (RUNTIME_ID, CONTROL_TYPE, NAME, CLASS_NAME):
        cache.AddProperty(pid)
    walker = uia.ControlViewWalker

    def cached(el, pid, default=None):
        try:
            value = el.GetCachedPropertyValue(pid)
            return default if value is None else value
        except Exception:
            return default

    edge = None
    edge_anchor = None
    cur = start
    for _ in range(20):
        if cur is None or cancelled():
            return {"found": False, "reason": "cancelled", "ms": ms(), "levels": seen["levels"]}
        if time.monotonic() > deadline:
            return {"found": False, "reason": "time limit", "ms": ms(), "levels": seen["levels"]}
        try:
            if cur.CurrentControlType == WINDOW:
                break  # the whole window: never searched
            found = cur.FindAllBuildCache(TREE_DESCENDANTS, condition, cache)
            count = min(found.Length, 800)
        except Exception:
            break
        seen["levels"] += 1
        seen["focusable"] = max(seen["focusable"], count)
        rows = []
        for i in range(count):
            try:
                item = found.GetElement(i)
            except Exception:
                continue
            if kinds and cached(item, CONTROL_TYPE) not in kinds:
                continue
            if is_message_row(cached(item, CLASS_NAME, "") or "", "region", cached(item, NAME, "") or ""):
                rows.append(item)
        seen["rows"] = max(seen["rows"], len(rows))
        if len(rows) >= 2:
            keys = [_key(cached(r, RUNTIME_ID)) for r in rows]
            names = [_text(cached(r, NAME, "")) for r in rows]
            here = keys.index(last_key) if last_key and last_key in keys else None
            if here is not None and len(probe) >= 20 and not names[here].startswith(probe):
                here = None  # recycled runtime id, do not trust an unrelated row
            if here is None and len(probe) >= 20:
                matches = [i for i, n in enumerate(names) if n.startswith(probe)]
                if len(matches) == 1:
                    here = matches[0]
                elif len(matches) > 1:
                    return {"found": False, "reason": "ambiguous anchor", "ms": ms(), "levels": seen["levels"]}
            if here is not None:
                step = -1 if up else 1
                at, moved = here, 0
                while moved < max(1, steps):
                    nxt = at + step
                    while 0 <= nxt < len(rows) and (not names[nxt] or (len(probe) >= 20 and names[nxt].startswith(probe))):
                        nxt += step  # copies of this message left by Read more, and nameless rows
                    if not 0 <= nxt < len(rows):
                        break
                    at, moved = nxt, moved + 1
                if moved:
                    return {"found": True, "row": at + 1, "of": len(rows), "ms": ms(), "levels": seen["levels"],
                            "steps_done": moved, "start_key": start_key, "_el": rows[at]}
                edge = (here + 1, len(rows))
                edge_anchor = rows[here]
        if found.Length > 1500:
            break
        try:
            cur = walker.GetParentElement(cur)
        except Exception:
            break
    if edge:
        if verify_up and edge_anchor is not None and last_key and start_key != last_key:
            # Native Up jumped away at the first loaded row. Keep the verified anchor, not the newest row.
            return {"found": True, "row": edge[0], "of": edge[1], "ms": ms(), "levels": seen["levels"],
                    "steps_done": 0, "start_key": start_key, "_el": edge_anchor}
        return {"found": False, "reason": "edge", "row": edge[0], "of": edge[1], "ms": ms(), "levels": seen["levels"]}
    return {"found": False, "reason": "no list", "ms": ms(), **seen}


def foreground_hwnd() -> int:  # pragma: no cover - Windows only
    """The window in front, the same way Kasa itself names it: WhatsApp's web engine window counts as WhatsApp's.
    The raw GetForegroundWindow here never equalled the window Kasa sent (it maps the web engine window to the
    app's), so every focus move answered "window changed" and the helper never moved once in the owner's logs
    (live test, 27 December, 08:16)."""
    try:
        from .winevents import foreground_window
        return int(foreground_window() or 0)
    except Exception:
        try:
            import ctypes
            return int(ctypes.windll.user32.GetForegroundWindow() or 0)
        except Exception:
            return 0


def same_app(a: int, b: int) -> bool:  # pragma: no cover - Windows only
    """Two windows of the same app (WhatsApp's own pop-ups, hover cards and its web engine's windows), and the
    app's main window not minimised. Live test, 27 December 14:35: a WhatsApp window that was not its main one
    came to the front for a moment and the move was refused as "window changed"."""
    try:
        import ctypes
        from ctypes import wintypes
        from .winevents import host_process_id
        u32 = ctypes.windll.user32
        if u32.IsIconic(wintypes.HWND(b)):
            return False
        pids = []
        for h in (a, b):
            pid = wintypes.DWORD()
            u32.GetWindowThreadProcessId(wintypes.HWND(h), ctypes.byref(pid))
            pids.append(host_process_id(int(pid.value)))
        return bool(pids[0]) and pids[0] == pids[1]
    except Exception:
        return False


def apply_focus(uia, target, expect_key: str, hwnd: int = 0, foreground=foreground_hwnd) -> dict:
    """Move focus to a message found earlier, only if nothing has changed: focus is still where the search began
    and the same window is still in front. Checked right before SetFocus, as late as possible."""
    try:
        if expect_key and _key(uia.GetFocusedElement().GetRuntimeId()) != expect_key:
            return {"moved": False, "reason": "focus moved"}  # never pull you back
    except Exception:
        if expect_key:
            return {"moved": False, "reason": "focus could not be verified"}
    front = foreground() if hwnd else 0
    if hwnd and front not in (0, hwnd) and not same_app(front, hwnd):
        return {"moved": False, "reason": "window changed"}  # never restore a window you left or minimised
    try:
        target.SetFocus()
    except Exception:
        return {"moved": False, "reason": "focus refused"}
    return {"moved": True}


def wa_move(uia, up: bool, last_key: str, probe: str, kinds: Iterable[int], deadline: float,
            cancelled: Callable[[], bool], is_message_row: Callable[[str, str, str], bool], steps: int = 1) -> dict:
    """Find and move in one go (tests, and older callers): wa_find then apply_focus."""
    result = wa_find(uia, up, last_key, probe, kinds, deadline, cancelled, is_message_row, steps)
    target = result.pop("_el", None)
    if not result.get("found"):
        result["moved"] = False
        return result
    if cancelled():
        return {**result, "moved": False, "reason": "cancelled"}
    outcome = apply_focus(uia, target, result.get("start_key", ""), foreground=lambda: 0)
    return {**result, **outcome}


# --------------------------------------------------------------------------------------------- the server
class Server:
    """Reads requests, runs searches one at a time on one worker thread, keeps only the newest search (older ones
    are stale once a newer key arrives), and answers pings at once even while a search runs, saying what the worker
    is doing (concern C: the process and its worker are watched separately). Found messages wait in a small store
    for Kasa's "wa_focus"; a found message that is not used within its deadline is forgotten."""

    def __init__(self, uia, out=None, is_message_row=None, uia_factory=None) -> None:
        self.uia = uia
        self._uia_factory = uia_factory  # UI Automation is made on the worker thread that uses it
        self.out = out or sys.stdout
        self._write_lock = threading.Lock()
        self._jobs: "queue.Queue" = queue.Queue(maxsize=8)
        self._cancelled: set = set()
        self._newest = 0
        self._busy: Optional[tuple] = None  # (request id, started) of the search running now
        self._found: dict = {}  # target key -> (element, expires)
        if is_message_row is None:
            from ..apps.chat_rows import is_message_row
        self.is_message_row = is_message_row

    def send(self, message: dict) -> None:
        line = json.dumps(message, ensure_ascii=False)
        with self._write_lock:
            self.out.write(line + "\n")
            self.out.flush()

    def handle(self, request: dict) -> None:
        op, rid = request.get("op"), request.get("id")
        if op == "ping":
            busy = self._busy
            status = {"busy_id": busy[0], "busy_ms": int((time.monotonic() - busy[1]) * 1000)} if busy else {}
            self.send({"id": rid, "ok": True, "pong": True, "queued": self._jobs.qsize(), **status})
        elif op == "cancel":
            self._cancelled.add(request.get("target"))
        elif op in ("wa_move", "wa_find", "wa_focus"):
            if op != "wa_focus":
                self._newest = max(self._newest, int(rid or 0))
            try:
                self._jobs.put_nowait(request)
            except queue.Full:
                self.send({"id": rid, "ok": False, "error": "busy"})
        elif op == "quit":
            self._jobs.put(None)
        else:
            self.send({"id": rid, "ok": False, "error": f"unknown op {op}"})

    def _focus(self, request: dict) -> None:
        rid = request.get("id")
        key = request.get("target_key") or ""
        entry = self._found.pop(key, None)
        if entry is None or time.monotonic() > entry[1]:
            self.send({"id": rid, "ok": True, "moved": False, "reason": "expired"})  # no late side effects
            return
        self.send({"id": rid, "ok": True, **apply_focus(self.uia, entry[0], request.get("expect_key") or "",
                                                         int(request.get("hwnd") or 0))})

    def work_one(self, request: dict) -> None:
        rid = request.get("id")
        if request.get("op") == "wa_focus":
            self._focus(request)
            return
        if rid in self._cancelled or int(rid or 0) < self._newest:
            self.send({"id": rid, "ok": True, "found": False, "moved": False, "reason": "superseded", "ms": 0})
            return
        limit = min(5.0, max(0.2, request.get("deadline_ms", 2500) / 1000))
        deadline = time.monotonic() + limit
        self._busy = (rid, time.monotonic())
        args = (self.uia, bool(request.get("up")), request.get("last_key") or "", request.get("probe") or "",
                request.get("kinds") or (), deadline,
                lambda: rid in self._cancelled or int(rid or 0) < self._newest, self.is_message_row,
                max(1, min(20, int(request.get("steps") or 1))))
        try:
            if request.get("op") == "wa_move":
                result = wa_move(*args)
            else:
                result = wa_find(*args, verify_up=bool(request.get("verify_up")))
                target = result.pop("_el", None)
                if target is not None:
                    try:
                        key = _key(target.GetRuntimeId())
                    except Exception:
                        key = ""
                    if key:
                        now = time.monotonic()
                        self._found = {k: v for k, v in self._found.items() if v[1] > now}
                        self._found[key] = (target, deadline + 1.0)  # usable only until the request's deadline
                        result["target_key"] = key
                    else:
                        result.update(found=False, reason="no key")
            self.send({"id": rid, "ok": True, **result})
        except Exception as exc:  # never die on one bad search
            self.send({"id": rid, "ok": False, "error": type(exc).__name__})
        finally:
            self._busy = None
            self._cancelled.discard(rid)

    def worker(self) -> None:
        if self._uia_factory is not None:
            try:
                self.uia = self._uia_factory()
            except Exception as exc:
                import traceback
                sys.stderr.write(time.strftime("%Y-%m-%dT%H:%M:%S ") + traceback.format_exc() + "\n")
                self.send({"id": 0, "ok": False, "error": f"no UI Automation: {type(exc).__name__}"})
                return
            self.send({"id": 0, "ok": True, "ready": True})
        while True:
            request = self._jobs.get()
            if request is None:
                return
            self.work_one(request)

    def serve(self, lines: Iterable[str]) -> None:
        thread = threading.Thread(target=self.worker, name="kasa-uia-helper-worker", daemon=True)
        thread.start()
        for line in lines:
            line = line.strip()
            if not line:
                continue
            try:
                request = json.loads(line)
            except ValueError:
                continue
            self.handle(request)
            if request.get("op") == "quit":
                break
        self._jobs.put(None)
        thread.join(2.0)


def make_uia():  # pragma: no cover - Windows only
    """A UI Automation object for the calling thread. Called on the worker thread itself, which joins the
    multithreaded apartment: the 0.56.83 helper called CoInitializeEx on its main thread, which comtypes had already
    set up as single-threaded, so it raised and the helper closed at once, three times, then stayed off (owner's
    log, 26 December, 11:37). Kasa's own reader has always caught that error; so does this now."""
    import comtypes
    import comtypes.client
    try:
        comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
    except OSError:
        pass  # this thread is already initialised
    comtypes.client.GetModule("UIAutomationCore.dll")
    from comtypes.gen import UIAutomationClient as UIA  # type: ignore
    try:
        uia = comtypes.client.CreateObject(UIA.CUIAutomation8, interface=UIA.IUIAutomation)
    except Exception:
        uia = comtypes.client.CreateObject(UIA.CUIAutomation, interface=UIA.IUIAutomation)
    try:
        uia2 = uia.QueryInterface(UIA.IUIAutomation2)
        # UI Automation's own limits: a single call into a program that has stopped answering gives up.
        uia2.ConnectionTimeout = 1500
        uia2.TransactionTimeout = 2000
    except Exception:
        pass
    return uia


def _error_file():  # pragma: no cover - Windows only
    import os
    base = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "KasaScreenReader")
    os.makedirs(base, exist_ok=True)
    return open(os.path.join(base, "uia_helper_errors.txt"), "a", encoding="utf-8", buffering=1)


def main() -> int:  # pragma: no cover - Windows only
    # COM in this process is multithreaded: set before comtypes is first imported, so no thread here is a
    # single-threaded apartment that would need a message pump.
    sys.coinit_flags = 0
    import traceback
    errors = _error_file()
    sys.stderr = errors
    try:
        sys.stdin.reconfigure(encoding="utf-8")
        sys.stdout.reconfigure(encoding="utf-8")
        server = Server(None, uia_factory=make_uia)
        server.serve(sys.stdin)
    except Exception:
        errors.write(time.strftime("%Y-%m-%dT%H:%M:%S ") + traceback.format_exc() + "\n")
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
