import json
import tempfile
import unittest
from pathlib import Path

from kasa_sr.speech.twi_words import Learner, TwiWords, parse_answer


class Dictionary(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "twi_words.json"

    def tearDown(self):
        self.dir.cleanup()

    def test_my_words_are_used_and_kept(self):
        w = TwiWords(self.path)
        w.set_word("Desktop", "dɛskitɔp")
        self.assertEqual(w.apply("Desktop. Recycle Bin."), "dɛskitɔp. Recycle Bin.")
        self.assertEqual(TwiWords(self.path).apply("open desktop"), "open dɛskitɔp")  # saved to disk

    def test_learning_never_overwrites_mine(self):
        w = TwiWords(self.path)
        w.set_word("computer", "kɔmputa")
        w.learn({"computer": "something else", "google": "Gugu", "nyame": "nyame"})
        self.assertEqual(w.entries()["computer"], "kɔmputa")
        self.assertEqual(w.entries()["google"], "Gugu")
        self.assertIn("nyame", w.checked)
        self.assertNotIn("google", w.unknown("Google search"))

    def test_unknown_skips_twi_and_short_words(self):
        w = TwiWords(self.path)
        self.assertEqual(w.unknown("Mepa wo kyɛw, open the Recycle Bin"), ["open", "the", "recycle", "bin"])

    def test_parse_answer_only_asked_words(self):
        reply = 'Sure: {"desktop": "dɛskitɔp", "extra": "x"}'
        self.assertEqual(parse_answer(reply, ["desktop"]), {"desktop": "dɛskitɔp"})
        self.assertEqual(parse_answer("no json here", ["a"]), {})

    def test_learner_asks_once_and_only_when_allowed(self):
        w = TwiWords(self.path)
        asked = []

        def ask(prompt):
            asked.append(prompt)
            return json.dumps({"desktop": "dɛskitɔp"})
        allowed = [False]
        learner = Learner(w, ask, lambda: allowed[0])
        learner.offer("Desktop")
        self.assertEqual(asked, [])
        allowed[0] = True
        learner.offer("Desktop")
        import time
        for _ in range(50):
            if w.entries().get("desktop"):
                break
            time.sleep(0.02)
        self.assertEqual(w.apply("Desktop"), "dɛskitɔp")
        learner.offer("Desktop")
        time.sleep(0.1)
        self.assertEqual(len(asked), 1)


if __name__ == "__main__":
    unittest.main()
