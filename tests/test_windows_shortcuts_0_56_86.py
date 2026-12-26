"""0.56.86: Windows+M sometimes did nothing with Kasa running (owner, 26 December). After Read more Kasa put focus
back on the WhatsApp message, which brought WhatsApp back up; it skipped that only after keys it saw, and Windows
shortcuts pass straight to Windows. Now they count, and Kasa never moves focus into a window no longer in front."""
import inspect
import unittest

from kasa_sr.platform_win import runtime
from kasa_sr.platform_win.keyboard_hook import ChordTracker

VK_LWIN, VK_M = 0x5B, 0x4D


class WindowsShortcutsCount(unittest.TestCase):
    def test_windows_m_is_seen_and_still_passed_to_windows(self):
        tracker = ChordTracker(lambda gesture: False)
        before = getattr(tracker, "last_win_key", 0.0)
        swallow_win = tracker.on_key(VK_LWIN, True, now=10.0)
        swallow_m = tracker.on_key(VK_M, True, now=10.1)
        self.assertGreater(tracker.last_win_key, before)
        for result in (swallow_win, swallow_m):
            swallowed = result[0] if isinstance(result, tuple) else result
            self.assertFalse(swallowed)  # Windows still gets Windows+M

    def test_refocus_after_read_more_checks_both(self):
        source = inspect.getsource(runtime)
        start = source.index("def _expand_and_read_now")
        body = source[start:source.index("\n    def ", start + 10)]
        self.assertIn("_last_any_key()", body)
        self.assertIn("_window_still_in_front(window_at_start)", body)


if __name__ == "__main__":
    unittest.main()
