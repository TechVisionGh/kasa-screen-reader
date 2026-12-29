"""0.56.83, senior engineering decision 1: slow UI Automation searches run in a helper process.

The search is tested with a fake WhatsApp tree; the server with real JSON lines; the client with a fake process
whose answers the test controls (heartbeat, deadline, restart limit, stale answers). A real helper process is
started too (python -m kasa_sr.platform_win.uia_helper) to measure the round trip, with a fake UI Automation."""
import io
import json
import subprocess
import sys
import threading
import time
import unittest

from kasa_sr.platform_win import uia_helper
from kasa_sr.platform_win.uia_helper import Server, wa_move
from kasa_sr.platform_win.uia_helper_client import UiaHelperClient, helper_command


# ----------------------------------------------------------------------------------- a fake WhatsApp tree
class El:
    def __init__(self, rid, name="", cls="", kind=50025, children=(), uia=None):
        self.rid, self.name, self.cls, self.kind = rid, name, cls, kind
        self.children, self.parent, self.uia = list(children), None, uia
        for c in self.children:
            c.parent = self
        self.CurrentControlType = kind

    def GetRuntimeId(self):
        return self.rid

    @property
    def CurrentName(self):
        return self.name

    @property
    def CurrentClassName(self):
        return self.cls

    def FindFirst(self, scope, condition):
        return next(iter(self.descendants()), None)

    def GetCachedPropertyValue(self, pid):
        return {30000: self.rid, 30003: self.kind, 30005: self.name, 30012: self.cls}[pid]

    def descendants(self):
        for c in self.children:
            yield c
            yield from c.descendants()

    def FindAllBuildCache(self, scope, condition, cache):
        self.uia.searches += 1
        return Found(list(self.descendants()))

    def SetFocus(self):
        self.uia.focus = self


class Found:
    def __init__(self, items):
        self.items, self.Length = items, len(items)

    def GetElement(self, i):
        return self.items[i]


class Walker:
    def __init__(self, uia=None):
        self.uia = uia

    def GetParentElement(self, el):
        return el.parent

    def _sibling(self, el, step):
        if el.parent is None:
            return None
        kids = el.parent.children
        i = kids.index(el) + step
        if self.uia is not None:
            self.uia.hops += 1
        return kids[i] if 0 <= i < len(kids) else None

    def GetNextSiblingElement(self, el):
        return self._sibling(el, 1)

    def GetPreviousSiblingElement(self, el):
        return self._sibling(el, -1)


class FakeUia:
    def __init__(self):
        self.focus, self.searches, self.hops = None, 0, 0
        self.ControlViewWalker = Walker(self)

    def CreatePropertyCondition(self, pid, value):
        return (pid, value)

    def CreateCacheRequest(self):
        class Cache:
            def AddProperty(self, pid):
                pass
        return Cache()

    def GetFocusedElement(self):
        return self.focus


def chat(uia, n=5):
    rows = [El((42, i), f"Message number {i} from Ama, 10:0{i} AM", "focusable-list-item", uia=uia) for i in range(n)]
    box = El((42, 99), "", "", kind=50033, children=rows, uia=uia)
    window = El((42, 1), "WhatsApp", "", kind=50032, children=[box], uia=uia)
    return window, box, rows


def is_row(cls, role, label):
    return "focusable-list-item" in cls


