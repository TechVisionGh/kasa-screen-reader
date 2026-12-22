import json
import sys
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from kasa_sr.platform_win import offline_dictation
from kasa_sr.platform_win.runtime import WindowsRuntime


class TestOfflineDictation(unittest.TestCase):
    def test_prompt_is_passed_as_data_and_recognized_text_is_normalized(self):
        prompt = 'Read this: "$draft"; do not parse it'
        with patch.object(offline_dictation.subprocess, "run", return_value=SimpleNamespace(
            stdout=json.dumps("Meet  me tomorrow")
        )) as run:
            self.assertEqual(offline_dictation.listen(prompt, confirm=True), "Meet me tomorrow")
        self.assertEqual(json.loads(run.call_args.kwargs["input"]), {"prompt": prompt, "confirm": True})
        self.assertTrue(all(prompt not in arg for arg in run.call_args.args[0]))

    def test_missing_recognizer_is_reported_without_raw_audio_or_exception_details(self):
        with patch.object(offline_dictation.subprocess, "run", return_value=SimpleNamespace(
            stdout='{"error":"recognizer"}'
        )):
            with self.assertRaisesRegex(offline_dictation.RecognitionUnavailable, "recognizer") as error:
                offline_dictation.listen("")
        self.assertIn("English desktop speech recognition", error.exception.spoken)

    @unittest.skipUnless(sys.platform == "win32", "requires Windows System.Speech")
    def test_windows_wake_grammar_works_without_the_microphone(self):
        try:
            heard = offline_dictation.listen("", wake=True, emulate="hello kasa")
        except offline_dictation.RecognitionUnavailable as error:
            if error.stage == "recognizer":
                self.skipTest("no English desktop recognizer is installed on this Windows runner")
            raise
        self.assertEqual(heard.casefold(), "hello kasa")

    @unittest.skipUnless(sys.platform == "win32", "requires Windows System.Speech")
    def test_windows_conversation_recognizes_a_command_after_wake(self):
        try:
            heard = offline_dictation.listen("", command=True, emulate="what time is it")
        except offline_dictation.RecognitionUnavailable as error:
            if error.stage == "recognizer":
                self.skipTest("no English desktop recognizer is installed on this Windows runner")
            raise
        self.assertEqual(heard.casefold(), "what time is it")

    def test_keyboard_summon_works_when_the_wake_phrase_is_turned_off(self):
        runtime = WindowsRuntime.__new__(WindowsRuntime)
        runtime.sr = SimpleNamespace(speech=Mock(), settings=SimpleNamespace(
            offline_assistant=True, assistant_wake_phrase=False))
        runtime._assistant_summoned = threading.Event()
        runtime._assistant_busy = False
        runtime._offline_assistant_lock = threading.Lock()
        runtime._assistant_microphone_allowed = Mock(return_value=True)
        runtime._assistant_conversation = Mock(side_effect=lambda _: self.assertFalse(runtime._assistant_wake_canceled()))
        runtime._stop = Mock()
        runtime._stop.wait.side_effect = [False, True]
        runtime._stop.is_set.return_value = False
        runtime._accurate_offered = True  # the one-time offer of the accurate recognizer was already made

        self.assertEqual(runtime._assistant_summon(), "")
        with patch.object(offline_dictation, "listen") as listen:
            runtime._assistant_wake_worker()
        runtime._assistant_conversation.assert_called_once_with(listen)
        listen.assert_not_called()
        self.assertFalse(runtime._assistant_manual_session)

    def test_natural_requests_map_to_supported_actions(self):
        from kasa_sr.speech.assistant_commands import interpret_request

        self.assertEqual(interpret_request("Could you please open Notepad?"), "notepad")
        self.assertEqual(interpret_request("Tell me the time, please."), "time")
        self.assertEqual(interpret_request("Help me reply on WhatsApp."), "draft")
        self.assertEqual(interpret_request("Could you download this video?"), "download_media")
        self.assertEqual(interpret_request("Find unlabeled controls."), "inspect_controls")
        self.assertIsNone(interpret_request("Open Notepad and delete all my files."))

    def test_recorder_support_keeps_live_control_labels(self):
        from kasa_sr.apps.sound_recorder import is_sound_recorder, recorder_label
        from kasa_sr.speech.assistant_commands import interpret_request

        self.assertEqual(interpret_request("Could you open Windows Sound Recorder?"), "sound_recorder")
        self.assertTrue(is_sound_recorder("SoundRecorder.exe"))
        self.assertTrue(is_sound_recorder("ApplicationFrameHost", "Voice Recorder"))
        self.assertFalse(is_sound_recorder("Chrome", "Sound Recorder"))
        self.assertEqual(recorder_label("Record button", "RecordButton"), "Record")
        self.assertEqual(recorder_label("Stop recording", "RecordStopButton"), "Stop recording")
        self.assertEqual(recorder_label("", "RecordStopButton"), "Record or stop recording")

    def test_muting_prevents_starting_the_recognizer(self):
        with patch.object(offline_dictation.subprocess, "Popen") as start:
            self.assertEqual(offline_dictation.listen("", wake=True, canceled=lambda: True), "")
        start.assert_not_called()

    def test_conversation_recovers_from_silence_and_continues_without_wake_phrase(self):
        runtime = WindowsRuntime.__new__(WindowsRuntime)
        runtime._assistant_wake_canceled = Mock(return_value=False)
        runtime._assistant_do_request = Mock(side_effect=["Downloads opened.", "Today is Monday."])
        runtime.say = Mock()
        listen = Mock(side_effect=["", "Open my Downloads", "What is the date?", "Cancel."])

        runtime._assistant_conversation(listen)

        prompts = [call.args[0] for call in listen.call_args_list]
        self.assertEqual(prompts[0], "I'm here. How may I help you?")
        self.assertIn("Please speak after the tone", prompts[1])
        self.assertEqual(prompts[2:], ["Downloads opened. Anything else?", "Today is Monday. Anything else?"])
        runtime.say.assert_called_once_with("Okay.")

    def test_mute_during_voice_command_prevents_action(self):
        runtime = WindowsRuntime.__new__(WindowsRuntime)
        runtime._assistant_wake_canceled = Mock(side_effect=[False, True])
        runtime._assistant_do_request = Mock()
        runtime._assistant_conversation(Mock(return_value="Open my Downloads"))
        runtime._assistant_do_request.assert_not_called()

    def test_named_control_navigation_only_scrolls_to_unique_match(self):
        from kasa_sr.reading.browse_buffer import BrowseBuffer, BrowseItem, BUTTON, LINK
        from kasa_sr.speech.assistant_commands import control_target

        runtime = WindowsRuntime.__new__(WindowsRuntime)
        runtime.mode = "browse"
        button = BrowseItem(BUTTON, "Enable")
        runtime.buffer = BrowseBuffer([BrowseItem(LINK, "Enable"), button])
        runtime._focus_state = Mock(return_value=(False, False))
        runtime._keyboard_focus_is_current = Mock(return_value=True)
        runtime._request = Mock()
        target = control_target("Find the Enable button.")
        self.assertEqual(runtime._assistant_screen_request(None, target), "At Enable button.")
        self.assertEqual(runtime.buffer.index, 1)
        runtime._request.assert_called_once_with("scroll", button)
        runtime._request.reset_mock()
        runtime.buffer.items.append(BrowseItem(BUTTON, "Enable"))
        self.assertIn("2 controls", runtime._assistant_screen_request(None, target))
        runtime._request.assert_not_called()

    def test_voice_activation_requires_exact_confirmation(self):
        from kasa_sr.reading.browse_buffer import BrowseBuffer, BrowseItem, BUTTON

        runtime = WindowsRuntime.__new__(WindowsRuntime)
        runtime.mode = "browse"
        runtime.buffer = BrowseBuffer([BrowseItem(BUTTON, "Enable", handle=object())])
        runtime._keyboard_focus_is_current = Mock(return_value=True)
        runtime._assistant_wake_canceled = Mock(return_value=False)
        runtime._read_window_title = Mock(return_value="Browser settings")
        runtime._request = Mock()
        runtime.say = Mock()
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=23):
            runtime._assistant_confirm_activation(Mock(return_value="yes"), ("enable", "button"))
            runtime._request.assert_not_called()
            listen = Mock(return_value="activate control")
            runtime._assistant_confirm_activation(listen, ("enable", "button"))
        self.assertIn("Enable, button, in Browser settings", listen.call_args.args[0])
        self.assertEqual(runtime._request.call_args.args[:3], ("voice_activate", 23, "Browser settings"))

    def test_voice_activation_cancels_if_browser_window_changes(self):
        runtime = WindowsRuntime.__new__(WindowsRuntime)
        runtime.mode, runtime.buffer = "browse", object()
        runtime._assistant_wake_canceled = Mock(return_value=False)
        runtime.say = Mock()
        reader = Mock()
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=24):
            runtime._assistant_activate_now(reader, 23, "Old page", runtime.buffer, Mock(), "Enable", "button", float("inf"))
        reader.web_document_for_focus.assert_not_called()

    def test_web_search_waits_for_reachability_and_encodes_terms(self):
        from kasa_sr.platform_win.web_search import search_url
        from kasa_sr.speech.assistant_commands import web_search_query

        query = web_search_query("Could you please search the web for weather & news?")
        self.assertEqual(query, "weather & news")
        self.assertTrue(search_url(query).endswith("?q=weather+%26+news"))
        runtime = WindowsRuntime.__new__(WindowsRuntime)
        with patch("kasa_sr.platform_win.web_search.search_reachable", return_value=False), \
             patch("kasa_sr.platform_win.web_search.open_search") as launch:
            self.assertIn("couldn't reach", runtime._assistant_do_request("Look up weather"))
        launch.assert_not_called()

    def test_draft_is_copied_only_after_confirmation(self):
        for confirmation, copied in [("cancel", False), ("copy draft", True), ("yes", False)]:
            with self.subTest(confirmation=confirmation):
                runtime = WindowsRuntime.__new__(WindowsRuntime)
                runtime.sr = SimpleNamespace(speech=Mock(), settings=SimpleNamespace(offline_assistant=True))
                runtime._focus_state = Mock(return_value=(False, False))
                runtime.say = Mock()
                runtime._offline_assistant_lock = threading.Lock()
                runtime._offline_assistant_lock.acquire()
                with patch.object(offline_dictation, "listen", side_effect=["Meet me tomorrow", confirmation]), \
                     patch("kasa_sr.platform_win.runtime.set_clipboard_text") as clipboard:
                    runtime._offline_assistant_draft()
                if copied:
                    clipboard.assert_called_once_with("Meet me tomorrow")
                else:
                    clipboard.assert_not_called()
                self.assertFalse(runtime._offline_assistant_lock.locked())


