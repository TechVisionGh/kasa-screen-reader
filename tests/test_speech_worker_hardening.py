"""Regression coverage for bounded native worker recovery and callback backpressure."""
import threading
import time
import unittest
from unittest.mock import patch

from kasa_sr.speech.backends import BackendWorker, SpeechBackend
from kasa_sr.speech.speech_engine import SpeechEngine, SpeechPriority


def wait_for(predicate, timeout=2):
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        if predicate():
            return True
        time.sleep(0.005)
    return predicate()


class Voice(SpeechBackend):
    name = "test voice"

    def __init__(self):
        self.spoken = []
        self.sink = None

    def set_event_sink(self, sink):
        self.sink = sink

    def speak(self, text, rate, pitch):
        self.spoken.append(text)

    def is_speaking(self):
        return False

    def cancel(self):
        pass


class RecoveryLimits(unittest.TestCase):
    def test_timed_out_factory_is_not_repeated_while_native_start_is_stuck(self):
        started = []
        release = threading.Event()
        fallback = Voice()
        def blocked():
            started.append(1)
            release.wait(3)
            return Voice()
        engine = SpeechEngine()
        self.addCleanup(release.set)
        self.addCleanup(lambda: engine.worker.close() if engine.worker else None)
        with patch.object(BackendWorker, "STARTUP_TIMEOUT_S", 0.05):
            engine.attach_backends([blocked, lambda: fallback])
        self.assertIs(engine.worker.backend, fallback)
        engine.retry_preferred_after_s = 0
        for _ in range(20):
            engine.try_preferred_backend()
        self.assertEqual(len(started), 1)
        engine.speak("still available", SpeechPriority.KEYBOARD_NAV)
        self.assertTrue(wait_for(lambda: "still available" in fallback.spoken))
        # Once the blocked call has returned, a legitimate later retry is allowed.
        release.set()
        self.assertTrue(wait_for(lambda: all(w is engine.worker or not w.thread_alive
                                             for _, w in engine._worker_registry.values() if w is not None)))

    def test_repeated_hung_speak_is_bypassed_after_one_replacement(self):
        release, entered = threading.Event(), threading.Event()
        calls = []
        class Hung(Voice):
            def speak(self, text, rate, pitch):
                entered.set()
                release.wait(3)
        def broken():
            calls.append(1)
            return Hung()
        fallback = Voice()
        engine = SpeechEngine()
        self.addCleanup(release.set)
        self.addCleanup(lambda: engine.worker.close() if engine.worker else None)
        engine.attach_backends([broken, lambda: fallback])
        engine.worker.hang_timeout_s = 0.03
        engine.speak("blocked")
        self.assertTrue(entered.wait(1))
        self.assertTrue(wait_for(lambda: not engine.worker.is_healthy()))
        engine.check_health()
        self.assertEqual(calls, [1, 1])
        entered.clear()
        engine.worker.hang_timeout_s = 0.03
        engine.speak("blocked again")
        self.assertTrue(entered.wait(1))
        self.assertTrue(wait_for(lambda: not engine.worker.is_healthy()))
        engine.check_health()
        self.assertIs(engine.worker.backend, fallback)
        engine.retry_preferred_after_s = 0
        for _ in range(10):
            engine.try_preferred_backend()
        self.assertEqual(calls, [1, 1])
        engine.speak("next focus", SpeechPriority.KEYBOARD_NAV)
        self.assertTrue(wait_for(lambda: "next focus" in fallback.spoken))

    def test_distinct_stuck_factories_cannot_exhaust_unlimited_threads(self):
        release = threading.Event()
        engine = SpeechEngine()
        self.addCleanup(release.set)
        calls = []
        def make(n):
            def blocked():
                calls.append(n)
                release.wait(3)
                return Voice()
            return blocked
        engine.MAX_LIVE_BACKEND_WORKERS = 3
        with patch.object(BackendWorker, "STARTUP_TIMEOUT_S", 0.02):
            for n in range(10):
                engine._make_backend([make(n)], 0)
        self.assertEqual(len(calls), 3)
        self.assertEqual(len(engine._worker_registry), 3)


class CallbackBackpressure(unittest.TestCase):
    def test_callback_flood_preserves_lifecycle_events_and_bounds_memory(self):
        release, entered = threading.Event(), threading.Event()
        seen = []
        class BusyVoice(Voice):
            def speak(self, text, rate, pitch):
                entered.set()
                release.wait(3)
        voice = BusyVoice()
        worker = BackendWorker(lambda: voice, on_event=lambda w, g, k, v: seen.append(k))
        self.addCleanup(worker.close)
        self.addCleanup(release.set)
        worker.speak("test")
        self.assertTrue(entered.wait(1))
        old = voice.sink
        old("onset", time.perf_counter())
        for i in range(10000):
            old("progress", i)
        old("failure")
        self.assertLessEqual(len(worker._events), worker.MAX_DRIVER_EVENTS)
        self.assertGreater(worker.dropped_driver_events, 0)
        release.set()
        self.assertTrue(wait_for(lambda: worker.start_error is not None))
        self.assertIn("onset", seen)
        self.assertIn("failure", seen)

    def test_retired_callbacks_and_optional_observer_errors_cannot_kill_voice(self):
        voice = Voice()
        def bad_observer(*args):
            raise RuntimeError("diagnostics failed")
        worker = BackendWorker(lambda: voice, on_event=bad_observer)
        self.addCleanup(worker.close)
        worker.speak("first")
        self.assertTrue(wait_for(lambda: voice.spoken == ["first"]))
        old = voice.sink
        worker.speak("second")
        self.assertTrue(wait_for(lambda: voice.spoken == ["first", "second"]))
        for _ in range(1000):
            old("failure")
        voice.sink("onset", time.perf_counter())
        self.assertTrue(wait_for(lambda: worker._onset_seen))
        self.assertTrue(worker.is_healthy())


if __name__ == "__main__":
    unittest.main()
