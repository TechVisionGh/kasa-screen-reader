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

    def test_fast_window_switch_restarts_only_slow_read_only_query(self):
        rt = self.runtime()
        with patch("kasa_sr.platform_win.runtime.time.monotonic", return_value=101.0), \
             patch("kasa_sr.platform_win.winevents.foreground_window", return_value=20), \
             patch("kasa_sr.platform_win.runtime.threading.Thread") as thread:
            rt._check_focus_switch()  # no query; perhaps an action is running
            self.assertEqual(rt._focus_gen, 0)
            rt._focus_query_context = (0, 10, 100.8)
            rt._check_focus_switch()  # too early
            self.assertEqual(rt._focus_gen, 0)
            rt._focus_query_context = (0, 10, 100.0)
            rt._check_focus_switch()
            self.assertEqual(rt._focus_gen, 1)
            self.assertIsNone(rt._focus_query_context)
            thread.assert_called_once()
            # A second abandoned provider is not spawned while the first lives.
            rt._focus_query_context = (1, 30, 100.0)
            rt._check_focus_switch()
            self.assertEqual(rt._focus_gen, 1)

    def test_fast_handoff_does_not_restart_completed_query_or_same_window(self):
        rt = self.runtime()
        old = rt._focus_query_context = (0, 10, 100.0)
        with patch("kasa_sr.platform_win.runtime.time.monotonic", return_value=101.0), \
             patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10), \
             patch("kasa_sr.platform_win.runtime.threading.Thread") as thread:
            rt._check_focus_switch()
            self.assertEqual(rt._focus_gen, 0)
            rt._focus_query_context = None
            rt._restart_focus("completed", expected_query=old)
            thread.assert_not_called()

    def test_recovery_reads_new_window_before_registering_event_subscriptions(self):
        from types import SimpleNamespace
        rt = self.runtime()
        rt._focus_gen = 1
        rt.sr = SimpleNamespace(event_pipeline=object())
        order = []
        callbacks = []
        rt._focus_iteration = Mock(side_effect=lambda *a, **kw: order.append("read"))
        rt._on_uia_notification = Mock()
        rt._on_live_region = Mock()
        rt._on_item_selected = Mock()
        rt._on_selection_winevent = Mock()
        rt._word_invoke_event = Mock()
        reader = Mock()
        def register(*args):
            order.append("register")
            callbacks.extend(args)
            rt._stop.set()
            return ["focus"]
        reader.register_events.side_effect = register
        with patch("kasa_sr.platform_win.uia_adapter.UIAReader", return_value=reader), \
             patch("kasa_sr.platform_win.winevents.FocusWinEvents"), \
             patch("kasa_sr.platform_win.winevents.SelectionWinEvents"):
            rt._focus_watcher(1)
        self.assertEqual(order, ["read", "register"])
        rt._focus_iteration.assert_called_once_with(reader, rt.sr.event_pipeline, gen=1)
        rt._stop.clear()
        rt._focus_gen = 2
        callbacks[1](1, 2, 3, "old notification")
        rt._on_uia_notification.assert_not_called()
        callbacks[5](1234)  # retired Word ribbon event is also ignored
        rt._word_invoke_event.assert_not_called()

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
