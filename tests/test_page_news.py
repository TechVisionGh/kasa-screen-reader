"""15 December: a generated API key appeared silently above the button and was found only with Up Arrow."""
import unittest

from kasa_sr.reading.browse_buffer import BrowseItem
from kasa_sr.reading.page_news import new_items, news_speech


def page(*pairs):
    return [BrowseItem(kind, name) for kind, name in pairs]


class TestPageNews(unittest.TestCase):
    def test_a_message_and_key_that_appear_are_found_in_order(self):
        before = page(("heading", "API Keys"), ("edit", "Key name"), ("button", "Generate key"))
        after = page(("heading", "API Keys"), ("text", "API key created. Copy it now."),
                     ("text", "pk_live_123"), ("button", "Copy"), ("edit", "Key name"), ("button", "Generate key"))
        fresh = new_items(before, after)
        self.assertEqual(fresh, [1, 2, 3])
        said = news_speech([after[i] for i in fresh])
        self.assertTrue(said.startswith("API key created. Copy it now."))
        self.assertIn("Copy button", said)

    def test_nothing_new_says_nothing(self):
        before = page(("heading", "A"), ("button", "Save"))
        self.assertEqual(new_items(before, page(("heading", "A"), ("button", "Save"))), [])

    def test_a_whole_new_page_is_not_read_as_news(self):
        before = page(*[("text", f"old {n}") for n in range(30)])
        after = page(*[("text", f"new {n}") for n in range(30)])
        self.assertEqual(new_items(before, after), [])

    def test_a_second_copy_of_the_same_item_counts_as_new(self):
        before = page(("button", "Copy"))
        self.assertEqual(new_items(before, page(("button", "Copy"), ("button", "Copy"))), [1])

    def test_passwords_are_not_read_out(self):
        secret = BrowseItem("edit", "Password", protected=True)
        self.assertEqual(news_speech([secret, BrowseItem("text", "Saved")]), "Saved")


if __name__ == "__main__":
    unittest.main()
