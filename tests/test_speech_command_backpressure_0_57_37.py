"""Stress regressions for pending speech-worker commands."""
import threading
import time
import unittest

from kasa_sr.speech.backends import BackendWorker, SpeechBackend


class BlockedVoice(SpeechBackend):
    name = "blocked test voice"

    def __init__(self):
        self.entered = threading.Event()
        self.release = threading.Event()
        self.calls = []
        self.sink = None

    def speak(self, text, rate, pitch):
        self.calls.append(("speak", text))
        if text == "initial":
            self.entered.set()
            self.release.wait(10)

    def set_event_sink(self, sink):
        self.sink = sink

    def select_voice(self, hints):
        self.calls.append(("voice", tuple(hints)))

    def set_volume(self, volume):
        self.calls.append(("volume", volume))

    def set_boost(self, boost):
        self.calls.append(("boost", boost))

    def pause(self):
        self.calls.append(("pause",))

    def resume(self):
        self.calls.append(("resume",))

    def cancel(self):
        self.calls.append(("cancel",))


def wait_for(predicate):
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.005)
    return bool(predicate())


class PendingSpeechCommands(unittest.TestCase):
    def blocked_worker(self):
        voice = BlockedVoice()
        worker = BackendWorker(lambda: voice)
        self.addCleanup(worker.wait_closed, 2)
        self.addCleanup(voice.release.set)
        self.addCleanup(worker.close)
        worker.speak("initial")
        self.assertTrue(voice.entered.wait(2))
        return worker, voice

    def test_busy_driver_coalesces_only_obsolete_settings(self):
        worker, voice = self.blocked_worker()
        for i in range(2000):
            worker.select_voice([f"voice {i}"])
            worker.set_volume(i % 101)
            worker.set_boost(i % 101)
        self.assertLessEqual(worker._q.qsize(), 3)
        voice.release.set()
        self.assertTrue(wait_for(lambda: ("boost", 1999 % 101) in voice.calls))
        self.assertEqual(voice.calls, [
            ("speak", "initial"), ("voice", ("voice 1999",)),
            ("volume", 1999 % 101), ("boost", 1999 % 101),
        ])

    def test_ordered_speech_and_pause_resume_are_barriers(self):
        worker, voice = self.blocked_worker()
        worker.set_volume(10)
        worker.set_volume(20)
        worker.speak("ordered", interrupt=False, after=True)
        worker.set_volume(30)
        worker.pause()
        worker.set_volume(40)
        worker.resume()
        worker.set_volume(50)
        voice.release.set()
        self.assertTrue(wait_for(lambda: ("volume", 50) in voice.calls))
        self.assertEqual(voice.calls, [
            ("speak", "initial"), ("volume", 20), ("speak", "ordered"),
            ("volume", 30), ("pause",), ("volume", 40), ("resume",), ("volume", 50),
        ])

    def test_interrupt_keeps_latest_settings_and_discards_old_speech(self):
        worker, voice = self.blocked_worker()
        worker.set_volume(20)
        worker.speak("obsolete", interrupt=False, after=True)
        worker.set_volume(40)
        worker.select_voice(["latest"])
        worker.speak("current")
        voice.release.set()
        self.assertTrue(wait_for(lambda: ("speak", "current") in voice.calls))
        self.assertEqual(voice.calls, [
            ("speak", "initial"), ("volume", 40),
            ("voice", ("latest",)), ("speak", "current"),
        ])

    def test_close_releases_retired_pending_commands_and_callbacks(self):
        worker, voice = self.blocked_worker()
        voice.sink("onset", time.perf_counter())
        for i in range(100):
            worker.speak("pending" * 1000, interrupt=False, after=True)
        worker.set_volume(20)
        worker.close()
        self.assertEqual(worker._q.qsize(), 0)
        self.assertFalse(worker._events)
        worker.set_volume(60)
        worker.speak("late request")
        voice.sink("onset", time.perf_counter())
        self.assertEqual(worker._q.qsize(), 0)
        self.assertFalse(worker._events)
        voice.release.set()
        worker.wait_closed(2)
        self.assertFalse(worker.thread_alive)
        self.assertEqual(voice.calls, [("speak", "initial")])


if __name__ == "__main__":
    unittest.main()
