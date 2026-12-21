import threading
import time
import unittest
from unittest.mock import Mock, patch

from kasa_sr.core.focus_watch import RESTART_GAP_S, STUCK_AFTER_S, focus_stuck, thread_stack


class FocusStuckTests(unittest.TestCase):
    def test_idle_thread_is_not_stuck(self):
        self.assertFalse(focus_stuck(None, 100.0, 200.0))

    def test_slow_step_without_keys_is_left_alone(self):
        self.assertFalse(focus_stuck(100.0, 90.0, 100.0 + STUCK_AFTER_S + 1))

    def test_short_step_is_not_stuck(self):
        self.assertFalse(focus_stuck(100.0, 101.0, 102.0))

    def test_stuck_while_keys_pressed(self):
        self.assertTrue(focus_stuck(100.0, 101.0, 100.0 + STUCK_AFTER_S))

    def test_not_restarted_again_straight_away(self):
        now = 100.0 + STUCK_AFTER_S
        self.assertFalse(focus_stuck(100.0, 101.0, now, last_restart=now - 1))
        self.assertTrue(focus_stuck(100.0, 101.0, now, last_restart=now - RESTART_GAP_S))

    def test_stack_of_a_waiting_thread_names_its_function(self):
        gate = threading.Event()

        def waiting_here():
            gate.wait(5)

        t = threading.Thread(target=waiting_here)
        t.start()
        try:
            time.sleep(0.05)
            self.assertIn("waiting_here", thread_stack(t.ident))
        finally:
            gate.set()
            t.join()
        self.assertEqual(thread_stack(None), "(unknown thread)")


class FocusRecoveryHealthTests(unittest.TestCase):
    def runtime(self):
        from kasa_sr.platform_win.runtime import WindowsRuntime
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.log = Mock()
        rt._stop = threading.Event()
        rt._wake = threading.Event()
        rt._focus_worker = Mock()
        rt._focus_worker.is_alive.return_value = True
        rt._focus_gen = 0
        rt._last_key_time = 100.0
        return rt

    def test_stall_remains_failed_until_replacement_completes_iteration(self):
        rt = self.runtime()
        rt._focus_busy_since = 96.0
        rt._restart_focus = Mock(wraps=rt._restart_focus)
        with patch("kasa_sr.platform_win.runtime.time.monotonic", return_value=102.0), \
             patch("kasa_sr.platform_win.runtime.threading.Thread") as thread:
            thread.return_value.is_alive.return_value = True
            rt._check_focus_thread()
            rt._restart_focus.assert_called_once()
            self.assertEqual(rt._focus_gen, 1)
            self.assertEqual(rt._watch_health().snapshot()["focus_tracking"].reason, "stalled")
            self.assertIn("1 repair actions", rt._watch_health().summary())
            rt._check_focus_thread()
            self.assertEqual(rt._watch_health().snapshot()["focus_tracking"].state, "failed")
            # Late success from a retired generation must not clear the failure.
            rt._publish_focus_health(0, "ok")
            rt._check_focus_thread()
            self.assertEqual(rt._watch_health().snapshot()["focus_tracking"].state, "failed")
            rt._publish_focus_health(1, "ok")
            rt._check_focus_thread()
            self.assertEqual(rt._watch_health().snapshot()["focus_tracking"].state, "ok")
            self.assertEqual(rt._watch_health().snapshot()["focus_tracking"].recoveries, 1)

    def test_exited_focus_worker_retries_only_when_user_waits(self):
        rt = self.runtime()
        rt._focus_worker.is_alive.return_value = False
        rt._restart_focus = Mock()
        with patch("kasa_sr.platform_win.runtime.time.monotonic", return_value=101.0):
            rt._publish_focus_health(0, "failed", "uia_init_failed")
            rt._check_focus_thread()
        rt._restart_focus.assert_not_called()
        self.assertEqual(rt._watch_health().snapshot()["focus_tracking"].reason, "uia_init_failed")
        rt._last_key_time = 102.0
        with patch("kasa_sr.platform_win.runtime.time.monotonic", return_value=103.0):
            rt._check_focus_thread()
        rt._restart_focus.assert_called_once()
        rt._restart_focus.reset_mock()
        rt._focus_restarted_at = 102.0
        with patch("kasa_sr.platform_win.runtime.time.monotonic", return_value=104.0):
            rt._check_focus_thread()
        rt._restart_focus.assert_not_called()

    def test_iteration_failure_is_not_scheduler_success(self):
        rt = self.runtime()
        rt._publish_focus_health(0, "failed", "focus_iteration_failed")
        rt._check_focus_thread()
        self.assertEqual(rt._watch_health().snapshot()["focus_tracking"].state, "failed")
        rt._publish_focus_health(0, "ok")
        rt._check_focus_thread()
        self.assertEqual(rt._watch_health().snapshot()["focus_tracking"].recoveries, 1)


if __name__ == "__main__":
    unittest.main()
