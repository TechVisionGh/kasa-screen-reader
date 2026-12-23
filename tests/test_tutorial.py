import unittest

from kasa_sr.core import tutorial
from kasa_sr.core.input_manager import InputManager


class TestTutorial(unittest.TestCase):
    def test_sections_cover_the_basics(self):
        headings = " ".join(h for h, _ in tutorial.SECTIONS).lower()
        for word in ("what is", "kasa key", "starting", "stopping", "reading", "web", "help"):
            self.assertIn(word, headings, f"the tutorial should cover {word!r}")

    def test_lines_have_every_heading_and_blank_separators(self):
        ls = tutorial.lines()
        for heading, _ in tutorial.SECTIONS:
            self.assertIn(heading, ls)
        # Sections are separated by a blank line, but the text does not end on one.
        self.assertIn("", ls)
        self.assertNotEqual(ls[-1], "")

    def test_plain_and_speech_text_hold_the_content(self):
        text = tutorial.plain_text()
        self.assertIn(tutorial.SECTIONS[0][0], text)
        self.assertIn("Control plus Alt plus K", text)  # the restart tip survives intact
        speech = tutorial.speech_text()
        self.assertNotIn("\n", speech)  # one spoken stream, no stray newlines
        self.assertIn("free screen reader", speech)

    def test_help_key_opens_the_tutorial_and_command_list_moved(self):
        im = InputManager()
        self.assertEqual(im.bindings["kasa+f1"].command, "open_getting_started")
        self.assertEqual(im.bindings["kasa+shift+f1"].command, "open_help_search")


if __name__ == "__main__":
    unittest.main()
