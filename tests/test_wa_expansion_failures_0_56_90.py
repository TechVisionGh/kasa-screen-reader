"""Second senior review, item 4: the expansion state machine's failure cases."""
import unittest

from kasa_sr.apps import wa_expansion as wx

BEFORE = "Ama: The meeting moved to Friday and everyone must bring… Read more 10:42"
AFTER = "Ama: The meeting moved to Friday and everyone must bring the reports, the budget and the plan. 10:42"


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class Failures(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.c = wx.ExpansionController(clock=self.clock)

    def test_control_disappears_without_new_content(self):
        self.c.begin("k", BEFORE)
        self.assertEqual(self.c.result("k", BEFORE, BEFORE.replace(" Read more", ""), False), wx.FAILED)
        self.assertFalse(self.c.is_complete("k"))

    def test_rebuilt_before_the_text_arrives(self):
        self.c.begin("k", BEFORE)
        self.assertEqual(self.c.result("k", BEFORE, None, True), wx.FAILED)

    def test_stale_content_is_not_an_expansion(self):
        before = ("Ama: The meeting moved to Friday and everyone must bring the reports, the budget and the "
                  "seating plan for the guests… Read more 10:42")
        self.c.begin("k", before)
        other = ("Kofi: Something completely different about the football match on Saturday evening at the "
                 "stadium with all our friends and family members, and then dinner at the new place in town afterwards. 11:05")
        self.assertEqual(self.c.result("k", before, other, False), wx.GONE)
        self.assertFalse(self.c.is_complete("k"))

    def test_expanded_visually_but_not_in_uia(self):
        self.c.begin("k", BEFORE)
        self.assertEqual(self.c.result("k", BEFORE, BEFORE, True), wx.FAILED)

    def test_conversation_change_while_pending(self):
        self.c.begin("k", BEFORE)
        self.c.cancel_all()
        self.assertEqual(self.c.state("k"), wx.COLLAPSED)
        self.assertTrue(self.c.begin("k", BEFORE))

    def test_identical_messages_have_separate_requests(self):
        self.assertTrue(self.c.begin("chat|fp|before-a|", BEFORE))
        self.assertTrue(self.c.begin("chat|fp|before-b|", BEFORE))
        self.assertFalse(self.c.begin("chat|fp|before-a|", BEFORE))  # no duplicate press while pending

    def test_request_expiry(self):
        self.c.begin("k", BEFORE)
        self.clock.t = wx.PENDING_LIMIT_S + 1
        self.assertEqual(self.c.state("k"), wx.FAILED)

    def test_arrow_during_expansion_drops_not_fails(self):
        self.c.begin("k", BEFORE)
        self.c.waiting("k")
        self.c.cancel("k")
        self.assertEqual(self.c.state("k"), wx.COLLAPSED)

    def test_no_endless_attempts(self):
        for _ in range(wx.MAX_ATTEMPTS):
            self.assertTrue(self.c.begin("k", BEFORE))
            self.c.result("k", BEFORE, None, True)
        self.assertFalse(self.c.begin("k", BEFORE))
        self.clock.t = wx.ATTEMPT_WINDOW_S + 1
        self.assertTrue(self.c.begin("k", BEFORE))

    def test_success_needs_proof(self):
        self.c.begin("k", BEFORE)
        self.assertEqual(self.c.result("k", BEFORE, AFTER, False), wx.EXPANDED)
        self.assertTrue(self.c.is_complete("k"))


if __name__ == "__main__":
    unittest.main()


class LabelStartsDifferentlyWhenOpened(unittest.TestCase):
    """Owner, 27 December 01:25: a real expansion was thrown away as stale."""

    def test_opened_label_with_another_start_is_still_this_message(self):
        c = wx.ExpansionController(clock=Clock())
        before = "Message from Ama. The meeting moved to Friday and everyone must bring… Read more 10:42"
        after = ("Ama: The meeting moved to Friday and everyone must bring the reports, the budget and the plan "
                 "for next year. 10:42 Delivered")
        c.begin("k", before)
        self.assertEqual(c.result("k", before, after, False), wx.EXPANDED)
