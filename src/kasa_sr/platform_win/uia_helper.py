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
def sibling_move(uia, start, up: bool, probe: str, is_message_row, deadline: float, cancelled,
                 start_key: str = "") -> Optional[dict]:
    """The quick way: from the message you are stuck on, ask WhatsApp for the message beside it, one step at a
    time. A handful of calls instead of a search of the whole chat (which took 5 to 14 seconds on 26 December).
    None when it cannot tell (focus is not inside a message): then the full search runs."""
    walker = uia.ControlViewWalker
    focusable = uia.CreatePropertyCondition(KEYBOARD_FOCUSABLE, True)

    def row_name(el):
        try:
            return el.CurrentClassName or "", _text(el.CurrentName)
        except Exception:
            return None

    def is_row(el) -> bool:
        info = row_name(el)
        return info is not None and is_message_row(info[0], "region", info[1])

    # The message itself: focus may be on it, or on something inside it (WhatsApp's box around a message).
    row = start
    for _ in range(4):
        if row and is_row(row):
            break
        try:
            row = walker.GetParentElement(row)
        except Exception:
            row = None
    if not row or not is_row(row):
        return None
    here = row_name(row)[1][:60] or probe

    def target_in(el):
        if is_row(el):
            return el
        try:
            inner = el.FindFirst(TREE_DESCENDANTS, focusable)  # a message inside a wrapper or a day group
        except Exception:
            return None
        return inner if inner and is_row(inner) else None

    calls = 0
    cur = row
    for _level in range(6):  # the message, its wrapper, a day group...
        sib = cur
        for _hop in range(15):
            if cancelled() or time.monotonic() > deadline:
                return {"moved": False, "reason": "cancelled" if cancelled() else "time limit", "quick": True}
            try:
                sib = walker.GetPreviousSiblingElement(sib) if up else walker.GetNextSiblingElement(sib)
            except Exception:
                sib = None
            calls += 1
            if not sib:
                break
            target = target_in(sib)
            if target is None:
                continue  # a date line, "unread messages", an empty spacer
            name = _text(row_name(target)[1] if row_name(target) else "")
            if not name or (len(here) >= 20 and name.startswith(here)):
                continue  # a copy of this message left by Read more
            try:
                if start_key and _key(uia.GetFocusedElement().GetRuntimeId()) != start_key:
                    return {"moved": False, "reason": "focus moved", "quick": True}  # never pull you back
            except Exception:
                pass
            try:
                target.SetFocus()
            except Exception:
                return {"moved": False, "reason": "focus refused", "quick": True}
            return {"moved": True, "quick": True, "calls": calls}
        try:
            parent = walker.GetParentElement(cur)
        except Exception:
            parent = None
        if not parent or parent.CurrentControlType == WINDOW:
            break
        cur = parent
    return {"moved": False, "reason": "edge", "quick": True, "calls": calls}


