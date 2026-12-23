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


class ReadMoreCandidates(unittest.TestCase):
    """15 December: Read more never opened because WhatsApp reported most long messages without class names."""

    def test_long_message_without_classes_is_checked(self):
        from kasa_sr.apps.chat_rows import may_be_shortened
        self.assertTrue(may_be_shortened("", "region", "Kofi: " + "news " * 80))
        self.assertTrue(may_be_shortened("x1 focusable-list-item", "region", "x" * 300))
        self.assertTrue(may_be_shortened("", "region", "the long news is Read more 9:05 AM Delivered"))

    def test_short_or_other_items_are_left_alone(self):
        from kasa_sr.apps.chat_rows import may_be_shortened
        self.assertFalse(may_be_shortened("", "region", "Ama: ok 12:01"))
        self.assertFalse(may_be_shortened("", "button", "x" * 300))
        self.assertFalse(may_be_shortened("html-div", "region", "x" * 300))


class ReadMoreInRow(unittest.TestCase):
    """16 December: the focused bubble had no Read more inside; the button sits in the message row around it."""

    def _reader(self, tree, classes):
        from kasa_sr.platform_win.uia_adapter import UIAReader
        reader = UIAReader.__new__(UIAReader)

        class El:
            def __init__(self, name):
                self.name = name

            @property
            def CurrentName(self):
                return self.name

            @property
            def CurrentClassName(self):
                return classes.get(self.name, "")

        els = {}

        def el(name):
            return els.setdefault(name, El(name))

        parents = {c: p for p, kids in tree.items() for c in kids}

        class Walker:
            def GetFirstChildElement(self, e):
                kids = tree.get(e.name, [])
                return el(kids[0]) if kids else None

            def GetNextSiblingElement(self, e):
                p = parents.get(e.name)
                kids = tree.get(p, [])
                i = kids.index(e.name) + 1 if p else len(kids)
                return el(kids[i]) if i < len(kids) else None

            def GetParentElement(self, e):
                p = parents.get(e.name)
                return el(p) if p else None

            def GetLastChildElement(self, e):
                kids = tree.get(e.name, [])
                return el(kids[-1]) if kids else None

            def GetPreviousSiblingElement(self, e):
                p = parents.get(e.name)
                kids = tree.get(p, [])
                i = kids.index(e.name) - 1 if p else -1
                return el(kids[i]) if i >= 0 else None

        class Uia:
            ControlViewWalker = Walker()
            RawViewWalker = ControlViewWalker  # Read more is looked for in the raw view (20 December)

        reader._uia = Uia()
        return reader, el

    def test_button_found_in_the_surrounding_row(self):
        tree = {"list": ["row1", "row2"], "row1": ["bubble1", "Read more"], "bubble1": ["text"],
                "row2": ["bubble2", "Read more "]}
        reader, el = self._reader(tree, {"row1": "x focusable-list-item", "row2": "x focusable-list-item"})
        button, _ = reader._read_more_under(el("bubble1"))
        self.assertIsNone(button)
        row = reader.message_row_of(el("bubble1"))
        self.assertEqual(row.name, "row1")
        button, _ = reader._read_more_under(row)
        self.assertEqual(button.name, "Read more")  # this row's button, never the next message's


class ReadMoreAtTheEnd(ReadMoreInRow):
    """23 December: a 904-letter message had 234 parts before its Read more; searching from the start gave up."""

    def test_long_message_finds_the_button_at_the_end(self):
        spans = [f"span{i}" for i in range(600)]
        tree = {"row": ["bubble", "Read more"], "bubble": spans}
        reader, el = self._reader(tree, {"row": "x focusable-list-item"})
        button, seen = reader._read_more_under(el("row"))
        self.assertEqual(button.name, "Read more")
        self.assertLess(seen, 5)
