"""App watchdog recovery and load verification exercises without a live DJ set."""
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
import tempfile
import threading
import time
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
                   "deck 1 get_filepath": self.loaded, "deck 2 play": "false"}
        return answers.get(script)

    def execute(self, script):
        self.commands.append(script)
        if self.apply:
            self.loaded = self.song
        return self.accepted


class TwoDeckClient(Client):
    def __init__(self, target):
        super().__init__()
        self.playing_track = r"C:\Music\live.mp3"
        self.decks = {target: {"loaded": "false", "play": "false", "is_audible": "false", "get_filepath": ""},
                      3 - target: {"loaded": "true", "play": "true", "is_audible": "true",
                                   "get_filepath": self.playing_track}}

    def query(self, script):
        if script.startswith("deck "):
            _, number, prop = script.split()
            return self.decks[int(number)].get(prop)
        return super().query(script)

    def execute(self, script):
        self.commands.append(script)
        _, number, verb = script.split()
        if verb == "load":
            self.decks[int(number)].update(loaded="true", get_filepath=self.song)
        return True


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

    def test_load_both_directions_leaves_the_partner_untouched(self):
        for target in (1, 2):
            partner = 3 - target
            c = TwoDeckClient(target)
            result = v.load_selected(c, target, wait=lambda _: None)
            self.assertEqual(result.code, "verified")
            self.assertIn(f"Deck {partner} is still playing. It is still audible.", result.speech)
            self.assertEqual(c.commands, [f"deck {target} load"])
            self.assertEqual(c.decks[partner]["get_filepath"], c.playing_track)
            self.assertEqual(c.decks[partner]["play"], "true")

    def test_partner_change_detected_no_replay_or_play_command(self):
        for property_, value in (("play", "false"), ("get_filepath", "another.mp3"),
                                  ("is_audible", "false"), ("play", None)):
            c = TwoDeckClient(2)
            send = c.execute
            def changed(script):
                answer = send(script)
                c.decks[1][property_] = value
                return answer
            c.execute = changed
            result = v.load_selected(c, 2, wait=lambda _: None)
            self.assertEqual(result.code, "partner_unverified" if value is None else "partner_changed")
            self.assertFalse(result.healthy)
            self.assertEqual(c.commands, ["deck 2 load"])
            self.assertIn("deck 1", result.speech.lower())

    def test_unchanged_already_loaded_track_is_not_reloaded(self):
        c = Client()
        c.loaded = c.song
        self.assertEqual(self.load(c).code, "already_loaded")
        self.assertEqual(c.commands, [])

    def test_navigation_after_send_does_not_skip_partner_verification(self):
        c = TwoDeckClient(2)
        send = c.execute
        current = [True]
        def navigate(script):
            answer = send(script)
            current[0] = False
            return answer
        c.execute = navigate
        result = v.load_selected(c, 2, lambda: current[0], wait=lambda _: None,
                                 verify_valid=lambda: True)
        self.assertEqual(result.code, "verified")
        self.assertIn("still playing", result.speech)
        self.assertEqual(c.commands, ["deck 2 load"])

    def test_guarded_native_key_and_explicit_key(self):
        for left_or_right, deck in (("Left", 1), ("Right", 2)):
            gesture = "Ctrl+" + left_or_right
            self.assertEqual(v.guarded_load_key(gesture, native_enabled=True, editable=False), deck)
            self.assertIsNone(v.guarded_load_key(gesture, native_enabled=False, editable=False))
            self.assertIsNone(v.guarded_load_key(gesture, native_enabled=True, editable=True))
            self.assertEqual(v.guarded_load_key(f"Kasa+Alt+Shift+{deck}", native_enabled=False,
                                               editable=True), deck)

    def test_hook_eats_native_chord_once_and_honors_pass_through(self):
        from kasa_sr.platform_win.keyboard_hook import ChordTracker
        passed = [False]
        def app_key(key):
            deck = v.guarded_load_key(key, native_enabled=True, editable=False)
            return f"vdj:load:{deck}" if deck else None
        tracker = ChordTracker(lambda _: False, app_intercept=app_key,
                               pass_through_armed=lambda: passed[0])
        tracker.on_key(0x11, True)
        self.assertEqual(tracker.on_key(0x27, True), (True, "vdj:load:2", None))
        self.assertEqual(tracker.on_key(0x27, True), (True, None, None))
        self.assertEqual(tracker.on_key(0x27, False), (True, None, None))
        passed[0] = True
        self.assertEqual(tracker.on_key(0x27, True), (False, "ctrl+right", None))

    def test_runtime_native_guard_only_in_virtualdj_outside_edit_fields(self):
        from kasa_sr.platform_win.runtime import WindowsRuntime
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt._vdj_active = True
        rt.mode = "app"
        settings = NS(vdj_guard_native_load_keys=True)
        rt.sr = NS(speech=NS(asleep=False), settings=settings)
        rt._keyboard_focus_is_current = Mock(return_value=True)
        rt._focus_node = Mock(return_value=NS(app_name="virtualdj.exe"))
        rt._focus_state = Mock(return_value=(False, False))
        rt._reaper_key = Mock(return_value=None)
        self.assertEqual(rt._app_key("ctrl+right"), "vdj:load:2")
        rt._focus_state.return_value = (False, True)
        self.assertIsNone(rt._app_key("ctrl+right"))
        rt._focus_state.return_value = (True, False)
        self.assertIsNone(rt._app_key("ctrl+right"))
        rt._focus_state.return_value = (False, False)
        settings.vdj_guard_native_load_keys = False
        self.assertIsNone(rt._app_key("ctrl+right"))
        self.assertEqual(rt._app_key("kasa+alt+shift+2"), "vdj:load:2")
        settings.vdj_guard_native_load_keys = True
        rt._keyboard_focus_is_current.return_value = False
        self.assertIsNone(rt._app_key("ctrl+right"))
        rt._keyboard_focus_is_current.return_value = True
        rt._focus_node.return_value = NS(app_name="notepad.exe")
        self.assertIsNone(rt._app_key("ctrl+right"))

    def test_delayed_load_request_refuses_new_selection_or_window(self):
        from kasa_sr.platform_win.runtime import WindowsRuntime
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt._vdj_context = Mock(return_value=(10, 20))
        rt._vdj_context_current = Mock(return_value=True)
        rt._key_event_sequence = 3
        rt._vdj_client = Mock()
        self.assertEqual(rt._vdj_load_request(2, received=(10, 2)), "")
        self.assertEqual(rt._vdj_load_request(2, received=(11, 3)), "")
        rt._vdj_client.assert_not_called()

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
                for key, command in (("1", "vdj_load_1"), ("2", "vdj_load_2"), ("H", "watchdog_status"), ("V", "vdj_help"),
                                     ("D", "vdj_two_deck_toggle"), ("P", "vdj_audio_setup")):
                    gesture = canonical_gesture("Kasa+Alt+Shift+" + key)
                    self.assertNotIn(gesture, im.profile_keys)
                    self.assertEqual(im.bindings[gesture].command, command)


