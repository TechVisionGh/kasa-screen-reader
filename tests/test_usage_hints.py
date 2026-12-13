import unittest

from kasa_sr.core.models import Role, State
from kasa_sr.core.usage_hints import hint


class TestUsageHints(unittest.TestCase):
    def test_files(self):
        self.assertTrue(hint(Role.LIST_ITEM, "explorer", "Holiday.jpg").startswith("Press Enter to view the picture"))
        self.assertTrue(hint(Role.LIST_ITEM, "explorer", "Report.docx, 2 MB").startswith(
            "Press Enter to open the document"))
        self.assertTrue(hint(Role.LIST_ITEM, "explorer", "Music").startswith("Press Enter to open."))

    def test_whatsapp_chat(self):
        self.assertEqual(hint(Role.LIST_ITEM, "WhatsApp.Root", "Family group"), "Press Enter to open.")

    def test_controls(self):
        self.assertEqual(hint(Role.CHECKBOX), "Press Space to check or uncheck.")
        self.assertEqual(hint(Role.TREE_ITEM, states=State.COLLAPSED), "Press Right arrow to expand, Enter to open.")
        self.assertEqual(hint(Role.EDIT, browse_mode=True), "Press Enter to start typing.")
        self.assertIsNone(hint(Role.EDIT))  # already typing: nothing to explain
        self.assertIsNone(hint(Role.LIST_ITEM, "notepad", "x"))  # ordinary lists say nothing extra

    def test_video_player(self):
        self.assertIn("describes the scene", hint(Role.WINDOW, "vlc", "VLC media player"))

    def test_viewer(self):
        self.assertEqual(hint(Role.IMAGE, "Microsoft.Photos.exe"), "Press F11 for full screen, Escape to leave it.")


if __name__ == "__main__":
    unittest.main()
