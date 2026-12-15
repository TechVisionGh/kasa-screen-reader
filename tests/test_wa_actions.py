import unittest

from kasa_sr.apps.wa_actions import ANSWER, END, PLAY, REPLY, SEND, best_match, is_message_label, message_text


class TestWhatsAppActions(unittest.TestCase):
    def test_call_buttons(self):
        names = ["Video", "Decline", "Accept"]
        self.assertEqual(best_match(names, ANSWER), 2)
        self.assertEqual(best_match(names, END), 1)
        self.assertEqual(best_match(["Mute", "Camera", "End call"], END), 2)

    def test_dangerous_buttons_never_match(self):
        self.assertIsNone(best_match(["Leave group", "Exit group", "Join group", "End-to-end encrypted"], END))
        self.assertIsNone(best_match(["Leave group", "Join group"], ANSWER))

    def test_end_prefers_end_call_over_decline(self):
        self.assertEqual(best_match(["Decline", "End call"], END), 1)

    def test_voice_note_and_send(self):
        self.assertEqual(best_match(["Forward", "Play voice message", "0:12"], PLAY), 1)
        self.assertEqual(best_match(["Emoji", "Attach", "Send"], SEND), 2)

    def test_never_a_message(self):
        long = "Kofi: please play the song at the end of the service tomorrow evening at the hall, 10:42"
        self.assertIsNone(best_match([long], PLAY))

    def test_reply_menu(self):
        self.assertEqual(best_match(["React", "Reply", "Forward", "Copy"], REPLY), 1)

    def test_copy_text(self):
        label = "Ama: The meeting is at 5 in the main hall, bring the keyboard 10:42 AM For more options press Enter"
        self.assertTrue(is_message_label(label))
        self.assertEqual(message_text(label), "The meeting is at 5 in the main hall, bring the keyboard")

    def test_copy_keeps_message_colons_line_breaks_and_punctuation(self):
        label = "Ama Mensah: Subject: rehearsal.\nBe there by 5:30. 10:42 AM For more options, press Enter"
        self.assertEqual(message_text(label), "Subject: rehearsal.\nBe there by 5:30.")
        self.assertEqual(message_text("Subject: rehearsal."), "Subject: rehearsal.")
        self.assertEqual(message_text("Meeting: ends at 5:30"), "Meeting: ends at 5:30")
        self.assertEqual(message_text("You Thank you! 16:42 Delivered"), "Thank you!")


if __name__ == "__main__":
    unittest.main()


class TestQuotedReplyCopy(unittest.TestCase):
    def test_copying_a_reply_keeps_only_the_reply(self):
        from kasa_sr.apps.wa_actions import message_text
        self.assertEqual(message_text("https://www.vmix.com/ to quoted message from @TechVissionGh: drop that link please"),
                         "https://www.vmix.com/")
        self.assertEqual(message_text("Kofi: Yes I will come to quoted message from Ama: are you coming? 12:37 "
                                      "For more options, press Enter"), "Yes I will come")


class TestLinkNames(unittest.TestCase):
    def test_raw_addresses_and_hash_links(self):
        from kasa_sr.core.names import link_name
        self.assertEqual(link_name("https://www.facebook.com/vMixHD/"), "facebook.com vMixHD")
        self.assertEqual(link_name("https://blog.vmix.com/"), "blog.vmix.com")
        self.assertEqual(link_name("#"), "")
        self.assertEqual(link_name("Download"), "Download")
        self.assertEqual(link_name("Version 2.0"), "Version 2.0")