class WorkflowClient(TwoDeckClient):
    def __init__(self, target=2):
        super().__init__(target)
        self.target = target
        self.other = 3 - target
        self.fader = "0%" if target == 2 else "100%"
        self.blend = "50%"
        self.settings = {"crossfader_disable": "false", "crossfader_hamster": "false", "fake_mixer": "false"}
        for deck in (1, 2):
            self.decks[deck].update(get_bpm="120" if deck == self.other else "118", pitch_lock="false",
                                    auto_pitch_lock="false", pfl="false", leftcross="true" if deck == 1 else "false",
                                    rightcross="true" if deck == 2 else "false")
        self.apply_match = True

    def query(self, script):
        if script in ("crossfader", 'get_crossfader_result "full"'):
            return self.fader
        if script == "headphone_mix":
            return self.blend
        if script in self.settings:
            return self.settings[script]
        return super().query(script)

    def execute(self, script):
        if script.endswith(" load"):
            return super().execute(script)
        self.commands.append(script)
        if script == f"deck {self.target} match_bpm" and self.apply_match:
            self.decks[self.target]["get_bpm"] = self.decks[self.other]["get_bpm"]
        elif script == f"deck {self.target} pfl on":
            self.decks[self.target]["pfl"] = "true"
        elif script == "headphone_mix 50%":
            self.blend = "50%"
        elif script == f"deck {self.target} play":
            self.decks[self.target]["play"] = "true"
        elif script == f"auto_crossfade 1500ms {0 if self.target == 1 else 100}%":
            self.decks[self.target]["is_audible"] = "true"
            self.decks[self.other]["is_audible"] = "false"
        return True


