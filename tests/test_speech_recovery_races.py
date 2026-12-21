"""Deterministic tests for worker queue, completion and automatic-recovery races."""
import threading
import time
import unittest
from unittest.mock import Mock, patch

from kasa_sr.speech.backends import BackendWorker, SpeechBackend
from kasa_sr.speech.speech_engine import SpeechEngine, SpeechPriority, UtteranceStatus


def wait_for(condition, seconds=2.0):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.005)
    return bool(condition())


class ControlledVoice(SpeechBackend):
    name = "controlled"

    def __init__(self):
        self.calls = []
        self.speaking = False
        self.block_speak = threading.Event()
        self.block_speak.set()
        self.started = threading.Event()

    def speak(self, text, rate, pitch):
        self.calls.append(("speak", text))
        self.speaking = True
        self.started.set()
        self.block_speak.wait(3)

    def cancel(self):
        self.calls.append(("cancel",))
        self.speaking = False

    def is_speaking(self):
        return self.speaking

    def set_volume(self, volume):
        self.calls.append(("volume", volume))

    def select_voice(self, hints):
        self.calls.append(("voice", tuple(hints)))


class TestWorkerRaces(unittest.TestCase):
    def test_latest_settings_survive_rapid_navigation_and_cancel(self):
        voice = ControlledVoice()
        voice.block_speak.clear()
        worker = BackendWorker(lambda: voice)
        self.addCleanup(worker.close)
        self.addCleanup(voice.block_speak.set)
        worker.speak("old")
        self.assertTrue(voice.started.wait(1))
        worker.select_voice(["Voice A"])
        worker.set_volume(20)
        worker.speak("discarded")
        worker.select_voice(["Voice B"])
        worker.set_volume(70)
        worker.cancel()
        worker.speak("new")
        voice.block_speak.set()
        self.assertTrue(wait_for(lambda: ("speak", "new") in voice.calls))
        self.assertNotIn(("speak", "discarded"), voice.calls)
        self.assertNotIn(("voice", ("Voice A",)), voice.calls)
        self.assertNotIn(("volume", 20), voice.calls)
        self.assertLess(voice.calls.index(("voice", ("Voice B",))), voice.calls.index(("speak", "new")))
        self.assertLess(voice.calls.index(("volume", 70)), voice.calls.index(("speak", "new")))

    def test_status_query_hang_is_detected(self):
        voice = ControlledVoice()
        entered, release = threading.Event(), threading.Event()

        def status():
            entered.set()
            release.wait(3)
            return True

        voice.is_speaking = status
        worker = BackendWorker(lambda: voice, hang_timeout_s=0.05)
        self.addCleanup(worker.close)
        self.addCleanup(release.set)
        worker.speak("old")
        self.assertTrue(entered.wait(1))
        self.assertTrue(wait_for(lambda: not worker.is_healthy()))

    def test_status_exception_is_an_unhealthy_driver_not_completion(self):
        voice = ControlledVoice()
        voice.is_speaking = Mock(side_effect=RuntimeError("device lost"))
        idle = Mock()
        worker = BackendWorker(lambda: voice, on_idle=idle)
        self.addCleanup(worker.close)
        worker.speak("old")
        self.assertTrue(wait_for(lambda: not worker.is_healthy()))
        idle.assert_not_called()

    def test_completion_token_cannot_clear_newer_speech(self):
        voice = ControlledVoice()
        engine = SpeechEngine()
        engine.attach_backends([lambda: voice])
        worker = engine.worker
        self.addCleanup(worker.close)
        engine.speak("first")
        first_generation = worker._generation
        latest = engine.speak("latest")
        engine._on_backend_idle(worker, first_generation)
        self.assertIs(engine.current_utterance, latest)
        worker.close()
        newer_voice = ControlledVoice()
        engine.switch_backends([lambda: newer_voice])
        self.addCleanup(engine.worker.close)
        newest = engine.speak("new worker")
        engine._on_backend_idle(worker, worker._generation)
        self.assertIs(engine.current_utterance, newest)

    def test_after_speech_waits_without_interrupting_first_phrase(self):
        voice = ControlledVoice()
        engine = SpeechEngine()
        engine.attach_backends([lambda: voice])
        self.addCleanup(engine.worker.close)
        first = engine.speak("first", SpeechPriority.DIRECT_REQUEST)
        self.assertTrue(wait_for(lambda: ("speak", "first") in voice.calls))
        following = engine.speak("second", SpeechPriority.KEYBOARD_NAV, after=True)
        self.assertEqual(following.status, UtteranceStatus.DEFERRED)
        self.assertIs(engine.current_utterance, first)
        self.assertNotIn(("speak", "second"), voice.calls)
        voice.speaking = False
        self.assertTrue(wait_for(lambda: ("speak", "second") in voice.calls))
        self.assertEqual(first.status, UtteranceStatus.SPOKEN)

    def test_navigation_discards_only_older_queued_focus(self):
        engine = SpeechEngine()
        engine.speak("urgent", SpeechPriority.URGENT_ALERT)
        engine.speak("old focus", SpeechPriority.KEYBOARD_NAV)
        engine.speak("message", SpeechPriority.BACKGROUND)
        key_time = time.perf_counter()
        focus = engine.speak("new focus", SpeechPriority.KEYBOARD_NAV)
        engine.stop_if_older(key_time)
        self.assertIs(engine.current_utterance, focus)
        self.assertEqual([r.original_text for r in engine.deferred_queue], ["message"])

    def test_delayed_navigation_stop_keeps_newer_focus(self):
        engine = SpeechEngine()
        engine.speak("old")
        key_time = time.perf_counter()
        result = []
        with engine._lock:
            thread = threading.Thread(target=lambda: result.append(engine.stop_if_older(key_time)))
            thread.start()
            latest = engine.speak("new item")
        thread.join(1)
        self.assertEqual(result, [False])
        self.assertIs(engine.current_utterance, latest)


