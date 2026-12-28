"""WhatsApp Desktop support: incoming and outgoing messages, typing / recording, voice notes, media, chat inbox.

Built on Chat Media Access 1.0.9, the NVDA add-on by Tech Vision GH (the author of Kasa), moved from NVDA's
IAccessible2 objects to UI Automation. What it does, without any key press:

* new messages in the open chat are spoken once, with the sender in groups ("Kofi: see you at 5");
* messages you send are confirmed ("You sent: on my way");
* "Ama is typing", "Kofi is recording audio", "Ama and Kofi are typing";
* voice notes with sender and length, stickers / photos / videos / GIFs by type;
* a per-chat inbox of messages received this session (Kasa+Shift+W), newest received (Kasa+Alt+W);
* Kasa+Alt+Shift+W moves to the newest message. Escape and Ctrl+W close the chat.

Privacy (as in the add-on): only the open chat is read, nothing is written to disk, nothing is sent anywhere.
Background reading (another app in front) is off unless you turn it on.
"""
from __future__ import annotations

import queue
import re
import threading
import time
import traceback
from collections import OrderedDict, deque
from datetime import datetime
from typing import Any, Callable, List, Optional, Tuple

from . import chat_format as fmt
from .chat_rows import (activity_from_text, chat_list_activity, direction_from_classes, header_title_and_activity, hide_sender_number,
                        is_marked_row, old_message_time, recent_message_time, recent_outgoing_text, row_message)
from .chat_tracker import Message, Tracker

WHATSAPP_PROCESSES = ("whatsapp.root", "whatsapp", "whatsappdesktop")
MAIN_LANDMARK = 80002
P_NAME, P_TYPE, P_CLASS, P_AID, P_LANDMARK = 30005, 30003, 30012, 30011, 30157
T_TEXT, T_BUTTON, T_GROUP, T_LINK, T_EDIT, T_DATAITEM, T_IMAGE = 50020, 50000, 50026, 50005, 50004, 50029, 50006


def is_whatsapp(app_name: str) -> bool:
    return (app_name or "").lower().removesuffix(".exe") in WHATSAPP_PROCESSES


def is_composer(name: str, aid: str = "") -> bool:
    """Distinguish the message box from search and other editable controls."""
    label = " ".join((name or "").casefold().split()).rstrip(" .…")
    identifier = (aid or "").casefold()
    return label in ("type a message", "message", "message input", "write a message", "message composer", "message input box") \
        or "compose" in identifier or "message-input" in identifier


class CachedNode:
    """A plain snapshot of one element (read in one cross-process call for the whole chat)."""

    __slots__ = ("el", "name", "ctype", "cls", "aid", "children")

    def __init__(self, el, name, ctype, cls, aid, children):
        self.el, self.name, self.ctype, self.cls, self.aid, self.children = el, name, ctype, cls, aid, children


