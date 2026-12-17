import time
import unittest
from collections import deque
from types import SimpleNamespace
from unittest.mock import Mock, patch

from kasa_sr.platform_win.runtime import WindowsRuntime


class TestHungWindowBackoff(unittest.TestCase):
    """A window whose UI Automation hangs must not keep the focus thread blocked (speech freezing)."""

    def runtime(self):
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.log = Mock()
        rt.sr = SimpleNamespace(speech=Mock())
        rt._last_key_time = 0.0
        return rt

    def test_slow_check_backs_off_idle_polling_of_that_window_only(self):
        rt, st = self.runtime(), {}
        with patch.object(WindowsRuntime, "_window_hung", return_value=False):
            rt._note_focus_query(st, 101, 3421)
        self.assertFalse(rt._focus_query_allowed(st, 101))
        self.assertTrue(rt._focus_query_allowed(st, 202))  # another window is checked as usual
        rt.sr.speech.speak.assert_not_called()

    def test_key_press_always_gets_a_check(self):
        rt, st = self.runtime(), {}
        with patch.object(WindowsRuntime, "_window_hung", return_value=False):
            rt._note_focus_query(st, 101, 3421)
        rt._last_key_time = time.monotonic() + 0.01
        self.assertFalse(rt._focus_query_allowed(st, 101))  # not on every key: the last try was just now
        st["hung"]["queried"] -= WindowsRuntime.HUNG_KEY_RECHECK
        self.assertTrue(rt._focus_query_allowed(st, 101))

    def test_a_minute_of_typing_in_a_stuck_window_costs_few_checks(self):
        rt, st = self.runtime(), {}
        clock = [1000.0]
        checks = 0
        with patch("kasa_sr.platform_win.runtime.time.monotonic", lambda: clock[0]), \
                patch.object(WindowsRuntime, "_window_hung", return_value=False):
            while clock[0] < 1060:
                rt._last_key_time = clock[0]  # a key every 0.4 s
                if rt._focus_query_allowed(st, 101):
                    checks += 1
                    clock[0] += 3.1
                    rt._note_focus_query(st, 101, 3100)
                clock[0] += 0.4
        self.assertLessEqual(checks, 11)  # before: a check after every key, about 17

    def test_backoff_doubles_up_to_the_limit_and_quick_answer_clears_it(self):
        rt, st = self.runtime(), {}
        with patch.object(WindowsRuntime, "_window_hung", return_value=False):
            for _ in range(6):
                rt._note_focus_query(st, 101, 3500)
        self.assertEqual(st["hung"]["backoff"], WindowsRuntime.HUNG_MAX_BACKOFF)
        st["hung"]["until"] = time.monotonic() - 1
        self.assertTrue(rt._focus_query_allowed(st, 101))
        rt._note_focus_query(st, 101, 40)
        self.assertNotIn("hung", st)

    def test_says_not_responding_once_when_windows_agrees(self):
        rt, st = self.runtime(), {}
        with patch.object(WindowsRuntime, "_window_hung", return_value=True):
            rt._note_focus_query(st, 101, 3421)
            rt._note_focus_query(st, 101, 3421)
        rt.sr.speech.speak.assert_called_once()

    def test_poll_cadence_seen_in_the_log_is_cut(self):
        # The log showed a 3.4 s check every ~3.8 s. Over 60 s of a hung window with no keys,
        # the back-off allows at most a handful of checks instead of about 16.
        rt, st = self.runtime(), {}
        clock = [1000.0]
        checks = 0
        with patch("kasa_sr.platform_win.runtime.time.monotonic", lambda: clock[0]), \
                patch.object(WindowsRuntime, "_window_hung", return_value=False):
            while clock[0] < 1300:
                if rt._focus_query_allowed(st, 101):
                    checks += 1
                    clock[0] += 3.4
                    rt._note_focus_query(st, 101, 3400)
                clock[0] += 0.4
        self.assertLessEqual(checks, 14)  # five minutes stuck: with an 8 s limit it was about 28 checks

    def test_live_events_do_not_spin_focus_loop_during_provider_backoff(self):
        from kasa_sr.__main__ import KasaScreenReader
        rt = WindowsRuntime(KasaScreenReader())
        rt._loop_state = {"last_id": None, "last_node": None, "last_value": None,
                          "next_terminal": 0.0, "observed_hwnd": 101}
        rt._process_uia_requests = Mock()
        reader = Mock()
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=101), \
             patch("kasa_sr.platform_win.runtime.time.monotonic", return_value=100), \
             patch.object(rt, "_window_hung", return_value=False):
            rt._note_focus_query(rt._loop_state, 101, 3100)
            rt._live_events = deque([(1, "old", False, object(), 96),
                                     (1, "recent", False, object(), 99.5)])
            self.assertGreaterEqual(rt._idle_wait(), 0.25)
            rt._focus_iteration(reader, rt.sr.event_pipeline)
            self.assertEqual([event[1] for event in rt._live_events], ["recent"])
            reader.focused_node.assert_not_called()
            reader.live_document_key.assert_not_called()

    def test_slow_request_yields_to_focus_before_next_queued_action(self):
        from kasa_sr.__main__ import KasaScreenReader
        rt = WindowsRuntime(KasaScreenReader())
        rt.say = Mock()
        reader = Mock()
        clock = [100.0]
        def formatting():
            clock[0] += 0.9
            return "formatting"
        reader.formatting_at_caret.side_effect = formatting
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=101), \
             patch("kasa_sr.platform_win.runtime.time.monotonic", side_effect=lambda: clock[0]):
            rt._request("formatting")
            rt._request("formatting")
            rt._process_uia_requests(reader)
            reader.formatting_at_caret.assert_called_once()
            self.assertEqual(rt._uia_requests.qsize(), 1)
            rt._process_uia_requests(reader)
            self.assertEqual(reader.formatting_at_caret.call_count, 2)

    def test_window_switch_while_serving_request_yields_to_new_focus(self):
        from kasa_sr.__main__ import KasaScreenReader
        rt = WindowsRuntime(KasaScreenReader())
        rt.say = Mock()
        reader = Mock()
        hwnd = [101]
        def formatting():
            hwnd[0] = 202
            rt._request("refresh_focus")
            return "old format"
        reader.formatting_at_caret.side_effect = formatting
        with patch("kasa_sr.platform_win.winevents.foreground_window", side_effect=lambda: hwnd[0]):
            rt._request("formatting")
            rt._process_uia_requests(reader)
            reader.focused_node.assert_not_called()
            self.assertEqual(rt._uia_requests.qsize(), 1)
            rt.say.assert_not_called()


