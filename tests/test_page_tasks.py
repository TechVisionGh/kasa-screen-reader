import unittest

from kasa_sr.reading import page_tasks as pt
from kasa_sr.reading.browse_buffer import BUTTON, CHECKBOX, EDIT, HEADING, LINK, LIST_ITEM, TEXT, BrowseItem
from kasa_sr.speech.assistant_commands import interpret_request, section_topic


def form():
    return [
        BrowseItem(HEADING, "Job application", level=1),
        BrowseItem(EDIT, "Full name", value="Ama Mensah", states=["required"]),
        BrowseItem(EDIT, "Email address", value="ama@", states=["required", "invalid"]),
        BrowseItem(TEXT, "Enter a valid email address."),
        BrowseItem(EDIT, "Phone number", value="", states=["required"]),
        BrowseItem(EDIT, "Password", protected=True, states=["required"]),
        BrowseItem(CHECKBOX, "I agree to the terms", states=["not checked"]),
        BrowseItem(BUTTON, "Upload CV"),
        BrowseItem(BUTTON, "Submit application"),
    ]


class TestPageTasks(unittest.TestCase):
    def test_what_the_form_needs(self):
        words, index = pt.form_needs(form())
        self.assertTrue(words.startswith("This form has 5 fields, 4 required."))
        self.assertIn("Email address, required, has an error", words)
        self.assertIn("Password, protected, required", words)
        self.assertEqual(index, 1)

    def test_what_stops_it_reads_the_page_error_and_moves_there(self):
        words, index = pt.form_problems(form())
        self.assertTrue(words.startswith("2 problems."))
        self.assertIn("Email address: Enter a valid email address.", words)
        self.assertIn("Phone number is required and empty", words)
        self.assertNotIn("Password", words)  # a protected field's content is never judged
        self.assertEqual(index, 2)

    def test_no_invented_problems(self):
        items = [BrowseItem(EDIT, "Name", value="Kofi", states=["required"]), BrowseItem(BUTTON, "Send")]
        words, index = pt.form_problems(items)
        self.assertIsNone(index)
        self.assertIn("I don't see a problem", words)

    def test_find_section_prefers_headings(self):
        items = [BrowseItem(LINK, "Register now"), BrowseItem(HEADING, "Registration", level=2)]
        self.assertEqual(pt.find_section(items, "registration")[1], 1)
        self.assertIsNone(pt.find_section(items, "payment")[1])

    def test_upload_and_latest_message(self):
        self.assertEqual(pt.find_upload(form())[1], 7)
        chat = [BrowseItem(LIST_ITEM, "Kofi: are you coming?"), BrowseItem(LIST_ITEM, "Ama: yes, at six"),
                BrowseItem(EDIT, "Type a message")]
        words, index = pt.latest_message(chat)
        self.assertEqual(index, 1)
        self.assertIn("yes, at six", words)

    def test_requests_are_understood(self):
        self.assertEqual(interpret_request("why won't this form submit"), "form_problems")
        self.assertEqual(interpret_request("what does this form need"), "form_needs")
        self.assertEqual(interpret_request("locate the upload button"), "find_upload")
        self.assertEqual(section_topic("Find the registration section on this website"), "registration")
        self.assertIsNone(section_topic("find my keys"))
