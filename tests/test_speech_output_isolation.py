"""Optional device/network output must not lock local speech or replay stale jobs."""
import json
import socket
import threading
import time
import unittest
from unittest.mock import Mock, patch

from kasa_sr.__main__ import KasaScreenReader
from kasa_sr.core.braille_view import BrailleView
from kasa_sr.core.speech_output import SpeechOutput
from kasa_sr.platform_win.runtime import WindowsRuntime
from kasa_sr.remote.websocket import WebSocket, WebSocketClosed
from kasa_sr.speech.speech_engine import SpeechEngine, SpeechPriority, UtteranceStatus


def wait_for(predicate, timeout=2):
    end = time.monotonic() + timeout
    while not predicate() and time.monotonic() < end:
        time.sleep(.005)
    return predicate()


class TestSpeechOutput(unittest.TestCase):
    def test_pending_braille_replaces_obsolete_items(self):
        entered, release = threading.Event(), threading.Event()
        delivered = []
        def send(text):
            delivered.append(text)
            if text == "first":
                entered.set()
                release.wait(3)
        q = SpeechOutput(send, capacity=1, name="test-output")
        self.addCleanup(q.close)
        try:
            q.offer("first")
            self.assertTrue(entered.wait(1))
            for item in ("old", "older", "latest"):
                q.offer(item)
        finally:
            release.set()
        self.assertTrue(wait_for(lambda: delivered == ["first", "latest"]))

    def test_closing_output_discards_pending_work(self):
        entered, release = threading.Event(), threading.Event()
        calls = []
        def send(text):
            calls.append(text)
            entered.set()
            release.wait(3)
        q = SpeechOutput(send, capacity=4, name="test-close")
        self.addCleanup(q.close)
        try:
            q.offer("first")
            self.assertTrue(entered.wait(1))
            q.offer("not after close")
            q.close()
            self.assertFalse(q.offer("not accepted"))
        finally:
            release.set()
        self.assertTrue(wait_for(lambda: not q._thread.is_alive()))
        self.assertEqual(calls, ["first"])


class TestRuntimeIsolation(unittest.TestCase):
    def setUp(self):
        self.rt = WindowsRuntime(KasaScreenReader())
        self.rt.sr.speech.on_spoken = self.rt._on_spoken
        self.addCleanup(self.rt._braille_output.close)
        self.addCleanup(self.rt._remote_speech_output.close)

    def test_blocked_braille_and_remote_cannot_block_new_announcement(self):
        rt = self.rt
        braille_entered, net_entered = threading.Event(), threading.Event()
        release = threading.Event()
        def blocked(entered):
            entered.set()
            release.wait(3)
        rt._braille_display = Mock()
        rt._braille_display.write.side_effect = lambda cells: blocked(braille_entered)
        rt._braille_view = BrailleView()
        rt._remote = Mock()
        rt._remote.send.side_effect = lambda _: blocked(net_entered)
        rt._remote_role = "controlled"
        finished = threading.Event()
        def speak():
            rt.sr.speech.speak("first item")
            finished.set()
        thread = threading.Thread(target=speak, daemon=True)
        thread.start()
        try:
            self.assertTrue(braille_entered.wait(1))
            self.assertTrue(net_entered.wait(1))
            self.assertTrue(finished.wait(.5), "optional output blocked local speech")
            finished.clear()
            def next_item():
                rt.sr.speech.speak("latest item", SpeechPriority.KEYBOARD_NAV)
                finished.set()
            threading.Thread(target=next_item, daemon=True).start()
            self.assertTrue(finished.wait(.5), "optional output blocked the next announcement")
            self.assertEqual(rt.sr.speech.current_utterance.original_text, "latest item")
        finally:
            release.set()
            thread.join(2)
        self.assertTrue(wait_for(lambda: rt._remote.send.call_count == 2))
        self.assertTrue(wait_for(lambda: rt._braille_display.write.call_count == 2))

    def test_old_session_jobs_never_send_to_new_session(self):
        rt = self.rt
        old, new = Mock(), Mock()
        entered, release = threading.Event(), threading.Event()
        def send(message):
            entered.set()
            release.wait(3)
        old.send.side_effect = send
        rt._remote, rt._remote_role = old, "controlled"
        rt._on_spoken("first")
        try:
            self.assertTrue(entered.wait(1))
            rt._on_spoken("queued for old")
            rt._remote = new
            rt._on_spoken("new session")
        finally:
            release.set()
        self.assertTrue(wait_for(lambda: new.send.call_count == 1))
        self.assertEqual(json.loads(new.send.call_args.args[0])["text"], "new session")
        old.send.assert_called_once()

    def test_stale_braille_routing_cannot_activate_a_different_control(self):
        from kasa_sr.reading.browse_buffer import BrowseBuffer, BrowseItem
        rt = self.rt
        rt.mode = "browse"
        rt.buffer = BrowseBuffer([BrowseItem("button", "First"), BrowseItem("button", "Second")])
        rt._request = Mock()
        rt._braille_display, rt._braille_view = Mock(), BrailleView()
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10):
            rt._deliver_braille(rt._braille_display, rt._braille_view, "First", None,
                               (10, rt.buffer, rt.buffer.current))
            rt.buffer.index = 1
            rt._braille_keys([], [0])
            rt._request.assert_not_called()
            rt._deliver_braille(rt._braille_display, rt._braille_view, "Second", None,
                               (10, rt.buffer, rt.buffer.current))
            rt._braille_keys([], [0])
            rt._request.assert_called_once_with("activate", rt.buffer.line_action_item())

    def test_remote_speech_is_not_queued_in_private_or_secret_mode(self):
        rt = self.rt
        rt._remote, rt._remote_role = Mock(), "controlled"
        rt.sr.security.private_mode = True
        rt._on_spoken("private")
        rt.sr.security.private_mode = False
        rt._secret_box_open = True
        rt._on_spoken("secret")
        rt._remote.send.assert_not_called()
        self.assertIsNone(rt._remote_speech_output._thread)


