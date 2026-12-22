"""Regressions for repeated voice turns, device recovery, cue timing and confirmation safety."""
import ctypes
import json
import subprocess
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from kasa_sr.__main__ import KasaScreenReader
from kasa_sr.core.models import AccessibleNode, Role
from kasa_sr.platform_win import offline_dictation as od, wave_in
from kasa_sr.platform_win.runtime import WindowsRuntime
from kasa_sr.speech import natural_listen as nl
from kasa_sr.speech.assistant_commands import without_prompt_echo
from kasa_sr.speech.speech_engine import SpeechPriority, SpeechEngine


class TestRecognitionSessions(unittest.TestCase):
    def test_yes_no_uses_distinct_grammar_from_copy_draft(self):
        with patch.object(od.subprocess, "run", return_value=SimpleNamespace(stdout='"yes"')) as run:
            self.assertEqual(od.listen("Say yes or no", confirm=True, confirmation="yes_no"), "yes")
        self.assertEqual(json.loads(run.call_args.kwargs["input"])["confirmation"], "yes_no")
        self.assertIn("@('yes', 'no', 'cancel')", od._SCRIPT)
        self.assertIn("@('copy draft', 'cancel')", od._SCRIPT)

    def test_long_reply_has_own_bounded_time_budget(self):
        short = od._session_timeout(json.dumps({"prompt": "Hello"}))
        long = od._session_timeout(json.dumps({"prompt": "x" * 800}))
        self.assertLess(short, long)
        self.assertEqual(od._session_timeout(json.dumps({"prompt": "x" * 100000})), 180)
        self.assertEqual(od._session_timeout("{}"), 35)

    def test_windows_wake_sessions_reopen_the_device_on_timeout(self):
        proc = Mock(returncode=None)
        proc.__enter__ = Mock(return_value=proc)
        proc.__exit__ = Mock(return_value=False)
        proc.communicate.side_effect = subprocess.TimeoutExpired("ps", 0.2)
        proc.poll.return_value = None
        with patch.object(od.subprocess, "Popen", return_value=proc), \
                patch.object(od.time, "monotonic", side_effect=[0, 0, 36]):
            self.assertIsNone(od._listen_cancellable(["ps"], "{}", 0, lambda: False, True))
        proc.kill.assert_called_once()
        proc.wait.assert_called_once()

    def test_failed_natural_capture_does_not_drop_opening_prompt(self):
        with patch.object(od, "NATURAL_LISTEN", True), patch.object(od, "NATURAL_VOICE", None), \
                patch.object(od, "MIC_FAILED_AT", 0), patch.object(nl, "ready", return_value=True), \
                patch.object(nl, "recognizer"), patch.object(od, "_listen_natural", return_value=None), \
                patch.object(od.subprocess, "run", return_value=SimpleNamespace(stdout='"hello"')) as run:
            self.assertEqual(od.listen(od.ATTENTION, command=True), "hello")
        self.assertEqual(json.loads(run.call_args.kwargs["input"])["prompt"], od.ATTENTION)

    def test_model_load_failure_preserves_followup_answer(self):
        reply = "It is five o'clock. Anything else?"
        with patch.object(od, "NATURAL_LISTEN", True), patch.object(od, "NATURAL_VOICE", None), \
                patch.object(od, "MIC_FAILED_AT", 0), patch.object(od, "MIC_PROBLEM", ""), \
                patch.object(nl, "ready", return_value=True), \
                patch.object(nl, "recognizer", side_effect=RuntimeError("model unavailable")), \
                patch.object(od.subprocess, "run", return_value=SimpleNamespace(stdout='"cancel"')) as run:
            self.assertEqual(od.listen(reply, command=True), "cancel")
        self.assertEqual(json.loads(run.call_args.kwargs["input"])["prompt"], reply)

    def test_invalid_recognizer_output_does_not_log_transcript(self):
        with patch.object(od.subprocess, "run", return_value=SimpleNamespace(stdout="private raw output")):
            with self.assertRaises(od.RecognitionUnavailable) as result:
                od.listen("")
        self.assertEqual(result.exception.stage, "recognizer-response")

    def test_recovery_cooldown_is_short_and_explicit_retry_resets_it(self):
        with patch.object(od, "MIC_FAILED_AT", 100.0), patch.object(od, "MIC_PROBLEM", "failed"):
            with patch.object(od.time, "monotonic", return_value=101):
                self.assertFalse(od.accurate_mic_usable())
                od.reset_mic_failure()
                self.assertTrue(od.accurate_mic_usable())
            od.MIC_FAILED_AT = 100.0
            with patch.object(od.time, "monotonic", return_value=116):
                self.assertTrue(od.accurate_mic_usable())

    def test_bare_word_no_longer_triggers_wake(self):
        self.assertIsNone(nl.wake_words("Kasa"))
        self.assertIsNone(nl.wake_words("assistant"))
        self.assertEqual(nl.wake_words("Hello Assistant, what time is it?"), "what time is it")

    def test_prompt_echo_without_user_words_is_ignored(self):
        self.assertEqual(without_prompt_echo("Anything else?", "It is five. Anything else?"), "")


