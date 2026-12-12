"""Browser tab keys, and pictures inside document lines (Word and other editors)."""
import unittest

from kasa_sr.core.browser_tabs import classify, is_browser, tab_names, tab_title
from kasa_sr.reading.embedded import has_objects, merge


class TestBrowserTabs(unittest.TestCase):
    def test_keys(self):
        self.assertEqual(classify(0x54, {"Ctrl"}), ("new tab", True))
        self.assertEqual(classify(0x54, {"Ctrl", "Shift"}), ("tab reopened", False))
        self.assertEqual(classify(0x44, {"Alt"}), ("address", True))
        self.assertEqual(classify(0x33, {"Ctrl"}), ("tab", False))
        self.assertIsNone(classify(0x54, set()))  # plain T is still a browse mode key

    def test_browsers_and_titles(self):
        self.assertTrue(is_browser("chrome"))
        self.assertTrue(is_browser("msedge.exe"))
        self.assertFalse(is_browser("WhatsApp.Root"))
        self.assertEqual(tab_title("Inbox (3) - Gmail - Google Chrome"), "Inbox (3) - Gmail")
        self.assertEqual(tab_title("New Tab - Google Chrome - Benjamin"), "New Tab")
        self.assertEqual(tab_title("BBC - Microsoft Edge"), "BBC")
        self.assertEqual(tab_names(["YouTube - Audio playing", "", "Gmail"]), ["YouTube", "Gmail"])


class TestDocumentPictures(unittest.TestCase):
    def test_picture_line_is_not_blank(self):
        self.assertEqual(merge("￼\r", [("A dog on a beach", "graphic")]), "graphic, A dog on a beach\r")
        self.assertEqual(merge("\x01\r", []), "graphic\r")  # Word's picture character, no label

    def test_text_boxes_and_floating_pictures(self):
        self.assertEqual(merge("Title\r", [("Logo", "graphic")]), "Title, graphic, Logo\r")
        self.assertEqual(merge("\r", [("Total sales 2026", "text box")]), "text box, Total sales 2026\r")

    def test_plain_text_unchanged(self):
        self.assertFalse(has_objects("plain words"))
        self.assertEqual(merge("plain\r", []), "plain\r")


if __name__ == "__main__":
    unittest.main()


class TestNotificationHosts(unittest.TestCase):
    def test_windows_notification_programs(self):
        from kasa_sr.core.calm import TOAST_HOSTS
        self.assertIn("shellexperiencehost", TOAST_HOSTS)
        self.assertNotIn("chrome", TOAST_HOSTS)
