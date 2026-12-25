import json
import unittest

from kasa_sr.remote import session


class WebHelp(unittest.TestCase):
    def test_link(self):
        self.assertEqual(session.help_link("1234567890"), "https://kasa.netwavesolution.net/remote/help/1234567890")

    def test_screen_message(self):
        data = json.loads(session.screen_message(b"\xff\xd8jpeg"))
        self.assertEqual(data["t"], "screen")
        self.assertEqual(session.screen_message(b""), "")
        self.assertEqual(session.screen_message(b"x" * 900000), "")  # too big for the relay

    def test_peer_says_who(self):
        self.assertEqual(session.parse('{"t":"peer","joined":true,"who":"viewer"}')["who"], "viewer")
        self.assertEqual(session.parse('{"t":"peer","joined":true,"who":"hacker"}')["who"], "")

    def test_relay_never_forwards_keys_from_a_viewer(self):
        src = open("relay/kasa-remote-worker.js", encoding="utf-8").read()
        self.assertIn('data.t !== "note"', src)


if __name__ == "__main__":
    unittest.main()
