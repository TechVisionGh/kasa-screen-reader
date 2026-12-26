"""Read more, batch 1 of the stability directive: the full message from the page's text provider, Read more in
other languages, and no second press on a message already opened."""
import types
import unittest

from kasa_sr.apps.chat_rows import is_read_more_button
from kasa_sr.platform_win.uia_adapter import UIAReader

START = "CHAPTER FIVE. She tried several times. Nothing. " * 70            # what the message's name holds
REST = " Then one month. Chike was nowhere to be reached. Amaka became restless. " * 30


def reader(provider: str, inner: str = "", button=None):
    r = UIAReader.__new__(UIAReader)
    r.last_read_more = ""
    r._read_more_under = lambda top: (button, 33)
    r.message_row_of = lambda row: None
    r._read_more_beside = lambda row: (None, 0)
    r.descendant_text = lambda row: inner
    r.element_text = lambda row: inner
    r.provider_text = lambda row: provider
    r.runtime_key = staticmethod(lambda el: "msg-1")
    r._press_read_more = lambda b, guard: True
    return r


class ProviderText(unittest.TestCase):
    def test_a_message_longer_than_its_name_is_read_from_the_page(self):
        row = types.SimpleNamespace(CurrentName=START)
        r = reader(provider=START + REST, inner=START)
        full = r.expand_read_more(row, press=True, timeout=0.05)
        self.assertEqual(full, START + REST)
        self.assertIn("text provider", r.last_read_more)

    def test_a_complete_message_is_left_alone(self):
        row = types.SimpleNamespace(CurrentName=START)
        r = reader(provider=START, inner=START)
        self.assertIsNone(r.expand_read_more(row, press=True, timeout=0.05))
        self.assertIn("no Read more button", r.last_read_more)

    def test_an_opened_message_is_never_pressed_again(self):
        row = types.SimpleNamespace(CurrentName=START)
        pressed = []
        r = reader(provider=START + REST, inner=START, button=object())
        r._press_read_more = lambda b, guard: pressed.append(b) or True
        r._opened_messages = {"msg-1": len(START)}
        r.expand_read_more(row, press=True, timeout=0.05)
        self.assertEqual(pressed, [])


class Words(unittest.TestCase):
    def test_read_more_in_other_words_and_languages(self):
        for name in ("Read more", "…Read more", "See more", "Show more…", "Voir plus", "Lire la suite", "Leer más",
                     "Ver mais"[:0] + "Ler mais", "Mehr anzeigen", "Weiterlesen"):
            self.assertTrue(is_read_more_button(name), name)
        for name in ("Read", "more", "Reply", "Show more options for this message"):
            self.assertFalse(is_read_more_button(name), name)


if __name__ == "__main__":
    unittest.main()


class Stages(unittest.TestCase):
    def test_read_more_is_opened_until_the_message_stops_growing(self):
        stages = iter([START + REST, START + REST + REST, None])
        r = reader(provider="")
        calls = []
        r.expand_read_more = lambda row, press=True, guard=None, timeout=1.5: calls.append(1) or next(stages)
        row = types.SimpleNamespace(CurrentName=START)
        self.assertEqual(r.expand_fully(row), START + REST + REST)
        self.assertEqual(len(calls), 3)
