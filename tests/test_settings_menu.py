import sys
import unittest

from kasa_sr.core import settings_menu as m
from kasa_sr.core.settings import UserSettings


class TestSettingsMenu(unittest.TestCase):
    def test_lines_and_switch(self):
        st = UserSettings()
        ls = m.lines(st)
        self.assertTrue(ls[0].startswith("Keyboard layout: "))
        self.assertEqual(ls[-1], m.CLOSE)
        line = next(x for x in ls if x.startswith("Usage hints"))
        before = st.usage_hints
        self.assertEqual(m.choose(st, line), "usage_hints")
        self.assertEqual(st.usage_hints, not before)
        self.assertTrue(m.lines(st)[m.index_of(m.lines(st), "usage_hints")].startswith("Usage hints"))

    def test_layout(self):
        st = UserSettings()
        st.kasa_keys = "capslock,insert"
        self.assertEqual(m.layout_of(st.kasa_keys), "desktop")
        self.assertEqual(m.choose(st, "Keyboard layout: Caps Lock and Insert"), "layout")
        self.assertEqual(st.kasa_keys, "capslock,insert")
        st.kasa_keys = "insert"
        self.assertEqual(m.layout_of(st.kasa_keys), "insert")
        self.assertEqual(m.lines(st)[0], "Keyboard layout: Insert only")

    def test_insert_user_can_enable_both_keys_without_restart(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from kasa_sr.platform_win.runtime import WindowsRuntime
        from kasa_sr.platform_win.keyboard_hook import VK_CAPITAL, VK_INSERT

        runtime = WindowsRuntime.__new__(WindowsRuntime)
        from kasa_sr.core.input_manager import InputManager
        runtime.sr = SimpleNamespace(settings=UserSettings(kasa_keys="insert"), input_manager=InputManager())
        runtime.log = Mock()
        runtime.hook = SimpleNamespace(tracker=SimpleNamespace(kasa_vks={VK_INSERT}))
        runtime._ask_user = Mock(return_value="Use Caps Lock and Insert")
        runtime._say_after_box = Mock()
        runtime._save_settings_soon = Mock()
        runtime._choose_kasa_modifier()
        self.assertEqual(runtime.hook.tracker.kasa_vks, {VK_CAPITAL, VK_INSERT})
        self.assertEqual(runtime._ask_user.call_args.kwargs["selected"], 2)

    @unittest.skipUnless(sys.platform == "win32", "requires Windows Forms")
    def test_native_settings_stages_changes_until_commit(self):
        import base64
        import json
        import subprocess
        from kasa_sr.platform_win.settings_dialog import _SCRIPT

        data = {
            "drivers": [{"id": "eloquence", "label": "Eloquence", "voices": ["Reed"], "selected": "Reed"},
                        {"id": "windows", "label": "Windows voices", "voices": ["David"], "selected": "David"}],
            "synth": "Eloquence", "rate": 100, "volume": 75, "boost": 250,
            "elo_language_labels": ["American English", "British English"], "elo_language_ids": [65536, 65537],
            "elo_language": "American English",
            "elo_rate_labels": ["22 kHz", "11 kHz"], "elo_rate_ids": [22050, 11025], "elo_rate": "22 kHz",
            "elo_head_size": -1, "elo_inflection": -1, "elo_roughness": -1, "elo_breathiness": -1,
            "layouts": ["Caps Lock and Insert", "Insert"], "layout": "Caps Lock and Insert",
            "categories": [{"name": "General", "items": []},
                           {"name": "Speech", "items": [{"label": "Speak emoji", "checked": True,
                                                         "key": "speak_emoji"}]},
                           {"name": "Voice tuning", "items": []}, {"name": "Audio and headset", "items": []},
                           {"name": "Keyboard", "items": []}, {"name": "Browse mode", "items": []}],
            "punctuation_levels": ["none", "some", "most", "all"], "punctuation": "most", "line_length": 100,
            "category": "Speech",
        }
        from kasa_sr.platform_win.settings_dialog import KEYBOARD_DEFAULTS
        data = {**KEYBOARD_DEFAULTS, **data,
                "profiles": KEYBOARD_DEFAULTS["profiles"] + [
                    {"id": "navigator", "layout": "laptop", "modifier": "capslock",
                     "defaults": {"desktop": "insert", "laptop": "capslock"}}],
                "profile_labels": ["Kasa Standard", "Kasa Navigator"]}
        # Build the same native controls as the app without opening a modal window in CI.
        script = _SCRIPT.replace("[void] $f.ShowDialog()", """
            if ($f.AcceptButton -ne $ok -or $f.CancelButton -ne $cancel) { throw 'Missing dialog defaults' }
            $eloLanguage.SelectedIndex = 1
            $eloRate.SelectedIndex = 1
            $synth.SelectedIndex = 1
            if ($voice.SelectedItem -ne 'David') { throw 'Voice choices did not follow synthesizer' }
            $rate.Value = 120
            $volume.Value = 60
            $checks.speak_emoji.Checked = $false
            if ($kbLayout.Enabled) { throw 'Kasa Standard has no layout choice' }
            $kbProfile.SelectedIndex = 1
            if ($kbLayout.SelectedIndex -ne 1 -or $kasaKey.SelectedIndex -ne 1) { throw 'Layout and key did not follow the profile' }
            $kbLayout.SelectedIndex = 0
            if ($kasaKey.SelectedIndex -ne 0) { throw 'Desktop layout did not bring Insert' }
            Save-Changes
            $rate.Value = 150
            $eloLanguage.SelectedIndex = 0
            $f.Dispose()
        """)
        from kasa_sr.platform_win.settings_dialog import powershell_file_command, script_file
        result = subprocess.run(
            powershell_file_command(script_file(script, "kasa_settings_test")),
            input=json.dumps(data) + "\n", capture_output=True, encoding="utf-8", timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        got = json.loads(result.stdout.lstrip("\ufeff"))
        self.assertEqual(set(got.pop("edited")), {"driver", "voice", "rate", "volume", "elo_language", "elo_rate",
                                                  "profile", "modifier", "switches"})
        self.assertEqual(got, {
            "driver": "windows", "voice": "David", "rate": 120, "volume": 60, "boost": 250,
            "elo_language": 65537, "elo_rate": 11025, "elo_head_size": -1, "elo_inflection": -1,
            "elo_roughness": -1, "elo_breathiness": -1,
            "switches": {"speak_emoji": False}, "punctuation": "most", "line_length": 100, "category": "Speech",
            "profile": "navigator", "profile_layout": "desktop", "modifier": "insert",
            "duck_mode": None, "split_mode": None,  # no ducking choices in this data: nothing changes (0.55.32)
            "output_device": "",  # no output-device choices in this data: stays system default (0.56.31)
        })

    def test_close(self):
        self.assertIsNone(m.choose(UserSettings(), m.CLOSE))


if __name__ == "__main__":
    unittest.main()