class Search(unittest.TestCase):
    def test_moves_down_and_up_from_the_stuck_message(self):
        uia = FakeUia()
        _, _, rows = chat(uia)
        uia.focus = rows[2]
        r = wa_move(uia, False, "42.2", "", (), time.monotonic() + 2, lambda: False, is_row)
        self.assertTrue(r["moved"])
        self.assertIs(uia.focus, rows[3])
        uia.focus = rows[2]
        wa_move(uia, True, "42.2", "", (), time.monotonic() + 2, lambda: False, is_row)
        self.assertIs(uia.focus, rows[1])

    def test_finds_a_rebuilt_message_by_its_text_and_skips_its_copies(self):
        uia = FakeUia()
        _, box, rows = chat(uia)
        copy = El((42, 77), rows[2].name, "focusable-list-item", uia=uia)
        box.children.insert(3, copy)
        copy.parent = box
        uia.focus = rows[2]
        r = wa_move(uia, False, "no-such-key", rows[2].name[:60], (), time.monotonic() + 2, lambda: False, is_row)
        self.assertTrue(r["moved"])
        self.assertIs(uia.focus, rows[3])

    def test_edge_is_reported_and_the_window_is_never_searched(self):
        uia = FakeUia()
        _, _, rows = chat(uia)
        uia.focus = rows[4]
        r = wa_move(uia, False, "42.4", "", (), time.monotonic() + 2, lambda: False, is_row)
        self.assertFalse(r["moved"])
        self.assertEqual(r["reason"], "edge")
        self.assertEqual(uia.searches, 0)  # found by stepping to siblings; the window is never searched

    def test_cancel_and_time_limit(self):
        uia = FakeUia()
        _, _, rows = chat(uia)
        uia.focus = rows[2]
        self.assertEqual(wa_move(uia, False, "42.2", "", (), time.monotonic() + 2, lambda: True, is_row)["reason"],
                         "cancelled")
        self.assertEqual(wa_move(uia, False, "42.2", "", (), time.monotonic() - 1, lambda: False, is_row)["reason"],
                         "time limit")
        self.assertIs(uia.focus, rows[2])

    def test_never_pulls_back_when_focus_moved_meanwhile(self):
        uia = FakeUia()
        _, box, rows = chat(uia)
        uia.focus = rows[2]
        original = uia.ControlViewWalker.GetNextSiblingElement

        def step_then_user_moves(el):
            found = original(el)
            uia.focus = rows[0]  # the user pressed another key while the search ran
            return found
        uia.ControlViewWalker.GetNextSiblingElement = step_then_user_moves
        r = wa_move(uia, False, "42.2", "", (), time.monotonic() + 2, lambda: False, is_row)
        self.assertEqual(r["reason"], "focus moved")
        self.assertIs(uia.focus, rows[0])


class QuickSearch(unittest.TestCase):
    """0.56.85: the message beside the stuck one, found by stepping to siblings, never searching the chat."""

    def test_next_message_without_any_full_search(self):
        uia = FakeUia()
        _, _, rows = chat(uia, n=120)
        uia.focus = rows[60]
        r = wa_move(uia, False, "42.60", "", (), time.monotonic() + 2, lambda: False, is_row)
        self.assertTrue(r["moved"] and r["quick"])
        self.assertIs(uia.focus, rows[61])
        self.assertEqual(uia.searches, 0)
        self.assertLessEqual(uia.hops, 3)

    def test_steps_over_date_lines_and_read_more_copies(self):
        uia = FakeUia()
        _, box, rows = chat(uia)
        date = El((42, 500), "TODAY", "", kind=50020, uia=uia)
        copy = El((42, 501), rows[2].name, "focusable-list-item", uia=uia)
        for at, el in ((3, copy), (4, date)):
            box.children.insert(at, el)
            el.parent = box
        uia.focus = rows[2]
        r = wa_move(uia, False, "42.2", "", (), time.monotonic() + 2, lambda: False, is_row)
        self.assertTrue(r["moved"])
        self.assertIs(uia.focus, rows[3])

    def test_message_in_a_wrapper(self):
        uia = FakeUia()
        inner = [El((7, i), f"Wrapped message {i} from Kofi, 9:1{i} AM", "focusable-list-item", uia=uia)
                 for i in range(3)]
        wrappers = [El((8, i), "", "x1n2onr6", kind=50026, children=[m], uia=uia) for i, m in enumerate(inner)]
        El((9, 0), "", "", kind=50033, children=wrappers, uia=uia)
        uia.focus = inner[0]
        self.assertTrue(wa_move(uia, False, "7.0", "", (), time.monotonic() + 2, lambda: False, is_row)["moved"])
        self.assertIs(uia.focus, inner[1])

    def test_edge_found_quickly(self):
        uia = FakeUia()
        _, _, rows = chat(uia)
        uia.focus = rows[0]
        r = wa_move(uia, True, "42.0", "", (), time.monotonic() + 2, lambda: False, is_row)
        self.assertEqual((r["moved"], r["reason"]), (False, "edge"))
        self.assertEqual(uia.searches, 0)


