import ctypes
import threading
import unittest
from ctypes import wintypes
from unittest.mock import Mock, patch

from kasa_sr.core.audio_mix import AudioMixer, RESCAN_S
from kasa_sr.platform_win import audio_sessions, winevents


class FakeSession:
    key, pid, system = "music", 9, False
    def __init__(self):
        self.volume = 0.8
        self.fail = False
    def get_volume(self):
        return self.volume
    def set_volume(self, value):
        if self.fail:
            raise OSError("device disconnected")
        self.volume = value
    def channel_count(self):
        return 2
    def set_channels(self, left, right):
        if self.fail:
            raise OSError("device disconnected")


class AudioResourceTests(unittest.TestCase):
    def test_empty_split_scans_once_per_second_not_per_tick(self):
        t = [0.0]
        sessions = Mock(return_value=[])
        mixer = AudioMixer(sessions, lambda: {1}, clock=lambda: t[0])
        mixer.set_split_mode("speech_left")
        for i in range(1000):
            t[0] = i / 10
            mixer.tick(False)
        self.assertEqual(sessions.call_count, 100)

    def test_failed_scan_preserves_original_volume_and_retries(self):
        t = [0.0]
        s = FakeSession()
        sessions = Mock(return_value=[s])
        mixer = AudioMixer(sessions, lambda: {1}, clock=lambda: t[0])
        mixer.set_duck_mode("always")
        mixer.tick(False)
        self.assertAlmostEqual(s.volume, .2)
        sessions.side_effect = OSError("device scan failed")
        t[0] += RESCAN_S
        mixer.tick(False)
        self.assertIn(s.key, mixer._saved)
        sessions.side_effect = None
        t[0] += RESCAN_S
        mixer.tick(False)
        self.assertAlmostEqual(s.volume, .2)
        mixer.set_duck_mode("off")
        mixer.tick(False)
        self.assertAlmostEqual(s.volume, .8)

    def test_failed_volume_write_not_marked_successful_and_restore_retried(self):
        t = [0.0]
        s = FakeSession()
        mixer = AudioMixer(lambda: [s], lambda: {1}, clock=lambda: t[0])
        s.fail = True
        mixer.set_duck_mode("always")
        mixer.tick(False)
        self.assertNotIn(s.key, mixer._saved)
        s.fail = False
        t[0] += RESCAN_S
        mixer.tick(False)
        self.assertAlmostEqual(s.volume, .2)
        s.fail = True
        mixer.set_duck_mode("off")
        mixer.tick(False)
        self.assertIn(s.key, mixer._saved)
        s.fail = False
        t[0] += RESCAN_S
        mixer.tick(False)
        self.assertAlmostEqual(s.volume, .8)
        self.assertNotIn(s.key, mixer._saved)

    def test_failed_native_scan_retries_at_rescan_interval(self):
        t = [0.0]
        sessions = Mock(side_effect=OSError("unavailable"))
        mixer = AudioMixer(sessions, lambda: {1}, clock=lambda: t[0])
        mixer.set_duck_mode("always")
        for i in range(100):
            t[0] = i / 10
            mixer.tick(False)
        self.assertEqual(sessions.call_count, 10)

    def test_native_snapshot_is_closed_as_full_width_handle(self):
        dll = Mock()
        handle = 0x123456789
        dll.CreateToolhelp32Snapshot.return_value = handle
        dll.Process32FirstW.return_value = False
        with patch.object(ctypes, "WinDLL", return_value=dll, create=True):
            with self.assertRaises(OSError):
                audio_sessions.own_process_ids(123)
        self.assertEqual(dll.CloseHandle.argtypes, [wintypes.HANDLE])
        self.assertEqual(dll.Process32FirstW.argtypes[0], wintypes.HANDLE)
        dll.CloseHandle.assert_called_once_with(handle)

    def test_call_protection_retries_failures_and_retires_old_session_keys(self):
        thread = audio_sessions.AudioThread(lambda: False, Mock())
        thread._own_pids = lambda: {1}
        session = Mock(key="voice", pid=1)
        session.keep_during_calls.side_effect = [OSError("not ready"), True]
        kept = {"closed"}
        with patch.object(audio_sessions, "list_sessions", return_value=[session]):
            thread._protect_own_sessions(kept)
            self.assertEqual(kept, set())
            thread._protect_own_sessions(kept)
            self.assertEqual(kept, {"voice"})
            thread._protect_own_sessions(kept)
            self.assertEqual(session.keep_during_calls.call_count, 2)
        with patch.object(audio_sessions, "list_sessions", return_value=[]):
            thread._protect_own_sessions(kept)
        self.assertEqual(kept, set())



class EventResourceTests(unittest.TestCase):
    def test_win_event_hook_always_unhooks_on_pump_exception(self):
        dll = Mock()
        dll.SetWinEventHook.return_value = 0x123456789
        dll.GetCurrentThreadId.return_value = 99
        dll.GetMessageW.side_effect = OSError("simulated pump failure")
        monitor = winevents.FocusWinEvents(Mock())
        ready = threading.Event()
        with patch.object(ctypes, "WinDLL", return_value=dll, create=True), \
             patch.object(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE, create=True):
            with self.assertRaises(OSError):
                monitor._run(ready)
        self.assertTrue(ready.is_set())
        self.assertFalse(monitor.active)
        self.assertEqual(monitor._tid, 0)
        self.assertIsNone(monitor._proc)
        self.assertEqual(dll.UnhookWinEvent.argtypes, [wintypes.HANDLE])
        dll.UnhookWinEvent.assert_called_once_with(0x123456789)

    def test_stop_during_start_prevents_late_hook_install(self):
        dll = Mock()
        dll.GetCurrentThreadId.return_value = 99
        monitor = winevents.FocusWinEvents(Mock())
        monitor.stop()
        ready = threading.Event()
        with patch.object(ctypes, "WinDLL", return_value=dll, create=True), \
             patch.object(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE, create=True):
            monitor._run(ready)
        dll.SetWinEventHook.assert_not_called()
        self.assertTrue(ready.is_set())
        self.assertEqual(monitor._tid, 0)

    def test_duplicate_start_does_not_create_second_thread(self):
        monitor = winevents.FocusWinEvents(Mock())
        monitor._thread = Mock()
        monitor._thread.is_alive.return_value = True
        monitor.active = True
        with patch.object(winevents.sys, "platform", "win32"), patch.object(winevents.threading, "Thread") as thread:
            self.assertTrue(monitor.start())
            thread.assert_not_called()


if __name__ == "__main__":
    unittest.main()