def wa_move(uia, up: bool, last_key: str, probe: str, kinds: Iterable[int], deadline: float,
            cancelled: Callable[[], bool], is_message_row: Callable[[str, str, str], bool]) -> dict:
    """Move focus to the WhatsApp message above or below the one focus is stuck on. The same rules as Kasa's
    in-process search (runtime._wa_back_to_messages), with UI Automation objects that live only here."""
    started = time.monotonic()
    kinds = set(kinds or ())
    seen = {"levels": 0, "focusable": 0, "rows": 0}
    probe = _text(probe)[:60]
    condition = uia.CreatePropertyCondition(KEYBOARD_FOCUSABLE, True)
    cache = uia.CreateCacheRequest()
    for pid in (RUNTIME_ID, CONTROL_TYPE, NAME, CLASS_NAME):
        cache.AddProperty(pid)
    walker = uia.ControlViewWalker

    def ms() -> int:
        return int((time.monotonic() - started) * 1000)

    def cached(el, pid, default=None):
        try:
            value = el.GetCachedPropertyValue(pid)
            return default if value is None else value
        except Exception:
            return default

    try:
        start = uia.GetFocusedElement()
        start_key = _key(start.GetRuntimeId())
    except Exception:
        return {"moved": False, "reason": "no focus", "ms": ms()}
    quick = sibling_move(uia, start, up, probe, is_message_row, deadline, cancelled, start_key)
    if quick is not None and (quick["moved"] or quick["reason"] in ("edge", "cancelled", "focus moved")):
        quick["ms"] = ms()
        return quick
    edge = None
    cur = start
    for _ in range(20):
        if cur is None or cancelled():
            return {"moved": False, "reason": "cancelled", "ms": ms(), "levels": seen["levels"]}
        if time.monotonic() > deadline:
            return {"moved": False, "reason": "time limit", "ms": ms(), "levels": seen["levels"]}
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
            if here is None and len(probe) >= 20:
                here = next((i for i, n in enumerate(names) if n.startswith(probe)), None)
            if here is not None:
                step = -1 if up else 1
                at = here + step
                while 0 <= at < len(rows) and (not names[at] or (len(probe) >= 20 and names[at].startswith(probe))):
                    at += step  # copies of this message left by Read more, and nameless rows
                if 0 <= at < len(rows):
                    # Stale check: if focus moved since this search began (the user pressed another key, or
                    # WhatsApp moved it), do nothing rather than pull the user back.
                    try:
                        if _key(uia.GetFocusedElement().GetRuntimeId()) != start_key:
                            return {"moved": False, "reason": "focus moved", "ms": ms(), "levels": seen["levels"]}
                    except Exception:
                        pass
                    if cancelled():
                        return {"moved": False, "reason": "cancelled", "ms": ms(), "levels": seen["levels"]}
                    try:
                        rows[at].SetFocus()
                    except Exception:
                        return {"moved": False, "reason": "focus refused", "ms": ms(), "levels": seen["levels"]}
                    return {"moved": True, "row": at + 1, "of": len(rows), "ms": ms(), "levels": seen["levels"]}
                edge = (here + 1, len(rows))
        if found.Length > 1500:
            break
        try:
            cur = walker.GetParentElement(cur)
        except Exception:
            break
    if edge:
        return {"moved": False, "reason": "edge", "row": edge[0], "of": edge[1], "ms": ms(), "levels": seen["levels"]}
    return {"moved": False, "reason": "no list", "ms": ms(), **seen}


# --------------------------------------------------------------------------------------------- the server
class Server:
    """Reads requests, runs them one at a time on one worker thread, keeps only the newest search (older ones are
    stale the moment a newer key arrives), and answers pings at once even while a search runs."""

    def __init__(self, uia, out=None, is_message_row=None, uia_factory=None) -> None:
        self.uia = uia
        self._uia_factory = uia_factory  # UI Automation is made on the worker thread that uses it
        self.out = out or sys.stdout
        self._write_lock = threading.Lock()
        self._jobs: "queue.Queue" = queue.Queue(maxsize=8)
        self._cancelled: set = set()
        self._newest = 0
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
            self.send({"id": rid, "ok": True, "pong": True})
        elif op == "cancel":
            self._cancelled.add(request.get("target"))
        elif op == "wa_move":
            self._newest = max(self._newest, int(rid or 0))
            try:
                self._jobs.put_nowait(request)
            except queue.Full:
                self.send({"id": rid, "ok": False, "error": "busy"})
        elif op == "quit":
            self._jobs.put(None)
        else:
            self.send({"id": rid, "ok": False, "error": f"unknown op {op}"})

    def work_one(self, request: dict) -> None:
        rid = request.get("id")
        if rid in self._cancelled or int(rid or 0) < self._newest:
            self.send({"id": rid, "ok": True, "moved": False, "reason": "superseded", "ms": 0})
            return
        deadline = time.monotonic() + min(5.0, max(0.2, request.get("deadline_ms", 2500) / 1000))
        try:
            result = wa_move(self.uia, bool(request.get("up")), request.get("last_key") or "",
                             request.get("probe") or "", request.get("kinds") or (), deadline,
                             lambda: rid in self._cancelled or int(rid or 0) < self._newest, self.is_message_row)
            self.send({"id": rid, "ok": True, **result})
        except Exception as exc:  # never die on one bad search
            self.send({"id": rid, "ok": False, "error": type(exc).__name__})
        finally:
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
