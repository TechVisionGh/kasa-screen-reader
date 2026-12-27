"""Deterministic checks for event-driven speech wakeup and bounded natural audio."""
import threading
import time
import unittest
from unittest.mock import Mock
from kasa_sr.speech.backends import BackendWorker, SpeechBackend
from kasa_sr.speech.natural_backend import NaturalSpeaker
from kasa_sr.speech import natural_voices as nv
from kasa_sr.platform_win.wave_out import idle_lead_in_bytes
from kasa_sr.speech.eloquence import HOST_SCRIPT


class CallbackVoice(SpeechBackend):
    name = "callback-test"
    scoped_audio_events = True
    reports_first_audio = True
    immediate_completion_status = True

    def __init__(self):
        self.busy = False
        self.started = threading.Event()

    def speak(self, text, rate, pitch):
        self.busy = True
        self._event_sink("onset", time.perf_counter())
        self.started.set()

    def is_speaking(self):
        return self.busy

    def cancel(self):
        self.busy = False


class SpeechPerformance(unittest.TestCase):
    def test_completion_wakes_worker_without_waiting_for_slow_poll(self):
        voice = CallbackVoice()
        done = threading.Event()
        worker = BackendWorker(lambda: voice, on_idle=lambda *_: done.set(), poll_s=2)
        self.addCleanup(worker.close)
        worker.speak("First utterance")
        self.assertTrue(voice.started.wait(1))
        voice.busy = False
        voice._event_sink("done")
        self.assertTrue(done.wait(.8), "driver completion should wake its owner rather than waiting 2 seconds")

    def test_idle_worker_wakes_on_command_and_close(self):
        voice = CallbackVoice()
        worker = BackendWorker(lambda: voice, poll_s=2)
        self.addCleanup(worker.close)
        worker.speak("Immediately")
        self.assertTrue(voice.started.wait(.8))
        worker.close()
        worker._thread.join(.8)
        self.assertFalse(worker._thread.is_alive())

    def test_lead_in_only_after_long_quiet(self):
        self.assertEqual(idle_lead_in_bytes(11025, 19.99), b"")
        self.assertEqual(idle_lead_in_bytes(11025, 20), bytes(882 * 2))
        self.assertEqual(idle_lead_in_bytes(24000, 60), bytes(1920 * 2))
        self.assertIn("pending.Count == 0", HOST_SCRIPT)
        self.assertIn("!hasWrittenAudio || audioClock.Elapsed.TotalSeconds - lastAudioActivity >= 20", HOST_SCRIPT)
        self.assertEqual(idle_lead_in_bytes(22050, 0, first_buffer=True), bytes(1764 * 2))
        self.assertEqual(idle_lead_in_bytes(22050, 0, first_buffer=False), b"")
        self.assertIn("hasWrittenAudio = true;", HOST_SCRIPT)
        self.assertIn("Stopwatch.StartNew()", HOST_SCRIPT)

    def test_synthesis_waits_for_playback_capacity_and_stop_interrupts_wait(self):
        made = []
        first_play = threading.Event()

        class CongestedOut:
            def __init__(self, rate):
                self.ahead = 0
            def play(self, pcm):
                self.ahead = 10
                first_play.set()
            def queued_ahead_seconds(self):
                return self.ahead
            def stop(self):
                self.ahead = 0
            def busy(self):
                return bool(self.ahead)
            def close(self):
                self.stop()

        def synth(_, text, __):
            made.append(text)
            return [0.5] * 100, 1000

        speaker = NaturalSpeaker(nv.VOICES[0], output_factory=CongestedOut, synthesize=synth)
        self.addCleanup(speaker.close)
        speaker.speak("First. Second. Third.")
        self.assertTrue(first_play.wait(1))
        time.sleep(.12)
        self.assertEqual(made, ["First."])
        speaker.stop()
        speaker.speak("Fresh.")
        deadline = time.monotonic() + 1
        while "Fresh." not in made and time.monotonic() < deadline:
            time.sleep(.01)
        self.assertEqual(made, ["First.", "Fresh."])

    def test_cache_has_entry_limit_as_well_as_byte_limit(self):
        speaker = NaturalSpeaker(nv.VOICES[0], synthesize=lambda *_: ([.3] * 10, 1000))
        self.addCleanup(speaker.close)
        speaker.CACHE_MAX_ENTRIES = 3
        for i in range(9):
            speaker._build(nv.VOICES[0], "Phrase " + str(i), 0)
        self.assertEqual(len(speaker._cache), 3)
        self.assertEqual(speaker._cache_bytes, sum(len(pcm) for pcm, _ in speaker._cache.values()))