class FindThenFocus(unittest.TestCase):
    """0.56.87 (concern B): the helper's search only finds; focus moves on a separate, checked request."""

    def test_up_recovers_from_native_jump_to_newest(self):
        from kasa_sr.platform_win.uia_helper import wa_find
        uia = FakeUia()
        _, _, rows = chat(uia, n=12)
        uia.focus = rows[11]  # WhatsApp rebuilt the list and jumped to the newest message
        r = wa_find(uia, True, "42.6", rows[6].name, (), time.monotonic() + 2,
                    lambda: False, is_row, verify_up=True)
        self.assertTrue(r["found"], r)
        self.assertIs(r["_el"], rows[5])
        self.assertIs(uia.focus, rows[11])  # the find phase must not move focus

    def test_up_that_already_worked_needs_no_focus_restore(self):
        from kasa_sr.platform_win.uia_helper import wa_find
        uia = FakeUia()
        _, _, rows = chat(uia, n=12)
        uia.focus = rows[5]
        r = wa_find(uia, True, "42.6", rows[6].name, (), time.monotonic() + 2,
                    lambda: False, is_row, verify_up=True)
        self.assertTrue(r["found"], r)
        self.assertIs(r["_el"], rows[5])
        self.assertEqual(uia.searches, 0)

    def test_up_at_loaded_top_recovers_anchor_after_jump(self):
        from kasa_sr.platform_win.uia_helper import wa_find
        uia = FakeUia()
        _, _, rows = chat(uia, n=12)
        uia.focus = rows[-1]
        r = wa_find(uia, True, "42.0", rows[0].name, (), time.monotonic() + 2,
                    lambda: False, is_row, verify_up=True)
        self.assertTrue(r["found"], r)
        self.assertIs(r["_el"], rows[0])
        self.assertEqual(r["steps_done"], 0)

    def test_up_does_not_guess_when_anchor_missing(self):
        from kasa_sr.platform_win.uia_helper import wa_find
        uia = FakeUia()
        _, _, rows = chat(uia, n=12)
        uia.focus = rows[-1]
        r = wa_find(uia, True, "missing", "A different group message that is no longer loaded", (),
                    time.monotonic() + 2, lambda: False, is_row, verify_up=True)
        self.assertFalse(r["found"], r)

    def test_up_does_not_guess_ambiguous_text_anchor(self):
        from kasa_sr.platform_win.uia_helper import wa_find
        uia = FakeUia()
        _, _, rows = chat(uia, n=12)
        rows[6].name = rows[4].name
        uia.focus = rows[11]
        r = wa_find(uia, True, "missing", rows[4].name, (), time.monotonic() + 2,
                    lambda: False, is_row, verify_up=True)
        self.assertFalse(r["found"], r)
        self.assertEqual(r["reason"], "ambiguous anchor")

    def test_steps_and_separate_focus(self):
        from kasa_sr.platform_win.uia_helper import wa_find
        uia = FakeUia()
        _, _, rows = chat(uia, n=10)
        uia.focus = rows[2]
        r = wa_find(uia, False, "42.2", "", (), time.monotonic() + 2, lambda: False, is_row, steps=3)
        self.assertTrue(r["found"])
        self.assertIs(r["_el"], rows[5])
        self.assertIs(uia.focus, rows[2])  # nothing moved yet

    def test_steps_stop_at_the_last_message(self):
        from kasa_sr.platform_win.uia_helper import wa_find
        uia = FakeUia()
        _, _, rows = chat(uia, n=4)
        uia.focus = rows[2]
        r = wa_find(uia, False, "42.2", "", (), time.monotonic() + 2, lambda: False, is_row, steps=5)
        self.assertIs(r["_el"], rows[3])
        self.assertEqual(r["steps_done"], 1)

    def test_server_find_then_focus_and_expiry(self):
        uia = FakeUia()
        _, _, rows = chat(uia)
        uia.focus = rows[1]
        out = io.StringIO()
        server = Server(uia, out=out, is_message_row=is_row)
        server.work_one({"id": 1, "op": "wa_find", "up": False, "last_key": "42.1"})
        found = json.loads(out.getvalue().splitlines()[-1])
        self.assertTrue(found["found"])
        self.assertIs(uia.focus, rows[1])
        server.work_one({"id": 2, "op": "wa_focus", "target_key": found["target_key"], "expect_key": "42.1"})
        self.assertTrue(json.loads(out.getvalue().splitlines()[-1])["moved"])
        self.assertIs(uia.focus, rows[2])
        # the same found message cannot be used twice, and an unknown one is refused
        server.work_one({"id": 3, "op": "wa_focus", "target_key": found["target_key"], "expect_key": "42.2"})
        self.assertEqual(json.loads(out.getvalue().splitlines()[-1])["reason"], "expired")

    def test_focus_refused_when_focus_or_window_changed(self):
        from kasa_sr.platform_win.uia_helper import apply_focus
        uia = FakeUia()
        _, _, rows = chat(uia)
        uia.focus = rows[0]
        self.assertEqual(apply_focus(uia, rows[3], "42.1")["reason"], "focus moved")
        uia.focus = rows[1]
        self.assertEqual(apply_focus(uia, rows[3], "42.1", hwnd=7, foreground=lambda: 9)["reason"], "window changed")
        self.assertIs(uia.focus, rows[1])

    def test_ping_reports_the_worker(self):
        out = io.StringIO()
        server = Server(FakeUia(), out=out, is_message_row=is_row)
        server._busy = (4, time.monotonic() - 2.0)
        server.handle({"id": 9, "op": "ping"})
        pong = json.loads(out.getvalue().splitlines()[-1])
        self.assertEqual(pong["busy_id"], 4)
        self.assertGreaterEqual(pong["busy_ms"], 1900)


