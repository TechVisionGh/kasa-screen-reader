"""First stabilization round: speech, deferred assistant actions, and keyboard."""
import unittest
from unittest.mock import Mock, patch
from kasa_sr.__main__ import KasaScreenReader
from kasa_sr.platform_win.runtime import WindowsRuntime
from kasa_sr.platform_win.keyboard_hook import ChordTracker, VK_CONTROL, VK_MENU
from kasa_sr.speech.speech_engine import SpeechEngine, SpeechPriority as P, UtteranceStatus as S


class FinalRoundOne(unittest.TestCase):
    def test_background_does_not_unpause_reading(self):
        engine = SpeechEngine()
        reading = engine.speak("Long document", P.CONTINUOUS_READING)
        engine.pause_or_resume()
        notification = engine.speak("New message", P.BACKGROUND)
        self.assertTrue(engine.paused)
        self.assertIs(engine.current_utterance, reading)
        self.assertEqual(notification.status, S.DEFERRED)
        engine.pause_or_resume()
        engine._on_backend_idle()
        self.assertIs(engine.current_utterance, notification)

    def test_urgent_still_interrupts_paused_reading(self):
        engine = SpeechEngine()
        engine.speak("Long document", P.CONTINUOUS_READING)
        engine.pause_or_resume()
        alert = engine.speak("Important", P.URGENT_ALERT)
        self.assertFalse(engine.paused)
        self.assertIs(engine.current_utterance, alert)

    def test_held_browse_key_never_leaks_into_edit_mode(self):
        mode = ["browse"]
        tracker = ChordTracker(lambda _: False, mode=lambda: mode[0])
        self.assertTrue(tracker.on_key(0x48, True)[0])
        mode[0] = "focus"
        self.assertEqual(tracker.on_key(0x48, True), (True, None, None))
        self.assertEqual(tracker.on_key(0x48, False), (True, None, None))
        self.assertFalse(tracker.on_key(0x48, True)[0])

    def test_restart_key_is_one_shot_until_release(self):
        tracker = ChordTracker(lambda _: False, intercept=lambda vk, mods:
                               "restart:shortcut" if vk == 0x4B and mods == {"Ctrl", "Alt"} else None)
        tracker.on_key(VK_CONTROL, True)
        tracker.on_key(VK_MENU, True)
        self.assertEqual(tracker.on_key(0x4B, True)[1], "restart:shortcut")
        self.assertEqual(tracker.on_key(0x4B, True), (True, None, None))
        tracker.on_key(0x4B, False)
        self.assertEqual(tracker.on_key(0x4B, True)[1], "restart:shortcut")

    def test_deferred_assistant_action_rejects_same_window_focus_change(self):
        rt = WindowsRuntime(KasaScreenReader())
        rt.sr.settings.offline_assistant = True
        rt._assistant_microphone_allowed = Mock(return_value=True)
        rt._keyboard_focus_is_current = Mock(return_value=True)
        rt._assistant_target = Mock(side_effect=[(10, "original"), (10, "new")])
        action = Mock()
        tasks = []
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10), patch("kasa_sr.platform_win.runtime.threading.Thread", side_effect=lambda **kw: tasks.append(kw["target"]) or Mock()):
            rt._assistant_later(action)
            self.assertTrue(rt._assistant_action_pending)
            tasks[0]()
        action.assert_not_called()
        self.assertFalse(rt._assistant_action_pending)

    def test_failed_action_worker_does_not_disable_assistant(self):
        rt = WindowsRuntime(KasaScreenReader())
        rt.say, rt.log = Mock(), Mock()
        rt._assistant_target = Mock(return_value=(10, "field"))
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10), patch("kasa_sr.platform_win.runtime.threading.Thread", side_effect=RuntimeError):
            rt._assistant_later(Mock())
        self.assertFalse(rt._assistant_action_pending)
        rt.say.assert_called_once()
