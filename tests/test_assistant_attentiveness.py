"""Regression coverage for weak wake audio and incomplete follow-up recognition."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from kasa_sr.__main__ import KasaScreenReader
from kasa_sr.platform_win import offline_dictation as od
from kasa_sr.platform_win.runtime import WindowsRuntime
from kasa_sr.speech import natural_listen as nl


class SpeechVad:
    def __init__(self, speech=True):
        self.speech = speech
        self.output = []
        self.windows = []

    def accept_waveform(self, samples):
        self.windows.append(samples)
        if self.speech:
            self.output.append(SimpleNamespace(samples=samples))

    def is_speech_detected(self):
        return False

    def empty(self):
        return not self.output

    @property
    def front(self):
        return self.output[0]

    def pop(self):
        self.output.pop(0)

    def flush(self):
        pass


class Attentiveness(unittest.TestCase):
    def test_quiet_wake_uses_gain_and_english_in_twi_mode(self):
        vad = SpeechVad()
        with patch.object(nl, "LANGUAGE", "twi"), patch.object(nl, "recognizer"), \
                patch.object(nl, "transcribe", return_value="Hello Kasa") as decode:
            self.assertEqual(nl.wait_for_wake([[0.025] * 512], vad=vad), "")
        audio, language = decode.call_args.args
        self.assertGreater(max(audio), 0.15)
        self.assertEqual(language, "en")

    def test_unrecognized_speech_is_reported_but_true_silence_is_not(self):
        for speech in (True, False):
            with self.subTest(speech=speech), patch.object(nl, "_load"), \
                    patch.object(nl, "transcribe", return_value=""):
                detected = Mock()
                self.assertEqual(nl.listen_from([[0.02] * 512], vad=SpeechVad(speech),
                                                on_speech=detected), "")
                self.assertEqual(detected.call_count, int(speech))

    def test_natural_recognition_preserves_uncertainty(self):
        def listen(*args, **kwargs):
            kwargs["on_speech"]()
            return ""
        with patch.object(nl, "ready", return_value=True), patch.object(nl, "_load"), \
                patch.object(nl, "listen", side_effect=listen), patch.object(od, "reset_mic_failure"):
            self.assertEqual(od._listen_natural("", True, None), "")
            self.assertTrue(od.last["unsure"])

    def test_followup_retries_unclear_speech_without_another_wake(self):
        rt = WindowsRuntime(KasaScreenReader())
        rt.say, rt.log = Mock(), Mock()
        rt._assistant_wake_canceled = Mock(return_value=False)
        rt._assistant_do_request = Mock(return_value="It is five.")
        turns = iter(["what time is it", "", "what time is it", "cancel"])
        def listen(prompt, **kwargs):
            heard = next(turns)
            od.last.update(heard=bool(heard), words=len(heard.split()), unsure=not heard)
            return heard
        with patch.object(od, "MIC_PROBLEM", ""):
            rt._assistant_conversation(listen)
        self.assertEqual(rt._assistant_do_request.call_count, 2)

    def test_true_silence_ends_completed_hands_free_conversation(self):
        rt = WindowsRuntime(KasaScreenReader())
        rt.say, rt.log = Mock(), Mock()
        rt.sr.settings.assistant_wake_phrase = True
        rt._assistant_wake_canceled = Mock(return_value=False)
        rt._assistant_do_request = Mock(return_value="It is five.")
        listen = Mock(side_effect=["what time is it", ""])
        with patch.object(od, "MIC_PROBLEM", ""):
            rt._assistant_conversation(listen)
        self.assertEqual(listen.call_count, 2)
