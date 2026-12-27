"""F1 Academy discoverability, accessible lesson controls, and all progress modes."""
import tempfile
import unittest
from pathlib import Path

from kasa_sr.core import academy
from kasa_sr.core.calm import ProgressReporter
from kasa_sr.core.input_manager import InputManager
from kasa_sr.platform_win import academy_window, settings_dialog


class AcademyProgressModes(unittest.TestCase):
    def test_accurate_course_metadata_and_resume(self):
        with tempfile.TemporaryDirectory() as folder:
            progress = academy.Progress(Path(folder) / "academy.json")
            data = academy.window_data(progress)
            self.assertEqual(len(data["courses"]), len(academy.COURSES))
            for c, course in enumerate(academy.COURSES):
                for u, unit in enumerate(course.units):
                    self.assertEqual(data["practice"][c][u], bool(unit.practice or unit.drill))
                    self.assertEqual(data["quiz"][c][u], bool(unit.quiz))
                    self.assertTrue(data["texts"][c][u])
            unit = academy.COURSES[2].units[0]
            progress.data["last"] = unit.id
            progress.save()
            self.assertEqual(academy.Progress(progress.path).next_unit(), (2, 0))

    def test_progress_modes_are_mutually_consistent(self):
        for beep, speak in ((False, False), (True, False), (False, True), (True, True)):
            with self.subTest(beep=beep, speak=speak):
                reporter = ProgressReporter(clock=lambda: 0)
                start = reporter.update("bar", "40%", beep=beep, speak=speak)
                done = reporter.update("bar", "100%", beep=beep, speak=speak)
                self.assertEqual([x[0] for x in start].count("beep"), int(beep))
                self.assertEqual([x[0] for x in start].count("say"), int(speak))
                self.assertEqual([x[0] for x in done].count("beep"), int(beep))
                self.assertEqual([x[0] for x in done].count("say"), int(speak))
                self.assertEqual(reporter.update("bar", "100%", beep=beep, speak=speak), [])

    def test_stationary_bar_does_not_repeat_speech(self):
        now = [0]
        reporter = ProgressReporter(clock=lambda: now[0])
        self.assertEqual(reporter.update("bar", "40%", beep=False, speak=True), [("say", "40 percent")])
        for now[0] in (5, 10, 15, 20):
            self.assertEqual(reporter.update("bar", "40%", beep=False, speak=True), [])

    def test_winforms_contract(self):
        script = settings_dialog._SCRIPT
        self.assertIn("Beep and speak progress bar updates", script)
        self.assertIn("No progress bar updates", script)
        self.assertIn("$progressMode.SelectedIndex -band 1", script)
        self.assertIn("$progressMode.SelectedIndex -band 2", script)
        self.assertIn("Play or pause lesson audio", academy_window.ACADEMY_SCRIPT)

    def test_standard_help_bindings(self):
        from kasa_sr.__main__ import KasaScreenReader
        im = KasaScreenReader().input_manager
        self.assertEqual(im.bindings["kasa+f1"].command, "open_getting_started")
        self.assertEqual(im.bindings["kasa+shift+f1"].command, "open_help_search")
