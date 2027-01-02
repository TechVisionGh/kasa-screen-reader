"""Regression tests: native dialog reading, settings, Academy and helper lifecycles."""
import json
import tempfile
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from kasa_sr.core import academy
from kasa_sr.platform_win import settings_dialog, ps_spare
from kasa_sr.platform_win.uia_adapter import UIAReader, UIA_IS_DIALOG
from test_windows_application_accessibility import element, collection


class NativeDialogPolish(unittest.TestCase):
    def setUp(self):
        self.reader = UIAReader.__new__(UIAReader)
        self.reader._uia = Mock()
        self.focus = element(1, 50000, "Finish")
        self.dialog = element(2, 50033, "Setup", {UIA_IS_DIALOG: True})
        self.reader._uia.ControlViewWalker.GetParentElement.side_effect = (
            lambda e: self.dialog if e is self.focus else None)
        self.patch = patch("kasa_sr.platform_win.winevents.foreground_window", return_value=88)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_late_dialog_text_is_announced_once(self):
        message = element(3, 50020, "Setup completed successfully.")
        self.dialog.FindAll = Mock(side_effect=[collection([]), collection([message])])
        key, words = self.reader.dialog_snapshot(focused=self.focus)
        self.assertEqual(words, "")
        self.assertEqual(self.reader.dialog_snapshot(key, focused=self.focus), (key, message.CurrentName))
        self.assertEqual(self.reader.dialog_snapshot(key, focused=self.focus), (key, ""))
        self.assertEqual(self.dialog.FindAll.call_count, 2)

    def test_empty_dialog_retry_is_bounded_and_reentry_is_fresh(self):
        self.dialog.FindAll = Mock(return_value=collection([]))
        key = None
        for _ in range(25):
            key, words = self.reader.dialog_snapshot(key, focused=self.focus)
            self.assertEqual(words, "")
        self.assertEqual(self.dialog.FindAll.call_count, 3)
        # A fresh dialog entry gets another chance to expose its text.
        self.dialog.FindAll.return_value = collection([element(3, 50020, "Now available.")])
        self.assertEqual(self.reader.dialog_snapshot(None, focused=self.focus)[1], "Now available.")


