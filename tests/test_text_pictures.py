import unittest

from kasa_sr.enterprise.office_com import local_path_for
from kasa_sr.vision_comm.text_pictures import is_text_picture, page_text


class TestTextPictures(unittest.TestCase):
    def test_scanned_page_is_text(self):
        lines = ["MICHIGAN CITY, IN. 46360", "Copyright 1999 - DPCI, All Rights Reserved.", "FIFTY"]
        self.assertTrue(is_text_picture(lines))
        self.assertEqual(page_text(lines), "Text in picture: MICHIGAN CITY, IN. 46360. Copyright 1999 - DPCI, "
                                           "All Rights Reserved. FIFTY")

    def test_photo_with_a_word_or_two_is_not(self):
        self.assertFalse(is_text_picture(["SALE"]))
        self.assertFalse(is_text_picture(["", "|| ::"]))

    def test_onedrive_address_becomes_local_file(self):
        import os
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "Books"))
            f = os.path.join(d, "Books", "Moses (1).pdf")
            open(f, "w").close()
            url = "https://d.docs.live.net/abc123/Books/Moses%20(1).pdf"
            self.assertEqual(local_path_for(url, {"OneDrive": d}), f)
            self.assertEqual(local_path_for("C:\\x\\a.pdf", {}), "C:\\x\\a.pdf")
            self.assertEqual(local_path_for("https://example.com/a.pdf", {"OneDrive": d}), "")


if __name__ == "__main__":
    unittest.main()