def parse_pane(pane: CachedNode) -> Tuple[str, Optional[Tuple[str, str]], List[Tuple[Message, Any]], bool]:
    """(title, activity, [(message, element)], has_composer) from a snapshot of WhatsApp's chat pane.

    Pure logic over CachedNode trees, so it is unit tested with hand-made trees.
    """
    top = pane
    while len(top.children) == 1:  # wrappers around the whole pane
        top = top.children[0]
    children = top.children

    def has_rows(n: CachedNode) -> bool:
        return any(is_marked_row(x.cls) or direction_from_classes(x.cls) is not None or x.ctype == T_EDIT
                   for x in _walk(n))

    def explicit_header(n):
        for x in _walk(n):
            marker = (x.aid + " " + x.cls).casefold()
            if any(token in marker for token in ("chat-header", "conversation-header", "chat_header")):
                return True
            if x.ctype == T_BUTTON and re.match(r"(?i)^(group info|contact info|profile details)[\s:,]+", x.name):
                return True
        return False

    header = next((c for c in children if not has_rows(c) and explicit_header(c)), None)
    if header is None and children and not has_rows(children[0]):
        header = children[0]
    # A header with many parts is not the open chat's header but a list of chats (the pane found was wider than
    # the chat). Its "Kofi is typing…" belongs to another chat and is not announced (15 December, other groups).
    header_is_list = header is not None and not explicit_header(header) and (
        sum(1 for _ in _walk(header)) > 60 or any(x.ctype == 50007 for x in _walk(header)))
    rest = [child for child in children if child is not header]
    header_items: List[Tuple[str, str]] = []
    if header is not None:
        for n in _walk(header):
            kind = {T_TEXT: "text", T_BUTTON: "button", T_GROUP: "group", T_LINK: "group"}.get(n.ctype, "")
            if kind and n is not header:
                header_items.append((kind, n.name))
        if not header_items and header.name:
            header_items.append(("text", header.name))
    title, activity = header_title_and_activity(header_items)
    if header_is_list:
        title, activity = "", None
    if activity is None and header is not None and not header_is_list:
        # "typing…" can sit in a node of any kind (a span, a group with a child): look at every name.
        for n in _walk(header):
            status = activity_from_text(n.name) if n.name and len(n.name) < 80 else None
            if status and (activity is None or status[1]):
                activity = status

    rows: List[Tuple[Message, Any]] = []
    has_composer = False
    marked_anywhere = any(is_marked_row(n.cls) for c in rest for n in _walk(c))
    loose_activity = None

    def visit(node: CachedNode, parents: List[str]) -> None:
        nonlocal has_composer, loose_activity
        if node.ctype == T_EDIT:
            has_composer = has_composer or is_composer(node.name, node.aid)
            return
        candidate = is_marked_row(node.cls) or direction_from_classes(node.cls) is not None or (
            node.ctype == T_DATAITEM and not marked_anywhere)
        if candidate and (node.name or node.children):
            controls, texts = [], []
            for leaf in _walk(node):
                if leaf is node:
                    continue
                if leaf.ctype == T_BUTTON:
                    controls.append(leaf.name)
                elif leaf.ctype in (T_TEXT, T_IMAGE) and not leaf.children:
                    texts.append(leaf.name)
                for marker in (leaf.aid, *leaf.cls.split()):
                    if marker.casefold() in ("msg-time", "msg-check", "msg-dblcheck", "msg-error"):
                        controls.append(marker)
            msg = row_message(_key(node), node.name, node.cls, list(reversed(parents[-3:])), controls, texts,
                              grid=node.ctype == T_DATAITEM)
            if msg is not None:
                rows.append((msg, node.el))
                return
        if rows and node.name and len(node.name) < 80 and node.ctype not in (T_DATAITEM, 50007):
            # Group chats show "Ama is typing…" below the messages, so only after them; a chat list is before
            # the open chat, and its rows (list items) say who is typing in other chats.
            status = activity_from_text(node.name)
            if status and (loose_activity is None or status[1]):
                loose_activity = status
        for child in node.children:
            visit(child, parents + [node.cls])

    for child in rest:
        visit(child, [top.cls])
    # New WhatsApp builds expose the transient status only in the chat list.
    # Read only the row that matches the independently verified open chat.
    preview_activity = None
    if title and has_composer and not (activity or loose_activity):
        matches = []
        for child in rest:
            if has_rows(child):
                continue
            for item in _walk(child):
                if item.ctype == 50007 and not is_marked_row(item.cls):
                    status = chat_list_activity(item.name, title)
                    if status:
                        matches.append(status)
        if len(matches) == 1:
            preview_activity = matches[0]
    return title, activity or loose_activity or preview_activity, rows, has_composer


def _walk(node: CachedNode):
    stack = [node]
    while stack:
        n = stack.pop()
        yield n
        stack.extend(reversed(n.children))


def _key(node: CachedNode) -> str:
    try:
        rid = node.el.GetRuntimeId()
        return ".".join(str(x) for x in rid)
    except Exception:
        return f"{node.cls}|{node.name}"


