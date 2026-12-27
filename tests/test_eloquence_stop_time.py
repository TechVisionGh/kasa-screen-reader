"""Tagged stop acknowledgement must belong to the stop that produced it."""
import threading
import unittest
from unittest.mock import Mock
from kasa_sr.speech.eloquence import EloquenceBackend, HOST_SCRIPT


class StopIsTimed(unittest.TestCase):
    def make(self):
        b = EloquenceBackend.__new__(EloquenceBackend)
        b._request_lock = threading.Lock()
        b._request_id = 0
        b._request_sink = None
        b._proc = Mock()
        b._proc.poll.return_value = None
        b._error = None
        b._speaking = True
        b._send = Mock()
        b._event_sink = Mock()
        return b

    def test_stop_time_read_from_the_helper(self):
        self.assertIn('Say("E " + request + " D stop")', HOST_SCRIPT)
        b = self.make()
        b.cancel()
        b._read_event(b._proc, "E 1 D stop")
        self.assertEqual(b._event_sink.call_args.args[0], "cancel")
        self.assertGreaterEqual(b._event_sink.call_args.args[1], 0)

    def test_late_events_cannot_end_new_request_or_report_progress(self):
        b = self.make()
        b.cancel()
        old_sink = b._event_sink
        b._event_sink = Mock()
        b._send_request("M", "New text")
        for event in ("D stop", "H 7", "O 0", "UR", "F"):
            b._read_event(b._proc, "E 1 " + event)
        b._read_event(Mock(), "E 2 D mark 0")
        self.assertTrue(b.is_speaking())
        old_sink.assert_not_called()
        b._event_sink.assert_not_called()
        b._read_event(b._proc, "E 2 H 0")
        b._event_sink.assert_called_once_with("progress", 0)
        b._read_event(b._proc, "E 2 D mark 4")
        self.assertFalse(b.is_speaking())