class WorkerHealth(unittest.TestCase):
    def test_stuck_worker_with_newer_requests_is_replaced(self):
        logs, procs, now = [], [], [100.0]
        client = UiaHelperClient(log=logs.append, spawn=lambda: procs.append(FakeProc()) or procs[-1],
                                 clock=lambda: now[0])
        client._watch = lambda: None
        first = client.request("wa_find", {}, lambda a: None, deadline_s=30)
        client.request("wa_find", {}, lambda a: None, deadline_s=30)
        client._on_answer({"id": 0, "ok": True, "ready": True})
        client._on_answer({"id": 99, "ok": True, "pong": True, "busy_id": first, "busy_ms": 9000})
        client._ping_sent[99] = now[0]
        client.check()
        self.assertTrue(procs[0].killed)
        self.assertTrue(any("search worker was stuck" in line for line in logs))

    def test_busy_worker_without_waiting_requests_is_left_alone(self):
        procs, now = [], [100.0]
        client = UiaHelperClient(spawn=lambda: procs.append(FakeProc()) or procs[-1], clock=lambda: now[0])
        client._watch = lambda: None
        first = client.request("wa_find", {}, lambda a: None, deadline_s=30)
        client._on_answer({"id": 0, "ok": True, "ready": True})
        client._on_answer({"id": 98, "ok": True, "pong": True, "busy_id": first, "busy_ms": 9000})
        client.check()
        self.assertFalse(procs[0].killed)


class ServerLines(unittest.TestCase):
    def test_ping_search_and_superseded(self):
        uia = FakeUia()
        _, _, rows = chat(uia)
        uia.focus = rows[1]
        out = io.StringIO()
        server = Server(uia, out=out, is_message_row=is_row)
        lines = [json.dumps({"id": 1, "op": "ping"}),
                 json.dumps({"id": 2, "op": "wa_move", "up": False, "last_key": "42.1"}),
                 json.dumps({"id": 3, "op": "nope"}), json.dumps({"op": "quit"})]
        server.serve(lines)
        answers = {a["id"]: a for a in map(json.loads, out.getvalue().splitlines())}
        self.assertTrue(answers[1]["pong"])
        self.assertTrue(answers[2]["moved"])
        self.assertFalse(answers[3]["ok"])
        # an older search behind a newer one is answered "superseded", not run
        server2 = Server(uia, out=io.StringIO(), is_message_row=is_row)
        server2._newest = 9
        server2.work_one({"id": 4, "op": "wa_move"})
        self.assertIn("superseded", server2.out.getvalue())


