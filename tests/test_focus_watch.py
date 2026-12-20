import threading
import time
import unittest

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


if __name__ == "__main__":
    unittest.main()
