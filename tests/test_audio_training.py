import os
import sys
import unittest
from types import SimpleNamespace
from threading import Event
from unittest import mock

from kasa_sr.core.audio_training import LESSONS, render_lessons, start_index
from kasa_sr.core.input_manager import InputManager
from kasa_sr.core.kasa_menu import flatten, menu_entries, help_buttons
from kasa_sr.core.settings import UserSettings
from kasa_sr.platform_win.audio_training_win import Narration, run_audio_training, events


class AudioTraining(unittest.TestCase):
    def test_every_profile_uses_its_active_keymap(self):
        for profile in ("standard", "navigator", "classic"):
            for layout in ("desktop", "laptop"):
                im = InputManager()
                im.apply_profile(profile, layout)
                self.assertEqual(im.bindings["kasa+alt+shift+f1"].command, "open_audio_training")
                lessons = render_lessons(im.bindings, profile, "capslock,insert")
                self.assertEqual(len(lessons), 12)
                self.assertIn("either Caps Lock or Insert", lessons[0]["text"])
                self.assertTrue(all("{" not in lesson["text"] for lesson in lessons))
                self.assertEqual(len({lesson["id"] for lesson in lessons}), len(LESSONS))

    def test_profile_specific_reading_and_assistant(self):
        im = InputManager()
        im.apply_profile("classic", "laptop")
        classic = render_lessons(im.bindings, "classic", "capslock")
        im.apply_profile("standard")
        standard = render_lessons(im.bindings, "standard", "insert")
        self.assertNotEqual(classic[4]["text"], standard[4]["text"])
        self.assertNotEqual(classic[8]["text"], standard[8]["text"])

    def test_menu_and_resume(self):
        self.assertIn("open_audio_training", flatten(menu_entries()))
        self.assertIn("open_audio_training", [action for _, action in help_buttons()])
        settings = UserSettings()
        lessons = render_lessons(InputManager().bindings, "standard", "insert")
        self.assertEqual(start_index(lessons, settings.audio_training_lesson), 0)
        self.assertEqual(start_index(lessons, "typing"), 3)
        self.assertEqual(start_index(lessons, "unknown"), 0)

    def test_only_trainer_speech_cancelled(self):
        speech = mock.Mock()
        first, second = object(), object()
        speech.speak.side_effect = [first, second]
        player = Narration(speech)
        player.play("first")
        player.play("second")
        player.stop()
        self.assertEqual(speech.cancel_utterance.call_args_list, [mock.call(first), mock.call(second)])
        speech.stop.assert_not_called()

    def test_play_stop_resume_and_safe_practice(self):
        im = InputManager()
        speech = mock.Mock()
        runtime = SimpleNamespace(sr=SimpleNamespace(settings=UserSettings(), input_manager=im, speech=speech),
                                  _stop=Event(), _profile_choice=lambda: ("standard", "desktop", "insert"),
                                  _save_settings_soon=mock.Mock(), say=mock.Mock())
        def source(data):
            self.assertEqual(data["selected"], 0)
            yield {"action": "select", "index": 3}
            yield {"action": "play", "index": 3}
            yield {"action": "stop", "index": 3}
            yield {"action": "play", "index": -1}
            yield {"action": "practice", "index": 3, "text": "ignore untrusted event text"}
        run_audio_training(runtime, source)
        self.assertEqual(runtime.sr.settings.audio_training_lesson, "typing")
        self.assertEqual(speech.speak.call_count, 2)
        self.assertIn("Type, correct", speech.speak.call_args_list[0].args[0])
        self.assertIn("Well done", speech.speak.call_args_list[1].args[0])
        runtime._save_settings_soon.assert_called_once()

    def test_secure_screen_never_opens_trainer(self):
        runtime = SimpleNamespace(secure=True, _stop=Event())
        source = mock.Mock()
        run_audio_training(runtime, source)
        source.assert_not_called()

    @unittest.skipUnless(sys.platform == "win32", "native WinForms test requires Windows")
    def test_native_window_controls(self):
        data = {"lessons": render_lessons(InputManager().bindings, "standard", "insert"),
                "selected": 0, "parent": os.getpid(), "selftest": True}
        received = list(events(data))
        self.assertIn({"action": "play", "index": 0}, received)
        self.assertIn({"action": "select", "index": 1}, received)
        self.assertIn({"action": "practice", "index": 1}, received)


if __name__ == "__main__":
    unittest.main()
