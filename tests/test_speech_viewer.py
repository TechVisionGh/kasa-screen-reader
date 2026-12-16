"""Speech viewer: what Kasa says, written to a file only while the setting is on."""
import os
import tempfile
import unittest

from kasa_sr.speech.speech_engine import write_viewer_line


class SpeechViewerFile(unittest.TestCase):
    def test_lines_have_time_and_words(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "speech_viewer.txt")
            write_viewer_line(path, "Blank document,  list item  1 of 3")
            write_viewer_line(path, "Kasa ready", waiting=True)
            write_viewer_line(path, "   ")
            with open(path, encoding="utf-8") as f:
                lines = f.read().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0].endswith(" Blank document, list item 1 of 3"))
        self.assertIn("(next) Kasa ready", lines[1])

    def test_off_by_default(self):
        from kasa_sr.core.settings import UserSettings
        self.assertFalse(UserSettings().speech_viewer)

    def test_assistant_phrase(self):
        from kasa_sr.speech.assistant_actions import kasa_command
        self.assertEqual(kasa_command("turn on the speech viewer"), "speech_viewer")


if __name__ == "__main__":
    unittest.main()
