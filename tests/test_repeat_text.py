import unittest

from kasa_sr.reading.repeat_text import inside, norm, repeats_container, same_as_before

LINK = (100, 10, 80, 20)


class RepeatTextTests(unittest.TestCase):
    def test_same_words_with_small_differences(self):
        # 20 December: "Home, Home" on websites
        self.assertTrue(repeats_container("Home ", "Home"))
        self.assertTrue(repeats_container("HOME.", "Home"))
        self.assertTrue(repeats_container("Shop  now", "Shop now"))

    def test_piece_of_a_link_inside_it(self):
        self.assertTrue(repeats_container("page", "Home page", (140, 12, 30, 16), LINK))
        self.assertFalse(repeats_container("page", "Home page", (300, 50, 30, 16), LINK))  # elsewhere: read it

    def test_piece_of_a_heading(self):
        self.assertTrue(repeats_container("lowest prices", "Buy data at the lowest prices in Ghana", heading=True))

    def test_different_text_is_read(self):
        self.assertFalse(repeats_container("Contact us", "Home"))
        self.assertFalse(repeats_container("Home", ""))

    def test_same_words_same_place(self):
        self.assertTrue(same_as_before("Browse", (10, 10, 50, 20), "browse", (10, 10, 50, 20)))
        self.assertFalse(same_as_before("Browse", (10, 200, 50, 20), "Browse", (10, 10, 50, 20)))

    def test_helpers(self):
        self.assertEqual(norm(" Home\u00a0– Page! "), "home page")
        self.assertTrue(inside((1, 1, 5, 5), (0, 0, 10, 10)))
        self.assertFalse(inside(None, (0, 0, 10, 10)))


if __name__ == "__main__":
    unittest.main()
