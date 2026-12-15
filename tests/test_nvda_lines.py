import unittest

from kasa_sr.reading.browse_buffer import BUTTON, HEADING, LINK, TEXT, BrowseBuffer, BrowseItem, group_lines


def item(kind, name, top, height=20, left=0, cell=None):
    it = BrowseItem(kind, name, rect=(left, top, 100, height))
    it.cell = cell
    return it


def page():
    items = [
        item(HEADING, "Getting started", 0, 30),
        item(TEXT, "Read the docs at", 40, left=0),
        item(LINK, "example.com", 40, left=130),
        item(TEXT, "for more.", 40, left=230),
        item(TEXT, "A second paragraph.", 80),
        item(BUTTON, "Ran command collapsed", 120),
        item(TEXT, "Last line", 160),
    ]
    items[0].level = 2
    group_lines(items, 100)
    return BrowseBuffer(items)


class TestNvdaLines(unittest.TestCase):
    def test_text_and_its_link_are_one_line(self):
        b = page()
        _, said = b.move(1)
        self.assertEqual(said, "Read the docs at example.com link for more.")
        _, said = b.move(1)
        self.assertEqual(said, "A second paragraph.")
        _, said = b.move(-1)
        self.assertEqual(said, "Read the docs at example.com link for more.")
        self.assertEqual(b.index, 1)  # at the start of the line

    def test_enter_on_the_line_follows_its_link(self):
        b = page()
        b.move(1)
        self.assertEqual(b.line_action_item().name, "example.com")

    def test_quick_keys_still_reach_the_link_alone(self):
        b = page()
        it, said = b.quick_nav("k")
        self.assertEqual(said, "example.com link")
        _, said = b.move(1)  # from the link, down is the next line
        self.assertEqual(said, "A second paragraph.")

    def test_buttons_headings_and_rows_apart_stay_lines_of_their_own(self):
        b = page()
        lines = b.say_all_from_here(10)
        self.assertEqual(lines, ["Getting started heading level 2", "Read the docs at example.com link for more.",
                                 "A second paragraph.", "Ran command collapsed button", "Last line"])

    def test_line_length_and_table_cells_are_respected(self):
        items = [item(TEXT, "x" * 60, 0), item(LINK, "y" * 50, 0), item(TEXT, "cell", 0, cell=(0, 0, 1))]
        group_lines(items, 100)
        self.assertEqual(len({i.line for i in items}), 3)

    def test_items_without_a_position_are_not_joined(self):
        items = [BrowseItem(TEXT, "one"), BrowseItem(LINK, "two")]
        group_lines(items, 100)
        self.assertNotEqual(items[0].line, items[1].line)

    def test_bottom_and_top(self):
        b = page()
        _, said = b.bottom()
        self.assertEqual(said, "Last line")
        self.assertEqual(b.move(1), (None, "Bottom."))
        b.index = 2
        _, said = b.top()
        self.assertEqual(said, "Getting started heading level 2")


class TestExpandStates(unittest.TestCase):
    def test_collapsed_button_speech(self):
        it = BrowseItem(BUTTON, "Ran command", states=["collapsed"])
        self.assertEqual(it.speech(), "Ran command button collapsed")
