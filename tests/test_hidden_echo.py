"""Hidden fields (passwords, API keys): Kasa says star for each character and where you are, never what."""
import unittest

from kasa_sr.core.typing_echo import TypingEcho

VK_BACK, VK_LEFT, VK_RIGHT, VK_HOME, VK_END, VK_UP = 0x08, 0x25, 0x27, 0x24, 0x23, 0x26


class TestHiddenEcho(unittest.TestCase):
    def setUp(self):
        self.e = TypingEcho()
        self.e.reset()

    def test_star_per_character(self):
        for c in "AIza":
            self.assertEqual(self.e.on_char(c, protected=True).speak, "star")
        self.assertEqual(self.e.on_nav(VK_UP, protected=True).speak, "Hidden text, 4 characters typed")

    def test_moving_and_deleting(self):
        for c in "abc":
            self.e.on_char(c, protected=True)
        self.assertEqual(self.e.on_nav(VK_RIGHT, protected=True).speak, "End")
        self.assertEqual(self.e.on_nav(VK_LEFT, protected=True).speak, "star")
        self.assertEqual(self.e.on_nav(VK_HOME, protected=True).speak, "Start")
        self.assertEqual(self.e.on_nav(VK_BACK, protected=True).speak, "Start")
        self.assertEqual(self.e.on_nav(VK_END, protected=True).speak, "End")
        self.assertEqual(self.e.on_nav(VK_BACK, protected=True).speak, "star deleted")
        self.assertEqual(self.e.on_nav(VK_UP, protected=True).speak, "Hidden text, 2 characters typed")

    def test_pasted_length_from_kasa_box(self):
        self.e.secret_state(39, 39)
        self.assertEqual(self.e.on_nav(VK_UP, protected=True).speak, "Hidden text, 39 characters typed")

    def test_never_the_character(self):
        said = [self.e.on_char(c, protected=True).speak for c in "secret"]
        self.assertTrue(all(s == "star" for s in said))


if __name__ == "__main__":
    unittest.main()
