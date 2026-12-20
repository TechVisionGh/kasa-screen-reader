"""0.55.24: problems the owner reported on 20 December, each checked against NVDA and JAWS."""
import unittest

from kasa_sr.core import models
from kasa_sr.core.models import AccessibleNode, Role, State, is_spin_field
from kasa_sr.core.suggestions import SuggestionReader, autofill_to_say, is_start_search
from kasa_sr.reading.browse_buffer import LIST, LIST_ITEM, TEXT, BrowseBuffer, BrowseItem


def items(*specs):
    out = []
    for line, (kind, name, *rest) in enumerate(specs):
        it = BrowseItem(kind, name)
        it.line = line
        if rest:
            it.level = rest[0]
        out.append(it)
    return out


class WebListsLikeNvda(unittest.TestCase):
    """Arrowing through a web page said 'list item' on every line."""

    def test_list_items_are_read_as_text(self):
        self.assertEqual(BrowseItem(LIST_ITEM, "Home").speech(), "Home")

    def test_entering_a_list_says_how_many_items(self):
        self.assertEqual(BrowseItem(LIST, "", level=3).speech(), "list with 3 items")
        self.assertEqual(BrowseItem(LIST, "", level=1).speech(), "list with 1 item")
        self.assertEqual(BrowseItem(LIST, "").speech(), "list")  # count unknown

    def test_the_start_of_a_long_item_is_passed_over(self):
        buf = BrowseBuffer(items((TEXT, "Answers"), (LIST, "", 2), (LIST_ITEM, ""), (TEXT, "First line of a reply"),
                                 (LIST_ITEM, "Short one")))
        buf.index = 1
        _, said = buf.move(1)
        self.assertEqual(said, "First line of a reply")
        _, said = buf.move(-1)
        self.assertEqual(said, "list with 2 items")

    def test_jumping_to_a_long_item_reads_its_first_line(self):
        buf = BrowseBuffer(items((TEXT, "Top"), (LIST_ITEM, ""), (TEXT, "Reply text")))
        _, said = buf.quick_nav("i")
        self.assertEqual(said, "Reply text")


class NumberBoxes(unittest.TestCase):
    """An amount box (HTML number input) was treated as a slider."""

    def node(self, localized):
        return AccessibleNode(runtime_id=("t",), name="Amount", role=Role.SLIDER, app_name="chrome",
                              window_title="w", value="50", localized_role=localized)

    def test_a_number_box_is_a_spin_button(self):
        self.assertTrue(is_spin_field(self.node("spin button")))
        self.assertFalse(is_spin_field(self.node("slider")))
        self.assertFalse(is_spin_field(None))

    def test_it_is_called_spin_button(self):
        sep, models.SUMMARY_SEPARATOR = models.SUMMARY_SEPARATOR, ", "
        try:
            self.assertEqual(self.node("spin button").to_summary(focus=True), "Amount, spin button, 50")
            self.assertEqual(self.node("slider").to_summary(focus=True), "Amount, slider, 50")
        finally:
            models.SUMMARY_SEPARATOR = sep


class StartSearchAndAddressBar(unittest.TestCase):
    """Typing T in Start said nothing for This PC; address bar suggestions were silent."""

    def test_start_search_apps(self):
        for app in ("SearchHost", "SearchHost.exe", "searchapp", "SearchUI"):
            self.assertTrue(is_start_search(app), app)
        self.assertFalse(is_start_search("chrome"))

    def test_start_results_come_from_another_process(self):
        reader = SuggestionReader(clock=lambda: 0.0)
        args = dict(item_name="This PC, System", item_type=50007, item_pid=900, item_is_focus=False,
                    focus_role="edit", focus_pid=100, focus_name="Search box")
        self.assertIsNone(reader.to_say(**args))
        self.assertEqual(reader.to_say(**args, any_process=True), "This PC, System")

    def test_address_bar_fill_in_is_read(self):
        self.assertEqual(autofill_to_say("tube.com", True), "tube.com")
        self.assertEqual(autofill_to_say("", True), "")
        self.assertEqual(autofill_to_say("tube.com", False), "")  # not straight after a letter
        self.assertEqual(autofill_to_say("x" * 500, True), "")    # a whole document selected, not a fill in


class StartResultsPageNeverTakesOver(unittest.TestCase):
    def test_the_rule_matches_only_start_documents(self):
        doc = AccessibleNode(runtime_id=("d",), name="Search", role=Role.DOCUMENT, app_name="SearchHost",
                             window_title="Search")
        self.assertTrue(doc.role == Role.DOCUMENT and is_start_search(doc.app_name))
        page = AccessibleNode(runtime_id=("p",), name="News", role=Role.DOCUMENT, app_name="chrome",
                              window_title="News")
        self.assertFalse(is_start_search(page.app_name))


if __name__ == "__main__":
    unittest.main()
