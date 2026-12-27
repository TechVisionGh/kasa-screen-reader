"""Second senior review, item 7: rapid navigation through the WhatsApp safety net."""
import unittest

from test_wa_two_phase_0_56_87 import FakeClient, move, runtime


def press(rt, up):
    rt._last_key += 1  # every arrow is a key
    return move(rt, up)


class Rapid(unittest.TestCase):
    def finds(self, client):
        return [(rid, p) for rid, op, p in client.sent if op == "wa_find"]

    def test_twenty_downs_while_blocked_are_one_search_of_twenty(self):
        client = FakeClient()
        rt = runtime(client)
        for _ in range(20):
            press(rt, False)
        rid, payload = self.finds(client)[-1]
        self.assertEqual((payload["up"], payload["steps"]), (False, 20))
        self.assertEqual(len(client.cancelled), 19)  # each older search cancelled

    def test_twenty_ups(self):
        client = FakeClient()
        rt = runtime(client)
        for _ in range(20):
            press(rt, True)
        self.assertEqual((self.finds(client)[-1][1]["up"], self.finds(client)[-1][1]["steps"]), (True, 20))

    def test_alternating_cancels_out(self):
        client = FakeClient()
        rt = runtime(client)
        for i in range(20):
            press(rt, i % 2 == 1)
        # Down, Up, Down, Up...: the last pair cancels, nothing is searched for
        self.assertIsNone(getattr(rt, "_wa_helper_request", None))
        self.assertTrue(any("cancelled each other" in l for l in rt.logs))

    def test_direction_change_during_a_blocked_search(self):
        client = FakeClient()
        rt = runtime(client)
        for _ in range(3):
            press(rt, False)
        press(rt, True)
        rid, payload = self.finds(client)[-1]
        self.assertEqual((payload["up"], payload["steps"]), (False, 2))

    def test_older_search_answering_late_never_moves_or_changes_the_count(self):
        client = FakeClient()
        rt = runtime(client)
        press(rt, False)
        first = self.finds(client)[0][0]
        press(rt, False)
        client.callbacks[first]({"ok": True, "found": True, "target_key": "1", "start_key": "0", "steps_done": 1})
        self.assertFalse([1 for _, op, _ in client.sent if op == "wa_focus"])
        self.assertEqual(rt._wa_pending_steps, (1, 2))

    def test_committed_move_is_not_counted_again(self):
        client = FakeClient()
        rt = runtime(client)
        press(rt, False)
        rid = self.finds(client)[0][0]
        client.callbacks[rid]({"ok": True, "found": True, "target_key": "1", "start_key": "0", "steps_done": 1})
        press(rt, False)  # after the focus move was sent: one more, not two
        self.assertEqual(self.finds(client)[-1][1]["steps"], 1)

    def test_end_of_loaded_messages_and_slow_search_are_silent(self):
        client = FakeClient()
        rt = runtime(client)
        from kasa_sr.platform_win.runtime import WindowsRuntime
        WindowsRuntime._wa_move_in_helper(rt, False, None, edge_words="End of messages.")
        rid = self.finds(client)[-1][0]
        client.callbacks[rid]({"ok": True, "found": False, "reason": "too slow"})
        self.assertNotIn("End of messages.", rt.said)  # no boundary from an expired search
        self.assertEqual(rt.said, [])  # owner requests silence if navigation did not move
        self.assertTrue(any("too slow" in line for line in rt.logs))
        rt.said.clear()
        WindowsRuntime._wa_move_in_helper(rt, False, None, edge_words="End of messages.")
        rid = self.finds(client)[-1][0]
        client.callbacks[rid]({"ok": True, "found": False, "reason": "edge"})
        self.assertEqual(rt.said, [])
        self.assertTrue(any("verified boundary" in line for line in rt.logs))

    def test_incoming_message_or_loading_key_invalidates_the_focus(self):
        client = FakeClient()
        rt = runtime(client)
        press(rt, False)
        rid = self.finds(client)[0][0]
        rt._wa_chat_generation = 9  # the list was rebuilt for another conversation while loading
        client.callbacks[rid]({"ok": True, "found": True, "target_key": "1", "start_key": "0"})
        self.assertFalse([1 for _, op, _ in client.sent if op == "wa_focus"])


if __name__ == "__main__":
    unittest.main()
