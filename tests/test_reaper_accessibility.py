"""Regression tests for REAPER integration; the DAW itself is not required."""
import ctypes
import ctypes.util
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from kasa_sr.apps import reaper
from kasa_sr.core.input_manager import InputManager
from kasa_sr.platform_win.keyboard_hook import ChordTracker, VK_CAPITAL, VK_INSERT, VK_SHIFT, VK_CONTROL, VK_LWIN


class ReaperKeys(unittest.TestCase):
    def test_new_layer_commands_and_meter_deduplication(self):
        router = reaper.Router()
        for key, expected in (("m", "monitor"), ("shift+m", "compressor"),
                              ("l", "tracks"), ("u", "undo_status")):
            self.assertEqual(router.route("kasa+z", 5, active=True, enabled=True), "reaper:layer")
            self.assertEqual(router.route(key, 5, active=True, enabled=True), "reaper:" + expected)
        monitor = reaper.CompressorFeedback()
        sample = lambda db: f"Track, effect 1 ReaComp: {db} decibels gain reduction"
        self.assertIn("-3.0", monitor.update(sample(-3), 0))
        self.assertEqual(monitor.update(sample(-6), 1), "")
        self.assertEqual(monitor.update(sample(-3.5), 2), "")
        self.assertIn("-6.0", monitor.update(sample(-6), 3))
        self.assertEqual(monitor.update("REAPER is busy. Try again.", 4), "")
        self.assertEqual(monitor.update(sample(-6), 5), "")
        self.assertIn("-1.0", monitor.update(sample(-1), 6))

    def test_scope_and_native_shortcuts(self):
        router = reaper.Router()
        def route(key, hwnd=5, active=True, enabled=True, editable=False):
            return router.route(key, hwnd, active=active, enabled=enabled, editable=editable)
        self.assertTrue(reaper.is_reaper("REAPER.EXE"))
        self.assertFalse(reaper.is_reaper("NotReaper.exe"))
        self.assertIsNone(route("kasa+z", active=False))
        self.assertIsNone(route("kasa+z", enabled=False))
        self.assertEqual(route("kasa+z"), "reaper:layer")
        self.assertEqual(route("shift+1"), "reaper:save:1")
        self.assertIsNone(route("1"))
        self.assertEqual(route("kasa+z"), "reaper:layer")
        self.assertIsNone(route("ctrl+tab"))
        self.assertIsNone(route("h"))
        self.assertEqual(route("kasa+z"), "reaper:layer")
        self.assertIsNone(route("1", hwnd=6))
        self.assertEqual(route("kasa+tab"), "reaper:last")
        self.assertEqual(route("kasa+pagedown"), "reaper:status")
        self.assertEqual(route("alt+shift+home"), "reaper:pass")
        self.assertIsNone(route("alt+shift+home", editable=True))

    def test_hook_prioritizes_application_only_when_active(self):
        for modifier in (VK_CAPITAL, VK_INSERT):
            im, router = InputManager(), reaper.Router()
            im.apply_profile("classic", "desktop")
            active = [True]
            tr = ChordTracker(im.is_bound, kasa_vks={modifier},
                              app_intercept=lambda g: router.route(g, 5, active=active[0], enabled=True))
            tr.on_key(modifier, True)
            self.assertEqual(tr.on_key(0x5A, True), (True, "reaper:layer", None))
            self.assertEqual(tr.on_key(0x5A, True), (True, None, None))
            tr.on_key(0x5A, False)
            tr.on_key(modifier, False)
            tr.on_key(VK_SHIFT, True)
            self.assertEqual(tr.on_key(0x31, True), (True, "reaper:save:1", None))
            self.assertEqual(tr.on_key(0x31, True), (True, None, None))
            tr.on_key(0x31, False)
            tr.on_key(VK_SHIFT, False)
            active[0] = False
            tr.on_key(modifier, True)
            self.assertEqual(tr.on_key(0x5A, True), (True, "kasa+z", None))

    def test_global_rescue_and_escape_leave_layer(self):
        router = reaper.Router()
        route = lambda key: router.route(key, 8, active=True, enabled=True)
        route("kasa+z")
        self.assertIsNone(route("kasa+ctrl+shift+k"))
        self.assertIsNone(route("t"))
        route("kasa+z")
        self.assertEqual(route("escape"), "reaper:close")
        self.assertIsNone(route("t"))

    def test_win_tab_bookmark_is_contextual(self):
        active = [True]
        tr = ChordTracker(lambda _: False, app_intercept=lambda g: "reaper:dialog_save"
                          if active[0] and g == "ctrl+win+tab" else
                          "reaper:dialog_goto" if active[0] and g == "win+tab" else None)
        tr.on_key(VK_CONTROL, True)
        tr.on_key(VK_LWIN, True)
        self.assertEqual(tr.on_key(9, True), (True, "reaper:dialog_save", None))
        self.assertEqual(tr.on_key(9, True), (True, None, None))
        tr.on_key(9, False)
        tr.on_key(VK_CONTROL, False)
        self.assertEqual(tr.on_key(9, True), (True, "reaper:dialog_goto", None))
        tr.on_key(9, False)
        active[0] = False
        self.assertFalse(tr.on_key(9, True)[0])

    def test_bookmark_identity_requires_unprotected_unique_stable_metadata(self):
        from kasa_sr.core.models import AccessibleNode, Role
        node = AccessibleNode("one", "Frequency", Role.SLIDER, "reaper", window_title="ReaEQ",
                              automation_id="15", class_name="Slider")
        saved = reaper.control_identity(node)
        self.assertEqual(reaper.dialog_key(node), "ReaEQ")
        self.assertTrue(reaper.matches_control(node, saved))
        node.name = "Gain"
        self.assertFalse(reaper.matches_control(node, saved))
        node.is_protected = True
        self.assertIsNone(reaper.control_identity(node))

    def test_bridge_roundtrip_and_no_leftover_requests(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bridge = reaper.Bridge(root, timeout=1)
            def daemon():
                req = root / "request"
                end = time.monotonic() + 1
                while not req.exists() and time.monotonic() < end:
                    time.sleep(.005)
                uid, command, expires = req.read_text().splitlines()
                self.assertEqual(command, "save:9")
                self.assertGreaterEqual(int(expires), int(time.time()))
                req.unlink()
                (root / ("reply-" + uid)).write_text("Bookmark 9 saved: Synth", encoding="utf-8")
            t = threading.Thread(target=daemon)
            t.start()
            self.assertEqual(bridge.request("save:9"), "Bookmark 9 saved: Synth")
            t.join()
            self.assertEqual(list(root.iterdir()), [])
            self.assertEqual(bridge.request("status", valid=lambda: False), "")
            self.assertEqual(bridge.request("unknown"), "Unsupported REAPER command.")

    def test_missing_bridge_and_setup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(reaper.Bridge(root, timeout=.03).request("status"), reaper.NOT_CONNECTED)
            self.assertEqual(list(root.iterdir()), [])
            script = reaper.install_script(root)
            self.assertEqual(script.name, reaper.BRIDGE_NAME)
            self.assertIn("GetTouchedOrFocusedFX", script.read_text())


@unittest.skipUnless(ctypes.util.find_library("lua5.4"), "optional Lua 5.4 runtime not installed")
class LuaSyntax(unittest.TestCase):
    def test_bridge_compiles_in_lua(self):
        lua = ctypes.CDLL(ctypes.util.find_library("lua5.4"))
        lua.luaL_newstate.restype = ctypes.c_void_p
        lua.luaL_loadfilex.argtypes = (ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p)
        lua.lua_close.argtypes = (ctypes.c_void_p,)
        state = lua.luaL_newstate()
        self.assertTrue(state)
        try:
            source = Path(reaper.__file__).with_name("reaper_bridge.lua")
            self.assertEqual(lua.luaL_loadfilex(state, str(source).encode(), None), 0)
        finally:
            lua.lua_close(state)