class TestMicrophoneReadiness(unittest.TestCase):
    def test_cue_is_after_model_vad_and_microphone_open(self):
        order = []
        class Mic:
            def __init__(self, rate):
                pass
            def __enter__(self):
                order.append("open")
                return self
            def __exit__(self, *exc):
                order.append("close")
            def discard_buffered(self):
                order.append("clear startup buffers")
            def chunks(self, stop):
                return []
        with patch.object(nl, "recognizer", side_effect=lambda: order.append("model")), \
                patch.object(nl, "_vad", side_effect=lambda _: order.append("vad") or object()), \
                patch.object(wave_in, "Microphone", Mic), \
                patch.object(nl, "listen_from", side_effect=lambda *a, **k: order.append("listen") or "word"):
            self.assertEqual(nl.listen(on_ready=lambda: order.append("cue")), "word")
        self.assertEqual(order, ["model", "vad", "open", "clear startup buffers", "cue", "listen", "close"])

    def test_long_speech_is_flushed_instead_of_discarded(self):
        class Vad:
            def __init__(self):
                self.output = []
            def accept_waveform(self, samples):
                pass
            def is_speech_detected(self):
                return True
            def empty(self):
                return not self.output
            def flush(self):
                self.output = [SimpleNamespace(samples=[0.1] * 512)]
            @property
            def front(self):
                return self.output[0]
            def pop(self):
                self.output.pop(0)
        vad = Vad()
        with patch.object(nl, "recognizer"), patch.object(nl, "transcribe", return_value="long request") as decode:
            self.assertEqual(nl.listen_from([[0.1] * 1600] * 25, longest=0.5, vad=vad), "long request")
        decode.assert_called_once()

    def test_valid_silent_audio_is_not_a_device_failure(self):
        mic = wave_in.Microphone.__new__(wave_in.Microphone)
        mic._ctypes, mic._next_buffer, mic.buffers_heard = ctypes, 0, 0
        mic._headers = [(SimpleNamespace(dwFlags=1, dwBytesRecorded=4, dwBufferLength=4),
                         ctypes.create_string_buffer(b"\0" * 4))]
        mic._requeue = Mock()
        self.assertEqual(next(mic.chunks()), [0.0, 0.0])
        self.assertEqual(mic.buffers_heard, 1)

    def test_failed_close_retries_before_releasing_buffer_memory(self):
        mic = wave_in.Microphone.__new__(wave_in.Microphone)
        mic._ctypes, mic._winmm, mic._kernel = ctypes, Mock(), Mock()
        mic._handle, mic._event = 7, 8
        mic._headers = [(ctypes.c_int(0), ctypes.create_string_buffer(4))]
        mic._winmm.waveInUnprepareHeader.side_effect = [33, 0]
        mic._winmm.waveInClose.return_value = 0
        self.assertTrue(mic._release())
        self.assertEqual(mic._winmm.waveInReset.call_count, 2)
        self.assertIsNone(mic._handle)
        mic._kernel.CloseHandle.assert_called_once_with(8)

    def test_empty_audio_buffers_trigger_recovery_not_infinite_loop(self):
        mic = wave_in.Microphone.__new__(wave_in.Microphone)
        mic._ctypes, mic._next_buffer, mic.buffers_heard = ctypes, 0, 0
        mic._headers = [(SimpleNamespace(dwFlags=1, dwBytesRecorded=0, dwBufferLength=4),
                         ctypes.create_string_buffer(4))]
        mic._requeue = Mock()
        with patch.object(wave_in.time, "monotonic", side_effect=[0.0, 4.0]):
            with self.assertRaisesRegex(OSError, "empty audio"):
                next(mic.chunks())


