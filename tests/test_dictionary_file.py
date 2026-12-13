import tempfile
import unittest
from pathlib import Path

from kasa_sr.speech.dictionary_file import read_entries, teach


class TestDictionaryFile(unittest.TestCase):
    def test_teach_and_replace(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "speech-dictionary.txt"
            self.assertTrue(teach(p, "Nsawam", "Nsahwahm"))
            self.assertTrue(teach(p, "Akwapim", "Ahkwahpim"))
            self.assertTrue(teach(p, "nsawam", "Insahwam"))  # taught again: one line, the new sound
            self.assertEqual(read_entries(p), {"Akwapim": "Ahkwahpim", "nsawam": "Insahwam"})
            self.assertTrue(p.read_text(encoding="utf-8").startswith("# Kasa speech dictionary"))

    def test_empty_or_odd(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.txt"
            self.assertFalse(teach(p, "  ", "x"))
            self.assertTrue(teach(p, "a=b", "c#d"))
            self.assertEqual(read_entries(p), {"a b": "c d"})


if __name__ == "__main__":
    unittest.main()
