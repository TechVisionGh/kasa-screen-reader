"""0.56.88, senior review Batch 2 (WhatsApp accuracy): the expansion controller, verified boundaries, and no
stale operation after the user moved on. The live parts need the owner's WhatsApp; these are their rules."""
import inspect
import unittest

from kasa_sr.apps.wa_expansion import (COLLAPSED, EXPANDED, FAILED, FAILED_WORDS, GONE, REQUESTED, UNKNOWN, WAITING,
                                       ExpansionController)
from kasa_sr.platform_win import runtime

LONG = "Ama: " + "a long story about the trip " * 30


class Clock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


class Expansion(unittest.TestCase):
    def test_expanded_needs_proof(self):
        c = ExpansionController()
        self.assertEqual(c.state("m1"), UNKNOWN)
        self.assertTrue(c.begin("m1", LONG[:300] + "… Read more"))
        c.waiting("m1")
        self.assertEqual(c.state("m1"), WAITING)
        self.assertEqual(c.result("m1", LONG[:300], LONG, still_has_read_more=False), EXPANDED)
        self.assertTrue(c.is_complete("m1"))

    def test_pressed_but_no_new_text_is_failed_not_expanded(self):
        c = ExpansionController()
        c.begin("m1", LONG[:300])
        self.assertEqual(c.result("m1", LONG[:300], LONG[:300], still_has_read_more=True), FAILED)
        self.assertFalse(c.is_complete("m1"))
        self.assertEqual(FAILED_WORDS, "Message is partially displayed. Unable to expand.")

    def test_stage_with_more_to_come_is_not_complete(self):
        c = ExpansionController()
        c.begin("m1", LONG[:300])
        self.assertEqual(c.result("m1", LONG[:300], LONG[:600], still_has_read_more=True), COLLAPSED)
        self.assertFalse(c.is_complete("m1"))
        self.assertTrue(c.begin("m1", LONG[:600]))  # the next stage may be opened

    def test_no_duplicate_press_while_pending_and_pending_expires(self):
        clock = Clock()
        c = ExpansionController(clock=clock)
        self.assertTrue(c.begin("m1", LONG))
        self.assertEqual(c.state("m1"), REQUESTED)
        self.assertFalse(c.begin("m1", LONG))  # zero duplicate expansions for one pending request
        clock.now += 9
        self.assertEqual(c.state("m1"), FAILED)  # WhatsApp never answered
        self.assertTrue(c.begin("m1", LONG))

    def test_gone(self):
        c = ExpansionController()
        c.begin("m1", LONG)
        c.gone("m1")
        self.assertEqual(c.state("m1"), GONE)


class Wiring(unittest.TestCase):
    def source(self, name):
        src = inspect.getsource(runtime)
        start = src.index(f"def {name}")
        return src[start:src.index("\n    def ", start + 10)]

    def test_expansion_uses_the_controller_and_says_failure(self):
        body = self.source("_expand_and_read_now")
        self.assertIn("controller.begin(key, short_label)", body)
        self.assertIn("FAILED_WORDS", body)
        self.assertIn("_wa_chat_generation", body)  # never refocus in another conversation

    def test_boundary_is_verified_before_it_is_said(self):
        src = inspect.getsource(runtime)
        at = src.index('text = "End of messages."')
        self.assertIn("_wa_verify_edge", src[at - 900:at])
        body = self.source("_wa_move_in_helper")
        self.assertIn('answer.get("reason") == "edge"', body)
        self.assertIn("boundary not verified", body)


if __name__ == "__main__":
    unittest.main()
