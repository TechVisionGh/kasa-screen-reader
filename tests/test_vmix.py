"""vMix through its TCP API: what is live, the inputs, outputs, events, and commands."""
import socket
import threading
import unittest

from kasa_sr.apps import vmix

XML = """<vmix><version>29.0.0.40</version><edition>4K</edition>
<inputs>
<input key="a1" number="1" type="Capture" title="Camera 1" state="Running" position="0" duration="0" muted="False" volume="100">Camera 1</input>
<input key="b2" number="2" type="Video" title="Intro.mp4" state="Paused" position="15000" duration="95000" muted="True" volume="80">Intro.mp4</input>
<input key="c3" number="3" type="GT" title="Lower third" state="Paused" position="0" duration="0">Lower third</input>
</inputs>
<overlays><overlay number="1">3</overlay><overlay number="2" /></overlays>
<preview>2</preview><active>1</active><fadeToBlack>False</fadeToBlack>
<recording>True</recording><external>False</external><streaming>False</streaming>
<audio><master volume="90" muted="False" /></audio>
</vmix>"""


class TestState(unittest.TestCase):
    def setUp(self):
        self.st = vmix.parse_state(XML)

    def test_parse(self):
        self.assertEqual([i.title for i in self.st.inputs], ["Camera 1", "Intro.mp4", "Lower third"])
        self.assertEqual((self.st.active, self.st.preview, self.st.overlays), (1, 2, {1: 3}))
        self.assertTrue(self.st.recording)
        self.assertEqual(self.st.master_volume, 90.0)

    def test_live_summary(self):
        self.assertEqual(vmix.live_summary(self.st),
                         "Live: Camera 1. Preview: Intro.mp4. Overlay 1: Lower third. On air: recording.")

    def test_outputs(self):
        self.assertEqual(vmix.output_summary(self.st),
                         "Recording on, streaming off, external output off, master volume 90 percent.")

    def test_input_lines(self):
        self.assertEqual(vmix.input_words(self.st, self.st.inputs[0]), "1 Camera 1, capture, live")
        self.assertEqual(vmix.input_words(self.st, self.st.inputs[1]),
                         "2 Intro.mp4, video, preview, muted, 15 seconds of 1 minutes 35 seconds")
        self.assertEqual(vmix.input_words(self.st, self.st.inputs[2]), "3 Lower third, gt, overlay 1")

    def test_events(self):
        self.assertEqual(vmix.event_words("ACTS OK Input 2 1", self.st), "Live: Intro.mp4.")
        self.assertIsNone(vmix.event_words("ACTS OK Input 1 0", self.st))  # the old one going off: nothing
        self.assertEqual(vmix.event_words("ACTS OK InputPreview 3 1", self.st), "Preview: Lower third.")
        self.assertEqual(vmix.event_words("ACTS OK Recording 0", self.st), "Recording stopped.")
        self.assertEqual(vmix.event_words("ACTS OK Streaming 1", self.st), "Streaming started.")
        self.assertEqual(vmix.event_words("ACTS OK Overlay1 3 1", self.st), "Overlay 1 on: Lower third.")
        self.assertIsNone(vmix.event_words("ACTS OK InputVolume 1 0.5", self.st))
        self.assertIsNone(vmix.event_words("SUBSCRIBE OK ACTS", self.st))

    def test_app_names(self):
        self.assertTrue(vmix.is_vmix("vMix64"))
        self.assertFalse(vmix.is_vmix("vMixSocial"))


class FakeVmix:
    """A stand-in for vMix's TCP API on a free local port."""

    def __init__(self):
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(4)
        self.port = self.sock.getsockname()[1]
        self.requests = []
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            with conn:
                line = conn.recv(4096).decode().strip()
                self.requests.append(line)
                if line == "XML":
                    data = XML.encode()
                    conn.sendall(f"XML {len(data)}\r\n".encode() + data)
                elif line.startswith("FUNCTION Bad"):
                    conn.sendall(b"FUNCTION ER Function not found\r\n")
                elif line.startswith("FUNCTION"):
                    conn.sendall(b"FUNCTION OK Completed\r\n")


class TestClient(unittest.TestCase):
    def test_state_and_functions_over_tcp(self):
        server = FakeVmix()
        client = vmix.Client(port=server.port)
        st = client.state()
        self.assertEqual(st.title_of(st.active), "Camera 1")
        self.assertTrue(client.function("PreviewInput", Input=3))
        self.assertEqual(server.requests[-1], "FUNCTION PreviewInput Input=3")
        self.assertTrue(client.function("Fade", Input="Lower third", Duration=1000))
        self.assertEqual(server.requests[-1], "FUNCTION Fade Input=Lower%20third&Duration=1000")
        self.assertFalse(client.function("Bad"))
        server.sock.close()

    def test_vmix_not_running(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        client = vmix.Client(port=port, timeout=0.3)
        self.assertIsNone(client.state())
        self.assertEqual(client.last_error, "offline")


if __name__ == "__main__":
    unittest.main()