class TestLooserRequests(unittest.TestCase):
    """Natural phrasing and small recognition slips still reach the right command; risky additions never do."""

    def test_paraphrases_and_fillers(self):
        from kasa_sr.speech.assistant_commands import interpret_request as ask
        cases = {
            "Hey Kasa, what's the time now please": "time",
            "Okay assistant, tell me the date": "date",
            "What day is it today?": "date",
            "Kasa, where am I?": "focus",
            "I would like to open the calculator": "calculator",
            "Can you open my documents for me": "documents",
            "open the download folder": "downloads",
            "What can I say?": "help",
            "read the next lines": "next_line",
            "Forget it": "cancel",
        }
        for said, expected in cases.items():
            self.assertEqual(ask(said), expected, said)

    def test_risky_or_unrelated_requests_stay_unknown(self):
        from kasa_sr.speech.assistant_commands import interpret_request as ask
        for said in ("Open Notepad and delete all my files.", "Delete my documents", "Send my documents to John",
                     "Pay the electricity bill", "Format the drive", "What is the capital of Ghana",
                     "Press every button", "download all my emails"):
            self.assertIsNone(ask(said), said)

    def test_acting_commands_need_a_close_match(self):
        from kasa_sr.speech.assistant_commands import interpret_request as ask
        self.assertEqual(ask("Download this video please"), "download_media")
        self.assertIsNone(ask("download the thing"))


