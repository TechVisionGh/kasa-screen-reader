"""Second senior review, Batch 3A to 3C: continuity attribution, synthesizer lifecycle, Speech Health Monitor.
Synthetic test phrases only."""
import threading
import time
import unittest

from kasa_sr.speech import backends
from kasa_sr.speech.backends import BackendWorker, SpeechBackend
from kasa_sr.speech.continuity import REPORT_EVERY, Continuity, SpeechState
from kasa_sr.speech.speech_engine import SpeechEngine, SpeechPriority as P


def wait_for(check, timeout=2.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(0.01)
    return check()


class Voice(SpeechBackend):
    name = "test voice"
    made = 0
    reports_first_audio = False

    def __init__(self):
        type(self).made += 1
        self.spoken, self.busy, self.closed = [], False, False

    def speak(self, text, rate, pitch):
        self.spoken.append(text)
        self.busy = True

    def cancel(self):
        self.busy = False

    def is_speaking(self):
        return self.busy

    def close(self):
        self.closed = True


class Continuity3A(unittest.TestCase):
    def make(self):
        e = SpeechEngine()
        voice = Voice()
        e.attach_backends([lambda: voice])
        self.addCleanup(lambda: e.worker and e.worker.close())
        return e, voice

    def test_every_cut_has_a_named_cause(self):
        e, _ = self.make()
        e.speak("test phrase one", P.CONTINUOUS_READING)
        e.speak("test phrase two", P.KEYBOARD_NAV)
        e.stop()
        e.speak("test phrase three", P.KEYBOARD_NAV)
        e.stop_for_typing()
        cut = dict(e.continuity.cut)
        self.assertEqual(cut.get("newer keyboard nav"), 1)
        self.assertEqual(cut.get("stop"), 1)
        self.assertEqual(cut.get("typing"), 1)

    def test_report_has_counts_and_timings_only(self):
        c = Continuity(clock=lambda: 0.0)
        for i in range(REPORT_EVERY):
            token = object()
            c.phrase_started(token)
            c.first_audio(0.0)
            c.phrase_completed(token)
        c.underrun()
        self.assertTrue(c.report_due())
        line = c.take_report()
        self.assertIn(f"{REPORT_EVERY} phrases", line)
        self.assertIn("underruns 1", line)
        self.assertFalse(c.report_due())

    def test_underrun_hook_is_counted(self):
        e, _ = self.make()
        e.speak("test phrase", P.KEYBOARD_NAV)
        backends.underrun()
        backends.underrun()
        self.assertEqual((e.continuity.underruns, e.continuity.underrun_phrases), (2, 1))

    def test_quiet_first_buffer_is_counted_apart(self):
        now = [0.0]
        c = Continuity(clock=lambda: now[0])
        a = object()
        c.phrase_started(a)
        c.first_audio(0.05)
        c.phrase_completed(a)
        now[0] = 30.0
        b = object()
        c.phrase_started(b)
        c.first_audio(30.4)
        self.assertEqual(len(c.first_buffer), 1)
        self.assertEqual(len(c.first_buffer_after_quiet), 1)


class Lifecycle3B(unittest.TestCase):
    def test_voice_change_leaves_one_worker(self):
        e = SpeechEngine()
        voices = []
        factory = lambda: voices.append(Voice()) or voices[-1]
        e.attach_backends([factory])
        old_workers = []
        for _ in range(3):
            old_workers.append(e.worker)
            e.switch_backends([factory])
        self.addCleanup(lambda: e.worker and e.worker.close())
        self.assertTrue(wait_for(lambda: all(v.closed for v in voices[:-1])))
        self.assertFalse(voices[-1].closed)
        # Only this engine's own workers are counted (other tests may leave theirs running).
        self.assertTrue(wait_for(lambda: not any(w._thread.is_alive() for w in old_workers if w is not e.worker)))
        self.assertTrue(e.worker._thread.is_alive())

    def test_typing_never_restarts_the_voice(self):
        e = SpeechEngine()
        made = []
        e.attach_backends([lambda: made.append(Voice()) or made[-1]])
        self.addCleanup(lambda: e.worker and e.worker.close())
        worker = e.worker
        for letter in "abcdefghij":
            e.stop_for_typing()
            e.speak(letter, P.KEYBOARD_NAV, key_feedback=True)
        self.assertIs(e.worker, worker)
        self.assertEqual(len(made), 1)

    def test_cancel_drops_queued_audio_so_old_speech_never_resumes(self):
        gate = threading.Event()

        class Slow(Voice):
            def speak(self, text, rate, pitch):
                gate.wait(1.0)
                super().speak(text, rate, pitch)

        voice = Slow()
        w = BackendWorker(lambda: voice)
        self.addCleanup(w.close)
        w.speak("old one")
        w.speak("old two", interrupt=False)
        w.cancel()
        gate.set()
        w.speak("new")
        self.assertTrue(wait_for(lambda: "new" in voice.spoken))
        self.assertNotIn("old two", voice.spoken)

    def test_rate_and_volume_survive_recovery(self):
        e = SpeechEngine()
        e.attach_backends([Voice])
        self.addCleanup(lambda: e.worker and e.worker.close())
        e.adjust_rate(0.2)
        e.adjust_volume(-10)
        rate, volume = e.rate_multiplier if hasattr(e, "rate_multiplier") else None, e.volume
        e.recover_audio_or_synth("test recovery")
        self.assertEqual(e.volume, volume)
        if rate is not None:
            self.assertEqual(e.rate_multiplier, rate)


class Health3C(unittest.TestCase):
    def make(self, reports=True):
        class Mute(Voice):
            reports_first_audio = reports

        e = SpeechEngine()
        made = []
        e.attach_backends([lambda: made.append(Mute()) or made[-1]])
        self.addCleanup(lambda: e.worker and e.worker.close())
        return e, made

    def test_states(self):
        e, _ = self.make()
        self.assertEqual(e.speech_state(), SpeechState.IDLE)  # silence is not failure
        e.speak("test phrase", P.KEYBOARD_NAV)
        self.assertEqual(e.speech_state(), SpeechState.PROCESSING)
        backends.audio_onset(time.perf_counter())
        self.assertEqual(e.speech_state(), SpeechState.PLAYING)

    def test_stall_restarts_the_voice_once_and_says_the_phrase_again(self):
        e, made = self.make()
        e.speak("test phrase", P.KEYBOARD_NAV)
        e.continuity._asked_at -= 10  # asked 10 s ago, no audio
        self.assertEqual(e.speech_state(), SpeechState.STALLED)
        self.assertIsNotNone(e.check_stall())
        self.assertEqual(len(made), 2)
        self.assertTrue(wait_for(lambda: made[-1].spoken == ["test phrase"]))
        e.continuity._asked_at -= 10
        self.assertIsNone(e.check_stall())  # paced: no loop
        self.assertEqual(e.continuity.stalls, 1)

    def test_no_replay_after_you_moved_on(self):
        e, made = self.make()
        e.speak("test phrase", P.KEYBOARD_NAV)
        e.continuity._asked_at -= 10
        e.note_activity()  # a key after the phrase was asked for
        self.assertIsNotNone(e.check_stall())
        time.sleep(0.2)
        self.assertEqual(made[-1].spoken, [])  # the new voice does not say the old phrase

    def test_voice_without_audio_reports_is_never_called_stalled(self):
        e, _ = self.make(reports=False)
        e.speak("test phrase", P.KEYBOARD_NAV)
        e.continuity._asked_at -= 60
        self.assertEqual(e.speech_state(), SpeechState.PROCESSING)
        self.assertIsNone(e.check_stall())

    def test_crashed_worker(self):
        e, _ = self.make()
        e.worker.start_error = "speak failed: OSError"
        self.assertEqual(e.speech_state(), SpeechState.CRASHED)

    def test_fallback_voice_announced_once(self):
        broken = [False]

        class Main(Voice):
            name = "main voice"

            def __init__(self):
                if broken[0]:
                    raise OSError("device gone")
                super().__init__()

        class StandIn(Voice):
            name = "stand-in"

        e = SpeechEngine()
        e.attach_backends([Main, StandIn])
        self.addCleanup(lambda: e.worker and e.worker.close())
        broken[0] = True
        e.recover_audio_or_synth("test failure")
        self.assertEqual(e.worker.backend_name, "stand-in")
        self.assertIn("stand-in", e.fallback_notice or "")
        e.fallback_notice = None
        e._next_recovery_at = 0.0
        e.recover_audio_or_synth("test failure again")
        self.assertIsNone(e.fallback_notice)  # said once, not at every recovery

if __name__ == "__main__":
    unittest.main()


class InterruptionClasses(unittest.TestCase):
    def test_every_source_has_a_class_and_unknown_is_reported(self):
        from kasa_sr.speech.continuity import interruption_class
        self.assertEqual(interruption_class("typing (notice kept for later)"), "typing")
        self.assertEqual(interruption_class("newer keyboard nav"), "navigation")
        self.assertEqual(interruption_class("newer urgent alert"), "notification")
        self.assertEqual(interruption_class("stop command"), "user cancellation")
        self.assertEqual(interruption_class("timed out"), "synthesizer failure")
        self.assertEqual(interruption_class("recovery (not replayed: you had moved on)"), "recovery")
        self.assertEqual(interruption_class("replaced"), "unknown")
        c = Continuity(clock=lambda: 0.0)
        t = object()
        c.phrase_started(t)
        c.phrase_cut(t, "replaced")
        self.assertIn("unknown 1", c.report())
