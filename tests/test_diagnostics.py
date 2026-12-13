"""Diagnostics never carry screen content, names or keys; error places are found in tracebacks."""
import unittest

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

    def test_health_report_has_no_log(self):
        r = d.build_report("health", "0.27.0", UserSettings(), LOG, crashed=True)
        self.assertNotIn("log", r)
        self.assertTrue(r["last_run_crashed"])
        self.assertFalse(UserSettings().share_diagnostics)  # off unless you turn it on


if __name__ == "__main__":
    unittest.main()
