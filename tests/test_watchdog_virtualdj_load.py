"""App watchdog recovery and load verification exercises without a live DJ set."""
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
import tempfile
import threading
import unittest
from pathlib import Path

from kasa_sr.apps import virtualdj as v
from kasa_sr.core.watchdog import WatchdogHealth
from kasa_sr.core.diagnostics import performance_summary
from kasa_sr.core.input_manager import InputManager, canonical_gesture


class Client:
    def __init__(self):
        self.song = r"C:\Music\song.mp3"
        self.loaded = ""
        self.commands = []
        self.play = "false"
        self.audible = "false"
        self.songs = "true"
        self.apply = True
        self.accepted = True

    def query(self, script):
        answers = {"browser_window 'songs'": self.songs,
                   "get_browsed_filepath": self.song, "get_browsed_title": "Song",
                   "get_browsed_artist": "DJ", "deck 1 loaded": "true" if self.loaded else "false",
                   "deck 1 play": self.play, "deck 1 is_audible": self.audible,
                   "deck 1 get_filepath": self.loaded}
        return answers.get(script)

    def execute(self, script):
        self.commands.append(script)
        if self.apply:
            self.loaded = self.song
        return self.accepted


class LoadTests(unittest.TestCase):
    def load(self, client, valid=lambda: True):
        return v.load_selected(client, 1, valid, wait=lambda _: None)

    def test_load_is_single_and_confirmed_by_actual_deck_identity(self):
        c = Client()
        result = self.load(c)
        self.assertEqual(result.code, "verified")
        self.assertEqual(result.speech, "DJ, Song is loaded on deck 1.")
        self.assertEqual(c.commands, ["deck 1 load"])
        self.assertTrue(result.healthy)

    def test_playing_or_audible_is_never_replaced(self):
        for play, audible in (("true", "false"), ("false", "true"), ("true", None)):
            c = Client()
            c.play, c.audible = play, audible
            self.assertEqual(self.load(c).code, "deck_busy")
            self.assertEqual(c.commands, [])

    def test_unknown_or_folder_selection_refused(self):
        c = Client()
        c.play = None
        self.assertEqual(self.load(c).code, "deck_state_unknown")
        c.play, c.songs = "false", "false"
        self.assertEqual(self.load(c).code, "song_list_unknown")
        c.songs, c.song = "true", ""
        self.assertEqual(self.load(c).code, "no_selection")
        self.assertEqual(c.commands, [])

    def test_lost_response_never_replays_and_can_still_verify(self):
        c = Client()
        c.accepted = False
        self.assertEqual(self.load(c).code, "verified")
        self.assertEqual(c.commands, ["deck 1 load"])
        c = Client()
        c.accepted = c.apply = False
        self.assertEqual(self.load(c).code, "load_unconfirmed")
        self.assertEqual(c.commands, ["deck 1 load"])

    def test_accepted_without_matching_file_is_not_success(self):
        c = Client()
        c.apply = False
        c.loaded = r"C:\Music\other.mp3"
        result = self.load(c)
        self.assertEqual(result.code, "load_unverified")
        self.assertFalse(result.healthy)
        self.assertEqual(c.commands, ["deck 1 load"])

    def test_changed_song_and_cancel_refuse_action(self):
        c = Client()
        q = c.query
        paths = iter([r"C:\Music\one.mp3", r"C:\Music\two.mp3"])
        c.query = lambda script: next(paths) if script == "get_browsed_filepath" else q(script)
        self.assertEqual(self.load(c).code, "selection_changed")
        self.assertEqual(c.commands, [])
        self.assertEqual(self.load(Client(), valid=lambda: False).code, "cancelled")

    def test_foreground_change_after_send_does_not_replay(self):
        c = Client()
        alive = [True]
        execute = c.execute
        def send(script):
            response = execute(script)
            alive[0] = False
            return response
        c.execute = send
        result = self.load(c, lambda: alive[0])
        self.assertEqual(result.code, "verification_cancelled")
        self.assertEqual(c.commands, ["deck 1 load"])

    def test_mixer_does_not_guess_silence(self):
        self.assertIn("unavailable", v.mixer_summary(lambda _: None).lower())
        self.assertNotIn("no deck is audible", v.mixer_summary(lambda _: None).lower())
        self.assertIn("no deck is audible", v.mixer_summary(lambda x: "false" if x.endswith("is_audible") else None).lower())

    def test_bridge_update_waits_until_closed(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "Kasa Bridge.dll"
            source.write_bytes(b"new")
            root = Path(folder) / "VirtualDJ"
            root.mkdir()
            (root / "settings.xml").write_text("<settings><masterEffects>Kasa Bridge</masterEffects></settings>")
            for sub in v.BRIDGE_FOLDERS:
                path = root / "Plugins64" / sub
                path.mkdir(parents=True)
                (path / v.BRIDGE_NAME).write_bytes(b"old")
            self.assertEqual(v.install_bridge(str(source), [str(root)], vdj_running=True), "close virtualdj")
            self.assertEqual((root / "Plugins64" / "SoundEffect" / v.BRIDGE_NAME).read_bytes(), b"old")
            self.assertEqual(v.install_bridge(str(source), [str(root)], vdj_running=False), "installed")
            self.assertEqual((root / "Plugins64" / "SoundEffect" / v.BRIDGE_NAME).read_bytes(), b"new")

    def test_keyboard_profiles_keep_new_commands_and_existing_controls(self):
        for profile in ("standard", "classic", "navigator"):
            for layout in ("desktop", "laptop"):
                im = InputManager()
                im.apply_profile(profile, layout)
                for key, command in (("1", "vdj_load_1"), ("2", "vdj_load_2"), ("H", "watchdog_status")):
                    gesture = canonical_gesture("Kasa+Alt+Shift+" + key)
                    self.assertNotIn(gesture, im.profile_keys)
                    self.assertEqual(im.bindings[gesture].command, command)


class HealthTests(unittest.TestCase):
    def test_failed_check_does_not_prevent_next_and_recovery_is_logged(self):
        logs = []
        now = [0]
        health = WatchdogHealth(logs.append, lambda: now[0])
        def bad():
            raise RuntimeError("private song path")
        other = Mock()
        health.guard("focus_tracking", bad)
        health.guard("speech_engine", other)
        other.assert_called_once()
        health.guard("focus_tracking", bad)
        self.assertEqual(len(logs), 1)
        self.assertNotIn("private", logs[0])
        now[0] = 61
        health.guard("focus_tracking", bad)
        self.assertEqual(len(logs), 2)
        health.guard("focus_tracking", lambda: None)
        self.assertIn("state=recovered", logs[-1])
        self.assertEqual(health.snapshot()["focus_tracking"].recoveries, 1)
        self.assertEqual(health.snapshot()["focus_tracking"].failures, 3)
        self.assertIn("No current monitored failures", health.summary())
        self.assertEqual(performance_summary(logs)["watchdog_focus_tracking_recoveries"], 1)
        health.note_repair("focus_tracking")
        self.assertIn("1 repair actions", health.summary())
        self.assertEqual(performance_summary(logs)["watchdog_focus_tracking_repair_actions"], 1)

    def test_watchdog_tick_keeps_running_other_checks(self):
        from kasa_sr.platform_win.runtime import WindowsRuntime
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.log = Mock()
        rt.sr = NS(settings=NS(battery_alerts=False))
        rt._watch_keyboard = Mock(side_effect=RuntimeError("keyboard"))
        rt._check_focus_thread = Mock()
        rt._watch_speech = Mock()
        rt._watch_dictionaries = Mock()
        rt._watch_clipboard = Mock()
        rt._vdj_health_check = Mock()
        rt._watchdog_tick()
        for fn in (rt._check_focus_thread, rt._watch_speech, rt._watch_dictionaries,
                   rt._watch_clipboard, rt._vdj_health_check):
            fn.assert_called_once()
        self.assertEqual(rt._watch_health().snapshot()["keyboard_hook"].state, "failed")

    def test_vdj_probe_is_read_only_and_does_not_overlap_load(self):
        from kasa_sr.platform_win.runtime import WindowsRuntime
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.log = Mock()
        rt._vdj_active = True
        rt._vdj_context = Mock(return_value=(1, 2))
        rt._vdj_context_current = Mock(return_value=True)
        client = NS(query=Mock(return_value=None), execute=Mock())
        rt._vdj_client = Mock(return_value=client)
        def inline(*args, target, **kwargs):
            return NS(start=target)
        with patch("kasa_sr.platform_win.runtime.threading.Thread", side_effect=inline):
            with rt._vdj_io():
                rt._vdj_health_check()
                client.query.assert_not_called()
            rt._vdj_probe_at = 0
            rt._vdj_health_check()
            client.query.assert_called_once_with("deck 1 loaded")
            client.execute.assert_not_called()
            client.query.return_value = "false"
            rt._vdj_probe_at = 0
            rt._vdj_health_check()
            self.assertEqual(rt._watch_health().snapshot()["virtualdj_bridge"].recoveries, 1)
            client.execute.assert_not_called()


if __name__ == "__main__":
    unittest.main()
