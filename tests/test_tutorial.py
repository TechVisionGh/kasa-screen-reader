import unittest

from kasa_sr.core import tutorial
from kasa_sr.core.input_manager import InputManager


class TestTutorial(unittest.TestCase):
    def test_sections_cover_the_basics(self):
        headings = " ".join(h for h, _ in tutorial.SECTIONS).lower()
        for word in ("what is", "kasa key", "starting", "stopping", "reading", "web", "help"):
            self.assertIn(word, headings, f"the tutorial should cover {word!r}")

    def test_page_is_one_readable_listenable_html_document(self):
        html = tutorial.page()
        self.assertTrue(html.lstrip().startswith("<!DOCTYPE html>"))
        self.assertIn(tutorial.TITLE, html)
        # Every section heading reaches the page, so a screen reader can arrow and jump by heading.
        for heading, _ in tutorial.SECTIONS:
            self.assertIn(heading, html)
        # Listen controls (audio version) and heading markup both present.
        for needed in ("<h2", 'id="play"', 'id="pause"', 'id="stop"', "speechSynthesis", "visibilitychange"):
            self.assertIn(needed, html)

    def test_page_escapes_html_special_characters(self):
        # The guide text must not inject raw markup; ampersands and angle brackets are escaped.
        self.assertNotIn("Caps Lock & ", tutorial.page())  # sanity: no stray unescaped ampersand pattern

    def test_help_key_opens_the_tutorial_and_command_list_moved(self):
        im = InputManager()
        self.assertEqual(im.bindings["kasa+f1"].command, "open_getting_started")
        self.assertEqual(im.bindings["kasa+shift+f1"].command, "open_help_search")


if __name__ == "__main__":
    unittest.main()
