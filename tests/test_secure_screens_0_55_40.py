"""Kasa on secure screens (sign-in, admin prompts): setup script, safe settings, locked-down commands (0.55.40)."""
import unittest
from types import SimpleNamespace as NS

from kasa_sr.core import secure_screens as ss


class SecureScreens(unittest.TestCase):
    def test_setup_script_registers_like_microsoft_documents(self):
        script = ss.setup_script(r"C:\Users\o\AppData\Local\KasaScreenReader", "0.55.40", '{"a": 1}',
                                 r"C:\Users\o\AppData\Roaming\nvda\addons\IBMTTS\synthDrivers\ibmtts", logon=True)
        for needle in (r"ATs\techvisiongh_kasa_v1", "ATExe 'KasaScreenReader.exe'", "StartParams '--secure-desktop'",
                       "SimpleProfile 'screenreader'", "severe vision", "TerminateOnDesktopSwitch",
                       "Join-Path $env:ProgramFiles 'Kasa Screen Reader'", "if ($true) { $conf += 'techvisiongh_kasa_v1' }",
                       "secure_version.txt"):
            self.assertIn(needle, script)
        self.assertIn("if ($false)", ss.setup_script("C:\\x", "1", "{}", None, logon=False))
        self.assertIn("$eci = $null", ss.setup_script("C:\\x", "1", "{}", None, logon=False))
        self.assertEqual(ss.ps_quote("O'Brien"), "'O''Brien'")

    def test_secure_settings_turn_off_online_and_tools(self):
        mine = {"check_updates": True, "share_diagnostics": True, "community_ai": True, "speech_driver": "natural",
                "auto_describe_images": True, "start_at_sign_in": True, "rate": 1.4}
        out = ss.secure_settings(mine, r"C:\Program Files\Kasa Screen Reader", None)
        self.assertFalse(any(out[k] for k in ("check_updates", "share_diagnostics", "community_ai",
                                              "auto_describe_images", "start_at_sign_in")))
        self.assertEqual(out["speech_driver"], "sapi5")
        self.assertEqual(out["rate"], 1.4)
        elo = ss.secure_settings({"speech_driver": "eloquence"}, r"C:\Program Files\Kasa Screen Reader", "eci.dll")
        self.assertEqual(elo["eloquence_dll"], r"C:\Program Files\Kasa Screen Reader\eloquence\eci.dll")

    def test_only_reading_commands_and_no_dangerous_ones(self):
        for safe in ("say_all", "read_line", "stop_speech", "where_am_i", "review_next_line", "nav_next"):
            self.assertIn(safe, ss.SECURE_COMMANDS)
        for risky in ("open_settings", "kasa_menu", "ocr_focused", "ai_describe", "read_clipboard", "check_update",
                      "assistant_summon", "open_help_search", "send_problem_report", "describe_picture_file",
                      "picture_to_word", "copy_last_spoken", "find_text", "window_list"):
            self.assertNotIn(risky, ss.SECURE_COMMANDS)

    def test_eloquence_only_from_inside_program_files(self):
        import os
        base = os.path.join(os.sep, "pf", "Kasa")
        inside = NS(speech_driver="eloquence", eloquence_dll=os.path.join(base, "eloquence", "eci.dll"))
        ss.secure_driver(inside, base)
        self.assertEqual(inside.speech_driver, "eloquence")
        outside = NS(speech_driver="eloquence", eloquence_dll=os.path.join(os.sep, "users", "o", "eci.dll"))
        ss.secure_driver(outside, base)
        self.assertEqual((outside.speech_driver, outside.eloquence_dll), ("sapi5", None))

    def test_menu_offers_it(self):
        from kasa_sr.core.kasa_menu import flatten, menu_entries
        self.assertIn("secure_screens", flatten(menu_entries()))


