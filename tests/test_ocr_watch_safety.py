"""OCR monitoring must not speak stale foreground captures or late helper replies."""
import queue
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from kasa_sr.platform_win.runtime import WindowsRuntime
from kasa_sr.vision_comm.windows_ocr import WindowsOcr, OcrLine


class OcrWatchSafety(unittest.TestCase):
    def run_watch(self, scans, change=None):
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt._stop = Mock()
        rt._stop.is_set.return_value = False
        rt._ocr_watch_hwnd = 10
        rt._ocr_watch_generation = 1
        rt._uia_reader = SimpleNamespace(focus_event_count=0)
        rt._focus_state = Mock(return_value=(False, False))
        rt.sr = SimpleNamespace(speech=Mock(asleep=False), terminal=Mock(scope=("ocr", 10, 1)))
        rt.log = Mock()
        rect = [10, 0, 0, 100, 100]
        remaining = iter(scans)
        def recognize(*args, **kwargs):
            index, words = next(remaining)
            if change:
                change(index, rt, rect)
            return [OcrLine(word, 0, 0, 10, 10) for word in words]
        rt._get_ocr = Mock(return_value=SimpleNamespace(recognize=recognize))
        def wait(_):
            if rt._get_ocr.call_count >= len(scans):
                rt._stop.is_set.return_value = True
        rt._stop.wait.side_effect = wait
        with patch("kasa_sr.vision_comm.windows_ocr.foreground_window_rect", side_effect=lambda: tuple(rect)):
            rt._ocr_watch_loop(10, 1)
        return rt

    def test_new_text_spoken_without_backlog(self):
        rt = self.run_watch([(0, ["old"]), (1, ["old", "new"])])
        rt.sr.terminal.append_output_lines.assert_called_once_with(["new"], scope=("ocr", 10, 1))
        rt.sr.speech.speak_if_idle.assert_called_once_with("new")

    def test_window_switch_during_capture(self):
        rt = self.run_watch([(0, ["old"]), (1, ["wrong window"])],
                            lambda i, rt, rect: rect.__setitem__(0, 11) if i else None)
        rt.sr.speech.speak_if_idle.assert_not_called()
        rt.sr.terminal.append_output_lines.assert_not_called()

    def test_protected_focus_during_capture(self):
        rt = self.run_watch([(0, ["old"]), (1, ["protected"])],
                            lambda i, rt, rect: setattr(rt._focus_state, "return_value", (True, False)) if i else None)
        rt.sr.speech.speak_if_idle.assert_not_called()
        rt.sr.terminal.append_output_lines.assert_not_called()

    def test_same_window_restarted_watch_discards_retired_worker(self):
        rt = self.run_watch([(0, ["old"]), (1, ["stale"])],
                            lambda i, rt, rect: setattr(rt, "_ocr_watch_generation", 3) if i else None)
        rt.sr.speech.speak_if_idle.assert_not_called()

    def test_other_capture_scope_invalidates_ocr(self):
        rt = self.run_watch([(0, ["old"]), (1, ["stale"])],
                            lambda i, rt, rect: setattr(rt.sr.terminal, "scope", ("native", 10, 2)) if i else None)
        rt.sr.speech.speak_if_idle.assert_not_called()
        rt.sr.terminal.append_output_lines.assert_not_called()

    def test_focus_events_invalidate_capture_even_same_window(self):
        rt = self.run_watch([(0, ["old"]), (1, ["stale"])],
                            lambda i, rt, rect: setattr(rt._uia_reader, "focus_event_count", 2) if i else None)
        rt.sr.speech.speak_if_idle.assert_not_called()


class OcrProtocolSafety(unittest.TestCase):
    def helper(self, *lines):
        ocr = WindowsOcr.__new__(WindowsOcr)
        ocr._lock = threading.Lock()
        ocr._broken = False
        ocr._proc = Mock()
        ocr._lines = queue.Queue()
        ocr.close = Mock()
        ocr.max_dimension = 2600
        for line in lines:
            ocr._lines.put(line)
        return ocr

    def test_image_timeout_retires_helper(self):
        ocr = self.helper()
        with self.assertRaises(RuntimeError):
            ocr.recognize_image(b"fake", timeout=0.001)
        self.assertTrue(ocr._broken)
        ocr.close.assert_called_once()
        with self.assertRaises(RuntimeError):
            ocr.recognize(0, 0, 100, 100)
        ocr._proc.stdin.write.assert_called_once()

    def test_error_drains_end_before_next_request(self):
        ocr = self.helper("ERR failed", "END", "L\t0\t0\t10\t10\tnew", "END")
        with self.assertRaisesRegex(RuntimeError, "failed"):
            ocr.recognize_image(b"fake")
        self.assertEqual([line.text for line in ocr.recognize(0, 0, 100, 100)], ["new"])

    def test_capture_error_does_not_poison_next_request(self):
        ocr = self.helper("ERR failed", "END", "L\t0\t0\t10\t10\tnew", "END")
        with self.assertRaisesRegex(RuntimeError, "failed"):
            ocr.capture_png(0, 0, 100, 100)
        self.assertEqual([line.text for line in ocr.recognize(0, 0, 100, 100)], ["new"])
