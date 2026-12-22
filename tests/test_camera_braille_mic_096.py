"""Regressions for confirmed camera captures, braille sessions and canceled speech."""
import ctypes
import threading
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

from kasa_sr.__main__ import KasaScreenReader
from kasa_sr.platform_win.runtime import WindowsRuntime
from kasa_sr.braille_mag.hid_braille import HidBrailleDisplay
from kasa_sr.vision_comm.read_paper import CameraSession
from kasa_sr.speech import natural_listen as nl


class TestHardwareSessionRaces(unittest.TestCase):
    def setUp(self):
        self.rt = WindowsRuntime(KasaScreenReader())
        self.rt.say = self.rt.log = Mock()
        self.rt._focus_state = Mock(return_value=(False, False))

    def test_capture_confirmation_starts_new_keyboard_baseline(self):
        rt = self.rt
        rt._say_all_run = 2
        def answer(*args, **kwargs):
            rt._say_all_run = 3
            return "Capture"
        rt._ask_user = answer
        session = Mock()
        def capture(edge, canceled):
            self.assertFalse(canceled())
            return b"fresh"
        session.capture_png.side_effect = capture
        with patch("kasa_sr.vision_comm.read_paper.CameraSession", return_value=session), \
             patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10):
            self.assertEqual(rt._camera_capture_when_ready(), (b"fresh", 3, 10))
        session.close.assert_called_once()

    def test_camera_ocr_uses_updated_baseline(self):
        rt = self.rt
        rt._say_all_run = 2
        rt._ask_user = Mock(return_value="Capture a printed page")
        rt._vision_pack_ready = Mock(return_value=True)
        rt._get_ocr = Mock(return_value=Mock(recognize_image=Mock(return_value=[NS(text="Text")])))
        rt._open_scan = Mock()
        def capture():
            rt._say_all_run = 3
            return b"png", 3, 10
        rt._camera_capture_when_ready = capture
        rt._document_lock.acquire()
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10):
            rt._document_reader()
        rt._open_scan.assert_called_once_with(["Text"], 3)

    def test_camera_discards_pre_confirmation_frame(self):
        session = CameraSession.__new__(CameraSession)
        session._stop = threading.Event()
        session._lock = threading.Lock()
        old, new = NS(shape=(200, 200)), NS(shape=(300, 300))
        session.frames = [(0.9, 500, old)]
        clock = [1.0]
        def sleep(seconds):
            clock[0] += seconds
            session.frames.append((clock[0], 30, new))
        session._time = NS(monotonic=lambda: clock[0], sleep=sleep)
        session._cv2 = Mock()
        session._cv2.imencode.return_value = (True, Mock(tobytes=Mock(return_value=b"new")))
        self.assertEqual(session.capture_png(1600), b"new")
        session._cv2.imencode.assert_called_once_with(".png", new)

    def test_retired_braille_input_is_discarded(self):
        rt = self.rt
        old, new = Mock(cells=40), Mock(cells=40)
        callbacks = []
        def find(callback):
            callbacks.append(callback)
            return [old, new][len(callbacks)-1]
        rt.hook = Mock()
        with patch("kasa_sr.braille_mag.hid_braille.find_display", side_effect=find):
            rt._start_braille()
            rt._start_braille()
        old.close.assert_called_once_with(blank=False)
        callbacks[0](["dot1"], [])
        rt.hook.send_text.assert_not_called()
        callbacks[1](["dot1"], [])
        rt.hook.send_text.assert_called_once_with("a")

    def test_incomplete_hid_write_is_not_success(self):
        display = HidBrailleDisplay.__new__(HidBrailleDisplay)
        display._hid, display._k32 = Mock(), Mock()
        display._cell_cap, display._cell_usage = NS(LinkCollection=1), 2
        display._pp, display._write_handle = None, 1
        display._hid.HidP_SetUsageValueArray.return_value = 0x00110000
        display._k32.WriteFile.return_value = True  # no bytes populated
        report = ctypes.create_string_buffer(4)
        with self.assertRaisesRegex(OSError, "complete"):
            display._write_report(report, 4, report, 4)
        display._hid.HidP_SetUsageValueArray.return_value = 0
        with self.assertRaisesRegex(OSError, "encoded"):
            display._write_report(report, 4, report, 4)

    def test_late_transcript_is_discarded(self):
        event = threading.Event()
        vad = Mock()
        vad.empty.side_effect = [False, True, True]
        vad.front = NS(samples=[0.1] * 512)
        vad.is_speech_detected.return_value = False
        def decode(samples):
            event.set()
            return "open notepad"
        with patch.object(nl, "recognizer"), patch.object(nl, "transcribe", side_effect=decode):
            self.assertEqual(nl.listen_from([[0.1] * 512], event.is_set, vad=vad), "")
