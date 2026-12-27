"""0.56.87, senior engineering review of Batch 1 (26 December): the WhatsApp safety net finds first and moves
focus only after Kasa authorizes it (concern B); arrows pressed while a search runs add up (concern E); when the
helper is resting, Kasa does not search WhatsApp itself (concern A)."""
import time
import types
import unittest

from kasa_sr.platform_win.runtime import WindowsRuntime


class FakeClient:
    disabled = False

    def __init__(self):
        self.sent, self.callbacks, self.cancelled = [], {}, []
        self._ids = iter(range(1, 1000))

    def request(self, op, payload, callback, deadline_s=2.5):
        rid = next(self._ids)
        self.sent.append((rid, op, payload))
        self.callbacks[rid] = callback
        return rid

    def cancel(self, rid):
        self.cancelled.append(rid)


def runtime(client):
    rt = types.SimpleNamespace()
    rt.logs = []
    rt.log = rt.logs.append
    rt.mode = "app"
    rt._loop_state = {"last_node": types.SimpleNamespace(name="Ama: a long story about the trip, 10:01 AM")}
    rt._last_key = 1.0
    rt._last_any_key = lambda: rt._last_key
    rt._window_still_in_front = lambda hwnd: rt.front
    rt.front = True
    rt._uia_helper = lambda: client
    rt.said = []
    rt.say = lambda text, priority=None: rt.said.append(text)
    rt._wa_degraded = lambda: WindowsRuntime._wa_degraded(rt)
    return rt


def move(rt, up=False, token=None):
    return WindowsRuntime._wa_move_in_helper(rt, up, token)


class TwoPhase(unittest.TestCase):
    def test_find_then_authorized_focus(self):
        client = FakeClient()
        rt = runtime(client)
        self.assertTrue(move(rt))
        rid, op, payload = client.sent[0]
        self.assertEqual((op, payload["steps"]), ("wa_find", 1))
        client.callbacks[rid]({"ok": True, "found": True, "target_key": "42.7", "start_key": "42.6", "steps_done": 1})
        rid2, op2, payload2 = client.sent[1]
        self.assertEqual(op2, "wa_focus")
        self.assertEqual((payload2["target_key"], payload2["expect_key"]), ("42.7", "42.6"))

    def test_no_focus_after_another_key_or_window_change_or_new_chat(self):
        for change in ("key", "window", "chat", "mode"):
            client = FakeClient()
            rt = runtime(client)
            move(rt)
            if change == "key":
                rt._last_key = 2.0  # Alt+Tab, typing, Windows+M...
            elif change == "window":
                rt.front = False  # minimised or another window in front
            elif change == "chat":
                rt._wa_chat_generation = 5
            else:
                rt.mode = "browse"
            client.callbacks[1]({"ok": True, "found": True, "target_key": "42.7", "start_key": "42.6"})
            self.assertEqual(len(client.sent), 1, change)  # no wa_focus was ever sent
            self.assertTrue(any("did not move" in line for line in rt.logs), change)

    def test_expired_search_never_moves(self):
        client = FakeClient()
        rt = runtime(client)
        move(rt)
        real = time.monotonic
        try:
            time.monotonic = lambda: real() + 10
            client.callbacks[1]({"ok": True, "found": True, "target_key": "42.7", "start_key": "42.6"})
        finally:
            time.monotonic = real
        self.assertEqual(len(client.sent), 1)


class ArrowsAddUp(unittest.TestCase):
    def test_five_downs_while_searching_move_five(self):
        client = FakeClient()
        rt = runtime(client)
        for _ in range(5):
            move(rt, up=False)
        self.assertEqual([p["steps"] for _, op, p in client.sent], [1, 2, 3, 4, 5])
        self.assertEqual(client.cancelled, [1, 2, 3, 4])  # older searches give way to the one carrying all five

    def test_direction_change_starts_again(self):
        client = FakeClient()
        rt = runtime(client)
        move(rt, up=False)
        move(rt, up=False)
        move(rt, up=True)
        self.assertEqual(client.sent[-1][2]["steps"], 1)


class VerifiedBoundary(unittest.TestCase):
    """Failed ordinary arrows are silent, regardless of direction or timeout; real moves still recover."""

    def test_no_move_is_silent_at_both_edges_and_on_timeout(self):
        for up in (True, False):
            for reason in ("edge", "time limit", "too slow", "unreadable", "too far", "no list"):
                with self.subTest(up=up, reason=reason):
                    client = FakeClient()
                    rt = runtime(client)
                    WindowsRuntime._wa_move_in_helper(rt, up, None,
                        edge_words="Top of loaded messages." if up else "End of messages.")
                    client.callbacks[1]({"ok": True, "found": False, "reason": reason})
                    self.assertEqual(rt.said, [])
                    self.assertEqual(len(client.sent), 1)
                    self.assertIsNone(rt._wa_helper_request)
                    self.assertEqual(rt._wa_pending_steps, (0, 0))
                    self.assertTrue(any(reason in line for line in rt.logs))
                    self.assertTrue(move(rt, up))
                    self.assertEqual(client.sent[-1][1], "wa_find")

    def test_message_beyond_means_moving_not_an_edge(self):
        client = FakeClient()
        rt = runtime(client)
        WindowsRuntime._wa_move_in_helper(rt, False, None, edge_words="End of messages.")
        client.callbacks[1]({"ok": True, "found": True, "target_key": "42.9", "start_key": "42.1"})
        self.assertEqual(rt.said, [])
        self.assertEqual(client.sent[-1][1], "wa_focus")


class Degraded(unittest.TestCase):
    def test_resting_helper_means_no_search_or_announcement(self):
        rt = runtime(None)
        import sys
        real = sys.platform
        try:
            sys.platform = "win32"
            self.assertTrue(move(rt))
            self.assertTrue(move(rt))
        finally:
            sys.platform = real
        self.assertEqual(rt.said, [])
        self.assertTrue(all("does not search WhatsApp itself" in line for line in rt.logs))


if __name__ == "__main__":
    unittest.main()
