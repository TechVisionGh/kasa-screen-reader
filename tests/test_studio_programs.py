import unittest

from kasa_sr.apps.studio import PROGRAMS, studio_program
from kasa_sr.core.unlabelled import words_on_it, worth_reading


class StudioProgramTests(unittest.TestCase):
    def test_programs_found_by_process_name(self):
        for app, key in (("Cubase15", "cubase"), ("Nuendo13.exe", "cubase"), ("FL64", "fl"),
                         ("Ableton Live 12 Suite", "ableton"), ("ProTools", "protools"),
                         ("Studio One", "studioone"), ("Studio Pro", "studioone"), ("Resolve", "resolve"),
                         ("CapCut", "capcut")):
            self.assertEqual(studio_program(app).key, key, app)

    def test_nuendo_name_and_review_help(self):
        self.assertEqual(studio_program("Nuendo13.exe").name, "Nuendo")
        for name in ("Nuendo13.exe", "Cubase15", "ProTools.exe", "Resolve.exe"):
            p = studio_program(name)
            self.assertIn("Alt plus Shift plus J", p.greeting())
            self.assertIn("Alt plus Shift plus J", p.help())

    def test_other_programs_are_not_studios(self):
        for app in ("chrome", "explorer", "flameshot", "WhatsApp.Root", "", "resolver"):
            self.assertIsNone(studio_program(app), app)

    def test_help_and_greeting(self):
        for p in PROGRAMS:
            self.assertIn("Kasa plus J", p.greeting())
            self.assertTrue(p.help().startswith(p.name))
            self.assertIn("Space", p.help())


class UnlabelledTests(unittest.TestCase):
    def test_small_unnamed_button_is_read(self):
        self.assertTrue(worth_reading("button", "", (10, 10, 60, 24)))

    def test_named_big_protected_or_web_is_not(self):
        self.assertFalse(worth_reading("button", "Play", (10, 10, 60, 24)))
        self.assertFalse(worth_reading("button", "", (0, 0, 1200, 800)))
        self.assertFalse(worth_reading("button", "", (10, 10, 60, 24), protected=True))
        self.assertFalse(worth_reading("button", "", (10, 10, 60, 24), browser=True))
        self.assertFalse(worth_reading("edit", "", (10, 10, 60, 24)))

    def test_words_tidied(self):
        self.assertEqual(words_on_it(["  Export ", "|", "Audio  Mixdown"]), "Export Audio Mixdown")
        self.assertEqual(words_on_it([]), "")
        self.assertEqual(len(words_on_it(["x" * 200])), 80)


if __name__ == "__main__":
    unittest.main()
