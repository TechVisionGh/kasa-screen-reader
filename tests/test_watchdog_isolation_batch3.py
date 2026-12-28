"""The maintenance watchdog must never wait on a failing optional component."""
import threading
import time
import unittest
from unittest.mock import Mock, patch

from kasa_sr.core.watchdog import WatchdogHealth, WatchdogJobs


def wait_for(fn, timeout=2.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if fn():
            return True
        time.sleep(0.005)
    return bool(fn())


class IndependentWatchdog(unittest.TestCase):
    def test_stuck_optional_check_does_not_block_keyboard_or_speech(self):
        entered = threading.Event()
        release = threading.Event()
        health = WatchdogHealth(lambda _: None)
        jobs = WatchdogJobs(health)
        self.addCleanup(release.set)
        self.addCleanup(jobs.close)
        calls = []
        def blocked():
            calls.append(1)
            entered.set()
            release.wait(3)
        self.assertTrue(jobs.schedule("clipboard", blocked, .01))
        self.assertTrue(entered.wait(1))
        self.assertTrue(wait_for(lambda: time.monotonic() - jobs._lanes["clipboard"].started >= .01))
        for _ in range(200):
            self.assertFalse(jobs.schedule("clipboard", blocked, .01))
        self.assertEqual(calls, [1])
        self.assertEqual(health.snapshot()["clipboard"].reason, "check_timed_out")
        keyboard, speech = threading.Event(), threading.Event()
        jobs.schedule("keyboard_hook", keyboard.set)
        jobs.schedule("speech_engine", speech.set)
        self.assertTrue(keyboard.wait(1))
        self.assertTrue(speech.wait(1))
        release.set()
        self.assertTrue(wait_for(lambda: health.snapshot()["clipboard"].state == "ok"))
        self.assertEqual(health.snapshot()["clipboard"].recoveries, 1)

    def test_persistent_lane_is_reused_and_close_does_not_start_more(self):
        health = WatchdogHealth(lambda _: None)
        jobs = WatchdogJobs(health)
        self.addCleanup(jobs.close)
        calls = []
        for i in range(10):
            self.assertTrue(jobs.schedule("dictionary", lambda: calls.append(1)))
            self.assertTrue(wait_for(lambda: len(calls) == i+1 and jobs._lanes["dictionary"].started is None))
            if i == 0:
                thread = jobs._lanes["dictionary"].thread
            self.assertIs(jobs._lanes["dictionary"].thread, thread)
        jobs.close()
        self.assertFalse(jobs.schedule("dictionary", lambda: calls.append(2)))
        thread.join(1)
        self.assertFalse(thread.is_alive())

    def test_older_timeout_cannot_overwrite_newer_health_result(self):
        health = WatchdogHealth(lambda _: None)
        health.record("speech", True, observed_at=20)
        health.record("speech", False, "check_timed_out", observed_at=10)
        self.assertEqual(health.snapshot()["speech"].state, "ok")


    def test_speech_health_worker_reports_timeout_without_stacking(self):
        from types import SimpleNamespace as NS
        from kasa_sr.platform_win.runtime import WindowsRuntime
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.log = Mock()
        entered, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)
        def check():
            entered.set()
            release.wait(3)
        rt.sr = NS(speech=NS(check_health=Mock(side_effect=check),
                             worker=NS(is_healthy=lambda: True, backend_name="voice"),
                             _recovery_token=None, fallback_notice=None))
        rt._watch_speech()
        self.assertTrue(entered.wait(1))
        rt._speech_watch_started = time.monotonic() - 16
        rt._watch_speech()
        self.assertEqual(rt._watch_health().snapshot()["speech_engine"].reason, "health_check_timed_out")
        rt.sr.speech.check_health.assert_called_once()
        release.set()
        self.assertTrue(wait_for(lambda: rt._watch_health().snapshot()["speech_engine"].state == "ok"))

    def test_virtualdj_probe_cannot_stack_if_context_lookup_hangs(self):
        from kasa_sr.platform_win.runtime import WindowsRuntime
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.log = Mock()
        rt._vdj_active = True
        entered, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)
        def get_context():
            entered.set()
            release.wait(3)
            return None
        rt._vdj_context = Mock(side_effect=get_context)
        rt._vdj_health_check()
        self.assertTrue(entered.wait(1))
        for _ in range(20):
            rt._vdj_probe_at = 0
            rt._vdj_health_check()
        rt._vdj_context.assert_called_once()
        release.set()
        self.assertTrue(wait_for(lambda: not rt._vdj_probe_lock.locked()))


class BoundedFocusRecovery(unittest.TestCase):
    def test_all_focus_restart_paths_share_a_hard_retired_worker_limit(self):
        from kasa_sr.platform_win.runtime import WindowsRuntime
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.log = Mock()
        rt._stop = threading.Event()
        rt._wake = threading.Event()
        workers = [Mock() for _ in range(4)]
        for w in workers:
            w.is_alive.return_value = True
        rt._focus_worker = workers[0]
        rt._focus_gen = 0
        with patch("kasa_sr.platform_win.runtime.threading.Thread", side_effect=workers[1:]) as thread:
            rt._restart_focus("first stall")
            rt._restart_focus("second stall")
            for _ in range(20):
                rt._restart_focus("another stall")
            self.assertEqual(thread.call_count, 2)
            self.assertEqual(rt._focus_gen, 2)
            self.assertEqual(rt._watch_health().snapshot()["focus_worker_budget"].state, "failed")
            workers[0].is_alive.return_value = False
            rt._restart_focus("one retired worker returned")
            self.assertEqual(thread.call_count, 3)
            self.assertEqual(rt._focus_gen, 3)
            self.assertEqual(rt._watch_health().snapshot()["focus_worker_budget"].state, "ok")
            rt._stop.set()
            rt._restart_focus("shutdown")
            self.assertEqual(thread.call_count, 3)


if __name__ == "__main__":
    unittest.main()