# ------------------------------------------------------------------------------------------ the client
class FakeProc:
    direct_writes = True  # the test reads what was written at once (no writer thread)

    def __init__(self):
        self.lines, self.killed, self.alive = [], False, True
        self.stdin = self
        self.stdout = iter(())

    def write(self, text):
        self.lines.extend(json.loads(l) for l in text.splitlines() if l.strip())

    def flush(self):
        pass

    def poll(self):
        return None if self.alive and not self.killed else 0

    def kill(self):
        self.killed = True


class Client(unittest.TestCase):
    def make(self):
        self.now = 100.0
        self.procs = []
        self.logs = []

        def spawn():
            proc = FakeProc()
            self.procs.append(proc)
            return proc
        client = UiaHelperClient(log=self.logs.append, spawn=spawn, clock=lambda: self.now)
        client._watch = lambda: None  # the test drives the heartbeat
        return client

    def test_request_never_blocks_and_answers_reach_the_callback(self):
        client = self.make()
        got = []
        rid = client.request("wa_move", {"up": True}, got.append)
        self.assertEqual(self.procs[0].lines[-1]["op"], "wa_move")
        client._on_answer({"id": rid, "ok": True, "moved": True})
        self.assertTrue(got[0]["moved"])

    def test_heartbeat_restarts_a_silent_helper(self):
        client = self.make()
        client.start()
        client._on_answer({"id": 0, "ok": True, "ready": True})
        self.now += 5
        client.check()
        self.assertTrue(self.procs[0].killed)
        self.assertEqual(len(self.procs), 2)

    def test_slow_search_is_not_a_hang(self):
        """0.56.85 (owner's test, 12:16): a search WhatsApp keeps waiting is answered "too slow" to Kasa, but the
        helper, which still answers pings, is not ended for it. Only a search far past its limit ends it."""
        client = self.make()
        got = []
        client.request("wa_move", {}, got.append, deadline_s=1.0)
        client._on_answer({"id": 0, "ok": True, "ready": True})
        self.now += 4.5
        client._last_pong = self.now  # pings fine: only the search is slow
        client.check()
        self.assertEqual(got[0]["reason"], "too slow")
        self.assertFalse(self.procs[0].killed)
        client.request("wa_move", {}, got.append, deadline_s=1.0)
        self.now += 14
        client._last_pong = self.now
        client.check()
        self.assertTrue(self.procs[0].killed)

    def test_restart_loop_is_stopped(self):
        client = self.make()
        client.start()
        for _ in range(4):
            client._restart("test")
        self.assertTrue(client.disabled)
        self.assertIsNone(client.request("wa_move", {}, lambda a: None))
        self.assertTrue(any("stays off" in line for line in self.logs))

    def test_round_trip_stats(self):
        client = self.make()
        client.start()
        client._on_answer({"id": 0, "ok": True, "ready": True})
        client.check()
        ping = self.procs[0].lines[-1]
        self.now += 0.004
        client._on_answer({"id": ping["id"], "ok": True, "pong": True})
        self.assertIn("median 4.0 ms", client.stats())

    def test_command(self):
        self.assertEqual(helper_command("python", frozen=False)[1:], ["-m", "kasa_sr.platform_win.uia_helper"])
        self.assertEqual(helper_command(r"C:\\Kasa\\KasaScreenReader.exe", frozen=True)[-1], "--uia-helper")


class PipeNeverBlocks(unittest.TestCase):
    """Concern D: a helper that stops reading its pipe must not block the caller of request()."""

    def test_blocked_pipe_does_not_block_requests(self):
        gate = threading.Event()

        class Stuck(FakeProc):
            direct_writes = False

            def write(self, text):
                gate.wait(5)  # the helper stopped reading: a real pipe write would block here

        procs = []
        client = UiaHelperClient(spawn=lambda: procs.append(Stuck()) or procs[-1])
        client._watch = lambda: None
        started = time.perf_counter()
        answers = [client.request("wa_find", {"up": True}, lambda a: None) for _ in range(100)]
        took = (time.perf_counter() - started) * 1000
        gate.set()
        self.assertLess(took, 100)
        self.assertTrue(any(a is None for a in answers))  # once the outbox is full, requests are refused, not waited on