class TestKeyWordsDecide(unittest.TestCase):
    def test_similar_sounding_questions_with_other_key_words_stay_unknown(self):
        from kasa_sr.speech.assistant_commands import interpret_request as ask
        for said in ("what is the weather", "what is the news", "open the door", "read my email"):
            self.assertIsNone(ask(said), said)
        # Since 0.51.2 these are everyday tasks of their own, never "close review" or "next line".
        self.assertEqual(ask("close the window"), "pc_close_window")
        self.assertEqual(ask("next song"), "pc_next_track")
        self.assertEqual(ask("delete this line"), "edit_delete_line")  # an editing request, never "next line"

    def test_recognition_slips_on_long_commands_still_work(self):
        from kasa_sr.speech.assistant_commands import interpret_request as ask
        self.assertEqual(ask("Graph to what's app message."), "draft")
        self.assertEqual(ask("open the calculater"), "calculator")


class TestReadingMovesByKeyWords(unittest.TestCase):
    def test_misheard_words_around_a_reading_move(self):
        from kasa_sr.speech.assistant_commands import interpret_request as ask
        self.assertEqual(ask("We're the next line."), "next_line")
        self.assertEqual(ask("We the next line"), "next_line")
        self.assertEqual(ask("go to the previous heading please"), "previous_heading")
        self.assertIsNone(ask("delete the next line"))


