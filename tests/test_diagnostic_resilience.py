"""Regression checks for watchdog completion and the local diagnostic writer."""
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from kasa_sr.core.logwriter import LogWriter
from kasa_sr.core.watchdog import WatchdogHealth, WatchdogJobs


class WatchdogCompletion(unittest.TestCase):
    def test_finished_check_cannot_timeout_while_reporting(self):
        entered = threading.Event()
        release = threading.Event()
        finished = threading.Event()
        now = [0.0]
        health = WatchdogHealth(lambda _: None, clock=lambda: now[0])
        record = health.record

        def delayed_report(component, healthy, reason="", *, observed_at=None):
            if healthy:
                entered.set()
                release.wait(3)
            result = record(component, healthy, reason, observed_at=observed_at)
            if healthy:
                finished.set()
            return result

        health.record = delayed_report
        jobs = WatchdogJobs(health)
        self.addCleanup(jobs.close)
        self.addCleanup(release.set)
        self.assertTrue(jobs.schedule("speech_engine", lambda: None))
        self.assertTrue(entered.wait(1))
        # The check itself is done; only recording its result is delayed.
        now[0] = 10.0
        self.assertFalse(jobs.schedule("speech_engine", lambda: None, timeout_s=1))
        self.assertNotIn("speech_engine", health.snapshot())
        release.set()
        self.assertTrue(finished.wait(1))
        self.assertEqual(health.snapshot()["speech_engine"].state, "ok")
        self.assertEqual(health.snapshot()["speech_engine"].failures, 0)

    def test_actual_timeout_still_recovers_when_check_returns(self):
        entered = threading.Event()
        release = threading.Event()
        recovered = threading.Event()
        now = [0.0]
        health = WatchdogHealth(lambda message: recovered.set() if "state=recovered" in message else None,
                                clock=lambda: now[0])
        jobs = WatchdogJobs(health)
        self.addCleanup(jobs.close)
        self.addCleanup(release.set)

        def check():
            entered.set()
            release.wait(3)

        self.assertTrue(jobs.schedule("speech_engine", check))
        self.assertTrue(entered.wait(1))
        now[0] = 10.0
        self.assertFalse(jobs.schedule("speech_engine", check, timeout_s=1))
        self.assertEqual(health.snapshot()["speech_engine"].reason, "check_timed_out")
        now[0] = 11.0
        release.set()
        self.assertTrue(recovered.wait(1))
        self.assertEqual(health.snapshot()["speech_engine"].recoveries, 1)


class DiagnosticWriterResilience(unittest.TestCase):
    def test_lone_surrogate_does_not_kill_writer_or_lose_following_messages(self):
        # Windows UTF-16 providers can expose unpaired surrogate code units.
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "kasa.log"
            log = LogWriter(path)
            log.write("provider error " + chr(0xD800))
            log.write("next diagnostic")
            log.close()
            content = path.read_text(encoding="utf-8")
            self.assertIn("provider error", content)
            self.assertIn("next diagnostic", content)
            self.assertIn(r"\ud800", content)

    def test_writer_start_failure_never_propagates_and_later_write_recovers(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "kasa.log"
            log = LogWriter(path)
            with patch("kasa_sr.core.logwriter.threading.Thread.start",
                       side_effect=RuntimeError("can't start new thread")):
                log.write("failed to enqueue")
            self.assertEqual(log.dropped, 1)
            log.write("writer recovered")
            log.close()
            contents = path.read_text(encoding="utf-8")
            self.assertIn("writer recovered", contents)
            self.assertIn("1 lines dropped", contents)

    def test_log_size_limit_keeps_valid_utf8_for_overlong_single_line(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "kasa.log"
            log = LogWriter(path, max_bytes=51)
            log.write("é" * 100 + " last")
            log.close()
            contents = path.read_text(encoding="utf-8")
            self.assertIn("last", contents)
            self.assertLessEqual(path.stat().st_size, 51)


if __name__ == "__main__":
    unittest.main()
