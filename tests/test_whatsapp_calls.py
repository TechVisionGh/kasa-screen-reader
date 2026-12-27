import unittest

from kasa_sr.apps.chat_rows import call_words, row_message
from kasa_sr.apps.wa_actions import call_control_label


class TestWhatsAppCalls(unittest.TestCase):
    def test_unlabelled_chat_call_controls(self):
        self.assertEqual(call_control_label("", "btn_voice_call"), "Voice call")
        self.assertEqual(call_control_label("button", "VideoCallButton"), "Video call")
        self.assertEqual(call_control_label("Call", "start_video_call"), "Video call")
        self.assertEqual(call_control_label("icon", help_text="Start voice call"), "Voice call")
        self.assertEqual(call_control_label("", legacy_name="Call options"), "Call options")
        self.assertEqual(call_control_label("", "CallButton"), "Call")

    def test_call_labels_are_not_guessed_or_overwritten(self):
        self.assertEqual(call_control_label("End call", "VoiceCallButton"), "End call")
        self.assertEqual(call_control_label("Llamada de voz", "VoiceCallButton"), "Llamada de voz")
        for aid in ("voice-message", "call-history", "video-call-settings", "voice-call123"):
            self.assertEqual(call_control_label("", aid), "")

    def test_call_metadata_disagreement_and_state_changes(self):
        self.assertEqual(call_control_label("Call button", "StartGroupAudioCall"), "Group voice call")
        self.assertEqual(call_control_label("", "VoiceCallButton", "Group voice call"), "Group voice call")
        self.assertEqual(call_control_label("", "VideoCallButton", "Voice call"), "Call")
        self.assertEqual(call_control_label("", "VoiceCallButton", "End call"), "End call")
        self.assertEqual(call_control_label("", "VideoCallButton", legacy_name="Answer call"), "Answer call")

    def test_missed(self):
        self.assertEqual(call_words("Missed voice call", ["10:42 AM"]), ("Missed voice call, at 10:42 AM", True))

    def test_length(self):
        self.assertEqual(call_words("", ["Voice call", "1 min", "9:05"])[0], "Voice call, 1 minute, at 9:05")
        self.assertEqual(call_words("Outgoing video call, 12 minutes 3:15 PM"),
                         ("Outgoing video call, 12 minutes, at 3:15 PM", False))

    def test_no_answer(self):
        self.assertEqual(call_words("", ["Voice call", "No answer", "08:12"])[0], "Voice call, no answer, at 08:12")

    def test_row_with_no_text_but_a_call_is_spoken(self):
        msg = row_message("k", "", texts=["Missed voice call", "08:12"])
        self.assertEqual(msg.text, "Missed voice call, at 08:12")
        self.assertTrue(msg.incoming)

    def test_ordinary_message_untouched(self):
        self.assertIsNone(call_words("I will call you at 5"))
        self.assertIsNone(call_words("See you, 10:42"))
        self.assertIsNone(call_words("Please join the video call at 10:42"))


if __name__ == "__main__":
    unittest.main()
