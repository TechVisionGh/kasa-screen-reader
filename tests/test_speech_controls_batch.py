"""Pause accounting and generation-owned natural playback regression tests."""
import unittest
from unittest.mock import patch
from kasa_sr.speech.continuity import Continuity
from kasa_sr.speech.natural_backend import NaturalSpeaker, say_and_wait
from kasa_sr.speech.natural_voices import VOICES
from kasa_sr.platform_win.wave_out import SilentOut


class SpeechControls(unittest.TestCase):
    def test_paused_time_does_not_count_as_waiting_even_across_report(self):
        now = [100.]
        c = Continuity(lambda: now[0])
        c.phrase_started(object())
        now[0] += .5
        c.pause()
        now[0] += 60
        c.take_report()
        self.assertEqual(c.waiting_for_audio(), .5)
        c.resume()
        now[0] += .25
        self.assertEqual(c.waiting_for_audio(), .75)
        c.first_audio()
        self.assertEqual(c.first_buffer, [.75])

    def make_speaker(self, synth):
        speaker = NaturalSpeaker(VOICES[0], output_factory=SilentOut, synthesize=synth)
        self.addCleanup(speaker.close)
        return speaker

    def test_canceled_old_request_cannot_stop_newer_speech(self):
        s = self.make_speaker(lambda *_: ([.1] * 50, 1000))
        old = s.speak("Old reply.")
        new = s.speak("New reply.")
        self.assertFalse(s.wait(canceled=lambda: True, generation=old))
        self.assertTrue(s.wait(timeout=2, generation=new))

    def test_assistant_reports_failure_and_recovers_for_next_request(self):
        def synth(voice, text, speed):
            return ([] if text == "Broken." else [.1] * 50, 1000)
        s = self.make_speaker(synth)
        with patch("kasa_sr.speech.natural_backend.assistant_speaker", return_value=s):
            self.assertFalse(say_and_wait("Broken."))
            self.assertTrue(say_and_wait("Good."))

    def test_closed_speaker_cannot_accept_a_new_request(self):
        s = self.make_speaker(lambda *_: ([.1] * 50, 1000))
        token = s.speak("Old reply.")
        s.close()
        s.close()
        self.assertFalse(s.wait(generation=token))
        with self.assertRaises(RuntimeError):
            s.speak("New reply.")

    def test_activity_uses_the_request_clock_not_monotonic_epoch(self):
        from types import SimpleNamespace
        from kasa_sr.speech import speech_engine as module
        engine = module.SpeechEngine()
        # Simulate Windows Python 3.12 when the clock origins differ. Only
        # replace this module's clock object, not the process-wide time module.
        clock = SimpleNamespace(perf_counter=lambda: 10000., monotonic=lambda: 42.)
        with patch.object(module, "time", clock):
            engine.note_activity()
            self.assertEqual(engine._last_activity, 10000.)
            self.assertTrue(engine.typing_or_active())
            with patch.object(engine, "_schedule_release"):
                engine.stop_for_typing()
            self.assertEqual(engine._last_typing, 10000.)
