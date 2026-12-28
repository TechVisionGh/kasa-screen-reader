import json
import queue
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from kasa_sr.apps.chat_tracker import Message
from kasa_sr.apps.whatsapp import WhatsAppMonitor
from kasa_sr.core.calm import PlaceMemory, ProgressReporter, PROGRESS_LIMIT
from kasa_sr.core.models import AccessibleNode, Role
from kasa_sr.core.place_tracker import PlaceTracker


def monitor():
    return WhatsAppMonitor(Mock(), Mock(), lambda: SimpleNamespace(),
                           lambda: "WhatsApp.Root", lambda: False, Mock(),
                           foreground_window=lambda: 10)


class LongSessionResources(unittest.TestCase):
    def test_command_flood_is_bounded_and_scan_gets_turn(self):
        m = monitor()
        m._cmd_latest = Mock()
        for _ in range(20_000):
            m.request("latest")
        self.assertEqual(m.requests.qsize(), m.REQUEST_LIMIT)
        self.assertFalse(m.request("latest"))
        self.assertIsNone(m.composer_step(lambda: False))
        m._handle_requests()
        self.assertEqual(m._cmd_latest.call_count, m.REQUEST_BATCH)
        self.assertEqual(m.requests.qsize(), m.REQUEST_LIMIT - m.REQUEST_BATCH)

    def test_expired_and_invalidated_commands_do_not_replay(self):
        m = monitor()
        m._cmd_latest = Mock()
        with patch("kasa_sr.apps.whatsapp.time.monotonic", return_value=1):
            self.assertTrue(m.request("latest"))
        with patch("kasa_sr.apps.whatsapp.time.monotonic", return_value=5):
            m._handle_requests()
        m._cmd_latest.assert_not_called()
        m.request("latest")
        m.invalidate()
        m._handle_requests()
        m._cmd_latest.assert_not_called()

    def test_shutdown_releases_waiting_composer_and_rejects_new_requests(self):
        m = monitor()
        reply = queue.Queue(maxsize=1)
        import time
        m._offer_request(("composer_step", 10, 0, time.monotonic() + 20,
                          lambda: False, None, None, reply))
        m.stop()
        self.assertIsNone(reply.get_nowait())
        self.assertTrue(m.requests.empty())
        self.assertFalse(m.request("latest"))
        self.assertIsNone(m.composer_step(lambda: False))

    def test_in_flight_request_cannot_act_after_timeout(self):
        m = monitor()
        with patch("kasa_sr.apps.whatsapp.time.monotonic", return_value=1) as clock:
            m.request("focus_messages")
            target = Mock()
            def slow():
                m.rows = [(Message("one", "Hello"), target)]
                clock.return_value = 5
                return True
            m._ensure_rows = slow
            m._handle_requests()
            target.SetFocus.assert_not_called()

    def test_reaction_churn_is_bounded_and_baseline_is_silent(self):
        m = monitor()
        st = SimpleNamespace(chat_announce_reactions=True)
        for i in range(10_000):
            self.assertEqual(m._reaction_changes("chat", [Message(str(i), "Hello")], st), [])
        self.assertEqual(len(m._reactions), m.REACTION_LIMIT)
        self.assertNotIn("0", m._reactions)
        changed = Message("9999", "Hello", reactions="👍 1")
        self.assertEqual(len(m._reaction_changes("chat", [changed], st)), 1)
        self.assertEqual(m._reaction_changes("chat", [changed], st), [])
        self.assertEqual(m._reaction_changes("other chat", [changed], st), [])
        self.assertEqual(len(m._reactions), 1)

    def test_progress_churn_preserves_active_bar_and_modes(self):
        p = ProgressReporter(clock=lambda: 100)
        p.update("active", "100%", beep=True, speak=True)
        for i in range(10_000):
            p.update(str(i), "10%", beep=True, speak=True)
            self.assertEqual(p.update("active", "100%", beep=True, speak=True), [])
        self.assertLessEqual(len(p._spoken), PROGRESS_LIMIT)
        self.assertLessEqual(len(p._beep._state), PROGRESS_LIMIT)
        self.assertEqual(p.update("beep", "100%", beep=True, speak=False), [("beep", 10)])
        self.assertEqual(p.update("speech", "100%", beep=False, speak=True),
                         [("say", "100 percent. Done.")])
        self.assertEqual(p.update("off", "10%", beep=False, speak=False), [])

    def test_caret_and_persisted_places_are_bounded(self):
        tracker = PlaceTracker()
        node = AccessibleNode("id", "text", Role.TEXT, "notepad")
        for i in range(10_000):
            tracker.save_context_anchor(str(i), node)
            tracker.save_context_anchor("active", node)
        self.assertEqual(len(tracker.caret_offsets), tracker.MAX_CARET_CONTEXTS)
        self.assertIn("active", tracker.caret_offsets)
        self.assertNotIn("0", tracker.caret_offsets)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "places.json"
            path.write_text(json.dumps({str(i): [0, "text", ""] for i in range(1000)}), encoding="utf-8")
            places = PlaceMemory(path)
            self.assertEqual(len(places._places), places.MAX_PLACES)
            self.assertNotIn("0", places._places)
            self.assertIn("999", places._places)


if __name__ == "__main__":
    unittest.main()
