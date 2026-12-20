"""Remote help: keys, messages checked before use, frames, and a session over a fake relay."""
import json
import threading
import unittest

from kasa_sr.remote import session as rs
from kasa_sr.remote.websocket import decode_frame, encode_frame


class Keys(unittest.TestCase):
    def test_key_shape(self):
        key = rs.new_key()
        self.assertEqual(len(key), 10)
        self.assertTrue(key.isdigit())
        self.assertEqual(rs.clean_key("482 913-507 1"), "4829135071")
        self.assertIsNone(rs.clean_key("12345"))
        self.assertEqual(rs.spoken_key("4829135071"), "482 913 507 1")


class Messages(unittest.TestCase):
    def test_only_expected_messages_are_used(self):
        self.assertEqual(rs.parse(rs.speak_message("Start button"))["text"], "Start button")
        self.assertEqual(rs.parse(rs.key_message(0x41, 30, True, False))["vk"], 0x41)
        self.assertEqual(rs.parse('{"t":"key","vk":999,"scan":1}'), {})
        self.assertEqual(rs.parse('{"t":"run","cmd":"format c:"}'), {})
        self.assertEqual(rs.parse("not json"), {})
        self.assertEqual(len(rs.parse(rs.speak_message("x" * 9000))["text"]), rs.MAX_TEXT)


class Frames(unittest.TestCase):
    def test_round_trip(self):
        for payload in (b"hi", b"x" * 300, b"y" * 70000):
            data = encode_frame(payload)
            pos = [0]

            def read(n):
                out = data[pos[0]:pos[0] + n]
                pos[0] += n
                return out
            self.assertEqual(decode_frame(read), (1, payload))


class FakeSocket:
    def __init__(self):
        self.incoming, self.sent = [], []
        self.ready = threading.Event()

    def recv(self):
        self.ready.wait(2)
        return self.incoming.pop(0) if self.incoming else None

    def send(self, text):
        self.sent.append(text)

    def close(self):
        pass


class Session(unittest.TestCase):
    def test_messages_reach_the_handler_and_end_is_reported(self):
        sock = FakeSocket()
        got, ended = [], threading.Event()
        s = rs.RemoteSession("controller", "4829135071", got.append, lambda why: ended.set(),
                             connect=lambda url: sock)
        sock.incoming = [json.dumps({"t": "peer", "joined": True}), rs.speak_message("Recycle Bin")]
        s.start()
        sock.ready.set()
        self.assertTrue(ended.wait(3))
        self.assertEqual([m["t"] for m in got], ["peer", "speak"])
        s2 = rs.RemoteSession("controller", "1", got.append, lambda w: None, connect=lambda url: sock)
        s2.ws = sock
        s2.send(rs.key_message(13, 28, True, False))
        self.assertIn('"vk": 13', sock.sent[-1])


if __name__ == "__main__":
    unittest.main()
