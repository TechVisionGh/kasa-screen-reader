"""Kasa Assistant and screen recognition fixes (14 December 2026, owner's report).

1. The accessibility recovery menu (Kasa+Ctrl+F7) never opened: "Manage this screen’s labels" has a curly
   apostrophe, which PowerShell also treats as a quote.
2. With Windows' microphone privacy switch off, the assistant listened to silence for Hello Kasa forever and never
   said why.
3. Words Windows was unsure of were thrown away with "I didn't catch that".
"""
import json
import subprocess
import sys
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from kasa_sr.platform_win import offline_dictation
from kasa_sr.platform_win.runtime import WindowsRuntime, ps_quote


class TestMenuText(unittest.TestCase):
    def test_every_kind_of_apostrophe_is_doubled(self):
        self.assertEqual(ps_quote("Manage this screen’s labels"), "Manage this screen’’s labels")
        self.assertEqual(ps_quote("it's"), "it''s")
        self.assertEqual(ps_quote("‘a’ ‚b‛"), "‘‘a’’ ‚‚b‛‛")
        self.assertEqual(ps_quote("plain"), "plain")

    @unittest.skipUnless(sys.platform == "win32", "requires Windows PowerShell")
    def test_powershell_reads_the_recovery_menu_choices_back_exactly(self):
        choices = ["Teach Kasa a name for this control", "Manage this screen’s labels and profiles", "it's ‘quoted’"]
        script = "@(" + ",".join(f"'{ps_quote(c)}'" for c in choices) + ") | ConvertTo-Json -Compress"
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", "-"], input=script,
                             capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout), choices)


class TestMicrophonePrivacy(unittest.TestCase):
    def fake_winreg(self, denied):
        class Key:
            def __init__(self, path): self.path = path
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def open_key(root, path):
            return Key((root, path))

        def query(key, name):
            if key.path in denied:
                return ("Deny", 1)
            raise OSError("no value")
        return SimpleNamespace(HKEY_LOCAL_MACHINE="HKLM", HKEY_CURRENT_USER="HKCU", OpenKey=open_key, QueryValueEx=query)

    def blocked_with(self, denied):
        with patch.object(offline_dictation.os, "name", "nt"), patch.dict(sys.modules, {"winreg": self.fake_winreg(denied)}):
            return offline_dictation.microphone_block()

    def test_privacy_switches_are_named(self):
        c = offline_dictation._CONSENT
        self.assertIsNone(self.blocked_with(set()))
        self.assertEqual(self.blocked_with({("HKCU", c)}), "microphone-off")
        self.assertEqual(self.blocked_with({("HKLM", c)}), "microphone-off")
        self.assertEqual(self.blocked_with({("HKCU", c + "\\NonPackaged")}), "microphone-desktop-apps")

    def test_a_blocked_microphone_is_explained_without_starting_windows_speech(self):
        with patch.object(offline_dictation, "microphone_block", return_value="microphone-desktop-apps"), \
                patch.object(offline_dictation.subprocess, "run") as run:
            with self.assertRaises(offline_dictation.RecognitionUnavailable) as e:
                offline_dictation.listen("", wake=True)
        run.assert_not_called()
        self.assertIn("Let desktop apps access your microphone", e.exception.spoken)

    def test_turning_hello_kasa_on_says_why_it_cannot_hear(self):
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.sr = SimpleNamespace(settings=SimpleNamespace(assistant_wake_phrase=False, offline_assistant=True))
        rt._assistant_microphone_allowed = Mock(return_value=True)
        rt._save_settings_soon = Mock()
        rt.log = Mock()
        with patch.object(offline_dictation, "microphone_block", return_value="microphone-off"):
            said = rt._assistant_wake_toggle()
        self.assertIn("Windows has the microphone turned off", said)
        self.assertFalse(rt.sr.settings.assistant_wake_phrase, "not switched on while it cannot hear")


class TestUnsureWords(unittest.TestCase):
    def test_unsure_answer_is_recorded_without_the_words(self):
        with patch.object(offline_dictation, "microphone_block", return_value=None), \
                patch.object(offline_dictation.subprocess, "run", return_value=SimpleNamespace(stdout='{"text":"","conf":0.31,"unsure":true}')):
            self.assertEqual(offline_dictation.listen("Hi"), "")
        self.assertEqual(offline_dictation.last, {"heard": False, "words": 0, "conf": 0.31, "unsure": True})

    def test_heard_words_keep_their_confidence(self):
        with patch.object(offline_dictation, "microphone_block", return_value=None), \
                patch.object(offline_dictation.subprocess, "run", return_value=SimpleNamespace(stdout='{"text":"open  the cart","conf":0.72}')):
            self.assertEqual(offline_dictation.listen("Hi"), "open the cart")
        self.assertEqual(offline_dictation.last["words"], 3)

    def test_the_assistant_suggests_a_short_command_when_unsure_and_logs_no_words(self):
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt._assistant_wake_canceled = Mock(return_value=False)
        rt.say = Mock(); rt.log = Mock()
        prompts = []

        def fake_listen(prompt, *, command, canceled=None):
            self.assertTrue(command)
            prompts.append(prompt)
            offline_dictation.last.update(heard=False, words=0, conf=0.3, unsure=True)
            return ""
        rt._assistant_conversation(fake_listen)
        self.assertIn("Try a short command", prompts[1])
        logged = " ".join(str(c.args[0]) for c in rt.log.call_args_list)
        self.assertIn("assistant heard: words=0 sure=0.3 unsure=True", logged)

    def test_dictation_threshold_is_lower_than_the_wake_phrase(self):
        self.assertIn("$threshold = if ($request.wake) { 0.60 } elseif ($request.confirm -or $request.activate) { 0.50 } else { 0.40 }",
                      offline_dictation._SCRIPT)


if __name__ == "__main__":
    unittest.main()
