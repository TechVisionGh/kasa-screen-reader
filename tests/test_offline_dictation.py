import json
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