class AcademyPolish(unittest.TestCase):
    def test_bad_nested_progress_does_not_hide_valid_learning_history(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "academy.json"
            unit = academy.COURSES[0].units[0]
            bad = academy.COURSES[0].units[1]
            valid = {p: 1 for p in unit.parts()}
            if not valid:
                valid["read"] = 1
            path.write_text(json.dumps({"name": "Ama", "last": unit.id, "certificates": ["done", 7],
                                        "units": {unit.id: valid, bad.id: {"quiz": "unavailable", "read": []},
                                                  "broken": ["not a record"]}}), encoding="utf-8")
            progress = academy.Progress(path)
            self.assertTrue(progress.finished(unit))
            self.assertFalse(progress.finished(bad))
            self.assertEqual(progress.data["name"], "Ama")
            self.assertEqual(progress.data["certificates"], ["done"])
            academy.window_data(progress)
            progress.mark(bad.id, "quiz", 0.8)
            self.assertEqual(academy.Progress(path).unit(bad.id)["quiz"], 0.8)

    def test_malformed_top_level_fields_recover_independently(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "academy.json"
            path.write_text('{"name":"Ama","units":null,"last":42,"certificates":"broken"}')
            progress = academy.Progress(path)
            self.assertEqual(progress.data["name"], "Ama")
            self.assertEqual(progress.data["last"], "")
            self.assertEqual(progress.data["certificates"], [])
            self.assertEqual(progress.next_unit(), (0, 0))

    def test_failed_atomic_save_preserves_previous_progress_and_cleans_temp(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "academy.json"
            progress = academy.Progress(path)
            progress.data["name"] = "Ama"
            progress.save()
            progress.data["name"] = "Kofi"
            with patch("kasa_sr.core.academy.os.replace", side_effect=OSError("locked")):
                progress.save()
            self.assertEqual(academy.Progress(path).data["name"], "Ama")
            self.assertEqual(list(Path(folder).iterdir()), [path])


class SettingsPolish(unittest.TestCase):
    def test_incomplete_cached_settings_script_is_repaired(self):
        with tempfile.TemporaryDirectory() as folder, patch("tempfile.gettempdir", return_value=folder):
            script = "Write-Output 'Kasa'"
            path = Path(settings_dialog.script_file(script))
            path.write_text("partial", encoding="utf-8")
            self.assertEqual(Path(settings_dialog.script_file(script)), path)
            self.assertEqual(path.read_text(encoding="utf-8-sig"), script)
            self.assertEqual(list(Path(folder).iterdir()), [path])


    @unittest.skipUnless(sys.platform == "win32", "requires native Windows Forms settings")
    def test_profile_switch_and_layout_round_trip_preserve_draft(self):
        from test_settings_like_nvda import sample_data
        data = sample_data()
        data.update(selftest=False, category="Keyboard")
        # Drive the actual controls after they are created; no saved settings,
        # user input or change to the normal window protocol.
        script = settings_dialog._SCRIPT.replace("[void] $f.ShowDialog()", """
$f.Add_Shown({
    $kbProfile.SelectedIndex = 1
    $kbLayout.SelectedIndex = 1
    $kasaKey.SelectedIndex = 2
    $kbProfile.SelectedIndex = 2
    $kbLayout.SelectedIndex = 0
    $kbProfile.SelectedIndex = 1
    $first = Get-Draft
    $kbLayout.SelectedIndex = 0
    $desktop = Get-Draft
    $kbLayout.SelectedIndex = 1
    $second = Get-Draft
    [Console]::WriteLine((ConvertTo-Json -InputObject @{
        profile_roundtrip = @($first.profile_layout, $first.modifier,
                              $desktop.profile_layout, $desktop.modifier,
                              $second.profile_layout, $second.modifier)
    } -Compress))
    [Console]::Out.Flush()
    $f.Close()
})
[void] $f.ShowDialog()
""")
        with patch.object(settings_dialog, "_SCRIPT", script):
            snapshots = list(settings_dialog.open_settings(data))
        report = next(item["profile_roundtrip"] for item in snapshots if "profile_roundtrip" in item)
        self.assertEqual(report, ["laptop", "capslock,insert", "desktop", "insert", "laptop", "capslock,insert"])


class HelperPolish(unittest.TestCase):
    def process(self, alive=True):
        proc = Mock()
        proc.poll.return_value = None if alive else 1
        return proc

    def test_failed_write_retires_unreturned_process(self):
        proc = self.process()
        helper = ps_spare.SparePowerShell(start=lambda: proc)
        proc.stdin.write.side_effect = BrokenPipeError("helper closed")
        with self.assertRaises(BrokenPipeError):
            helper.run("script")
        proc.kill.assert_called_once()
        proc.wait.assert_called_once()
        for stream in (proc.stdin, proc.stdout, proc.stderr):
            stream.close.assert_called_once()

    def test_warm_thread_start_failure_does_not_discard_launched_window(self):
        proc = self.process()
        helper = ps_spare.SparePowerShell(start=lambda: proc)
        with patch("kasa_sr.platform_win.ps_spare.threading.Thread") as thread:
            thread.return_value.start.side_effect = RuntimeError("thread limit")
            self.assertIs(helper.run("script"), proc)
        proc.kill.assert_not_called()

    def test_dead_spare_is_reaped_before_replacement(self):
        old, new = self.process(False), self.process()
        helper = ps_spare.SparePowerShell(start=lambda: new)
        helper._spare = old
        helper.warm()
        self.assertIs(helper._spare, new)
        old.wait.assert_called_once()
        for stream in (old.stdin, old.stdout, old.stderr):
            stream.close.assert_called_once()
        helper.close()
        new.kill.assert_called_once()
        new.wait.assert_called_once()


if __name__ == "__main__":
    unittest.main()