class TestTypingAndRemoteShutdown(unittest.TestCase):
    def test_typing_drops_stale_navigation_and_reading_keeps_alerts(self):
        e = SpeechEngine()
        e.speak("current urgent", SpeechPriority.URGENT_ALERT)
        nav = e.speak("old focus", SpeechPriority.KEYBOARD_NAV)
        reading = e.speak("old passage", SpeechPriority.CONTINUOUS_READING)
        alert = e.speak("waiting alert", SpeechPriority.URGENT_ALERT, defer_if_busy=True)
        bg = e.speak("background", SpeechPriority.BACKGROUND)
        e.worker = Mock()
        e.stop_for_typing()
        self.assertEqual(list(e.deferred_queue), [alert])
        self.assertEqual(e._typing_held, [bg])  # background speech waits for a pause in typing (0.56.78)
        self.assertEqual(nav.status, UtteranceStatus.INTERRUPTED)
        self.assertEqual(reading.status, UtteranceStatus.INTERRUPTED)
        # 0.56.83 (senior engineering decision 2): an urgent alert being said finishes; typing never cuts it.
        self.assertEqual(e.current_utterance.original_text, "current urgent")
        e.worker.cancel.assert_not_called()

    def test_remote_close_does_not_wait_for_blocked_send_lock(self):
        ws = WebSocket.__new__(WebSocket)
        ws.closed = False
        ws.sock = Mock()
        ws._send_lock = threading.Lock()
        finished = threading.Event()
        def close():
            ws.close()
            finished.set()
        ws._send_lock.acquire()
        thread = threading.Thread(target=close, daemon=True)
        thread.start()
        try:
            self.assertTrue(finished.wait(.5))
            self.assertTrue(ws.closed)
            ws.sock.shutdown.assert_called_once_with(socket.SHUT_RDWR)
            ws.sock.close.assert_called_once()
        finally:
            ws._send_lock.release()
            thread.join(1)
        with self.assertRaises(WebSocketClosed):
            ws.send("no further messages")


if __name__ == "__main__":
    unittest.main()
