"""Exercise Java accessibility without a Windows DLL."""
import queue
import threading
import unittest
from types import SimpleNamespace

from kasa_sr.platform_win.java_bridge import JavaAccessBridge, collect_snapshot, raw_from_info
from kasa_sr.apps.java_review import java_items


def info(name, role="text", states="visible,showing,enabled,editable", count=0):
    return SimpleNamespace(name=name, description="", role_en_US=role, states_en_US=states,
                           childrenCount=count)


class JavaBridgeSafety(unittest.TestCase):
    def bridge(self):
        bridge = JavaAccessBridge.__new__(JavaAccessBridge)
        bridge._ready = threading.Event()
        bridge._busy = threading.Lock()
        bridge._requests = queue.Queue(maxsize=1)
        bridge.error = None
        return bridge

    def test_starting_bridge_does_not_queue_or_wait(self):
        bridge = self.bridge()
        self.assertIsNone(bridge.focused_raw(1))
        self.assertTrue(bridge._requests.empty())

    def test_timeout_does_not_enqueue_second_request(self):
        bridge = self.bridge()
        bridge._ready.set()
        self.assertIsNone(bridge._call("focus", 1, timeout=0.001))
        self.assertIsNone(bridge.focused_raw(2))
        self.assertEqual(bridge._requests.qsize(), 1)

    def test_protected_field_never_contains_value_or_name(self):
        raw = raw_from_info("Passcode", "", "password text", "visible,showing,editable", 1, 0, 0, 0, 20, 20, "secret")
        self.assertTrue(raw["is_password"])
        self.assertNotIn("value", raw)
        self.assertNotIn("secret", str(raw))
        self.assertNotIn("Passcode", str(raw))

    def test_snapshot_releases_child_objects_and_skips_password_subtree(self):
        nodes = {1: info("Application", "frame", count=2), 2: info("Public"), 3: info("Password", "password text", count=1)}
        children = {1: [2, 3]}
        released, read = [], []
        def raw(ac, item):
            read.append(ac)
            return raw_from_info(item.name, "", item.role_en_US, item.states_en_US, 0, item.childrenCount, 0, 0, 10, 10, "")
        records, limited = collect_snapshot(1, nodes.get, raw, lambda ac, i: children[ac][i], released.append, lambda: True)
        self.assertFalse(limited)
        self.assertEqual(released, [2, 3])
        self.assertEqual(read, [1, 2])
        items = java_items(records, "workplace")
        self.assertEqual(len(items), 1)
        self.assertFalse(items[0].can_focus)

    def test_cancel_during_child_read_releases_cookie(self):
        nodes = {1: info("App", "frame", count=1), 2: info("Public")}
        active = [True]
        released = []
        def raw(ac, item):
            if ac == 2:
                active[0] = False
            return raw_from_info(item.name, "", item.role_en_US, item.states_en_US, 0, item.childrenCount, 0, 0, 10, 10)
        result = collect_snapshot(1, nodes.get, raw, lambda ac, i: 2, released.append, lambda: active[0])
        self.assertIsNone(result)
        self.assertEqual(released, [2])