if __name__ == "__main__":
    unittest.main()


class TestInnerNamesIsBounded(unittest.TestCase):
    def test_walks_at_most_sixty_elements_even_in_a_huge_tree(self):
        from kasa_sr.platform_win.uia_adapter import UIAReader as UiaFocusReader

        class El:
            def __init__(self, name, depth):
                self.CurrentName, self.depth, self.kids = name, depth, None

        visits = [0]

        class Walker:
            def children(self, el):
                if el.kids is None:
                    el.kids = [El("", el.depth + 1) for _ in range(50)] if el.depth < 6 else []
                return el.kids

            def GetFirstChildElement(self, el):
                visits[0] += 1
                kids = self.children(el)
                if kids:
                    kids[0].parent, kids[0].index = el, 0
                return kids[0] if kids else None

            def GetNextSiblingElement(self, el):
                visits[0] += 1
                kids = el.parent.kids
                nxt = el.index + 1
                if nxt < len(kids):
                    kids[nxt].parent, kids[nxt].index = el.parent, nxt
                    return kids[nxt]
                return None

        reader = UiaFocusReader.__new__(UiaFocusReader)
        reader._uia = SimpleNamespace(ControlViewWalker=Walker())
        root = El("", 0)
        self.assertEqual(reader.inner_names(root), [])
        self.assertLessEqual(visits[0], 62)


class TestStaleFocusAfterKey(unittest.TestCase):
    def test_waits_once_just_after_a_key(self):
        from kasa_sr.platform_win.runtime import wait_for_focus_move
        self.assertTrue(wait_for_focus_move(0.03, False))
        self.assertFalse(wait_for_focus_move(0.03, True))   # waited already: read it
        self.assertFalse(wait_for_focus_move(0.4, False))   # no key just now: nothing to wait for


class TestHookCheck(unittest.TestCase):
    def test_keys_after_the_hook_went_quiet_mean_lost(self):
        from kasa_sr.platform_win.keyboard_hook import hook_seems_lost
        # raw keys at 10 s, hook last heard at 5 s, now 11 s: lost
        self.assertTrue(hook_seems_lost(10000, 5000, 11000, 0, False))
        # raw keys at 5.1 s, hook heard at 5 s: alive
        self.assertFalse(hook_seems_lost(5100, 5000, 11000, 0, False))
        # no raw key for a long time (mouse only): never a repair
        self.assertFalse(hook_seems_lost(1000, 5000, 60000, 0, False))


class BoxPullLimit(unittest.TestCase):
    """16 December: an always-on-top Task Manager and Kasa's update box swapped focus every second for minutes."""

    def test_pulls_back_a_few_times_then_stops(self):
        from kasa_sr.platform_win.runtime import BOX_PULL_LIMIT, box_should_pull
        pulls, last, gave_up = [], 0.0, False
        for second in range(1, 100):  # two minutes of focus leaving the box
            now = float(second) * 1.2
            recent = [t for t in pulls if now - t < 15.0]
            if box_should_pull(recent, now, last, gave_up):
                pulls.append(now)
                last = now
            elif len(recent) >= BOX_PULL_LIMIT:
                gave_up = True
        self.assertEqual(len(pulls), BOX_PULL_LIMIT)

    def test_waits_a_second_between_pulls(self):
        from kasa_sr.platform_win.runtime import box_should_pull
        self.assertFalse(box_should_pull([10.0], 10.5, 10.0))
        self.assertTrue(box_should_pull([10.0], 11.2, 10.0))


class AccessibleChild(unittest.TestCase):
    """A focused child with its own MSAA object is converted through that object, not the refused pair."""

    def _adapter(self, calls):
        from kasa_sr.platform_win.uia_adapter import UIAReader
        reader = UIAReader.__new__(UIAReader)

        class Uia:
            def ElementFromIAccessible(self, acc, child):
                calls.append((acc, child))
                if child:
                    raise OSError(-2147024809, "The parameter is incorrect.")
                return "element:" + acc.name

        reader._uia, reader._IAccessible = Uia(), object
        return reader

    def test_child_object_is_used(self):
        calls = []

        class Child:
            name = "child"

            def QueryInterface(self, _iface):
                return self

        class Parent:
            name = "parent"

            def accChild(self, _cid):
                return Child()

        self.assertEqual(self._adapter(calls)._element_from_accessible(Parent(), 3), "element:child")

    def test_simple_child_keeps_old_behaviour(self):
        calls = []

        class Parent:
            name = "parent"

            def accChild(self, _cid):
                return None

        reader = self._adapter(calls)
        with self.assertRaises(OSError):
            reader._element_from_accessible(Parent(), 3)
        self.assertEqual(reader._element_from_accessible(Parent(), 0), "element:parent")
