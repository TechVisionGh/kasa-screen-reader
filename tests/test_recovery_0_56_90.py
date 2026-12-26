"""Second senior review, items 5 and 6: adaptive recovery, manual recovery, separate deadlines, wait times."""
import json
import unittest

from kasa_sr.core.recovery import DEADLINES, Backoff
from kasa_sr.platform_win.uia_helper_client import MAX_RESTARTS, UiaHelperClient


class Schedule(unittest.TestCase):
    def test_5_15_30_60_then_slower_up_to_5_minutes(self):
        now = [0.0]
        b = Backoff(clock=lambda: now[0])
        waits = []
        for _ in range(8):
            b.failed()
            waits.append(b.wait())
        self.assertEqual(waits, [5, 15, 30, 60, 120, 240, 300, 300])

    def test_due_and_success_resets(self):
        now = [0.0]
        b = Backoff(clock=lambda: now[0])
        b.failed()
        self.assertFalse(b.due())
        now[0] = 5.0
        self.assertTrue(b.due())
        b.succeeded()
        self.assertEqual(b.wait(), 0)

    def test_deadlines_are_separate_and_ordered(self):
        self.assertLessEqual(DEADLINES.request_s, DEADLINES.user_response_s)
        self.assertLess(DEADLINES.user_response_s, DEADLINES.worker_stuck_s)
        self.assertLess(DEADLINES.worker_stuck_s, DEADLINES.process_restart_s)


class Proc:
    direct_writes = True

    def __init__(self):
        self.lines, self.killed = [], False
        self.stdin = self
        self.stdout = iter(())

    def write(self, text):
        self.lines.extend(json.loads(l) for l in text.splitlines() if l.strip())

    def flush(self):
        pass

    def poll(self):
        return 0 if self.killed else None

    def kill(self):
        self.killed = True


class Revive(unittest.TestCase):
    def make(self):
        self.now = 100.0
        self.procs = []
        c = UiaHelperClient(spawn=lambda: self.procs.append(Proc()) or self.procs[-1], clock=lambda: self.now)
        c._watch = lambda: None
        return c

    def test_one_failure_after_a_revive_turns_it_off_again(self):
        c = self.make()
        c.disabled = True
        c.revive()
        self.assertFalse(c.disabled)
        c.start()
        c._restart("test failure")
        self.assertTrue(c.disabled)  # no restart loop: Kasa's schedule paces the next try
        self.assertEqual(len(self.procs), 1)
        self.assertGreater(len(c._restarts), MAX_RESTARTS)

    def test_wait_behind_a_busy_request_is_recorded(self):
        c = self.make()
        got = []
        rid = c.request("wa_find", {}, got.append)
        self.now += 0.9  # 900 ms round trip, 100 ms of it the search itself
        c._on_answer({"id": rid, "ok": True, "found": False, "ms": 100})
        self.assertAlmostEqual(c.waits_ms[-1], 800, delta=1)
        self.assertEqual(c.blocked_waits, 1)
        c.round_trips_ms.append(1.0)
        self.assertIn("behind a busy one", c.stats())


class Command(unittest.TestCase):
    def test_bound_and_free_in_every_profile(self):
        from kasa_sr.core import keyboard_profiles as kp
        for profile in kp.PROFILES:
            for layout in kp.LAYOUTS:
                others = [a for g, a, _ in kp.bindings_for(profile, layout)
                          if g.lower() == "kasa+ctrl+alt+h" and a != "recover_helper"]
                self.assertEqual(others, [], (profile, layout))


if __name__ == "__main__":
    unittest.main()
