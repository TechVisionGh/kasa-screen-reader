"""The assistant understands everyday computer tasks said in different ways (members: train it with more)."""
import unittest

from kasa_sr.speech.assistant_actions import KASA_COMMANDS, kasa_command
from kasa_sr.speech.assistant_commands import COMMAND_PHRASES, interpret_request
from kasa_sr.core.input_manager import InputManager


class TestEverydayRequests(unittest.TestCase):
    def check(self, cases, understand):
        for said, wanted in cases:
            self.assertEqual(understand(said), wanted, said)

    def test_sound_music_and_windows(self):
        self.check([
            ("turn up the volume please", "pc_volume_up"), ("make it louder", "pc_volume_up"),
            ("turn the volume down", "pc_volume_down"), ("mute the sound", "pc_mute"),
            ("pause the music", "pc_play_pause"), ("skip this song", "pc_next_track"),
            ("minimise this window", "pc_minimize"), ("go to the desktop", "pc_show_desktop"),
            ("switch to the next window", "pc_switch_window"), ("take a screenshot", "pc_screenshot"),
            ("close this window", "pc_close_window"), ("lock my computer", "pc_lock"),
        ], interpret_request)

    def test_browser_tabs_and_settings(self):
        self.check([
            ("open a new tab", "pc_new_tab"), ("close this tab", "pc_close_tab"), ("go to the next tab", "pc_next_tab"),
            ("refresh the page", "pc_reload"), ("go back a page", "pc_back"), ("go to the address bar", "pc_address_bar"),
            ("connect to wifi", "pc_wifi_settings"), ("connect my headphones", "pc_bluetooth_settings"),
            ("check for windows updates", "pc_windows_update"),
        ], interpret_request)

    def test_kasa_requests(self):
        self.check([
            ("how much battery", "time_and_battery"), ("speak faster", "speech_rate_up"), ("slow down", "speech_rate_down"),
            ("list my tabs", "tab_list"), ("what font is this", "report_formatting"),
        ], lambda s: interpret_request(s) or kasa_command(s))

    def test_closing_and_locking_need_a_close_match(self):
        self.assertIsNone(interpret_request("close this window and delete everything"))

    def test_kasa_commands_exist(self):
        known = {b.command for b in InputManager().bindings.values()}
        self.assertEqual(sorted(set(KASA_COMMANDS) - known), [])

    def test_runtime_has_keys_for_every_task(self):
        from kasa_sr.platform_win.runtime import WindowsRuntime
        tasks = {i for i in COMMAND_PHRASES if i.startswith("pc_")}
        handled = set(WindowsRuntime._PC_KEYS) | set(WindowsRuntime._PC_SETTINGS)
        self.assertEqual(sorted(tasks - handled), [])


if __name__ == "__main__":
    unittest.main()
