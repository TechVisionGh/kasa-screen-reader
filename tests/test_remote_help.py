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


class Capture(unittest.TestCase):
    def setUp(self):
        from kasa_sr.remote.capture import KeyCapture
        self.sent, self.home = [], []
        self.c = KeyCapture(lambda vk, sc, d, e: self.sent.append((vk, d)), lambda: self.home.append(1))

    def test_keys_are_sent(self):
        self.assertTrue(self.c.feed(0x41, 30, True, False))
        self.c.feed(0x41, 30, False, False)
        self.assertEqual(self.sent, [(0x41, True), (0x41, False)])

    def test_kasa_key_with_another_key_is_sent_together(self):
        for key in ((0x2D, True), (0x54, True), (0x54, False), (0x2D, False)):
            self.c.feed(key[0], 0, key[1], False)
        self.assertEqual(self.sent, [(0x2D, True), (0x54, True), (0x54, False), (0x2D, False)])

    def test_kasa_key_f11_comes_home_and_is_never_sent(self):
        for key in ((0x2D, True), (0x7A, True), (0x7A, False), (0x2D, False)):
            self.c.feed(key[0], 0, key[1], False)
        self.assertEqual(self.sent, [])
        self.assertEqual(self.home, [1])

    def test_kasa_key_tapped_alone_is_sent(self):
        self.c.feed(0x14, 58, True, False)
        self.c.feed(0x14, 58, False, False)
        self.assertEqual(self.sent, [(0x14, True), (0x14, False)])


class WhatsAppMenuButton(unittest.TestCase):
    def test_menu_button_names(self):
        from kasa_sr.apps.wa_actions import is_message_menu_button
        for name in ("Context menu", "Menu", "Message options", "More options"):
            self.assertTrue(is_message_menu_button(name), name)
        for name in ("React", "Emoji reaction", "Forward", "", "Kofi: are you coming?"):
            self.assertFalse(is_message_menu_button(name), name)


class QuotedNumbersHidden(unittest.TestCase):
    def test_quoted_sender_loses_the_number(self):
        from kasa_sr.apps.chat_rows import hide_sender_number as h
        self.assertEqual(h("Maybe Kofi +233 24 448 1034 Thanks, to quoted message from Maybe Ama +233 20 111 2222, "
                           "Meeting at 5", True), "Kofi: Thanks, to quoted message from Ama, Meeting at 5")
        self.assertEqual(h("Good idea, to quoted message from +233 20 111 2222, see you", True),
                         "Good idea, to quoted message from an unsaved number, see you")
        self.assertEqual(h("Call me on +233 20 111 2222 tomorrow", True), "Call me on +233 20 111 2222 tomorrow")
        self.assertIn("+233", h("ok, to quoted message from +233 20 111 2222", False))  # numbers on: kept


class StickerSizes(unittest.TestCase):
    def test_full_width_sticker_message_is_looked_at(self):
        from kasa_sr.ai.media_focus import may_hide_picture
        self.assertTrue(may_hide_picture("Sticker", (666, 296, 1239, 496)))   # the owner's sticker message
        self.assertFalse(may_hide_picture("Sticker", (97, 287, 554, 109)))    # a chat list row
        self.assertFalse(may_hide_picture("", (666, 296, 1239, 496)))         # not a picture message


class SparePowerShellTests(unittest.TestCase):
    def test_spare_is_used_once_and_replaced(self):
        import base64
        from kasa_sr.platform_win.ps_spare import SparePowerShell

        class P:
            def __init__(self):
                self.written = b""
                self.stdin = self
            def write(self, b):
                self.written += b
            def flush(self):
                pass
            def poll(self):
                return None
            def kill(self):
                pass
        made = []
        sp = SparePowerShell(start=lambda: made.append(P()) or made[-1])
        sp.warm()
        proc = sp.run("Write-Output hi")
        self.assertIs(proc, made[0])
        self.assertEqual(base64.b64decode(proc.written.strip()).decode(), "Write-Output hi")
        import time
        time.sleep(0.2)
        self.assertEqual(len(made), 2)  # the next one is ready
