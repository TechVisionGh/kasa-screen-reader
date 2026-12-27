"""Owner, 27 December 02:10: at the second Read more the message was read again from the start, and object
replacement characters were read out."""
import unittest

from kasa_sr.apps.chat_rows import rest_after_expand
from kasa_sr.speech.text_cleanup import clean_for_speech

STAGE1 = ("Ama: Good morning everyone \ufffc. The meeting moved to Friday and everyone must bring the reports. "
          "We start at nine and Kofi will chair it. Lunch is provided by the office and parking is free for all "
          "of us who come early enough to find a pla… Read more 10:42")
STAGE2 = ("Good morning everyone. The meeting moved to Friday and everyone must bring the reports. We start at nine "
          "and Kofi will chair it. Lunch is provided by the office and parking is free for all of us who come "
          "early enough to find a place near the gate. Please confirm by Thursday so we can plan seats. 10:42")


class SecondStage(unittest.TestCase):
    def test_only_the_new_part_is_read(self):
        rest = rest_after_expand(STAGE1, STAGE2)
        self.assertTrue(rest.startswith("place near the gate"), rest)
        self.assertNotIn("Good morning", rest)

    def test_whole_word_not_said_twice(self):
        rest = rest_after_expand("Esi: one two three four five six seven… Read more", "one two three four five six seven eight nine")
        self.assertEqual(rest, "eight nine")

    def test_unrelated_text_is_read_whole(self):
        self.assertEqual(rest_after_expand("Esi: alpha beta gamma delta… Read more", "totally different words here now"),
                         "totally different words here now")


class ObjectCharacter(unittest.TestCase):
    def test_never_spoken(self):
        self.assertNotIn("object", clean_for_speech("Hello \ufffc friends \ufffc\ufffc").lower())


if __name__ == "__main__":
    unittest.main()


class ButtonNamesInTheText(unittest.TestCase):
    """Owner, 27 December 08:08: newer WhatsApp puts its buttons' names after the time; the rest of a three-step
    message was never read, and "Context menu for message from ..." was read out."""

    CUT = ('Jopafada: Note THE SHRINE IN THE BACKYARD my story. He walked into the yard and said. "... Read more '
           '08:01 Context menu for message from Jopafada React')

    def test_read_more_still_recognised(self):
        from kasa_sr.apps.chat_rows import has_read_more
        self.assertTrue(has_read_more(self.CUT))

    def test_button_names_never_spoken(self):
        from kasa_sr.apps.chat_rows import tidy_row_for_speech
        said = tidy_row_for_speech("Hello there my friend 08:01 Context menu for message from Ama React")
        self.assertEqual(said, "Hello there my friend 08:01")
        self.assertEqual(tidy_row_for_speech("Please react"), "Please react")  # a real word is kept

    def test_next_stage_reads_on(self):
        more = self.CUT.replace(' "... Read more', '" Then the night came and the shrine began to glow brightly.')
        self.assertTrue(rest_after_expand(self.CUT, more).startswith("Then the night came"))
