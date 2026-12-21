"""Regression tests for exact speech completion, cancellation and continuous reading."""
import threading
import time
import unittest
from unittest.mock import Mock, patch

from kasa_sr.__main__ import KasaScreenReader
from kasa_sr.platform_win.runtime import WindowsRuntime
from kasa_sr.reading.browse_buffer import BrowseBuffer, BrowseItem
from kasa_sr.speech.backends import ConsoleBackend, SpeechBackend
from kasa_sr.speech.speech_engine import SpeechEngine, SpeechPriority, UtteranceStatus


class ControlledVoice(SpeechBackend):
    name = "controlled"
    def __init__(self):
        self.spoken = []
        self.busy = False
    def speak(self, text, rate, pitch):
        self.spoken.append(text)
        self.busy = True
    def cancel(self):
        self.busy = False
    def is_speaking(self):
        return self.busy


def wait_for(predicate, timeout=2):
    deadline = time.monotonic() + timeout
    while not predicate() and time.monotonic() < deadline:
        time.sleep(.005)
    return predicate()


class TestCompletion(unittest.TestCase):
    def test_completed_record_does_not_wait_for_unrelated_alert(self):
        engine = SpeechEngine()
        voice = ControlledVoice()
        engine.attach_backends([lambda: voice])
        self.addCleanup(engine.worker.close)
        record = engine.speak("first line", SpeechPriority.CONTINUOUS_READING)
        self.assertTrue(wait_for(lambda: voice.spoken == ["first line"]))
        other = engine.speak("background message", SpeechPriority.BACKGROUND)
        self.assertIs(other.status, UtteranceStatus.DEFERRED)
        self.assertIsNone(engine.wait_for_utterance(record, 0))
        voice.busy = False
        self.assertTrue(wait_for(lambda: voice.spoken == ["first line", "background message"]))
        self.assertTrue(engine.wait_for_utterance(record, 0))
        self.assertIsNone(engine.wait_for_utterance(other, 0))

    def test_exact_cancel_does_not_interrupt_newer_speech(self):
        engine = SpeechEngine()
        old = engine.speak("reading", SpeechPriority.CONTINUOUS_READING)
        new = engine.speak("new control", SpeechPriority.KEYBOARD_NAV)
        engine.cancel_utterance(old)
        self.assertFalse(engine.wait_for_utterance(old, 0))
        self.assertIs(engine.current_utterance, new)

    def test_key_removes_queued_continuous_reading(self):
        engine = SpeechEngine()
        engine.speak("alert", SpeechPriority.URGENT_ALERT)
        rec = engine.speak("old queued line", SpeechPriority.CONTINUOUS_READING)
        cutoff = time.perf_counter()
        engine.speak("new alert", SpeechPriority.URGENT_ALERT)
        engine.stop_if_older(cutoff)
        self.assertFalse(engine.wait_for_utterance(rec, 0))
        self.assertNotIn(rec, engine.deferred_queue)

    def test_stuck_driver_completion_not_counted_as_read(self):
        engine = SpeechEngine()
        voice = ControlledVoice()
        engine.attach_backends([lambda: voice])
        self.addCleanup(engine.worker.close)
        engine.worker.max_extra_s = 0.05
        engine.worker.max_s_per_char = 0
        rec = engine.speak("stuck line", SpeechPriority.CONTINUOUS_READING)
        self.assertTrue(wait_for(lambda: engine.wait_for_utterance(rec, 0) is False))
        self.assertFalse(rec.completed)
        self.assertEqual(rec.status, UtteranceStatus.INTERRUPTED)

    def test_console_wrapper_does_not_add_start_grace(self):
        engine = SpeechEngine()
        engine.attach_backends([lambda: ConsoleBackend(stream=None)])
        self.addCleanup(engine.worker.close)
        self.assertEqual(engine.worker.start_grace_s, 0)
        # Console is a legitimate simulation sink on Linux but must NOT
        # count as audible completion on Windows (see the separate test).
        with patch("kasa_sr.speech.speech_engine.sys.platform", "linux"):
            rec = engine.speak("short")
            self.assertTrue(wait_for(lambda: engine.wait_for_utterance(rec, 0) is True))

    def test_windows_silent_console_cannot_complete_reading(self):
        engine = SpeechEngine()
        engine.attach_backends([lambda: ConsoleBackend(stream=None)])
        self.addCleanup(engine.worker.close)
        with patch("kasa_sr.speech.speech_engine.sys.platform", "win32"):
            rec = engine.speak("silent fallback", SpeechPriority.CONTINUOUS_READING)
            self.assertTrue(wait_for(lambda: engine.wait_for_utterance(rec, 0) is False))
            self.assertFalse(rec.completed)


class TestRuntimeContinuous(unittest.TestCase):
    def runtime(self):
        rt = WindowsRuntime(KasaScreenReader())
        rt._request = Mock()
        rt.buffer = BrowseBuffer([BrowseItem("text", "First"), BrowseItem("text", "Second")])
        rt.mode = "browse"
        rt.sr.speech.attach_backends([ControlledVoice])
        self.addCleanup(rt.sr.speech.worker.close)
        return rt, rt.sr.speech.worker.backend

    def test_interruption_keeps_cursor_on_current_line(self):
        rt, voice = self.runtime()
        thread = threading.Thread(target=rt._say_all_browse_items, args=(0,), daemon=True)
        thread.start()
        self.assertTrue(wait_for(lambda: voice.spoken == ["First"]))
        rt.sr.speech.speak("new focus", SpeechPriority.KEYBOARD_NAV)
        thread.join(1)
        self.assertFalse(thread.is_alive())
        self.assertEqual(rt.buffer.index, 0)
        self.assertNotIn("Second", voice.spoken)

    def test_window_change_cancels_pending_read_without_advancing(self):
        rt, voice = self.runtime()
        hwnd = [10]
        with patch("kasa_sr.platform_win.winevents.foreground_window", side_effect=lambda: hwnd[0]):
            thread = threading.Thread(target=rt._say_all_browse_items, args=(0,), daemon=True)
            thread.start()
            self.assertTrue(wait_for(lambda: voice.spoken == ["First"]))
            hwnd[0] = 20
            thread.join(1)
        self.assertFalse(thread.is_alive())
        self.assertEqual(rt.buffer.index, 0)
        self.assertIsNone(rt.sr.speech.current_utterance)

    def test_shift_preserves_continuous_run(self):
        rt, _ = self.runtime()
        rt._say_all_run = 9
        rt._on_key_event(None, "pause_resume_speech")
        self.assertEqual(rt._say_all_run, 9)
        self.assertEqual(rt._urgent.get_nowait(), "pause_resume_speech")
        rt._on_key_event(None, "stop_speech")
        self.assertEqual(rt._say_all_run, 10)

if __name__ == "__main__":
    unittest.main()