class WhatsAppMonitor:  # pragma: no cover - Windows only (logic above is tested)
    INTERVAL, BACKGROUND_INTERVAL = 1.0, 2.0
    REQUEST_LIMIT, REQUEST_BATCH, REQUEST_TTL = 32, 4, 3.0
    REACTION_LIMIT = Tracker.SEEN_LIMIT

    def __init__(self, speak: Callable[[str, bool], None], log: Callable[[str], None],
                 settings: Callable[[], Any], foreground_app: Callable[[], str],
                 composer_focused: Callable[[], bool], show_lines: Callable[[str, List[str]], None],
                 on_chat_change: Optional[Callable[[str, str], None]] = None,
                 foreground_window: Optional[Callable[[], int]] = None) -> None:
        self.speak, self.log, self.settings = speak, log, settings
        self.on_chat_change = on_chat_change
        self.foreground_app, self.composer_focused, self.show_lines = foreground_app, composer_focused, show_lines
        self.tracker = Tracker()
        self.inbox: deque = deque(maxlen=50)      # (chat title, key, text, "HH:MM")
        self.history: deque = deque(maxlen=50)
        self.requests: "queue.Queue[tuple]" = queue.Queue(maxsize=self.REQUEST_LIMIT)
        self._request_lock = threading.Lock()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self.pane = None
        self.hint = None  # the element Kasa last announced in WhatsApp (message box or a message)
        self.pane_key = ""
        self.title = ""
        self.rows: List[Tuple[Message, Any]] = []
        self._last_find = 0.0
        self._errors = 0
        self.foreground_window = foreground_window or (lambda: 0)
        self._pane_hwnd = 0
        self._generation = 0
        self._applied_generation = 0
        self._state_lock = threading.RLock()
        self._next_scan = 0.0
        self._invalid_until = 0.0
        self.thread = threading.Thread(target=self._run, name="kasa-whatsapp", daemon=True)

    # ------------------------------------------------------------------ public
    def start(self) -> None:
        self.thread.start()

    def stop(self) -> None:
        # No more work can enter after shutdown; release queued composer callers immediately.
        with self._request_lock:
            self._stop.set()
            while True:
                try:
                    request = self.requests.get_nowait()
                except queue.Empty:
                    break
                self._discard_request(request)
        self._wake.set()

    def wake(self) -> None:
        self._wake.set()

    @staticmethod
    def _discard_request(request) -> None:
        if request[0] == "composer_step":
            request[-1].put_nowait(None)

    def _offer_request(self, request) -> bool:
        # A slow UIA provider must never block the input thread or accumulate unbounded work.
        with self._request_lock:
            if self._stop.is_set():
                return False
            try:
                self.requests.put_nowait(request)
            except queue.Full:
                return False
        self._wake.set()
        return True

    def request(self, cmd: str) -> bool:
        # Commands belong to the active window and chat, and should not replay minutes later.
        return self._offer_request((cmd, self.foreground_window(), self._generation,
                                    time.monotonic() + self.REQUEST_TTL))

    def invalidate(self) -> None:
        """Stop using a chat as soon as its close/navigation was requested, without waiting on UIA."""
        with self._state_lock:
            self._generation += 1
            self._invalid_until = time.monotonic() + 0.35
            if self.on_chat_change is not None:
                self.on_chat_change(self.title, "")
        self._wake.set()

    def _clear_pane(self) -> None:
        old = self.title
        self.pane, self.pane_key, self.title, self.rows = None, "", "", []
        self.hint = None
        self.tracker.reset()
        self.__dict__.pop("_reactions", None)
        self.__dict__.pop("_reaction_chat", None)
        if old and self.on_chat_change is not None:
            self.on_chat_change(old, "")

    def _apply_invalidation(self) -> None:
        if self._applied_generation != self._generation:
            self._clear_pane()
            self._applied_generation = self._generation
            self._last_find = 0.0
            self._next_scan = 0.0

    # ------------------------------------------------------------------ thread
    def _run(self) -> None:
        # At sign in Windows accessibility may not be ready yet and the first call fails with
        # "Unspecified error". Try again a few times instead of leaving chats unread all session.
        delays = (1.0, 2.0, 4.0, 8.0, 15.0, 30.0)
        for attempt in range(len(delays) + 1):
            if self._start_uia():
                break
            if attempt == len(delays) or self._stop.wait(delays[attempt]):
                return
        self._loop()

    def _start_uia(self) -> bool:
        try:
            import comtypes  # type: ignore
            import comtypes.client  # type: ignore
            try:
                comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
            except OSError:
                pass
            comtypes.client.GetModule("UIAutomationCore.dll")
            from comtypes.gen import UIAutomationClient as UIA  # type: ignore
            try:
                self.uia = comtypes.client.CreateObject(UIA.CUIAutomation8, interface=UIA.IUIAutomation)
                uia2 = self.uia.QueryInterface(UIA.IUIAutomation2)
                uia2.ConnectionTimeout, uia2.TransactionTimeout = 1500, 2000
            except Exception:
                self.uia = comtypes.client.CreateObject(UIA.CUIAutomation, interface=UIA.IUIAutomation)
            cr = self.uia.CreateCacheRequest()
            for pid in (P_NAME, P_TYPE, P_CLASS, P_AID):
                cr.AddProperty(pid)
            cr.TreeScope = 7  # element, children and all descendants: the whole chat in ONE call
            self.cr = cr
        except Exception as exc:
            # Right after Windows starts, UI Automation often refuses the first call (COMError "Unspecified
            # error") and the retry works a moment later. That is not a fault, so it is logged in one line; only
            # a failure that lasts (5 tries) is logged as an error with its details, for problem reports.
            self._start_fails = getattr(self, "_start_fails", 0) + 1
            err = traceback.format_exc()
            if self._start_fails == 1:
                self.log(f"WhatsApp support not ready yet ({type(exc).__name__}); trying again")
            elif self._start_fails == 5 and err != getattr(self, "_start_err", ""):
                self._start_err = err
                self.log("WhatsApp support could not start, trying again:\n" + err)
            return False
        if getattr(self, "_start_fails", 0):
            self.log(f"WhatsApp support started after {self._start_fails} tries")
            self._start_fails = 0
        return True

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self._apply_invalidation()
                self._handle_requests()
                now = time.monotonic()
                if now >= max(self._next_scan, self._invalid_until):
                    started = now
                    self._tick()
                    # Rapid arrows/focus events may wake us hundreds of times. Never hammer a slow webview.
                    cost = time.monotonic() - started
                    interval = self.INTERVAL if is_whatsapp(self.foreground_app()) else self.BACKGROUND_INTERVAL
                    self._next_scan = time.monotonic() + max(interval, min(cost * 2, 8.0))
            except Exception:
                err = traceback.format_exc()
                if err != getattr(self, "_last_err", ""):  # each different problem once, not every second
                    self._last_err = err
                    self.log("WhatsApp check failed:\n" + err)
                self._clear_pane()
                self._next_scan = time.monotonic() + 2.0
            in_front = is_whatsapp(self.foreground_app())
            wait = self.INTERVAL if in_front else self.BACKGROUND_INTERVAL
            next_scan = max(self._next_scan, self._invalid_until)
            if self.requests.empty():
                self._wake.wait(max(0.05, min(wait, next_scan - time.monotonic())))
            self._wake.clear()

    def _tick(self) -> None:
        st = self.settings()
        if not getattr(st, "chat_announcements", True):
            return
        self._apply_invalidation()
        if time.monotonic() < self._invalid_until:
            return
        generation = self._generation
        hwnd = self.foreground_window()
        in_front = is_whatsapp(self.foreground_app())
        if in_front and self._pane_hwnd and hwnd != self._pane_hwnd:
            self._clear_pane()
            self._last_find = 0.0
        background = not in_front
        if background and not (getattr(st, "chat_background", False) and self.pane is not None):
            if self.pane is not None:
                self._clear_pane()
            return
        since = time.monotonic() - self._last_find
        if in_front and ((self.pane is None and since > 2.5) or (since > 10 and not self.rows)):
            self._find_pane()  # rationed: searching the whole window is the slow part
        if self.pane is None:
            return
        t0 = time.monotonic()
        snap = self._snapshot(self.pane)
        if snap is None:
            self._clear_pane()
            return
        title, activity, rows, composer = parse_pane(snap)
        # Do not announce a closed chat, search results, or a stale pane with no verified composer.
        with self._state_lock:
            if generation != self._generation or (in_front and hwnd != self.foreground_window()):
                return
            if not title or not composer:
                self._clear_pane()
                return
            if not background and not is_whatsapp(self.foreground_app()):
                return
            if activity != getattr(self, "_logged_activity", None):  # kind only, never who or what
                self._logged_activity = activity
                self.log(f"whatsapp: activity {activity[0] if activity else 'none'}")
            state = (self.pane_key, bool(rows), bool(title), composer)
            if state != getattr(self, "_logged_state", None):  # diagnostics only when something changes; no content
                self._logged_state = state
                self.log(f"whatsapp: chat pane read, rows={len(rows)} title={'yes' if title else 'no'} "
                         f"composer={'yes' if composer else 'no'} in {int((time.monotonic() - t0) * 1000)} ms")
            if title and self.title and title != self.title and self.on_chat_change is not None:
                try:  # you opened another chat: what was waiting to be read from the old one is dropped
                    self.on_chat_change(self.title, title)
                except Exception:
                    pass
            self.title, self.rows = title or self.title, rows
            self._process(title, activity, [m for m, _ in rows], st, background)

    # ------------------------------------------------------------------ UIA
    def _find_pane(self) -> None:
        import ctypes
        from ctypes import wintypes
        self._last_find = time.monotonic()
        u32 = ctypes.WinDLL("user32")
        u32.GetForegroundWindow.restype = wintypes.HWND
        top = self.uia.ElementFromHandle(u32.GetForegroundWindow())
        cond = self.uia.CreateOrCondition(self.uia.CreatePropertyCondition(P_AID, "main"),
                                          self.uia.CreatePropertyCondition(P_LANDMARK, MAIN_LANDMARK))
        pane = top.FindFirst(4, cond)
        how = "main"
        if not pane:
            pane, how = self._pane_from_ancestors(top), "composer"
        found = bool(pane)  # comtypes returns a NULL pointer, not None, when nothing matches
        if found != bool(getattr(self, "_logged_find", False)):
            self._logged_find = found
            self.log(f"whatsapp: open chat {'found via ' + how if found else 'not found'}")
        if found:
            key = ".".join(str(x) for x in (pane.GetRuntimeId() or []))
            if key != self.pane_key:
                self.pane_key = key
            self.pane = pane
            self._pane_hwnd = self.foreground_window()
        else:
            self._clear_pane()

    def _pane_from_ancestors(self, top):
        """The new WhatsApp has no id="main": start from the message box (or the message Kasa last read) and go
        up until the container also holds message rows. That container is the open chat."""
        starts = []
        hint = self.hint
        if hint:
            starts.append(hint)
        try:
            edits = top.FindAll(4, self.uia.CreatePropertyCondition(P_TYPE, T_EDIT))
            for i in range(min(edits.Length if edits else 0, 4)):
                starts.append(edits.GetElement(i))
        except Exception:
            pass
        walker = self.uia.ControlViewWalker
        for start in starts:
            cur = start
            for _level in range(9):
                try:
                    cur = walker.GetParentElement(cur)
                except Exception:
                    break
                if not cur:
                    break
                try:
                    snap = self._snapshot(cur)
                except Exception:
                    continue  # one container refusing to answer must not stop the search
                if snap is None:
                    continue
                _t, _a, rows, _c = parse_pane(snap)
                if _t and _c and rows and any(is_marked_row(n.cls) for n in _walk(snap)):
                    return cur
                if len(list(_walk(snap))) > 6000:
                    break  # this is the whole window: the start was not inside a chat
        return None

    def _snapshot(self, pane) -> Optional[CachedNode]:
        el = pane.BuildUpdatedCache(self.cr)

        remaining = 8000

        def build(e, depth: int) -> CachedNode:
            nonlocal remaining
            remaining -= 1
            def get(pid, default=""):
                try:
                    v = e.GetCachedPropertyValue(pid)
                    return v if isinstance(v, type(default)) else default
                except Exception:
                    return default
            kids = []
            if depth < 30 and remaining > 0:
                try:
                    arr = e.GetCachedChildren()
                    for i in range(arr.Length if arr else 0):
                        if remaining <= 0:
                            break
                        kids.append(build(arr.GetElement(i), depth + 1))
                except Exception:
                    pass
            return CachedNode(e, (get(P_NAME) or "").strip(), get(P_TYPE, 0), get(P_CLASS), get(P_AID), kids)

        node = build(el, 0)
        return node if node.children else None

    # ------------------------------------------------------------------ speech
    def _process(self, title: str, activity, messages: List[Message], st, background: bool) -> None:
        now = time.monotonic()
        tracker = self.tracker
        same_title = (title or "").casefold()
        if getattr(self, "_composer_title", "") != same_title:
            self._composer_title, self._composer_seen_at = same_title, float("-inf")
        if not background and self.composer_focused():
            self._composer_seen_at = now
        recent_composer = not background and now - getattr(self, "_composer_seen_at", float("-inf")) <= 5.0
        tracker.update(
            ("whatsapp", self.pane_key), messages, now,
            media_announcement=fmt.media_announcement,
            text_announcement=lambda t: fmt.text_announcement(hide_sender_number(t)),
            outgoing_announcement=fmt.confirmed_outgoing_announcement if getattr(st, "chat_announce_outgoing", True) else None,
            continuity=(title or "").casefold(), recent_incoming=recent_message_time, old_message=old_message_time,
            recent_outgoing=recent_outgoing_text if recent_composer else None,
        )
        stamp = datetime.now().strftime("%H:%M")
        seen = {(c, k) for c, k, _t, _s in self.inbox}
        for key, text in tracker.take_received():
            if (title, key) not in seen:
                self.inbox.append((title, key, text, stamp))
        for text in tracker.take_recorded():
            self.history.append(fmt.history_entry(title, text))
        parts = []
        previous_activity = tracker.activity
        if tracker.new_activity(activity, now):
            option = "chat_announce_typing" if activity[0] == "typing" else "chat_announce_recording"
            if getattr(st, option, True) and (background or is_whatsapp(self.foreground_app())):
                text = ("WhatsApp. " if background else "") + fmt.activity_announcement(activity)
                # A temporary typing-speech gate is not a successful announcement.
                # Retry only while the next snapshot still reports this activity.
                if self.speak(text, True) is False:
                    tracker.activity = previous_activity
        if tracker.pending:
            parts.append(tracker.speech(summarize=False, summary=fmt.new_messages))
        parts.extend(self._reaction_changes(title, messages, st))
        if parts and (background or is_whatsapp(self.foreground_app())):
            text = ("WhatsApp. " if background else "") + " ".join(p for p in parts if p)
            self.speak(text, False)

    def _reaction_changes(self, title: str, messages: List[Message], st) -> List[str]:
        """Reactions added, changed or removed on messages in the open chat (yours or anyone's)."""
        seen = self.__dict__.setdefault("_reactions", OrderedDict())
        chat = (title or "").casefold()
        new_chat = getattr(self, "_reaction_chat", None) != chat
        if new_chat:
            seen.clear()
            self._reaction_chat = chat
        out = []
        for m in messages:
            old = seen.get(m.key)
            seen[m.key] = m.reactions
            seen.move_to_end(m.key)
            if not new_chat and old is not None and old != m.reactions:
                if getattr(st, "chat_announce_reactions", True):
                    out.append(fmt.reaction_announcement(m, m.reactions))
        while len(seen) > self.REACTION_LIMIT:
            seen.popitem(last=False)
        return out

    # ------------------------------------------------------------------ commands
    def _handle_requests(self) -> None:
        # Let incoming messages and typing/recording scans run between command batches.
        for _ in range(self.REQUEST_BATCH):
            if self._stop.is_set():
                return
            try:
                request = self.requests.get_nowait()
            except queue.Empty:
                return
            cmd, hwnd, generation, deadline, *args = request
            if (self._stop.is_set() or time.monotonic() >= deadline
                    or (cmd != "history" and (generation != self._generation
                        or hwnd != self.foreground_window() or not is_whatsapp(self.foreground_app())))):
                self._discard_request(request)
                continue
            self._active_request = None if cmd == "history" else (hwnd, generation, deadline)
            try:
                if cmd == "composer_step":
                    self._composer_step_now(deadline, *args)
                else:
                    getattr(self, "_cmd_" + cmd, lambda: None)()
            finally:
                self._active_request = None

    def composer_step(self, canceled, action=None, expected=None):
        """Inspect or act on the live composer using the monitor's UI Automation thread."""
        reply = queue.Queue(maxsize=1)
        if not self._offer_request(("composer_step", self.foreground_window(), self._generation,
                                    time.monotonic() + self.REQUEST_TTL, canceled, action, expected, reply)):
            return None  # never authorize an action when the queue is full or stopped
        try:
            return reply.get(timeout=self.REQUEST_TTL)
        except queue.Empty:
            return None

    def _composer_step_now(self, deadline, canceled, action, expected, reply):
        def current():
            return (not self._stop.is_set() and time.monotonic() < deadline
                    and not canceled() and self._request_current())

        result = None
        try:
            if current():
                snapshot = self._composer_snapshot()
                if snapshot is not None and current():
                    if action is None:
                        result = snapshot
                    elif snapshot == expected:
                        result = action()
        except Exception:
            pass  # A missing or changed accessibility provider cannot authorize an action.
        finally:
            reply.put_nowait(result)

    def _composer_snapshot(self):
        hwnd = self.foreground_window()
        if (not is_whatsapp(self.foreground_app()) or time.monotonic() < self._invalid_until):
            return None
        if self.pane is None or self._pane_hwnd != hwnd:
            self._find_pane()
        if self.pane is None or self._pane_hwnd != hwnd:
            return None
        tree = self._snapshot(self.pane)
        if tree is None:
            return None
        title, _, _, has_composer = parse_pane(tree)
        if not title or not has_composer:
            return None
        focused = self.uia.GetFocusedElement()
        if (not focused or focused.CurrentIsPassword or not focused.CurrentIsEnabled
                or focused.CurrentControlType != T_EDIT
                or not is_composer(focused.CurrentName, focused.CurrentAutomationId)):
            return None
        if not any(item.ctype == T_EDIT and self.uia.CompareElements(item.el, focused)
                   for item in _walk(tree)):
            return None
        if focused.GetCurrentPropertyValue(30046) is True:  # Value.IsReadOnly
            return None
        draft = focused.GetCurrentPropertyValue(30045)  # Value.Value
        if not isinstance(draft, str):
            from comtypes.gen.UIAutomationClient import IUIAutomationTextPattern
            pattern = focused.GetCurrentPattern(10014)
            if not pattern:
                return None
            draft = pattern.QueryInterface(IUIAutomationTextPattern).DocumentRange.GetText(2001)
            if isinstance(draft, str):
                draft = draft.removesuffix("\r")  # UI Automation document terminator
        if not isinstance(draft, str) or len(draft) > 2000:
            return None
        pane_id, composer_id = tuple(self.pane.GetRuntimeId()), tuple(focused.GetRuntimeId())
        if not pane_id or not composer_id or not self.uia.CompareElements(focused, self.uia.GetFocusedElement()):
            return None
        return (hwnd, self._generation, pane_id, composer_id, title), draft

    def _request_current(self) -> bool:
        context = getattr(self, "_active_request", None)
        return not self._stop.is_set() and (context is None or (
            context[:2] == (self.foreground_window(), self._generation)
            and time.monotonic() < context[2] and is_whatsapp(self.foreground_app())))

    def _ensure_rows(self) -> bool:
        generation, hwnd = self._generation, self.foreground_window()
        if not is_whatsapp(self.foreground_app()) or time.monotonic() < self._invalid_until:
            return False
        if self.pane is None or (self._pane_hwnd and self._pane_hwnd != hwnd):
            self._find_pane()
        if self.pane is None:
            return False
        snap = self._snapshot(self.pane)
        if snap is None:
            return False
        title, _a, rows, _c = parse_pane(snap)
        with self._state_lock:
            if generation != self._generation or hwnd != self.foreground_window() or not title or not (_c or rows):
                return False
            self.title, self.rows = title, rows
            return True

    def _cmd_focus_messages(self) -> None:
        """Go to the newest message so the arrows can read the conversation."""
        ready = self._ensure_rows()
        if not self._request_current():
            return
        if not ready or not self.rows:
            self.speak("No messages to read in this chat.", True)
            return
        message, el = self.rows[-1]
        try:
            el.SetFocus()
        except Exception:
            self.speak(self._row_text(message), True)

    def _cmd_latest(self) -> None:
        ready = self._ensure_rows()
        if not self._request_current():
            return
        if not ready:
            self.speak("No open WhatsApp chat.", True)
            return
        incoming = [m for m, _ in self.rows if m.incoming]
        if not incoming:
            self.speak("No received message in this chat yet.", True)
            return
        self.speak(self._row_text(incoming[-1]), True)

    def _cmd_inbox(self) -> None:
        ready = self._ensure_rows()
        if not self._request_current():
            return
        if not ready:
            self.speak("No open WhatsApp chat.", True)
            return
        items = [f"{s}. {t}" for c, _k, t, s in reversed(self.inbox) if c == self.title]
        if not items:
            self.speak("No incoming messages captured for this chat yet.", True)
            return
        self.show_lines(f"Inbox for {self.title}", items)

    def _cmd_history(self) -> None:
        if not self.history:
            self.speak("No chat announcements yet.", True)
            return
        self.show_lines("Recent chat announcements", list(reversed(self.history)))

    @staticmethod
    def _row_text(message: Message) -> str:
        if message.voice_note or message.media_kind:
            return fmt.media_announcement(message)
        text = fmt.text_announcement(message.text)
        return text if message.incoming else f"You: {text}"


__all__ = ["WhatsAppMonitor", "parse_pane", "CachedNode", "is_whatsapp", "activity_from_text"]