class RealProcess(unittest.TestCase):
    """A real second process talking JSON lines: measures what the extra process costs."""

    def test_round_trip_through_a_real_process(self):
        code = ("import sys, json;"
                "from kasa_sr.platform_win.uia_helper import Server;"
                "s = Server(object(), is_message_row=lambda *a: False);"
                "s.send({'id': 0, 'ok': True, 'ready': True});"
                "s.serve(sys.stdin)")
        import os
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(sys.path))
        proc = subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                text=True, bufsize=1, env=env)
        try:
            self.assertTrue(json.loads(proc.stdout.readline())["ready"])
            trips = []
            for i in range(1, 51):
                t = time.perf_counter()
                proc.stdin.write(json.dumps({"id": i, "op": "ping"}) + "\n")
                proc.stdin.flush()
                self.assertTrue(json.loads(proc.stdout.readline())["pong"])
                trips.append((time.perf_counter() - t) * 1000)
            trips.sort()
            self.assertLess(trips[len(trips) // 2], 20.0)  # median well under the 100 ms speech target
        finally:
            proc.stdin.write('{"op": "quit"}\n')
            proc.stdin.flush()
            proc.wait(5)


if __name__ == "__main__":
    unittest.main()


class NeverBlocks(unittest.TestCase):
    def test_a_frozen_helper_never_holds_up_kasa(self):
        """Stress: the helper stops answering. Sending still returns at once (keys, speech and stop go on), the
        heartbeat ends it, and the search's caller hears that it failed so Kasa can search by itself."""
        logs, procs, now = [], [], [100.0]

        class Frozen(FakeProc):
            pass

        client = UiaHelperClient(log=logs.append, spawn=lambda: procs.append(Frozen()) or procs[-1],
                                 clock=lambda: now[0])
        client._watch = lambda: None
        got = []
        started = time.perf_counter()
        for _ in range(50):  # rapid arrows while the helper is frozen
            client.request("wa_move", {"up": False}, got.append)
        self.assertLess((time.perf_counter() - started) * 1000, 50)
        client._on_answer({"id": 0, "ok": True, "ready": True})
        now[0] += 6
        client.check()
        self.assertTrue(procs[0].killed)
        self.assertTrue(got and all(not a.get("moved") for a in got))


def _has_comtypes() -> bool:
    try:
        import comtypes  # noqa: F401
        return True
    except ImportError:
        return False


@unittest.skipUnless(sys.platform == "win32" and _has_comtypes(), "needs Windows UI Automation and comtypes (the "
                     "built program is checked by build_windows.ps1 with KasaConsole.exe --uia-helper)")
class RealHelperOnWindows(unittest.TestCase):
    """0.56.84: the real helper must start, make its UI Automation and answer. In 0.56.83 it closed at once on
    every start (COM set up twice) and no test noticed, because none started it for real."""

    def test_helper_starts_and_answers(self):
        import os
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(sys.path))
        proc = subprocess.Popen([sys.executable, "-m", "kasa_sr.platform_win.uia_helper"], stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, text=True, bufsize=1, env=env, encoding="utf-8")
        try:
            first = json.loads(proc.stdout.readline())
            self.assertTrue(first.get("ready"), first)
            proc.stdin.write(json.dumps({"id": 5, "op": "ping"}) + "\n")
            proc.stdin.flush()
            self.assertTrue(json.loads(proc.stdout.readline())["pong"])
            proc.stdin.write(json.dumps({"id": 6, "op": "wa_move", "up": False, "deadline_ms": 1500}) + "\n")
            proc.stdin.flush()
            answer = json.loads(proc.stdout.readline())
            self.assertEqual(answer["id"], 6)
            self.assertTrue(answer["ok"], answer)  # no WhatsApp here: "not moved", but a real search ran
        finally:
            try:
                proc.stdin.write('{"op": "quit"}\n')
                proc.stdin.flush()
            except OSError:
                pass
            proc.wait(10)


class HelperNamesTheWindowLikeKasa(unittest.TestCase):
    """Live test, 27 December 08:16: the helper compared the raw foreground window with the app window Kasa sent,
    so every move answered "window changed". It must name the window as Kasa does."""

    def test_uses_kasas_window_mapping(self):
        from unittest import mock
        from kasa_sr.platform_win import uia_helper, winevents
        with mock.patch.object(winevents, "foreground_window", return_value=4242):
            self.assertEqual(uia_helper.foreground_hwnd(), 4242)
