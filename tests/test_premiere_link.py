"""Kasa Link and the Premiere plugin: framing, safety, words, and the real plugin code against a pretend Premiere."""
import os
import shutil
import socket
import subprocess
import threading
import time
import unittest

from kasa_sr.apps import app_link
from kasa_sr.apps.app_link import Server

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def free_ports(n=4):
    socks = []
    for _ in range(n):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        socks.append(s)
    ports = [s.getsockname()[1] for s in socks]
    for s in socks:
        s.close()
    return ports


class TestWords(unittest.TestCase):
    def test_timecode(self):
        self.assertEqual(app_link.timecode(12.48, 25.0), "12 seconds, frame 12")
        self.assertEqual(app_link.timecode(3725, 0), "1 hour, 2 minutes, 5 seconds")
        self.assertEqual(app_link.fps_of(str(254016000000 // 25)), 25.0)

    def test_location(self):
        st = {"sequence": "Episode 1", "position": 12.5, "timebase": str(254016000000 // 25)}
        words = app_link.location_words(st, [{"track": "V1", "name": "Interview.mp4"},
                                             {"track": "A2", "name": "Song.mp3"}])
        self.assertEqual(words, "Episode 1, at 12 seconds, frame 12. V1: Interview.mp4. A2: Song.mp3.")
        self.assertEqual(app_link.location_words({}, []), "No sequence is open in Premiere.")

    def test_tracks_and_markers(self):
        self.assertEqual(app_link.track_words({"kind": "audio", "index": 1, "name": "Music", "clips": 1,
                                               "muted": True}), "audio 2, Music, 1 clip, muted")
        self.assertEqual(app_link.marker_words({"name": "Intro ends", "start": 20, "comments": "cut"}, 25),
                         "Intro ends, at 20 seconds, frame 0. cut")


class TestTelegramApps(unittest.TestCase):
    def test_unigram_is_telegram(self):
        from kasa_sr.apps.social import which_app
        self.assertEqual(which_app("Unigram.exe", "Chats"), "telegram")
        self.assertEqual(which_app("Telegram.exe", ""), "telegram")


class TestSafety(unittest.TestCase):
    def test_web_pages_cannot_connect(self):
        server = Server(ports=free_ports(1))
        self.assertTrue(server.start())
        s = socket.create_connection(("127.0.0.1", server.port))
        s.sendall(b"GET / HTTP/1.1\r\nHost: localhost\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                  b"Origin: https://evil.example\r\nSec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n"
                  b"Sec-WebSocket-Version: 13\r\n\r\n")
        self.assertIn(b"403", s.recv(100))
        s.close()
        server.stop()

    def test_accept_key_from_the_rfc(self):
        self.assertEqual(app_link.accept_key("dGhlIHNhbXBsZSBub25jZQ=="), "s3pPLMBiTxaQ9kYGzzhZRbK+xOo=")


@unittest.skipUnless(shutil.which("node"), "Node.js runs the Premiere plugin code")
class TestPluginEndToEnd(unittest.TestCase):
    def test_the_real_plugin_answers_kasa(self):
        events = []
        ports = free_ports(4)
        server = Server(on_event=lambda app, msg: events.append((app, msg.get("event"))), ports=[ports[0]])
        self.assertTrue(server.start())
        # The plugin tries 47830 to 47833; point it at the test port by rewriting a copy of it.
        with open(os.path.join(ROOT, "premiere_bridge", "index.js"), encoding="utf-8") as f:
            src = f.read()
        self.assertIn("const PORTS = [47830, 47831, 47832, 47833];", src)
        tmp = os.path.join(ROOT, "tests", "_premiere_bridge_copy")
        os.makedirs(os.path.join(tmp, "premiere_bridge"), exist_ok=True)
        with open(os.path.join(tmp, "premiere_bridge", "index.js"), "w", encoding="utf-8") as f:
            f.write(src.replace("[47830, 47831, 47832, 47833]", f"[{server.port}]"))
        os.makedirs(os.path.join(tmp, "tests"), exist_ok=True)
        shutil.copy(os.path.join(ROOT, "tests", "premiere_mock.js"), os.path.join(tmp, "tests", "premiere_mock.js"))
        proc = subprocess.Popen(["node", os.path.join(tmp, "tests", "premiere_mock.js"), "30000"])
        try:
            deadline = time.monotonic() + 20
            while server.link("premiere") is None and time.monotonic() < deadline:
                time.sleep(0.05)
            link = server.link("premiere")
            self.assertIsNotNone(link, "the plugin connected")
            self.assertEqual(link.version, "26.2.0")
            st = link.ask("status")["result"]
            self.assertEqual((st["sequence"], st["position"]), ("Episode 1", 12.5))
            clips = link.ask("at_playhead")["result"]["clips"]
            self.assertEqual(app_link.location_words(st, clips),
                             "Episode 1, at 12 seconds, frame 12. V1: Interview.mp4. A1: Interview.mp4. "
                             "A2: Song.mp3.")
            sel = link.ask("selection")["result"]["clips"]
            self.assertEqual(sel[0]["name"], "B-roll.mp4")
            tracks = link.ask("tracks")["result"]["tracks"]
            self.assertEqual([app_link.track_words(t) for t in tracks],
                             ["video 1, 2 clips", "audio 1, Voice, 1 clip", "audio 2, Music, 1 clip, muted"])
            self.assertEqual(tracks[0]["clips"], 2)
            self.assertTrue(tracks[2]["muted"])
            markers = link.ask("markers")["result"]["markers"]
            self.assertEqual(markers[0]["name"], "Intro ends")
            self.assertTrue(link.ask("seek", seconds=20)["result"]["ok"])
            self.assertEqual(link.ask("status")["result"]["position"], 20)
            self.assertIn("error", link.ask("delete_everything"))
            self.assertIn(("premiere", "connected"), events)
        finally:
            proc.kill()
            proc.wait()
            server.stop()
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()


class TestBothLocalAddresses(unittest.TestCase):
    def test_localhost_by_ipv4_and_ipv6(self):
        server = Server(ports=free_ports(1))
        self.assertTrue(server.start())
        for family, host in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
            try:
                s = socket.socket(family, socket.SOCK_STREAM)
                s.settimeout(2)
                s.connect((host, server.port))
                s.close()
            except OSError as exc:
                if family == socket.AF_INET6 and len(server._socks) == 1:
                    continue  # this machine has no IPv6 at all (Windows does): nothing to test
                self.fail(f"{host}: {exc}")
        server.stop()
