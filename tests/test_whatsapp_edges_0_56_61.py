import unittest

from kasa_sr.platform_win.runtime import _same_message_wrapper


class FalseEdges(unittest.TestCase):
    def test_the_box_around_the_same_message_is_not_the_top_of_the_chat(self):
        message = "Kofi: The meeting is moved to Friday at the usual place, please tell the others. " * 8
        self.assertTrue(_same_message_wrapper(message, message))
        self.assertTrue(_same_message_wrapper(message, message + " 21:04"))

    def test_the_real_message_list_still_counts(self):
        message = "Ama: see you soon. " * 20
        many = " ".join(f"Person {i}: a different message number {i}." * 6 for i in range(30))
        self.assertFalse(_same_message_wrapper(message, many))
        self.assertFalse(_same_message_wrapper("", many))


if __name__ == "__main__":
    unittest.main()
