import unittest

from kasa_sr.core import tutorial
from kasa_sr.core.input_manager import InputManager


class TestTutorial(unittest.TestCase):
    def test_course_covers_the_basics(self):
        titles = " ".join(tutorial.chapter_titles()).lower()
        for word in ("welcome", "kasa key", "starting", "reading", "web browser", "voice", "help"):
            self.assertIn(word, titles, f"the course should have a lesson on {word!r}")

    def test_chapters_and_titles_line_up(self):
        self.assertEqual(len(tutorial.chapter_titles()), len(tutorial.CHAPTERS))
        self.assertGreaterEqual(len(tutorial.CHAPTERS), 5)
        # SECTIONS stays as an alias for anything still referring to it.
        self.assertIs(tutorial.SECTIONS, tutorial.CHAPTERS)

    def test_chapter_lines_start_with_the_title(self):
        for i, (title, _) in enumerate(tutorial.CHAPTERS):
            lines = tutorial.chapter_lines(i)
            self.assertEqual(lines[0], title)
            self.assertIn("", lines)  # a blank line under the title

    def test_chapter_speech_is_one_spoken_block(self):
        speech = tutorial.chapter_speech(0)
        self.assertIn(tutorial.CHAPTERS[0][0], speech)  # the title is spoken first
        self.assertNotIn("\n", speech)  # one stream, no stray newlines
        # The web-browser lesson keeps its navigation keys intact when spoken.
        web = next(i for i, (t, _) in enumerate(tutorial.CHAPTERS) if "web" in t.lower())
        self.assertIn("heading", tutorial.chapter_speech(web).lower())

    def test_whole_course_text_available_for_one_block_uses(self):
        self.assertIn(tutorial.CHAPTERS[0][0], tutorial.plain_text())
        self.assertNotIn("\n", tutorial.speech_text())

    def test_help_key_opens_the_course_and_command_list_moved(self):
        im = InputManager()
        self.assertEqual(im.bindings["kasa+f1"].command, "open_getting_started")
        self.assertEqual(im.bindings["kasa+shift+f1"].command, "open_help_search")


if __name__ == "__main__":
    unittest.main()