class TestRecoveryRaces(unittest.TestCase):
    def make_recovering(self):
        old = ControlledVoice()
        new = ControlledVoice()
        entered, release = threading.Event(), threading.Event()
        calls = []

        def factory():
            calls.append(1)
            if len(calls) == 1:
                return old
            entered.set()
            release.wait(3)
            return new

        engine = SpeechEngine()
        engine.attach_backends([factory])
        self.addCleanup(release.set)
        self.addCleanup(lambda: engine.worker.close() if engine.worker is not None else None)
        engine.select_preset("studio_abena_gh_en")
        engine.system_voice_override = "My selected voice"
        engine.volume = 63
        engine.rate_multiplier = 1.6
        engine.user_pitch = 4
        voice_id = engine.studio.active_voice_id
        engine.worker.start_error = "simulated audio failure"
        recovery_thread = threading.Thread(target=engine.check_health, daemon=True)
        recovery_thread.start()
        self.assertTrue(entered.wait(1))
        return engine, new, release, recovery_thread, voice_id

    def test_backend_start_does_not_block_latest_navigation_or_change_voice_preferences(self):
        engine, new, release, recovering, voice_id = self.make_recovering()
        spoken = threading.Event()

        def navigate():
            engine.speak("old item", SpeechPriority.KEYBOARD_NAV)
            engine.speak("latest item", SpeechPriority.KEYBOARD_NAV)
            spoken.set()

        threading.Thread(target=navigate, daemon=True).start()
        self.assertTrue(spoken.wait(0.4), "backend startup held the speech coordinator lock")
        release.set()
        recovering.join(2)
        self.assertTrue(wait_for(lambda: ("speak", "latest item") in new.calls))
        self.assertNotIn(("speak", "old item"), new.calls)
        self.assertEqual(engine.studio.active_voice_id, voice_id)
        self.assertEqual(engine.system_voice_override, "My selected voice")
        self.assertEqual((engine.rate_multiplier, engine.user_pitch, engine.volume), (1.6, 4, 63))
        self.assertIn(("voice", ("My selected voice",)), new.calls)
        self.assertIn(("volume", 63), new.calls)

    def test_stop_while_driver_starts_discards_pending_announcement(self):
        engine, new, release, recovering, _ = self.make_recovering()
        engine.speak("must not play")
        engine.stop(clear_pending=True)
        release.set()
        recovering.join(2)
        self.assertFalse(any(call[0] == "speak" for call in new.calls))
        self.assertIsNone(engine.current_utterance)
        engine.speak("next key")
        self.assertTrue(wait_for(lambda: ("speak", "next key") in new.calls))

    def test_windows_silent_console_fallback_retries_preferred_audio(self):
        from kasa_sr.speech.backends import ConsoleBackend
        console = ConsoleBackend(stream=None)
        count = []
        voice = ControlledVoice()
        def factory():
            count.append(1)
            if len(count) == 1:
                raise RuntimeError("transient startup error")
            return voice
        engine = SpeechEngine()
        with patch("kasa_sr.speech.speech_engine.sys.platform", "win32"):
            engine.attach_backends([factory, lambda: console])
        self.addCleanup(lambda: engine.worker.close() if engine.worker else None)
        self.assertIsNotNone(engine._left_preferred_at)
        engine.retry_preferred_after_s = 0
        self.assertIn("chosen voice", engine.check_health() or "")
        self.assertIs(engine.worker.backend, voice)

    def test_trying_preferred_driver_does_not_cut_off_new_speech(self):
        fallback, preferred = ControlledVoice(), ControlledVoice()
        entered, release = threading.Event(), threading.Event()
        calls = []

        def factory():
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError("preferred initially unavailable")
            entered.set()
            release.wait(3)
            return preferred

        engine = SpeechEngine()
        engine.attach_backends([factory, lambda: fallback])
        self.addCleanup(lambda: engine.worker.close() if engine.worker is not None else None)
        self.addCleanup(release.set)
        engine._left_preferred_at = time.monotonic() - 100
        thread = threading.Thread(target=engine.try_preferred_backend, daemon=True)
        thread.start()
        self.assertTrue(entered.wait(1))
        latest = engine.speak("keep reading")
        release.set()
        thread.join(2)
        self.assertIs(engine.worker.backend, fallback)
        self.assertIs(engine.current_utterance, latest)
        self.assertTrue(wait_for(lambda: ("speak", "keep reading") in fallback.calls))


