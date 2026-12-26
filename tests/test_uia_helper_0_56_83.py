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
    def GetParentElement(self, el):
        return el.parent


class FakeUia:
    def __init__(self):
        self.focus, self.searches = None, 0
        self.ControlViewWalker = Walker()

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
        self.assertEqual((r["reason"], r["row"], r["of"]), ("edge", 5, 5))
        self.assertEqual(uia.searches, 2)  # the message itself and its box; never the window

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
        original = box.FindAllBuildCache

        def search_then_user_moves(*a):
            found = original(*a)
            uia.focus = rows[0]  # the user pressed another key while the search ran
            return found
        box.FindAllBuildCache = search_then_user_moves
        r = wa_move(uia, False, "42.2", "", (), time.monotonic() + 2, lambda: False, is_row)
        self.assertEqual(r["reason"], "focus moved")
        self.assertIs(uia.focus, rows[0])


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

    def test_overdue_search_restarts_and_fails_its_callback(self):
        client = self.make()
        got = []
        client.request("wa_move", {}, got.append, deadline_s=1.0)
        client._on_answer({"id": 0, "ok": True, "ready": True})
        self.now += 4.5
        client._last_pong = self.now  # pings fine: only the search is stuck
        client.check()
        self.assertEqual(got[0]["error"], "helper restarted")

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
        self.assertTrue(got and all(not a["ok"] for a in got))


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
