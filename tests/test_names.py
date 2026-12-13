import unittest

from kasa_sr.core.names import fallback_name, humanize_id


class TestNames(unittest.TestCase):
    def test_tooltip_first(self):
        self.assertEqual(fallback_name("Save (Ctrl+S)", "x", "y"), "Save (Ctrl+S)")

    def test_automation_ids(self):
        self.assertEqual(humanize_id("FileSaveAs"), "File save as")
        self.assertEqual(humanize_id("btn_send_message"), "Send message")
        self.assertEqual(humanize_id("12345678"), "")
        self.assertEqual(humanize_id("{3F2504E0-4F89}"), "")
        self.assertEqual(fallback_name("", "", ""), "")


if __name__ == "__main__":
    unittest.main()