class TestExplicitRestartSafety(unittest.TestCase):
    def test_manual_restart_keeps_navigation_responsive(self):
        first, replacement = ControlledVoice(), ControlledVoice()
        entered, release = threading.Event(), threading.Event()
        calls = []
        def factory():
            calls.append(1)
            if len(calls) == 1:
                return first
            entered.set()
            release.wait(3)
            return replacement
        engine = SpeechEngine()
        engine.attach_backends([factory])
        self.addCleanup(release.set)
        self.addCleanup(lambda: engine.worker.close() if engine.worker else None)
        restart = threading.Thread(target=engine.restart_speech, daemon=True)
        restart.start()
        self.assertTrue(entered.wait(1))
        written = threading.Event()
        def navigate():
            engine.speak("old", SpeechPriority.KEYBOARD_NAV)
            engine.speak("new", SpeechPriority.KEYBOARD_NAV)
            written.set()
        threading.Thread(target=navigate, daemon=True).start()
        self.assertTrue(written.wait(0.5))
        release.set()
        restart.join(2)
        self.assertTrue(wait_for(lambda: ("speak", "new") in replacement.calls))
        self.assertNotIn(("speak", "old"), replacement.calls)

    def test_recovery_rechecks_speech_mode_before_sending_unsent(self):
        old, replacement = ControlledVoice(), ControlledVoice()
        entered, release = threading.Event(), threading.Event()
        calls = []
        def factory():
            calls.append(1)
            if len(calls) == 1:
                return old
            entered.set()
            release.wait(3)
            return replacement
        engine = SpeechEngine()
        engine.attach_backends([factory])
        self.addCleanup(release.set)
        self.addCleanup(lambda: engine.worker.close() if engine.worker else None)
        engine.worker.start_error = "test audio failure"
        recovery = threading.Thread(target=engine.check_health, daemon=True)
        recovery.start()
        self.assertTrue(entered.wait(1))
        pending = engine.speak("not while muted", SpeechPriority.KEYBOARD_NAV)
        engine.speech_mode = "off"
        release.set()
        recovery.join(2)
        self.assertEqual(pending.status, UtteranceStatus.SILENCED)
        self.assertIsNone(engine.current_utterance)
        self.assertNotIn(("speak", "not while muted"), replacement.calls)

    def test_watchdog_keeps_one_speech_check_in_flight(self):
        from kasa_sr.platform_win.runtime import WindowsRuntime
        from types import SimpleNamespace
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.log = Mock()
        entered, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)
        def health():
            entered.set()
            release.wait(2)
            return None
        worker = SimpleNamespace(backend_name="test", is_healthy=lambda: True)
        speech = SimpleNamespace(check_health=Mock(side_effect=health), worker=worker, _recovery_token=None)
        rt.sr = SimpleNamespace(speech=speech)
        rt._watch_speech()
        self.assertTrue(entered.wait(1))
        rt._watch_speech()
        speech.check_health.assert_called_once()
        release.set()
        self.assertTrue(wait_for(lambda: "speech_engine" in rt._watch_health().snapshot()))
        self.assertEqual(rt._watch_health().snapshot()["speech_engine"].state, "ok")


class TestRuntimeRestartAnnouncement(unittest.TestCase):
    def test_navigation_during_restart_does_not_get_replaced_by_welcome(self):
        from kasa_sr.platform_win.runtime import WindowsRuntime
        from types import SimpleNamespace
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt._speech_restart_lock = threading.Lock()
        rt._stop = threading.Event()
        rt._wake = threading.Event()
        rt.log = Mock()
        rt._last_nav_key = 10
        speech = Mock()
        def restart():
            rt._last_nav_key = 20
            return "test"
        speech.restart_speech.side_effect = restart
        rt.sr = SimpleNamespace(settings=SimpleNamespace(startup_sound=False), speech=speech)
        rt._restart_speech()
        speech.speak.assert_not_called()
        self.assertTrue(rt._wake.is_set())

    def test_failed_restart_never_claims_ready(self):
        from kasa_sr.platform_win.runtime import WindowsRuntime
        from types import SimpleNamespace
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt._speech_restart_lock = threading.Lock()
        rt._stop = threading.Event()
        rt._wake = threading.Event()
        rt.log = Mock()
        speech = Mock()
        speech.restart_speech.return_value = "none"
        rt.sr = SimpleNamespace(settings=SimpleNamespace(startup_sound=False), speech=speech)
        rt._restart_speech()
        speech.speak.assert_not_called()


if __name__ == "__main__":
    unittest.main()