class TestRepeatedConversation(unittest.TestCase):
    def setUp(self):
        self.rt = WindowsRuntime(KasaScreenReader())
        self.rt.say, self.rt.log = Mock(), Mock()
        self.rt._assistant_wake_canceled = Mock(return_value=False)
        self.rt._assistant_edit_problem = Mock(return_value="")
        self.rt._assistant_target = Mock(return_value=(10, "editor"))
        self.rt._assistant_target_current = Mock(return_value=True)
        self.rt._assistant_edit = Mock(return_value="Undone.")
        self.rt._assistant_pc = Mock(return_value="Opening the next tab.")

    def test_edit_and_tab_command_continue_without_new_wake_phrase(self):
        listen = Mock(side_effect=["undo", "go to the next tab", "cancel"])
        self.rt._assistant_conversation(listen)
        self.rt._assistant_edit.assert_called_once_with("edit_undo")
        self.rt._assistant_pc.assert_called_once_with("pc_next_tab")
        self.assertIn("Undone. Anything else?", listen.call_args_list[1].args[0])
        self.assertIn("Opening the next tab. Anything else?", listen.call_args_list[2].args[0])
        self.assertFalse(self.rt.sr.speech.assistant_listening)

    def test_no_confirmation_when_answer_contains_cancel(self):
        self.rt._assistant_conversation(Mock(side_effect=["delete all the text", "yes cancel", "cancel"]))
        self.rt._assistant_edit.assert_not_called()

    def test_no_destructive_edit_when_focus_changes_during_confirmation(self):
        self.rt._assistant_target_current.return_value = False
        listen = Mock(side_effect=["delete all the text", "yes", "cancel"])
        self.rt._assistant_conversation(listen)
        self.rt._assistant_edit.assert_not_called()
        self.assertEqual(listen.call_args_list[1].kwargs["confirmation"], "yes_no")

    def test_assistant_key_during_conversation_requests_fresh_session(self):
        self.rt._assistant_busy = True
        self.rt._assistant_microphone_allowed = Mock(return_value=True)
        self.rt._assistant_mic_blocked = Mock(return_value="")
        self.assertEqual(self.rt._assistant_summon(), "Restarting Kasa Assistant.")
        self.assertTrue(self.rt._assistant_restart_requested)
        self.assertTrue(self.rt._assistant_summoned.is_set())

    def test_active_listening_suppresses_automatic_speech_but_not_requested_speech(self):
        engine = self.rt.sr.speech
        def listen(prompt, **kwargs):
            self.assertTrue(engine.assistant_listening)
            self.assertTrue(engine.silenced(SpeechPriority.KEYBOARD_NAV))
            self.assertFalse(engine.silenced(SpeechPriority.DIRECT_REQUEST))
            self.assertFalse(engine.silenced(SpeechPriority.URGENT_ALERT))
            return ""
        self.rt._assistant_turn_listener(listen)("test")
        self.assertFalse(engine.assistant_listening)

    def test_microphone_fault_retries_same_turn_once(self):
        listen = Mock(side_effect=[od.RecognitionUnavailable("microphone"), "what time is it"])
        self.assertEqual(self.rt._assistant_turn_listener(listen)("Anything else?"), "what time is it")
        self.assertEqual(listen.call_count, 2)
        self.assertFalse(self.rt.sr.speech.assistant_listening)

    def test_listening_flag_restored_on_error(self):
        with self.assertRaises(RuntimeError):
            self.rt._assistant_turn_listener(Mock(side_effect=RuntimeError("failure")))("test")
        self.assertFalse(self.rt.sr.speech.assistant_listening)


if __name__ == "__main__":
    unittest.main()
