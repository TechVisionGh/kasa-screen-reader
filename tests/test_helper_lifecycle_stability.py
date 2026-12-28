"""Regression tests for helper failure isolation and long-running recovery."""
import threading
import unittest

from kasa_sr.core.recovery import Backoff
from kasa_sr.platform_win.uia_helper_client import UiaHelperClient, OUTBOX_SIZE
from test_uia_helper_0_56_83 import FakeProc


class HelperLifecycle(unittest.TestCase):
    def setUp(self):
        self.procs = []
        self.now = 100.0
        self.client = UiaHelperClient(spawn=self.spawn, clock=lambda: self.now)
        self.client._watch = lambda: None
        self.addCleanup(self.client.close)

    def spawn(self):
        proc = FakeProc()
        self.procs.append(proc)
        return proc

    def test_late_success_never_grants_permission_to_move_focus(self):
        got = []
        rid = self.client.request("wa_find", {}, got.append, deadline_s=1)
        self.now += 1.1
        self.client._on_answer({"id": rid, "ok": True, "found": True})
        self.assertEqual(got, [{"ok": True, "moved": False, "reason": "too slow"}])

    def test_cancelled_request_never_calls_back(self):
        got = []
        rid = self.client.request("wa_find", {}, got.append)
        self.client.cancel(rid)
        self.client._on_answer({"id": rid, "ok": True, "found": True})
        self.assertEqual(got, [])
        self.assertNotIn(rid, self.client._pending)

    def test_stale_process_cannot_revive_or_restart_current_process(self):
        self.client.start()
        old = self.procs[-1]
        self.client._restart("test", old)
        new = self.procs[-1]
        self.client._on_answer({"id": 0, "ready": True}, old)
        self.client._on_answer({"id": 1, "pong": True, "busy_ms": 30000}, old)
        self.assertFalse(self.client.ready.is_set())
        self.assertEqual(self.client.worker_busy_ms, 0)
        self.client._restart("stale monitor", old)
        self.assertFalse(new.killed)
        self.assertIs(self.client._proc, new)

    def test_hung_single_worker_is_recovered_even_without_waiting_keys(self):
        self.client.start()
        self.client._on_answer({"id": 0, "ready": True})
        self.client._on_answer({"id": 9, "pong": True, "busy_ms": 21000, "busy_id": 2})
        self.client.check()
        self.assertTrue(self.procs[0].killed)

    def test_outstanding_requests_are_bounded_even_when_pipe_drains(self):
        got = []
        requests = [self.client.request("wa_find", {}, got.append) for _ in range(OUTBOX_SIZE * 3)]
        self.assertEqual(sum(r is not None for r in requests), OUTBOX_SIZE)
        self.assertEqual(len(self.client._pending), OUTBOX_SIZE)

    def test_close_never_writes_to_blocked_pipe_or_resurrects_process(self):
        class Blocked(FakeProc):
            direct_writes = False

            def write(self, text):
                raise AssertionError("shutdown must not write to the pipe")

        self.client._spawn = Blocked
        self.client.start()
        proc = self.client._proc
        self.client.close()
        self.assertTrue(proc.killed)
        self.assertFalse(self.client.start())
        self.assertFalse(self.client.ready.is_set())

    def test_backoff_saturates_after_days_of_failures(self):
        backoff = Backoff()
        backoff.failures = 100000
        self.assertEqual(backoff.wait(), 300.0)


class EventQueueStability(unittest.TestCase):
    def test_background_flood_preserves_focus_and_alert(self):
        from kasa_sr.core.event_pipeline import EventPipeline, AccessibilityEvent, EventType
        from kasa_sr.core.models import AccessibleNode, Role
        pipe = EventPipeline(max_queue_size=2)
        self.addCleanup(pipe.shutdown)
        for event_type, name in [(EventType.FOCUS_CHANGED, "Focus"), (EventType.ALERT, "Alert")]:
            pipe.enqueue(AccessibilityEvent(event_type, AccessibleNode(name, name, Role.TEXT)))
        for i in range(100):
            pipe.enqueue(AccessibilityEvent(EventType.VALUE_CHANGED, AccessibleNode(str(i), str(i), Role.TEXT)))
        got = []
        pipe.drain_ready(got.append)
        self.assertEqual([e.node.name for e in got], ["Focus", "Alert"])

    def test_provider_saturation_does_not_queue_unbounded_work(self):
        from kasa_sr.core.event_pipeline import EventPipeline
        gate = threading.Event()
        pipe = EventPipeline(provider_timeout_s=0.02)
        self.addCleanup(pipe.shutdown)
        self.addCleanup(gate.set)
        for _ in range(2):
            self.assertIsNone(pipe.query_provider_isolated(lambda: gate.wait(2)))
        ran = []
        for _ in range(100):
            self.assertIsNone(pipe.query_provider_isolated(lambda: ran.append(True)))
        self.assertEqual(pipe.provider_timeouts, 2)
        self.assertEqual(ran, [])
        gate.set()
        pipe.shutdown()
        self.assertEqual(ran, [])


if __name__ == "__main__":
    unittest.main()
