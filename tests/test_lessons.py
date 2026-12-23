"""Lessons: step by step, keys named for your profile, right keys move on, wrong keys repeat the step."""
import unittest

from kasa_sr.core.kasa_menu import flatten, menu_entries
from kasa_sr.core.lessons import LESSONS, LessonRun, by_title, key_tokens, spoken_key, titles

KEYS = {"say_focus": "Kasa+Up", "read_window_title": "Kasa+T", "where_am_i": "Kasa+Tab",
        "toggle_browse_focus": "Kasa+Space"}


class Lessons(unittest.TestCase):
    def test_moving_lesson_runs_to_the_end(self):
        run = LessonRun(by_title("Moving with the keyboard"), KEYS.get)
        self.assertIn("Press Tab", run.start())
        self.assertIn("Next: Press Shift and Tab", run.feed(["nav:9"]))
        for token in ("nav:9:shift", "browse:down", "nav:38", "nav:36"):
            self.assertIsNotNone(run.feed([token]))
        self.assertIn("Lesson one is done", run.feed(["nav:35"]))
        self.assertTrue(run.finished)

    def test_keys_named_for_the_profile(self):
        run = LessonRun(by_title("Kasa's reading keys"), {"say_focus": "Insert+Tab"}.get)
        self.assertIn("Press Insert and Tab", run.start())
        self.assertIn("Next:", run.feed(key_tokens("insert+tab", None, "say_focus")))

    def test_wrong_keys_repeat_the_step_on_the_second_miss(self):
        run = LessonRun(by_title("Moving with the keyboard"), KEYS.get)
        run.start()
        self.assertIsNone(run.feed(["nav:40"]))
        self.assertIn("Not that key. Press Tab", run.feed(["nav:40"]))

    def test_typed_text_is_never_a_token(self):
        self.assertEqual(key_tokens(None, "char:secret", None), [])

    def test_every_lesson_is_reachable(self):
        self.assertEqual(len(titles()), len(LESSONS))
        self.assertEqual(spoken_key("Kasa+Shift+T"), "Kasa, Shift and T")
        self.assertIn("lessons", flatten(menu_entries({})))
        from kasa_sr.core.kasa_menu import help_buttons
        self.assertIn("lessons", [command for _, command in help_buttons()])


if __name__ == "__main__":
    unittest.main()


class PracticePlaceTests(unittest.TestCase):
    """A lesson listens only in its own practice window or page, so WhatsApp keys are never called wrong."""

    def test_listens_only_in_the_practice_place(self):
        from kasa_sr.core.lessons import listens
        self.assertTrue(listens("Kasa lessons practice"))
        self.assertTrue(listens("Kasa lessons practice page - Google Chrome"))
        self.assertFalse(listens("WhatsApp"))
        self.assertFalse(listens(""))

    def test_web_lesson_uses_the_practice_page(self):
        from kasa_sr.core.lessons import PRACTICE_PAGE, PRACTICE_TITLE
        self.assertEqual(by_title("Reading web pages").place, "web")
        self.assertEqual(by_title("Moving with the keyboard").place, "window")
        self.assertIn(f"<title>{PRACTICE_TITLE}", PRACTICE_PAGE)
        for needed in ("<h2>", "<a href", "<input"):
            self.assertIn(needed, PRACTICE_PAGE)

    def test_coming_back_repeats_the_step_and_forgets_misses(self):
        run = LessonRun(LESSONS[0], lambda c: None)
        run.feed(["nav:40"])
        self.assertEqual(run.misses, 1)
        said = run.resume()
        self.assertTrue(said.startswith("Back to the lesson."))
        self.assertIn("Tab", said)
        self.assertEqual(run.misses, 0)
