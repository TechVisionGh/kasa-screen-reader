"""Regression coverage for cancellation while WhatsApp rebuilds long group messages."""
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from kasa_sr.platform_win.runtime import WindowsRuntime
from kasa_sr.platform_win.uia_adapter import UIAReader


class TestLongGroupNavigation(unittest.TestCase):
    def test_refocus_does_not_touch_provider_after_key_during_settle(self):
        reader = SimpleNamespace(focused_element=lambda: (_ for _ in ()).throw(
            AssertionError("stale operation queried UIA")))
        row = SimpleNamespace(CurrentName="long group message", SetFocus=lambda: (_ for _ in ()).throw(
            AssertionError("stale operation moved focus")))
        active = [True]
        with patch("time.sleep", side_effect=lambda _: active.__setitem__(0, False)):
            assert not UIAReader.refocus_message(reader, row, "long group message", guard=lambda: active[0])


    def test_refocus_rechecks_guard_after_provider_read(self):
        active = [True]

        class Row:
            @property
            def CurrentName(self):
                active[0] = False
                return "text"

            def SetFocus(self):
                raise AssertionError("key pressed while reading provider; must not restore focus")

        reader = SimpleNamespace(focused_element=lambda: None)
        with patch("time.sleep"):
            assert not UIAReader.refocus_message(reader, Row(), "text", guard=lambda: active[0])


    def test_busy_expansion_drops_duplicate_and_releases_held_read(self):
        lock = threading.Lock()
        lock.acquire()
        hold = {"name": "long group message", "done": threading.Event()}
        runtime = SimpleNamespace(_wa_hold=hold, _wa_expansion_lock=lock,
                                  _expand_and_read_now=lambda *a: (_ for _ in ()).throw(
                                      AssertionError("second expansion ran concurrently")))
        try:
            WindowsRuntime._expand_and_read(runtime, None, None, hold["name"], True, False)
            assert hold["done"].is_set()
            assert lock.locked()
        finally:
            lock.release()


    def test_expansion_lock_released_on_error(self):
        runtime = SimpleNamespace(_expand_and_read_now=lambda *a: (_ for _ in ()).throw(RuntimeError("UIA")))
        try:
            WindowsRuntime._expand_and_read(runtime, None, None, "message", True, False)
        except RuntimeError:
            pass
        assert runtime._wa_expansion_lock.acquire(blocking=False)
        runtime._wa_expansion_lock.release()
