"""Third senior review: a logical message buffer, letter-level verification, glued lines."""
import unittest

from kasa_sr.apps.chat_rows import rest_after_expand
from kasa_sr.apps.wa_buffer import END, MORE, TOP, MessageBuffer
from kasa_sr.apps.wa_expansion import verify_expansion

TEXT = "Good morning all.\nThe meeting is on Friday. Bring the reports.\n\nLunch is at one. Parking is free."


class Buffer(unittest.TestCase):
    def test_lines_words_chars(self):
        b = MessageBuffer(TEXT)
        self.assertEqual(b.current("line"), "Good morning all.")
        self.assertEqual(b.move("line", 1), ("The meeting is on Friday. Bring the reports.", True))
        self.assertEqual(b.move("word", 1), ("meeting", True))
        self.assertEqual(b.move("char", 1), ("e", True))
        self.assertEqual(b.move("char", -1), ("m", True))

    def test_boundaries_only_past_the_edge(self):
        b = MessageBuffer(TEXT)
        self.assertEqual(b.move("line", -1), (TOP, False))
        b.edge(True)
        self.assertEqual(b.move("word", 1), (END, False))
        cut = MessageBuffer("Start of a long message that is cut", complete=False)
        cut.edge(True)
        self.assertEqual(cut.move("char", 1), (MORE, False))  # never "End of message" behind Read more

    def test_sentences_are_lines_when_there_are_no_breaks(self):
        b = MessageBuffer("One here. Two here! Three here?")
        self.assertEqual([b.current("line"), b.move("line", 1)[0], b.move("line", 1)[0]],
                         ["One here.", "Two here!", "Three here?"])

    def test_paragraphs(self):
        b = MessageBuffer(TEXT)
        self.assertEqual(b.move("paragraph", 1), ("Lunch is at one. Parking is free.", True))

    def test_place_kept_when_read_more_brings_more(self):
        b = MessageBuffer("Start of a long message that is cut", complete=False)
        b.move("word", 1)
        b.move("word", 1)
        grown = b.grown("Start of a long message that is cut short here and goes on.", True)
        self.assertEqual(grown.current("word"), "a")


LONG = ("Ama: The committee met yesterday and agreed the budget for next year, including the new hall roof and "
        "the repairs to the kitchen, which everyone said were overdue… Read more 10:42")


class Verification(unittest.TestCase):
    def test_glued_lines_still_match(self):
        opened = LONG.replace("… Read more", " and will start in March.").replace("year, including", "year,including") \
            .replace("roof and", "roofand")
        self.assertEqual(verify_expansion(LONG, opened), "same")

    def test_other_message(self):
        self.assertEqual(verify_expansion(LONG, "Kofi: football on Saturday evening at the stadium with friends, "
                                                "bring water and snacks for everyone please. 11:05"), "other")

    def test_repeated_words_do_not_fake_a_match(self):
        self.assertNotEqual(verify_expansion(LONG, "the the the and and and budget budget roof roof " * 5), "same")

    def test_rest_found_when_words_are_glued(self):
        short = LONG
        full = ("The committee met yesterday and agreed the budget for next year,including the new hall roofand "
                "the repairs to the kitchen, which everyone said were overdue and will start in March. 10:42")
        rest = rest_after_expand(short, full)
        self.assertTrue(rest.startswith("overdue and will start") or rest.startswith("and will start"), rest)


if __name__ == "__main__":
    unittest.main()
