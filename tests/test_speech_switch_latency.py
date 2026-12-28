"""Regression tests for speech dispatch while navigating or switching applications."""
from collections import deque
import threading
import time
import unittest
from unittest.mock import Mock

from kasa_sr.speech.backends import BackendWorker, SpeechBackend
from kasa_sr.speech.speech_engine import SpeechEngine, SpeechPriority as P, UtteranceStatus as S


class Voice(SpeechBackend):
    name = "latency-test"

    def __init__(self):
        self.spoken = []
        self.cancel_count = 0
        self.speaking = False

    def speak(self, text, rate, pitch):
        self.spoken.append(text)
        self.speaking = True

    def cancel(self):
        self.cancel_count += 1
        self.speaking = False

    def is_speaking(self):
        return self.speaking


def wait_for(check):
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        if check():
            return True
        time.sleep(.005)
    return bool(check())


class SwitchLatencyTests(unittest.TestCase):
    def test_dequeued_old_speech_never_enters_driver(self):
        voice = Voice()
        worker = BackendWorker(lambda: voice)
        self.addCleanup(worker.close)
        entered, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)
        execute = worker._execute

        def delayed(cmd):
            if cmd[:2] == ("speak", "Old WhatsApp window"):
                entered.set()
                release.wait(2)
            execute(cmd)

        worker._execute = delayed
        worker.speak("Old WhatsApp window")
        self.assertTrue(entered.wait(1))
        worker.speak("New desktop window")
        release.set()
        self.assertTrue(wait_for(lambda: "New desktop window" in voice.spoken))
        self.assertEqual(voice.spoken, ["New desktop window"])

    def test_event_flood_does_not_keep_worker_in_one_drain(self):
        worker = BackendWorker.__new__(BackendWorker)
        worker._events = deque()
        worker._events_lock = threading.Lock()
        worker._dispatch_id = 0
        for _ in range(1000):
            worker._events.append((-1, -1, "progress", 0))
        worker._drain_events()
        self.assertEqual(len(worker._events), 872)

    def test_stop_submits_one_cancel_not_two(self):
        voice = Voice()
        engine = SpeechEngine()
        engine.attach_backends([lambda: voice])
        self.addCleanup(engine.worker.close)
        engine.speak("Old control", P.KEYBOARD_NAV)
        self.assertTrue(wait_for(lambda: voice.spoken))
        generation = engine.worker._generation
        engine.stop(clear_pending=True)
        self.assertEqual(engine.worker._generation, generation + 1)
        self.assertTrue(wait_for(lambda: voice.cancel_count == 1))

    def test_idle_navigation_does_not_reset_driver(self):
        engine = SpeechEngine()
        engine.worker = Mock()
        engine.stop_if_older(time.perf_counter())
        engine.worker.cancel.assert_not_called()

    def test_navigation_does_not_discard_forced_mode_feedback(self):
        engine = SpeechEngine()
        engine.speak("Busy", P.URGENT_ALERT)
        forced = engine.speak("Speech mode changed", P.KEYBOARD_NAV, force=True)
        old = engine.speak("Old location", P.KEYBOARD_NAV)
        engine.stop_if_older(time.perf_counter())
        self.assertIs(engine.current_utterance, forced)
        self.assertEqual(old.status, S.INTERRUPTED)
        self.assertFalse(engine.stop_if_older(time.perf_counter()))
        self.assertIs(engine.current_utterance, forced)
