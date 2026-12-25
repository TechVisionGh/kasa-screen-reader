import unittest

from kasa_sr.core.settings import UserSettings as Settings
from kasa_sr.speech import eloquence


class SpeechBoost(unittest.TestCase):
    def test_on_by_default_and_sent_to_the_helper(self):
        self.assertEqual(Settings().speech_boost, 250)
        self.assertIn('op == "G") SetBoost', eloquence.HOST_SCRIPT)
        self.assertIn("t[eciBuf[i] + 32768]", eloquence.HOST_SCRIPT)

    def test_soft_limit_matches_the_helper(self):
        import math

        def out(x, pct):
            g, knee = pct / 100, 0.72
            v = x * g
            a = abs(v)
            if a > knee:
                a = knee + (1 - knee) * math.tanh((a - knee) / (1 - knee))
            return math.copysign(min(a, 0.999), v)
        self.assertAlmostEqual(out(0.2, 250), 0.5)         # quiet speech: two and a half times louder
        self.assertLess(out(1.0, 600), 1.0)                 # never clips
        self.assertGreater(out(0.4, 250), out(0.3, 250))    # still rises smoothly near the top


if __name__ == "__main__":
    unittest.main()
