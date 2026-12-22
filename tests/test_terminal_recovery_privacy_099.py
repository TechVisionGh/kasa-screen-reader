"""Scoped terminal history, recovery scheduling, and diagnostic privacy."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from datetime import datetime
from unittest.mock import Mock, patch

from kasa_sr.core import diagnostics, run_marker
from kasa_sr.core.security import SecurityManager
from kasa_sr.enterprise.terminal_ide import TerminalReviewBuffer, BlockKind
from kasa_sr.enterprise.access_db import AccessDatabaseNavigator, AccessFieldMeta
from kasa_sr.speech.speech_engine import SpeechEngine
from kasa_sr.speech.backends import BackendWorker, ConsoleBackend


class TestScopedTerminal(unittest.TestCase):
    def test_terminal_switch_removes_previous_output_and_rejects_late_append(self):
        t = TerminalReviewBuffer(SecurityManager())
        first, second = ("native", 1, "pane1"), ("native", 1, "pane2")
        t.bind_scope(first)
        t.append_output_lines(["Private error"], scope=first)
        t.bind_scope(second)
        t.append_output_lines(["late error"], scope=first)
        t.append_output_lines(["New output"], scope=second)
        self.assertEqual(t.history_snapshot(scope=second), (1, ["New output"]))
        self.assertEqual(t.history_snapshot(scope=first), (1, []))
        self.assertEqual(t.review_blocks(BlockKind.ERROR, scope=second), [])
        self.assertEqual(t.search("Private", scope=second), [])

    def test_private_mode_suppresses_capture_and_review(self):
        sec = SecurityManager()
        t = TerminalReviewBuffer(sec)
        t.bind_scope(("ocr", 1, 1))
        t.append_output_lines(["existing"])
        sec.private_mode = True
        t.append_output_lines(["private"])
        self.assertEqual(t.history_snapshot(), (1, []))
        sec.private_mode = False
        self.assertEqual(t.history_snapshot(), (1, ["existing"]))

    def test_failed_query_does_not_leave_earlier_results(self):
        nav = AccessDatabaseNavigator()
        with sqlite3.connect(":memory:") as connection:
            self.assertTrue(nav.execute_sqlite_query(connection, "SELECT 5 AS amount")[0])
            self.assertIn("5", nav.read_current_cell())
            self.assertFalse(nav.execute_sqlite_query(connection, "SELECT * FROM nonexistent")[0])
            self.assertEqual(nav.read_current_cell(), "Empty datasheet.")
        nav.load_datasheet([AccessFieldMeta("Value", "TEXT")], [[]])
        self.assertIn("not exposed", nav.read_current_cell())


class TestRecovery(unittest.TestCase):
    def test_worker_constructor_failure_falls_back(self):
        engine = SpeechEngine()
        real = BackendWorker(lambda: ConsoleBackend(stream=None))
        self.addCleanup(real.close)
        with patch("kasa_sr.speech.speech_engine.BackendWorker", side_effect=[RuntimeError("thread limit"), real]):
            self.assertEqual(engine.attach_backends([lambda: None, lambda: None]), "console")
        self.assertIsNone(engine._recovery_token)

    def test_failed_recovery_thread_start_releases_reservation(self):
        engine = SpeechEngine()
        engine._backend_factories = [lambda: ConsoleBackend(stream=None)]
        with patch("kasa_sr.speech.speech_engine.threading.Thread", side_effect=RuntimeError("thread limit")):
            engine.speak("requested text")
        self.assertIsNone(engine._recovery_token)
        self.assertGreater(engine._next_recovery_at, 0)
        self.assertFalse(engine.speak_if_idle("stale monitor"))

    def test_monitor_does_not_create_pending_speech_during_recovery(self):
        engine = SpeechEngine()
        engine._backend_factories = [lambda: ConsoleBackend(stream=None)]
        engine._recovery_token = object()
        self.assertFalse(engine.speak_if_idle("meter"))
        self.assertIsNone(engine.current_utterance)


class TestDiagnosticsPrivacy(unittest.TestCase):
    def test_unknown_log_and_traceback_source_are_not_transmitted(self):
        lines = ["2026-12-22T03:01:00 custom provider printed customer's account",
                 '  File "C:/Users/name/kasa_sr/platform_win/runtime.py", line 42, in _watchdog',
                 "    show('secret banking data')",
                 "RuntimeError: customer name",
                 "2026-12-22T03:01:01 slow focus query: 550ms"]
        result = "\n".join(diagnostics.safe_lines(lines))
        self.assertNotIn("customer", result)
        self.assertNotIn("secret", result)
        self.assertNotIn("Users", result)
        self.assertIn("kasa_sr/platform_win/runtime.py:42", result)
        self.assertIn("RuntimeError", result)
        self.assertIn("550ms", result)

    def test_invalid_timezone_does_not_break_startup(self):
        self.assertFalse(run_marker.was_normal_stop("1.0 started 2026-12-22T01:00:00+00:00",
                                                   "1.0", datetime.now()))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            run_marker.begin(path, "1.0", datetime(2020, 1, 1))
            self.assertTrue((path / run_marker.MARKER_NAME).exists())
            self.assertFalse((path / "running.tmp").exists())
