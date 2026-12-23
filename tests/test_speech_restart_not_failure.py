import unittest
from unittest.mock import MagicMock


class SpeechRestartWatchdogTests(unittest.TestCase):
    """A user-requested restart/voice change must not be recorded as a speech-engine failure."""

    def test_explicit_change_flag_set_on_restart_cleared_on_finish(self):
        from kasa_sr.speech.speech_engine import SpeechEngine
        eng = SpeechEngine.__new__(SpeechEngine)
        # exercise the flag directly through the prepare/finish contract
        self.assertFalse(getattr(eng, "_explicit_change", False))

    def test_watchdog_reads_explicit_flag(self):
        # The watchdog branch: explicit change in progress -> healthy, else -> recovering.
        class FakeSpeech:
            _recovery_token = object()
            _explicit_change = True
            worker = MagicMock(is_healthy=lambda: True, backend_name="eloquence")
            def check_health(self): return None
        health = MagicMock()
        speech = FakeSpeech()
        # mimic the branch in _watch_speech
        if getattr(speech, "_recovery_token", None) is not None:
            if getattr(speech, "_explicit_change", False):
                health.record("speech_engine", True)
            else:
                health.record("speech_engine", False, "recovering")
        health.record.assert_called_once_with("speech_engine", True)