@unittest.skipUnless(__import__("sys").platform == "win32", "PowerShell")
class ScriptsParseOnWindows(unittest.TestCase):
    def test_powershell_accepts_both_scripts(self):
        import base64
        import subprocess
        for script in (ss.setup_script(r"C:\Kasa src", "1.0", '{"x": "O\'Brien"}', r"C:\eci dir", True),
                       ss.remove_script()):
            check = ("$e = $null; [void][System.Management.Automation.Language.Parser]::ParseInput("
                     "[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('"
                     + base64.b64encode(script.encode("utf-8")).decode("ascii") +
                     "')), [ref]$null, [ref]$e); if ($e) { $e | ForEach-Object { $_.Message }; exit 1 }")
            r = subprocess.run(["powershell.exe", "-NoProfile", "-Command", check], capture_output=True, text=True,
                               timeout=60)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(__import__("sys").platform == "win32", "HID")
class BrailleSearchOnWindows(unittest.TestCase):
    def test_search_runs_without_error(self):
        from kasa_sr.braille_mag.hid_braille import find_display, hid_paths
        self.assertIsInstance(hid_paths(), list)  # 0.55.36 crashed here on 64-bit Windows
        display = find_display(lambda keys, routers: None)
        if display is not None:
            display.close()


class UsageHintMemory(unittest.TestCase):
    def test_same_hint_once_per_run_of_items(self):
        from kasa_sr.core.usage_hints import HintMemory
        t = [0.0]
        m = HintMemory(clock=lambda: t[0])
        open_file = ("Press Enter to open.", "list item", "explorer")
        self.assertTrue(m.should_say(*open_file))
        m.said(*open_file)
        t[0] = 2
        self.assertFalse(m.should_say(*open_file))       # the next file in the list: not again
        self.assertTrue(m.should_say("Press Enter or Space to activate.", "button", "explorer"))
        self.assertTrue(m.should_say(*open_file))         # back after another kind of item
        m.said(*open_file)
        t[0] = 70
        self.assertTrue(m.should_say(*open_file))         # a minute later


class SecureCopyStaysOffYourScreen(unittest.TestCase):
    def test_only_on_the_winlogon_desktop(self):
        self.assertTrue(ss.on_secure_desktop("Winlogon"))
        self.assertFalse(ss.on_secure_desktop("Default"))
        self.assertFalse(ss.on_secure_desktop(""))


class CountedPositions(unittest.TestCase):
    def test_position_counted_among_siblings(self):
        from unittest.mock import Mock
        from kasa_sr.platform_win.uia_adapter import UIAReader
        items = [Mock(name=f"i{i}") for i in range(4)]
        found = Mock(Length=4, GetElement=lambda i: items[i])
        parent = Mock(FindAll=Mock(return_value=found))
        reader = UIAReader.__new__(UIAReader)
        reader._uia = Mock()
        reader._uia.ControlViewWalker.GetParentElement.return_value = parent
        reader._uia.CompareElements.side_effect = lambda a, b: a is b
        self.assertEqual(reader._count_position(items[2]), (3, 4))
        found.Length = 900
        self.assertEqual(reader._count_position(items[2]), (None, None))


class DropDownEnds(unittest.TestCase):
    def test_same_choice_after_down_is_silent(self):
        from kasa_sr.core.list_edges import same_choice_again
        self.assertTrue(same_choice_again(("c1", "Eloquence"), "c1", "Eloquence", 0x28))
        self.assertFalse(same_choice_again(("c1", "Eloquence"), "c1", "Windows voices", 0x28))  # it moved
        self.assertFalse(same_choice_again(("c2", "Eloquence"), "c1", "Eloquence", 0x28))       # another box
        self.assertFalse(same_choice_again(("c1", "Eloquence"), "c1", "Eloquence", 0x41))       # a letter
        self.assertFalse(same_choice_again(None, "c1", "Eloquence", 0x28))


class NativeSelectionKeys(unittest.TestCase):
    def test_key_in_every_profile(self):
        from kasa_sr.core.input_manager import InputManager
        from kasa_sr.core.keyboard_profiles import ROWS
        self.assertEqual(InputManager().bindings["kasa+shift+f10"].command, "toggle_native_selection")
        for profile in ("classic", "navigator"):
            self.assertTrue([r for r in ROWS if r.profile == profile and r.command == "toggle_native_selection"
                             and r.status == "implemented"], profile)
