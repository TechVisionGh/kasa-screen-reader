import unittest

from kasa_sr.core.dialog_focus import box_intro, outside_box


class TestDialogFocus(unittest.TestCase):
    def test_desktop_is_outside_the_box(self):
        self.assertTrue(outside_box("Kasa report", "Program Manager", "explorer"))
        self.assertTrue(outside_box("Kasa report", "", "explorer"))

    def test_the_box_itself_is_read(self):
        self.assertFalse(outside_box("Kasa report", "Kasa report", "powershell"))
        self.assertFalse(outside_box("Kasa report", "", "powershell"))

    def test_no_box_open(self):
        self.assertFalse(outside_box("", "Program Manager", "explorer"))

    def test_intro(self):
        self.assertEqual(box_intro("Kasa", "Send it?", ["Yes", "No"]),
                         "Kasa dialog. Send it? 2 choices. Up and down arrows to choose, Enter to confirm, "
                         "Escape to cancel.")


if __name__ == "__main__":
    unittest.main()