class TwoDeckWorkflowTests(unittest.TestCase):
    def test_complete_two_deck_workflow_both_directions(self):
        for target in (1, 2):
            c = WorkflowClient(target)
            prepare = v.prepare_next(c, wait=lambda _: None)
            self.assertEqual(prepare.code, "verified")
            self.assertEqual(prepare.prepared.deck, target)
            self.assertNotIn(c.song, repr(prepare))
            self.assertEqual(v.match_prepared_bpm(c, prepare.prepared, wait=lambda _: None).code, "bpm_matched")
            self.assertEqual(v.headphone_action(c, prepare.prepared, "cue", True, wait=lambda _: None).code, "cue_enabled")
            self.assertEqual(v.headphone_action(c, prepare.prepared, "preview", True, wait=lambda _: None).code,
                             "preview_verified")
            self.assertEqual(v.headphone_action(c, prepare.prepared, "release", True, wait=lambda _: None).code,
                             "release_verified")
            self.assertEqual(c.commands, [f"deck {target} load", f"deck {target} match_bpm", f"deck {target} pfl on",
                                         f"deck {target} play", f"auto_crossfade 1500ms {0 if target == 1 else 100}%"])
            self.assertEqual(c.decks[c.other]["play"], "true")  # no unrequested stop

    def test_initial_empty_setup_chooses_deck_one_and_same_track_is_not_reloaded(self):
        c = WorkflowClient(1)
        c.decks[2].update(loaded="false", play="false", is_audible="false", get_filepath="")
        result = v.prepare_next(c, wait=lambda _: None)
        self.assertEqual(result.prepared.deck, 1)
        self.assertEqual(v.prepare_next(c, previous=1, wait=lambda _: None).code, "already_loaded")
        self.assertEqual(c.commands, ["deck 1 load"])

    def test_both_decks_busy_or_unknown_no_command(self):
        c = WorkflowClient()
        c.decks[2]["play"] = "true"
        self.assertEqual(v.prepare_next(c, wait=lambda _: None).code, "decks_busy")
        c.decks[2]["play"] = None
        self.assertEqual(v.prepare_next(c, wait=lambda _: None).code, "deck_state_unknown")
        self.assertEqual(c.commands, [])

    def test_bpm_refuses_pitch_lock_or_stale_or_audible_deck(self):
        c = WorkflowClient()
        prep = v.prepare_next(c, wait=lambda _: None).prepared
        c.commands.clear()
        c.decks[1]["pitch_lock"] = "true"
        self.assertEqual(v.match_prepared_bpm(c, prep, wait=lambda _: None).code, "pitch_lock")
        c.decks[1]["pitch_lock"] = "false"
        c.decks[2]["is_audible"] = "true"
        self.assertEqual(v.match_prepared_bpm(c, prep, wait=lambda _: None).code, "deck_audible")
        c.decks[2]["is_audible"] = "false"
        c.decks[2]["get_filepath"] = "different"
        self.assertEqual(v.match_prepared_bpm(c, prep, wait=lambda _: None).code, "prepared_changed")
        self.assertEqual(c.commands, [])

    def test_unverified_bpm_not_retried(self):
        c = WorkflowClient()
        prep = v.prepare_next(c, wait=lambda _: None).prepared
        c.apply_match = False
        c.commands.clear()
        self.assertEqual(v.match_prepared_bpm(c, prep, wait=lambda _: None).code, "bpm_unverified")
        self.assertEqual(c.commands, ["deck 2 match_bpm"])

    def test_private_preview_refuses_unconfirmed_physical_setup_or_nonisolated_mix(self):
        c = WorkflowClient()
        prep = v.prepare_next(c, wait=lambda _: None).prepared
        c.commands.clear()
        self.assertEqual(v.headphone_action(c, prep, "preview", False, wait=lambda _: None).code,
                         "routing_not_confirmed")
        c.fader = "1%"  # not the full left endpoint
        self.assertEqual(v.headphone_action(c, prep, "preview", True, wait=lambda _: None).code,
                         "mix_not_isolated")
        c.fader = "0%"
        c.settings["crossfader_hamster"] = None
        self.assertEqual(v.headphone_action(c, prep, "preview", True, wait=lambda _: None).code,
                         "mix_not_isolated")
        self.assertEqual(c.commands, [])

    def test_master_only_headphones_are_mixed_by_explicit_cue_action(self):
        c = WorkflowClient()
        prep = v.prepare_next(c, wait=lambda _: None).prepared
        c.blend = "100%"
        result = v.headphone_action(c, prep, "cue", True, wait=lambda _: None)
        self.assertEqual(result.code, "cue_enabled")
        self.assertEqual(c.commands[-2:], ["deck 2 pfl on", "headphone_mix 50%"])
        self.assertEqual(c.decks[1]["play"], "true")

    def test_unexpected_preview_on_air_is_reported_without_fader_change(self):
        c = WorkflowClient()
        prep = v.prepare_next(c, wait=lambda _: None).prepared
        c.decks[2]["pfl"] = "true"
        original = c.execute
        def leak(script):
            original(script)
            c.decks[2]["is_audible"] = "true"
        c.execute = leak
        c.commands.clear()
        self.assertEqual(v.headphone_action(c, prep, "preview", True, wait=lambda _: None).code, "preview_on_air")
        self.assertEqual(c.commands, ["deck 2 play"])

    def test_native_workflow_keys_optional_and_not_in_text_fields_or_dialogs(self):
        from kasa_sr.platform_win.runtime import WindowsRuntime
        from kasa_sr.core.models import Role
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt._vdj_active = True
        rt.mode = "app"
        settings = NS(vdj_two_deck_mode=True, vdj_guard_native_load_keys=True)
        rt.sr = NS(speech=NS(asleep=False), settings=settings)
        rt._keyboard_focus_is_current = Mock(return_value=True)
        rt._focus_node = Mock(return_value=NS(app_name="virtualdj.exe", role=Role.WINDOW))
        rt._focus_state = Mock(return_value=(False, False))
        rt._reaper_key = Mock(return_value=None)
        for key, command in (("enter", "prepare"), ("shift+space", "bpm"), ("shift+enter", "cue"),
                             ("space", "preview"), ("ctrl+space", "release")):
            self.assertEqual(rt._app_key(key), "vdj:workflow:" + command)
        rt._focus_node.return_value.role = Role.DIALOG
        self.assertIsNone(rt._app_key("enter"))
        rt._focus_node.return_value.role = Role.WINDOW
        rt._focus_state.return_value = (False, True)
        self.assertIsNone(rt._app_key("shift+space"))
        rt._focus_state.return_value = (False, False)
        settings.vdj_two_deck_mode = False
        self.assertIsNone(rt._app_key("enter"))
        self.assertEqual(rt._app_key("ctrl+right"), "vdj:load:2")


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
        self.addCleanup(rt._watchdog_jobs.close)
        checks = ("keyboard_hook", "focus_watch_scheduler", "speech_watch_scheduler",
                  "dictionaries", "clipboard", "bridge_probe_scheduler")
        until = time.monotonic() + 2
        while time.monotonic() < until and not all(name in rt._watch_health().snapshot() for name in checks):
            time.sleep(0.005)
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
