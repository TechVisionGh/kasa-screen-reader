"""The user guide lists every Kasa key with a short note (members asked for a guide that explains each key)."""
import re
import unittest
from pathlib import Path

from kasa_sr.core.input_manager import InputManager

GUIDE = Path(__file__).resolve().parents[1] / "docs" / "USER_GUIDE_AND_KEYMAP.md"
SPOKEN = {".": "Period", ",": "Comma", "PageUp": "Page Up", "PageDown": "Page Down", "Up": "Up Arrow", "Down": "Down Arrow",
          "Left": "Left Arrow", "Right": "Right Arrow"}


def written(gesture: str) -> str:
    parts = gesture.split("+")
    return "+".join(SPOKEN.get(p, p) for p in parts)


class TestUserGuide(unittest.TestCase):
    def test_every_kasa_key_is_in_the_guide(self):
        text = GUIDE.read_text(encoding="utf-8")
        cells = set()
        for line in text.splitlines():
            if line.startswith("| "):
                first = line.split("|")[1].strip()
                cells.update(c.strip() for c in re.split(r",\s*", first))
        missing = [b.gesture for b in InputManager().bindings.values()
                   if b.gesture not in ("Control", "Shift") and written(b.gesture) not in cells]
        self.assertEqual(missing, [], "add these keys to the guide, each with a short note")

    def test_every_key_row_has_a_note(self):
        for line in GUIDE.read_text(encoding="utf-8").splitlines():
            if line.startswith("| ") and not line.startswith("| ---"):
                cells = [c.strip() for c in line.strip().strip("|").split("|")]
                self.assertEqual(len(cells), 2, line)
                self.assertTrue(cells[1], line)


if __name__ == "__main__":
    unittest.main()
