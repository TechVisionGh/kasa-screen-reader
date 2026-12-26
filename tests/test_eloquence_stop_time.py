"""0.56.89: the Eloquence helper's "D stop" (sent after eciStop and waveOutReset) times a stop."""
import inspect
import unittest

from kasa_sr.speech import eloquence


class StopIsTimed(unittest.TestCase):
    def test_stop_time_read_from_the_helper(self):
        src = inspect.getsource(eloquence)
        self.assertIn('Say("D stop")', eloquence.HOST_SCRIPT)
        self.assertIn('line == "D stop"', src)
        self.assertIn("cancel_done(", src)


if __name__ == "__main__":
    unittest.main()
