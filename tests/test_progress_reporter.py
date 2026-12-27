import unittest

from kasa_sr.core.calm import ProgressReporter


class Clock:
    def __init__(self): self.t = 0.0
    def __call__(self): return self.t


class ProgressReporterTests(unittest.TestCase):
    def setUp(self):
        self.c = Clock()
        self.r = ProgressReporter(every_s=1.0, forget_s=10.0, clock=self.c)

    def test_off_when_both_disabled(self):
        self.assertEqual(self.r.update("b", "50%", beep=False, speak=False), [])

    def test_beep_only_throttles_to_one_a_second(self):
        self.assertEqual(self.r.update("b", "5%", beep=True, speak=False), [("beep", 0)])
        self.c.t = 0.5
        self.assertEqual(self.r.update("b", "15%", beep=True, speak=False), [])  # under a second
        self.c.t = 1.6
        self.assertEqual(self.r.update("b", "25%", beep=True, speak=False), [("beep", 2)])

    def test_speak_says_each_new_ten_percent(self):
        self.assertEqual(self.r.update("b", "10%", beep=False, speak=True), [("say", "10 percent")])
        self.c.t += 0.1
        self.assertEqual(self.r.update("b", "17%", beep=False, speak=True), [])  # same ten-percent band
        self.c.t += 0.1
        self.assertEqual(self.r.update("b", "20%", beep=False, speak=True), [("say", "20 percent")])

    def test_done_said_once_at_hundred(self):
        self.r.update("b", "90%", beep=False, speak=True)
        self.assertEqual(self.r.update("b", "100%", beep=False, speak=True), [("say", "100 percent. Done.")])
        self.assertEqual(self.r.update("b", "100%", beep=False, speak=True), [])

    def test_beep_only_plays_completion_tone_at_hundred(self):
        self.r.update("b", "50%", beep=True, speak=False)
        self.c.t = 5.0
        self.assertEqual(self.r.update("b", "100%", beep=True, speak=False), [("beep", 10)])
        self.assertEqual(self.r.update("b", "100%", beep=True, speak=False), [])

    def test_both_modes_beep_and_speak(self):
        out = self.r.update("b", "30%", beep=True, speak=True)
        self.assertIn(("say", "30 percent"), out)
        self.assertIn(("beep", 3), out)

    def test_bad_value_is_ignored(self):
        self.assertEqual(self.r.update("b", "loading", beep=True, speak=True), [])

    def test_a_new_job_after_a_quiet_gap_speaks_again(self):
        self.r.update("b", "100%", beep=False, speak=True)
        self.c.t = 30.0  # bar reused for a new install after a long quiet
        self.assertEqual(self.r.update("b", "10%", beep=False, speak=True), [("say", "10 percent")])
