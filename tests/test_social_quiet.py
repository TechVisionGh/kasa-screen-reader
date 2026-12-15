"""15 December: members asked for adverts to be left out on Facebook, Instagram, X, TikTok and Messenger, and
for WhatsApp's Read more to open every shortened message."""
import unittest

from kasa_sr.apps.chat_rows import has_read_more, without_read_more
from kasa_sr.reading.browse_buffer import BrowseItem, drop_sponsored, is_ad_label


def item(kind, name, rect):
    i = BrowseItem(kind, name)
    i.rect = rect
    return i


class TestSkipAdverts(unittest.TestCase):
    def test_sponsored_post_is_left_out_and_others_stay(self):
        items = [item("text", "Kofi shared a photo", (10, 10, 300, 20)),
                 item("link", "Sponsored", (10, 410, 80, 20)),
                 item("text", "Buy cheap shoes now", (10, 440, 300, 20)),
                 item("text", "Ama posted an update", (10, 810, 300, 20)),
                 item("text", "A line with no box", None)]
        posts = [(0, 0, 400, 380), (0, 400, 400, 380), (0, 800, 400, 380)]
        self.assertEqual(drop_sponsored(items, posts), 1)
        self.assertEqual([i.name for i in items], ["Kofi shared a photo", "Ama posted an update", "A line with no box"])

    def test_words_that_mark_adverts(self):
        for label in ("Sponsored", "Promoted", "Ad", "Paid partnership", " Sponsored · "):
            self.assertTrue(is_ad_label(label), label)
        for label in ("Add friend", "Advertising jobs in Accra", "Sponsored by my church, thank you"):
            self.assertFalse(is_ad_label(label), label)

    def test_no_posts_no_change(self):
        items = [item("text", "Sponsored", (0, 0, 10, 10))]
        self.assertEqual(drop_sponsored(items, []), 0)
        self.assertEqual(len(items), 1)


class TestReadMore(unittest.TestCase):
    def test_read_more_before_time_and_delivery_words(self):
        self.assertTrue(has_read_more("Kofi: the long news is … Read more 12:37 Read"))
        self.assertTrue(has_read_more("the long news is Read more 9:05 AM Delivered"))
        self.assertFalse(has_read_more("I will read more tomorrow, thanks 12:37"))
        self.assertEqual(without_read_more("long news … Read more 12:37 Delivered"), "long news 12:37 Delivered")


if __name__ == "__main__":
    unittest.main()
