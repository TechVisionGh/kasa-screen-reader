"""Diagnostics never carry screen content, names or keys; error places are found in tracebacks."""
import json
import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from kasa_sr.core import diagnostics as d
from kasa_sr.core.settings import UserSettings

LOG = [
    "2026-12-12T17:16:01.881 browse buffer: reading page 'Bank statement for Kofi Mensah'",
    "2026-12-12T17:16:02.000 focus app=chrome role=edit class=ProseMirror nameLen=17 mode=app via=uia read=15ms",
    '2026-12-12T17:27:39.340 watchdog error:',
    'Traceback (most recent call last):',
    '  File "C:\\Users\\tech vission\\AppData\\Local\\KasaScreenReader\\_internal\\kasa_sr\\platform_win\\runtime.py", line 2165, in _watchdog',
    'ctypes.ArgumentError: argument 1: OverflowError: int too long to convert',
    "2026-12-12T17:30:00 key saved AIzaSyA1b2C3d4E5f6G7h8I9j0KlMnOpQrStUv for user kofi@example.com phone 0244123456",
    "2026-12-12T17:31:00 opened https://bank.example.com/account/123",
]


class TestDiagnostics(unittest.TestCase):
    def test_redaction(self):
        text = "\n".join(d.safe_lines(LOG))
        for secret in ("Kofi Mensah", "Bank statement", "tech vission", "AIzaSy", "kofi@example.com",
                       "0244123456", "bank.example.com"):
            self.assertNotIn(secret, text)
        self.assertIn("role=edit", text)  # the useful parts stay

    def test_legacy_debug_payloads_and_continuations_removed(self):
        lines = [
            "2026-12-20T10:00:00.000 suggestion (uia): Confidential text with a name",
            "Second line with private words",
            "2026-12-20T10:00:01.000 app notice: app=WhatsApp activity=Private activity kind=1 chars=22",
            "2026-12-20T10:00:02.000 whatsapp: no close button among 3 controls: Alice; Bob",
            "2026-12-20T10:00:03.000 whatsapp: no menu button inside the message; its buttons: Private title",
            "2026-12-20T10:00:04.000 whatsapp: Right Arrow left the message; stopped: text:Personal message",
            "2026-12-20T10:00:05.000 whatsapp: buttons passed on the way to the message menu: button:Private label",
            "2026-12-20T10:00:06.000 key gesture=a action=typed secret mode=app",
            "2026-12-20T10:00:07.000 box 'Settings' closed: answered=True exit=1 error=private data",
            "2026-12-20T10:00:08.000 suggestion (uia): chars=15",
            "2026-12-20T10:00:09.000 app notice: kind=1 chars=22",
            "2026-12-20T10:00:10.000 focus failed:",
            '  File "C:/app/kasa_sr/platform_win/runtime.py", line 20, in _focus_watcher',
            "RuntimeError: private exception detail",
            "2026-12-20T10:00:11.000 watchdog component=focus_tracking state=failed reason=stalled failures=1 recoveries=0",
        ]
        report = d.build_report("problem", "0.55.73", UserSettings(), lines)
        body = "\n".join(report["log"])
        for secret in ("Confidential", "private", "Private", "Alice", "Bob", "Personal message", "typed secret"):
            self.assertNotIn(secret, body)
        self.assertIn("suggestion (uia): chars=15", body)
        self.assertIn("app notice: kind=1 chars=22", body)
        self.assertIn("RuntimeError", body)
        self.assertEqual(report["errors"], {"kasa_sr/platform_win/runtime.py:20 _focus_watcher: RuntimeError": 1})
        self.assertEqual(report["performance"]["watchdog_focus_tracking_failures"], 1)

    def test_truncated_tail_skips_incomplete_multiline_record(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "kasa.log"
            path.write_text(
                "2026-12-20T10:00:00.000 suggestion (uia): " + "secret " * 100 +
                "\nprivate continuation\n2026-12-20T10:00:01.000 slow focus query: 601ms\n",
                encoding="utf-8")
            lines = d.read_log_tail(path, 100)
            self.assertEqual(lines, ["2026-12-20T10:00:01.000 slow focus query: 601ms"])

    def test_error_places(self):
        self.assertEqual(d.error_places(LOG),
                         {"kasa_sr/platform_win/runtime.py:2165 _watchdog: ctypes.ArgumentError": 1})

    def test_problem_report(self):
        st = UserSettings()
        r = d.build_report("problem", "0.27.0", st, LOG, "eloquence", "Speech stops in Word, my name is Ama")
        self.assertEqual(r["kind"], "problem")
        self.assertEqual(len(st.diagnostics_id), 16)
        self.assertEqual(r["install"], st.diagnostics_id)
        self.assertTrue(r["log"])
        self.assertNotIn("Kofi", str(r))

    def test_health_report_includes_numeric_timings_without_screen_text(self):
        log = ["slow focus query: 601ms",
               "window switch focus speech queued: app=whatsapp-desktop elapsed=1234ms max_query=567ms"]
        report = d.build_report("health", "0.44.24", UserSettings(), log)
        self.assertEqual(report["performance"], {
            "slow_focus_queries": 1, "max_slow_focus_query_ms": 601, "max_whatsapp_focus_ms": 1234,
        })
        self.assertNotIn("log", report)

    def test_health_report_has_no_log(self):
        r = d.build_report("health", "0.27.0", UserSettings(), LOG, crashed=True)
        self.assertNotIn("log", r)
        self.assertTrue(r["last_run_crashed"])
        self.assertFalse(UserSettings().share_diagnostics)  # off unless you turn it on


    def test_copy_report_uses_the_sanitized_payload_without_sending(self):
        from kasa_sr.platform_win.runtime import WindowsRuntime

        runtime = WindowsRuntime.__new__(WindowsRuntime)
        runtime._ask_user = Mock(side_effect=["Copy a report to the clipboard", "WhatsApp focus delayed"])
        runtime._diag_report = Mock(side_effect=lambda kind, words: d.build_report(
            kind, "0.44.17", UserSettings(), LOG, description=words))
        runtime._say_after_box = Mock()
        with patch.object(d, "send") as send, \
             patch("kasa_sr.platform_win.runtime.set_clipboard_text", return_value=True) as clipboard:
            runtime._problem_report()

        send.assert_not_called()
        copied = clipboard.call_args.args[0]
        self.assertEqual(runtime._clip_skip, copied)
        self.assertEqual(json.loads(copied)["description"], "WhatsApp focus delayed")
        self.assertNotIn("Bank statement", copied)


if __name__ == "__main__":
    unittest.main()
