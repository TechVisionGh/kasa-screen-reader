import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from kasa_sr.core.logwriter import LogWriter
from kasa_sr.platform_win.ps_spare import SparePowerShell
from kasa_sr.platform_win.runtime import WindowsRuntime


class StartupShutdownLifecycle(unittest.TestCase):
    def test_late_powershell_launch_is_killed_after_close(self):
        opened = threading.Event()
        release = threading.Event()
        proc = Mock()
        def start():
            opened.set()
            release.wait(2)
            return proc
        spare = SparePowerShell(start)
        worker = threading.Thread(target=spare.warm, daemon=True)
        worker.start()
        self.assertTrue(opened.wait(1))
        spare.close()  # does not wait for process creation
        release.set()
        worker.join(1)
        proc.kill.assert_called_once()
        self.assertIsNone(spare._spare)
        with self.assertRaises(RuntimeError):
            spare.run("test")

    def test_log_close_does_not_duplicate_blocked_writer_or_wait_for_full_queue(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = LogWriter(Path(tmp) / "log.txt", max_queue=1)
            entered, release = threading.Event(), threading.Event()
            original = log._append
            def slow(text):
                entered.set()
                release.wait(2)
                original(text)
            log._append = slow
            log.write("first")
            self.assertTrue(entered.wait(1))
            log.write("queued")
            worker = log._thread
            log.close(timeout=0.01)
            log.write("cannot create a second writer")
            self.assertIs(log._thread, worker)
            self.assertTrue(worker.is_alive())
            release.set()
            worker.join(1)
            self.assertFalse(worker.is_alive())
            log.write("reopened")
            log.close()
            self.assertIn("reopened", log.path.read_text())

    def test_partial_start_failure_still_runs_shutdown(self):
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt._run_live = Mock(side_effect=RuntimeError("start failed"))
        rt._shutdown_runtime = Mock()
        with self.assertRaises(RuntimeError):
            rt.run()
        rt._shutdown_runtime.assert_called_once_with(False)

    def test_shutdown_restores_curtain_and_continues_after_device_error(self):
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt._stop = threading.Event()
        rt.log = Mock()
        rt.hook = Mock()
        rt._curtain = SimpleNamespace(on=True, toggle=Mock())
        rt._remote = SimpleNamespace(ended=False, stop=Mock(side_effect=OSError("network")))
        rt._release_mouse_buttons = Mock()
        rt._startup_previous_flag = False
        rt._set_screen_reader_flag = Mock()
        rt._braille_display = Mock()
        rt._braille_display.close.side_effect = OSError("braille failed")
        rt._uia_helper_client = Mock()
        rt._app_link = Mock()
        rt._audio_mix = Mock()
        rt._remember_place = Mock()
        rt.places = Mock()
        rt.sr = SimpleNamespace(settings=SimpleNamespace(startup_sound=False),
                                speech=SimpleNamespace(worker=Mock()))
        rt._shutdown_runtime(False)
        self.assertTrue(rt._stop.is_set())
        self.assertTrue(rt._remote.ended)
        rt._curtain.toggle.assert_called_once()
        rt._release_mouse_buttons.assert_called_once()
        rt._set_screen_reader_flag.assert_called_once_with(False)
        rt._uia_helper_client.close.assert_called_once()
        rt._app_link.stop.assert_called_once()
        rt._audio_mix.stop.assert_called_once()
        rt.sr.speech.worker.close.assert_called_once()
        rt.places.save.assert_called_once()

    def test_optional_startup_does_not_start_before_hook_or_after_stop(self):
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt._startup_done = threading.Event()
        rt._stop = threading.Event()
        rt._welcome_after_setup = Mock()
        thread = threading.Thread(target=rt._optional_startup, args=(False,), daemon=True)
        thread.start()
        rt._stop.set()
        thread.join(1)
        self.assertFalse(thread.is_alive())
        rt._welcome_after_setup.assert_not_called()


if __name__ == "__main__":
    unittest.main()