class TestFirstAssistantKey(unittest.TestCase):
    def test_first_kasa_a_offers_the_accurate_recognizer_then_listens(self):
        runtime = WindowsRuntime.__new__(WindowsRuntime)
        runtime.sr = SimpleNamespace(speech=Mock(), settings=SimpleNamespace(
            offline_assistant=False, assistant_wake_phrase=False, natural_listening=False))
        runtime._assistant_summoned = threading.Event()
        runtime._assistant_busy = False
        runtime._assistant_microphone_allowed = Mock(return_value=True)
        runtime._assistant_mic_blocked = Mock(return_value="")
        runtime._save_settings_soon = Mock()
        runtime._natural_installed = Mock(return_value=False)
        offered = threading.Event()
        runtime._offer_accurate_then_summon = lambda: (offered.set(), runtime._assistant_summoned.set())
        with patch("kasa_sr.speech.natural_voices.unsupported_reason", return_value=""):
            self.assertEqual(runtime._assistant_summon(), "")
        self.assertTrue(offered.wait(2))
        self.assertTrue(runtime.sr.settings.offline_assistant)  # pressing the key allowed the microphone
        self.assertTrue(runtime._assistant_summoned.is_set())
        runtime._assistant_summoned.clear()
        with patch("kasa_sr.speech.natural_voices.unsupported_reason", return_value=""):
            runtime._assistant_summon()  # second press: straight to listening, no second offer
        self.assertTrue(runtime._assistant_summoned.is_set())


class TestAccurateMicrophoneFallback(unittest.TestCase):
    def test_microphone_failure_falls_back_to_windows_and_logs_why(self):
        from kasa_sr.speech import natural_listen
        logged = []
        with patch.object(natural_listen, "ready", return_value=True), \
                patch.object(natural_listen, "recognizer", return_value=object()), \
                patch.object(natural_listen, "listen", side_effect=OSError("The microphone sent no sound")), \
                patch.object(offline_dictation, "LOG", logged.append), \
                patch.object(offline_dictation, "MIC_FAILED_AT", 0.0), \
                patch.object(offline_dictation, "MIC_PROBLEM", ""), \
                patch("kasa_sr.platform_win.microphone_check.diagnose", return_value=""):
            self.assertIsNone(offline_dictation._listen_natural("", True, None))
            self.assertFalse(offline_dictation.accurate_mic_usable())
        self.assertIn("OSError", logged[0])
        self.assertNotIn("The microphone sent no sound", logged[0])


class TestListeningTimeoutIsSilence(unittest.TestCase):
    def test_timeout_returns_none_instead_of_raising(self):
        import subprocess

        class Slow:
            returncode = None

            def __init__(self, *a, **k):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def communicate(self, input=None, timeout=None):
                raise subprocess.TimeoutExpired("ps", timeout)

            def poll(self):
                return None

            def kill(self):
                pass

            def wait(self):
                pass

        clock = iter([0.0, 0.0, 40.0, 40.0])
        with patch.object(subprocess, "Popen", Slow), \
                patch.object(offline_dictation.time, "monotonic", lambda: next(clock)):
            self.assertIsNone(offline_dictation._listen_cancellable(["ps"], "{}", 0, lambda: False, False))
