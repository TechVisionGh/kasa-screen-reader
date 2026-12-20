import unittest

from kasa_sr.apps.wa_actions import opens_popup


class OpensPopupTests(unittest.TestCase):
    def test_menu_and_reaction_buttons(self):
        for name in ("React", "Context menu", "Menu", "More options", "Emoji"):
            self.assertTrue(opens_popup(name), name)

    def test_voice_note_and_close_buttons_never_search(self):
        # 20 December: after Play on a voice note Kasa searched all of WhatsApp for 5 s and read nothing
        for name in ("Play voice message", "Pause", "Download", "Close", "Cancel", "Send", "", "Playback speed"):
            self.assertFalse(opens_popup(name), name)


if __name__ == "__main__":
    unittest.main()
