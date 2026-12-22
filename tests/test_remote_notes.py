"""Remote help notes: a helper's spoken note reaches the student, and only as words."""
import json
import unittest

from kasa_sr.remote.session import MAX_NOTE, note_message, parse


class Notes(unittest.TestCase):
    def test_round_trip(self):
        self.assertEqual(parse(note_message("Now press   Tab twice")), {"t": "note", "text": "Now press Tab twice"})

    def test_limits_and_junk(self):
        self.assertEqual(len(parse(note_message("a" * 2000))["text"]), MAX_NOTE)
        self.assertEqual(parse(json.dumps({"t": "note", "text": "   "})), {})
        self.assertEqual(parse(json.dumps({"t": "note", "text": 5})), {})
        self.assertEqual(parse(json.dumps({"t": "run", "cmd": "format c:"})), {})


if __name__ == "__main__":
    unittest.main()
