import threading
import time
import unittest
from unittest.mock import Mock, patch

from kasa_sr.__main__ import KasaScreenReader
from kasa_sr.core.math_speech import MathNode as M, MathReview
from kasa_sr.platform_win.keyboard_hook import ChordTracker
from kasa_sr.platform_win.runtime import WindowsRuntime
from kasa_sr.reading.browse_buffer import BrowseBuffer, BrowseItem
from kasa_sr.speech.backends import BackendWorker, SpeechBackend


def fraction():
    return M("math", children=[M("fraction", children=[
        M("superscript", children=[M("mi", "x"), M("mn", "2")]), M("mn", "3")])])


class TestMathReview(unittest.TestCase):
    def test_nested_semantic_parts(self):
        r = MathReview(fraction())
        self.assertIn("fraction", r.current())
        self.assertIn("fraction", r.key("down")[0])
        self.assertIn("numerator. x squared", r.key("down")[0])
        self.assertEqual(r.key("2")[0], "exponent. 2")
        self.assertEqual(r.key("home")[0], "base. x")
        self.assertIn("numerator", r.key("up")[0])
        self.assertEqual(r.key("right")[0], "denominator. 3")
        self.assertEqual(r.key("space")[0], "denominator. 3")
        self.assertEqual(r.key("escape"), ("Equation review closed.", True))

    def test_empty_tree_does_not_invent_structure(self):
        r = MathReview(M("math", "x over y", incomplete=True))
        self.assertIn("Partial structure", r.current())
        self.assertIn("No such part", r.key("down")[0])

    def test_hook_only_takes_plain_math_keys(self):
        t = ChordTracker(lambda g: False, mode=lambda: "math")
        for vk, name in [(0x28, "down"), (0x31, "1"), (0x20, "space"), (0x1B, "escape")]:
            self.assertEqual(t.on_key(vk, True)[:2], (True, "browse:" + name))
            t.on_key(vk, False)
        self.assertFalse(t.on_key(0x09, True)[0])
        t.on_key(0x09, False)
        self.assertFalse(t.on_key(0x41, True)[0])

    def test_math_review_escapes_to_page_and_rejects_stale_window(self):
        rt = WindowsRuntime(KasaScreenReader())
        rt.say = Mock()
        rt._focused_hwnd = 10
        item = BrowseItem("text", "math, x squared over 3", starts=["math"], math_tree=fraction())
        rt.buffer = BrowseBuffer([item], doc_key="doc")
        rt.mode = "browse"
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10):
            self.assertIn("Down enters", rt._math_interact())
            rt._handle_browse("down")
            rt._handle_browse("escape")
            self.assertEqual(rt.mode, "browse")
            self.assertIs(rt.buffer.current, item)
            rt._math_interact()
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=11):
            self.assertEqual(rt._keyboard_mode(), "app")
            rt.say.reset_mock()
            rt._handle_browse("down")
            rt.say.assert_not_called()
            self.assertEqual(rt.mode, "app")


class TestTouchReview(unittest.TestCase):
    def test_touch_review_flat_order_and_window_boundary(self):
        rt = WindowsRuntime(KasaScreenReader())
        rt.say = Mock()
        rt.sr.input_manager.apply_profile("classic")
        reader = Mock()
        reader.focused_element.return_value = "a"
        reader.element_in_window.side_effect = lambda el, hwnd: el in ("a", "b") and hwnd == 10
        reader.describe.side_effect = lambda el: el
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10):
            rt._classic_touch_cursor_now(reader, 10)
            self.assertEqual(rt._classic_cursor_type(), "Touch-style cursor.")
            reader.explore_flat.return_value = "b"
            rt._explore_key(reader, "right")
            reader.explore_flat.assert_called_once_with("a", True)
            self.assertEqual(rt._explore_el, "b")
            reader.explore_flat.return_value = "outside"
            rt._explore_key(reader, "right")
            self.assertEqual(rt._explore_el, "b")
            rt._classic_restrict_review_now(reader, 10)
            self.assertEqual(rt._classic_review_window, 10)
            rt._explore_key(reader, "escape")
            self.assertFalse(rt._classic_touch)
            reader.activate.assert_not_called()


class Voice(SpeechBackend):
    name = "test"
    def __init__(self):
        self.busy = False
        self.cancelled = threading.Event()
    def speak(self, *args):
        self.busy = True
    def cancel(self):
        self.busy = False
        self.cancelled.set()
    def is_speaking(self):
        return self.busy


def wait_until(predicate, limit=2):
    end = time.monotonic() + limit
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(.005)
    return predicate()


class TestSpeechResponsiveness(unittest.TestCase):
    def test_timeout_actually_cancels_stuck_audio(self):
        voice = Voice()
        worker = BackendWorker(lambda: voice)
        self.addCleanup(worker.close)
        worker.max_extra_s = .03
        worker.max_s_per_char = 0
        worker.start_grace_s = 0
        worker.speak("phrase")
        self.assertTrue(voice.cancelled.wait(2))
        self.assertFalse(voice.busy)
        self.assertIsNotNone(worker.timed_out_generation)

    def test_paused_time_does_not_consume_speech_deadline(self):
        voice = Voice()
        worker = BackendWorker(lambda: voice)
        self.addCleanup(worker.close)
        worker.max_extra_s = .5
        worker.max_s_per_char = 0
        worker.speak("phrase")
        self.assertTrue(wait_until(lambda: worker._speaking))
        worker.pause()
        self.assertTrue(wait_until(lambda: worker._paused))
        old_deadline = worker._speak_deadline
        time.sleep(.1)
        worker.resume()
        self.assertTrue(wait_until(lambda: not worker._paused))
        self.assertGreaterEqual(worker._speak_deadline - old_deadline, .09)
        self.assertFalse(voice.cancelled.is_set())


if __name__ == "__main__":
    unittest.main()
