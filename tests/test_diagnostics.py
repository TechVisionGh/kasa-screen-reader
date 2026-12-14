"""Diagnostics never carry screen content, names or keys; error places are found in tracebacks."""
import json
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
