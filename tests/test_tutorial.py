import unittest

from kasa_sr.core import tutorial
from kasa_sr.core.input_manager import InputManager


class TestTutorial(unittest.TestCase):
    def test_course_covers_the_basics(self):
        titles = " ".join(tutorial.chapter_titles()).lower()
        for word in ("welcome", "kasa key", "starting", "reading", "web", "voice", "whatsapp",
                     "pictures", "music", "help"):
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
        # The web quick-keys are taught somewhere in the course, spoken intact.
        whole = " ".join(tutorial.chapter_speech(i) for i in range(len(tutorial.CHAPTERS))).lower()
        self.assertIn("heading", whole)
        self.assertIn("kasa plus q", whole)  # the correct quit key is taught (not the old wrong one)

    def test_whole_course_text_available_for_one_block_uses(self):
        self.assertIn(tutorial.CHAPTERS[0][0], tutorial.plain_text())
        self.assertNotIn("\n", tutorial.speech_text())

    def test_help_key_opens_the_course_and_command_list_moved(self):
        im = InputManager()
        self.assertEqual(im.bindings["kasa+f1"].command, "open_getting_started")
        self.assertEqual(im.bindings["kasa+shift+f1"].command, "open_help_search")

    def test_every_lesson_has_a_hands_on_step_and_a_recap(self):
        # The JAWS/NVDA-style practice layer: each lesson makes the learner do it, then sums it up.
        self.assertEqual(len(tutorial.PRACTICE), len(tutorial._TEACH))
        for i in range(len(tutorial.CHAPTERS)):
            lines = tutorial.chapter_lines(i)
            self.assertTrue(any(x.startswith("Try it now.") for x in lines), f"lesson {i} has no Try it now")
            self.assertTrue(any(x.startswith("Recap.") for x in lines), f"lesson {i} has no Recap")
            # Both are spoken too, in the one block.
            speech = tutorial.chapter_speech(i)
            self.assertIn("Try it now.", speech)
            self.assertIn("Recap.", speech)

    def test_courses_structure_is_academy_ready(self):
        # A course is (name, description, lessons); Getting started is the first, and its lessons are CHAPTERS.
        self.assertGreaterEqual(len(tutorial.COURSES), 1)
        name, description, lessons = tutorial.COURSES[0]
        self.assertTrue(name and description)
        self.assertIs(lessons, tutorial.CHAPTERS)
        for title, paragraphs in lessons:  # same (title, paragraphs) shape, so a new course drops straight in
            self.assertIsInstance(title, str)
            self.assertTrue(all(isinstance(p, str) for p in paragraphs))


if __name__ == "__main__":
    unittest.main()
