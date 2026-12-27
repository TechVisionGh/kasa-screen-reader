"""Regression checks for speech ownership, tracked segments and stalled playback."""
import time
import unittest
from unittest.mock import Mock, patch
from kasa_sr.speech.backends import BackendWorker, SpeechBackend
from kasa_sr.speech.speech_engine import SpeechEngine
from kasa_sr.speech.natural_backend import NaturalSpeaker
from kasa_sr.speech import natural_voices as nv, backends
from kasa_sr.platform_win.wave_out import SilentOut


def wait_for(predicate, timeout=2):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(.005)
    return bool(predicate())


class Voice(SpeechBackend):
    name = "test-scoped"
    scoped_audio_events = True
    reports_first_audio = True
    immediate_completion_status = True

    def __init__(self):
        self.calls = []
        self.speaking = False

    def speak(self, text, rate, pitch):
        self.speaking = True
        self.calls.append((text, self._event_sink))

    def is_speaking(self):
        return self.speaking

    def cancel(self):
        self.speaking = False


class RequestOwnership(unittest.TestCase):
    def test_old_and_retired_events_cannot_advance_current_reading(self):
        engine = SpeechEngine()
        voice = Voice()
        engine.attach_backends([lambda: voice])
        self.addCleanup(lambda: engine.worker and engine.worker.close())
        engine.speak("Old. Old again.", progress=True)
        self.assertTrue(wait_for(lambda: len(voice.calls) == 1))
        old_worker, old_sink = engine.worker, voice.calls[0][1]
        rec = engine.speak("New. Last.", progress=True)
        self.assertTrue(wait_for(lambda: len(voice.calls) == 2))
        old_sink("onset", time.perf_counter())
        old_sink("progress", 1)
        engine._on_backend_event(Mock(), old_worker._generation, "progress", 1)
        time.sleep(.08)
        self.assertEqual(rec.heard, 0)
        self.assertFalse(engine.continuity.playing())
        voice.calls[1][1]("onset", time.perf_counter())
        self.assertTrue(wait_for(engine.continuity.playing))
        voice.speaking = False
        self.assertTrue(wait_for(lambda: len(voice.calls) == 3))
        self.assertEqual(rec.heard, 1)
        # A delayed first-segment event is not evidence of second-segment playback.
        voice.calls[1][1]("onset", time.perf_counter())
        voice.speaking = False
        time.sleep(.08)
        self.assertFalse(rec.completed)
        self.assertEqual(rec.heard, 1)
        voice.calls[2][1]("onset", time.perf_counter())
        self.assertTrue(wait_for(lambda: rec.completed))
        self.assertEqual(rec.heard, 2)

    def test_no_audio_is_never_success_and_timeout_is_recoverable(self):
        voice = Voice()
        idle = Mock()
        w = BackendWorker(lambda: voice, on_idle=idle, poll_s=.005)
        self.addCleanup(w.close)
        w.max_extra_s, w.max_s_per_char = .12, 0
        w.speak("No sound.")
        self.assertTrue(wait_for(lambda: voice.calls))
        voice.speaking = False
        time.sleep(.04)
        idle.assert_not_called()
        self.assertTrue(wait_for(lambda: not w.is_healthy()))
        self.assertEqual(w.timed_out_generation, 1)

    def test_long_reading_preserves_confirmed_section_on_stall(self):
        voice = Voice()
        engine = SpeechEngine()
        engine.attach_backends([lambda: voice])
        self.addCleanup(lambda: engine.worker and engine.worker.close())
        engine.worker.max_extra_s, engine.worker.max_s_per_char = .2, 0
        rec = engine.speak("First. Second. Third.", progress=True)
        self.assertTrue(wait_for(lambda: voice.calls))
        voice.calls[0][1]("onset", time.perf_counter())
        voice.speaking = False
        self.assertTrue(wait_for(lambda: len(voice.calls) == 2))
        self.assertTrue(wait_for(lambda: not engine.worker.is_healthy()))
        self.assertTrue(wait_for(lambda: engine.last_interrupted is rec))
        self.assertFalse(rec.completed)
        self.assertEqual(rec.heard, 1)
        self.assertEqual([text for text, _ in voice.calls], ["First.", "Second."])

    def test_assistant_voice_does_not_report_screen_reader_audio(self):
        speaker = NaturalSpeaker(nv.VOICES[0], output_factory=SilentOut,
                                 synthesize=lambda *_: ([.1] * 50, 1000))
        self.addCleanup(speaker.close)
        with patch.object(backends, "AUDIO_ONSET", Mock()) as onset:
            speaker.speak("Assistant speaking.")
            self.assertTrue(speaker.wait(timeout=2))
            onset.assert_not_called()

    def test_natural_output_error_is_reported_to_own_request(self):
        speaker = NaturalSpeaker(nv.VOICES[0], output_factory=SilentOut,
                                 synthesize=lambda *_: ([], 1000))
        self.addCleanup(speaker.close)
        sink = Mock()
        speaker.speak("Empty audio", event_sink=sink)
        self.assertFalse(speaker.wait(timeout=2))
        sink.assert_called_once_with("failure")
