"""Targeted regression tests for speech, WhatsApp and keyboard profile reliability."""
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
from kasa_sr.core.input_manager import InputManager
from kasa_sr.speech.speech_engine import SpeechEngine, SpeechPriority, UtteranceStatus
from kasa_sr.platform_win.uia_helper import wa_find
from test_uia_helper_0_56_83 import FakeUia, chat, is_row


class SpeechPolish(unittest.TestCase):
    def make(self):
        engine = SpeechEngine()
        engine.worker = Mock(backend_name="test", timed_out_generation=None)
        engine.worker.is_healthy.return_value = True
        engine.worker.is_current_idle.return_value = True
        return engine

    def test_completion_received_while_paused_releases_queue_on_resume(self):
        engine = self.make()
        first = engine.speak("first")
        second = engine.speak("next", SpeechPriority.KEYBOARD_NAV, after=True)
        self.assertEqual(second.status, UtteranceStatus.DEFERRED)
        engine.pause_or_resume()
        engine._on_backend_idle(engine.worker, 1)
        self.assertFalse(first.completed)
        self.assertIs(engine.current_utterance, first)
        self.assertEqual(engine.pause_or_resume(), "Speech resumed.")
        self.assertTrue(first.completed)
        self.assertIs(engine.current_utterance, second)

    def test_timeout_while_paused_is_not_reported_as_completed(self):
        engine = self.make()
        first = engine.speak("first")
        engine.worker.timed_out_generation = 1
        engine.pause_or_resume()
        engine._on_backend_idle(engine.worker, 1)
        engine.pause_or_resume()
        self.assertFalse(first.completed)
        self.assertIs(engine.last_interrupted, first)
        self.assertIsNone(engine.current_utterance)

    def test_stale_paused_completion_does_not_clear_replacement(self):
        engine = self.make()
        engine.speak("first")
        engine.pause_or_resume()
        engine._on_backend_idle(engine.worker, 1)
        engine.stop()
        next_record = engine.speak("replacement")
        engine.pause_or_resume()
        engine.pause_or_resume()
        self.assertIs(engine.current_utterance, next_record)
        self.assertFalse(next_record.completed)

    def test_timer_start_failure_does_not_orphan_notification(self):
        engine = self.make()
        engine._typing_held.append(Mock())
        with patch("kasa_sr.speech.speech_engine.threading.Timer") as factory:
            factory.return_value.start.side_effect = RuntimeError("thread limit")
            with engine._lock:
                engine._schedule_release()
            self.assertIsNone(engine._release_timer)
            factory.return_value.start.side_effect = None
            engine.check_health()
            self.assertIs(engine._release_timer, factory.return_value)


class WhatsAppPolish(unittest.TestCase):
    def test_distinct_long_messages_with_identical_prefix_are_not_skipped(self):
        shared = "The group has the following long announcement: " * 5
        for up, source, destination in ((False, 1, 2), (True, 2, 1)):
            with self.subTest(up=up):
                uia = FakeUia()
                _, _, rows = chat(uia)
                rows[1].name = shared + "first topic"
                rows[2].name = shared + "second topic"
                uia.focus = rows[source]
                result = wa_find(uia, up, f"42.{source}", rows[source].name, (),
                                 float("inf"), lambda: False, is_row, verify_up=True)
                self.assertIs(result["_el"], rows[destination])

    def test_native_navigation_between_same_prefix_messages_is_not_repeated(self):
        uia = FakeUia()
        _, _, rows = chat(uia)
        shared = "The group has the following long announcement: " * 5
        rows[1].name = shared + "first topic"
        rows[2].name = shared + "second topic"
        uia.focus = rows[1]
        result = wa_find(uia, True, "42.2", rows[2].name, (),
                         float("inf"), lambda: False, is_row, verify_up=True)
        self.assertTrue(result["found"])
        self.assertIs(result["_el"], rows[1])
        self.assertEqual(uia.searches, 0)

    def test_down_uses_pre_key_snapshot_when_native_focus_already_moved(self):
        from kasa_sr.platform_win.runtime import WindowsRuntime
        shared = "The group has the following long announcement: " * 5
        def row(rid, label):
            return SimpleNamespace(runtime_id=rid, name=label, class_name="focusable-list-item",
                                   role=SimpleNamespace(value="region"))
        anchor = row("1", shared + "first topic")
        moved = row("2", shared + "second topic")
        rt = SimpleNamespace(_last_key_time=1, _wa_chat_generation=7, _wa_down_anchor=(1, 7, anchor),
                             _loop_state={"last_node": moved}, mode="app", sr_reader=lambda: object(),
                             _last_any_key=lambda: 1, _wa_move_in_helper=Mock(return_value=True), log=Mock())
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=42), \
             patch("kasa_sr.platform_win.runtime.time.sleep"), \
             patch("kasa_sr.platform_win.runtime.threading.Thread", side_effect=lambda **kw:
                   SimpleNamespace(start=kw["target"])):
            WindowsRuntime._wa_arrow_watch(rt, False, received=1)
            rt._wa_move_in_helper.assert_not_called()
            rt._loop_state["last_node"] = anchor
            WindowsRuntime._wa_arrow_watch(rt, False, received=1)
            rt._wa_move_in_helper.assert_called_once()
            self.assertEqual(rt._wa_move_in_helper.call_args.kwargs["anchor_key"], "1")
            self.assertTrue(rt._wa_move_in_helper.call_args.kwargs["verify_up"])

    def test_cached_search_same_prefix_keeps_real_adjacent_message(self):
        shared = "The group has the following long announcement: " * 5
        uia = FakeUia()
        _, _, rows = chat(uia)
        rows[1].name = shared + "first topic"
        rows[2].name = shared + "second topic"
        uia.focus = rows[4]  # the provider jumped to the newest row
        result = wa_find(uia, False, "42.1", rows[1].name, (),
                         float("inf"), lambda: False, is_row, verify_up=True)
        self.assertIs(result["_el"], rows[2])


class ProfilePolish(unittest.TestCase):
    def test_remapping_does_not_mutate_standard_help_after_profile_switch(self):
        im = InputManager()
        original = {k: (b.gesture, b.command, b.description) for k, b in im.bindings.items()}
        old = next(iter(im.bindings))
        self.assertTrue(im.remap_gesture(old, "Kasa+Ctrl+Alt+Shift+F11")[0])
        im.apply_profile("classic", "desktop")
        im.apply_profile("navigator", "laptop")
        im.apply_profile("standard")
        self.assertEqual({k: (b.gesture, b.command, b.description) for k, b in im.bindings.items()}, original)

    def test_remapped_profile_key_remains_profile_owned(self):
        im = InputManager()
        im.apply_profile("navigator", "desktop")
        old = "kasa+down"
        new = "kasa+ctrl+alt+shift+f11"
        self.assertIn(old, im.profile_keys)
        self.assertTrue(im.remap_gesture(old, new)[0])
        self.assertIn(new, im.profile_keys)
        self.assertNotIn(old, im.profile_keys)
        self.assertEqual(im.bindings[new].command, "say_all")


if __name__ == "__main__":
    unittest.main()
