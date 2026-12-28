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
                              ("l", "tracks"), ("u", "undo_status"), ("b", "mixer"),
                              ("ctrl+up", "volume_up"), ("ctrl+down", "volume_down"),
                              ("ctrl+left", "pan_left"), ("ctrl+right", "pan_right"),
                              ("f", "param_first"), ("left", "param_prev"),
                              ("right", "param_next"), ("p", "param_read"),
                              ("shift+p", "param_prepare"), ("ctrl+shift+up", "param_preview_up"),
                              ("ctrl+shift+down", "param_preview_down"), ("shift+up", "param_fine_up"),
                              ("shift+down", "param_fine_down"), ("shift+enter", "param_apply"),
                              ("shift+escape", "param_cancel"),
                              ("r", "transport_monitor"), ("c", "position"), ("s", "selection"),
                              ("i", "items"), ("a", "armed"), ("n", "markers"), ("g", "tempo"), ("d", "routing")):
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

    def test_universal_layer_preserves_profile_keys_and_is_only_active_in_reaper(self):
        from kasa_sr.core.models import AccessibleNode, Role
        from test_profile_application_keys import runtime
        for profile in ("standard", "navigator", "classic"):
            rt = runtime(profile, AccessibleNode("a", "Track", Role.LIST_ITEM, "reaper"))
            with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10):
                self.assertIsNone(rt._reaper_key("kasa+tab"))
                if profile != "classic":
                    self.assertIsNone(rt._reaper_key("kasa+z"))
                    self.assertIsNone(rt._reaper_key("n"))
                self.assertEqual(rt._reaper_key(reaper.UNIVERSAL_LAYER), "reaper:layer")
                self.assertEqual(rt._reaper_key("n"), "reaper:markers")
                self.assertIsNone(rt._reaper_key("n"))
                self.assertEqual(rt._reaper_key(reaper.UNIVERSAL_LAYER), "reaper:layer")
                rt._focus_state.return_value = True, False
                self.assertIsNone(rt._reaper_key("d"))
                rt._focus_state.return_value = False, False
                rt._focus_node.return_value = AccessibleNode("b", "Other", Role.WINDOW, "chrome")
                self.assertIsNone(rt._reaper_key(reaper.UNIVERSAL_LAYER))
            for layout in ("desktop", "laptop"):
                im = InputManager()
                im.apply_profile(profile, layout)
                self.assertFalse(im.is_bound(reaper.UNIVERSAL_LAYER))

    def test_profile_shortcuts_and_native_osara_keys(self):
        for profile in ("standard", "classic", "navigator"):
            for layout in ("desktop", "laptop"):
                im = InputManager()
                im.apply_profile(profile, layout)
                router = reaper.Router()
                def route(key):
                    return router.route(key, 5, active=True, enabled=True, classic=profile == "classic")
                for key in ("up", "down", "shift+up", "ctrl+left", "ctrl+right", "ctrl+shift+space",
                            "space", "f5", "f6", "ctrl+s", "ctrl+tab"):
                    self.assertIsNone(route(key), (profile, layout, key))
                for key in ("kasa+tab", "kasa+t", "kasa+b", "kasa+1", "kasa+f2", "kasa+3", "kasa+pagedown"):
                    self.assertEqual(route(reaper.UNIVERSAL_LAYER), "reaper:layer")
                    self.assertIsNone(route(key), (profile, layout, key))
                    self.assertIsNone(route("j"))
                if profile != "standard":
                    self.assertEqual(im.bindings["kasa+tab"].command, "say_focus")
                for key, command in (("j", "last"), ("k", "status")):
                    self.assertEqual(route(reaper.UNIVERSAL_LAYER), "reaper:layer")
                    self.assertEqual(route(key), "reaper:" + command)
                    self.assertIsNone(route(key))

    def test_all_profiles_dispatch_read_only_reaper_layer(self):
        from kasa_sr.core.models import AccessibleNode, Role
        from test_profile_application_keys import runtime
        for profile in ("standard", "navigator", "classic"):
            rt = runtime(profile, AccessibleNode("a", "Track", Role.LIST_ITEM, "reaper"))
            rt._key_event_sequence = 12
            rt._reaper_bridge = Mock()
            rt._reaper_bridge.request.return_value = "Edit cursor 2: 120 BPM"
            def inline(*args, target, **kwargs):
                return Mock(start=target)
            with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10), \
                 patch("kasa_sr.platform_win.runtime.threading.Thread", side_effect=inline):
                rt._reaper_dispatch("tempo", (10, 12))
                rt._reaper_bridge.request.assert_called_once()
                self.assertEqual(rt._reaper_bridge.request.call_args.args, ("tempo",))
                rt._reaper_bridge.request.reset_mock()
                rt._reaper_dispatch("tempo", (10, 11))
                rt._reaper_bridge.request.assert_not_called()
                rt.sr.speech.asleep = True
                rt._reaper_dispatch("tempo", (10, 12))
                rt._reaper_bridge.request.assert_not_called()

    def test_watchdog_only_records_health_metadata(self):
        self.assertEqual(reaper.bridge_health(reaper.NOT_CONNECTED), (False, "not_connected"))
        self.assertEqual(reaper.bridge_health("Unsupported REAPER command."), (False, "unsupported_command"))
        self.assertEqual(reaper.bridge_health("The REAPER command could not be completed."), (False, "command_failed"))
        self.assertEqual(reaper.bridge_health("Routing for Private Project. Track Send 1."), (True, ""))
        self.assertIsNone(reaper.bridge_health("REAPER is busy. Try again."))
        self.assertIsNone(reaper.bridge_health(""))

    def test_transport_feedback_retries_latest_only_when_idle(self):
        feedback = reaper.TransportFeedback()
        recording = "Transport: Recording. Repeat off."
        stopped = "Transport: Stopped. Repeat off."
        self.assertEqual(feedback.pending(recording), recording)
        self.assertEqual(feedback.pending(recording), recording)  # not yet spoken
        self.assertEqual(feedback.pending(stopped), stopped)  # replace a missed transition
        feedback.mark_spoken(stopped)
        self.assertEqual(feedback.pending(stopped), "")
        self.assertEqual(feedback.pending("REAPER is busy. Try again."), "")
        paused = "Transport: Recording paused. Repeat on."
        self.assertEqual(feedback.pending(paused), paused)
        feedback.mark_spoken(paused)
        self.assertEqual(feedback.pending(paused), "")

    def test_background_bridge_cannot_change_project_and_does_not_wait_on_active_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            bridge = reaper.Bridge(Path(tmp), timeout=5)
            for command in ("volume_up", "param_prepare", "param_preview_up", "param_apply"):
                self.assertEqual(bridge.request(command, background=True),
                                 "Unsupported REAPER background command.")
            with bridge.lock:
                self.assertEqual(bridge.request("transport", background=True), "REAPER is busy. Try again.")
            start = time.monotonic()
            self.assertEqual(bridge.request("transport", background=True), reaper.NOT_CONNECTED)
            self.assertLess(time.monotonic() - start, 1.0)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_dialog_keys_context_and_column_exposure(self):
        from kasa_sr.core.models import AccessibleNode, Role, TableCellInfo
        node = AccessibleNode("row", "Action", Role.ROW, "reaper", window_title="Actions: Main")
        self.assertEqual(reaper.dialog_command("ctrl+shift+f", node), "dialog_filter")
        self.assertEqual(reaper.dialog_command("kasa+ctrl+0", node), "dialog_column:10")
        node.window_title = "Song - REAPER"
        self.assertIsNone(reaper.dialog_command("ctrl+shift+f", node))
        node.window_title = "Render Queue"
        self.assertEqual(reaper.dialog_command("kasa+ctrl+2", node), "dialog_column:2")
        self.assertIsNone(reaper.dialog_command("ctrl+shift+c", node))
        first = AccessibleNode("c1", "Action", Role.CELL, table_cell=TableCellInfo(1, 1))
        second = AccessibleNode("c2", "Enabled", Role.CELL, table_cell=TableCellInfo(1, 2))
        self.assertIn("Enabled", reaper.column_words(node, [second, first], 2))
        self.assertEqual(reaper.column_words(node, [first], 2), "")
        second.is_protected = True
        self.assertEqual(reaper.column_words(node, [first, second], 2), "")
        node.name = "Render, mixdown"
        self.assertEqual(reaper.column_words(node, [], 2), "")
        node.name = "Render\tReady"
        self.assertEqual(reaper.column_words(node, [], 2), "Column 2, Ready")

    def test_dialog_targets_and_monitor_keys(self):
        from kasa_sr.core.models import AccessibleNode, Role, State
        filter_node = AccessibleNode("a", "Filter:", Role.EDIT)
        self.assertEqual(reaper.dialog_target_score("dialog_filter", filter_node), 2)
        filter_node.states = State.OFFSCREEN
        self.assertEqual(reaper.dialog_target_score("dialog_filter", filter_node), 0)
        self.assertEqual(reaper.dialog_target_score("dialog_close", AccessibleNode("b", "Add", Role.BUTTON)), 0)
        self.assertEqual(reaper.dialog_target_score("dialog_close", AccessibleNode("c", "Close", Role.BUTTON)), 2)
        router = reaper.Router()
        for key, action in (("shift+home", "monitor_save"), ("ctrl+home", "monitor_read")):
            router.route("kasa+z", 1, active=True, enabled=True)
            self.assertEqual(router.route(key, 1, active=True, enabled=True), "reaper:" + action)
            self.assertIsNone(router.route(key, 1, active=True, enabled=True))

    def test_parameter_apply_requires_current_received_preview(self):
        from kasa_sr.core.models import AccessibleNode, Role
        from test_profile_application_keys import runtime
        rt = runtime("classic", AccessibleNode("a", "Track", Role.LIST_ITEM, "reaper"))
        rt._key_event_sequence = 12
        rt._reaper_bridge = Mock()
        rt._reaper_bridge.request.return_value = "Preview: Frequency, 440 Hz. Not applied."
        def inline(*args, target, **kwargs):
            return Mock(start=target)
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=5), \
             patch("kasa_sr.platform_win.runtime.threading.Thread", side_effect=inline):
            rt._reaper_dispatch("param_apply", (5, 12))
            rt._reaper_bridge.request.assert_not_called()
            rt._reaper_dispatch("param_preview_up", (5, 12))
            self.assertEqual(rt._reaper_preview_ready[0], 5)
            rt._reaper_dispatch("layer", (5, 12))
            rt._reaper_bridge.request.return_value = "Applied."
            rt._reaper_dispatch("param_apply", (5, 12))
            self.assertEqual(rt._reaper_bridge.request.call_args.args, ("param_apply",))
            self.assertIsNone(rt._reaper_preview_ready)
            rt._reaper_bridge.request.reset_mock()
            rt._reaper_dispatch("param_apply", (5, 12))
            rt._reaper_bridge.request.assert_not_called()
            rt._reaper_bridge.request.return_value = "REAPER is busy. Try again."
            rt._reaper_dispatch("param_preview_up", (5, 12))
            self.assertIsNone(rt._reaper_preview_ready)
            rt._reaper_preview_ready = (5, time.monotonic() - 31)
            rt._reaper_bridge.request.reset_mock()
            rt._reaper_dispatch("param_apply", (5, 12))
            rt._reaper_bridge.request.assert_not_called()

    def test_reaper_dialog_runtime_never_invokes_add_fx_close(self):
        from types import SimpleNamespace as NS
        from kasa_sr.core.models import AccessibleNode, Role
        from test_profile_application_keys import runtime
        focus_node = AccessibleNode("a", "Filter", Role.EDIT, "reaper", window_title="Add FX to: Track 1")
        rt = runtime("classic", focus_node)
        rt._key_event_sequence = 11
        rt._focus_state = Mock(return_value=(False, False))
        root = Mock(CurrentClassName="#32770")
        target = Mock(CurrentIsKeyboardFocusable=True)
        close = AccessibleNode("b", "Close", Role.BUTTON, "reaper")
        found = Mock(Length=1)
        found.GetElement.return_value = target
        root.FindAll.return_value = found
        reader = Mock()
        reader.focused_element.return_value = root
        reader.element_to_node.side_effect = lambda el: focus_node if el is root else close
        reader.set_focus_to.return_value = True
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=5):
            rt._reaper_dialog_now(reader, "dialog_close", 11, 5)
        reader.set_focus_to.assert_called_once_with(target)
        reader.activate.assert_not_called()

    def test_monitor_object_read_does_not_move_focus_and_rejects_other_dialogs(self):
        from kasa_sr.core.models import AccessibleNode, Role
        from test_profile_application_keys import runtime
        focus_node = AccessibleNode("a", "Frequency", Role.SLIDER, "reaper", window_title="FX: ReaEQ",
                                    automation_id="100", class_name="Slider", value="440 Hz")
        rt = runtime("classic", focus_node)
        rt._key_event_sequence = 12
        rt._focus_state = Mock(return_value=(False, False))
        root = Mock(CurrentClassName="#32770")
        target = Mock()
        found = Mock(Length=1)
        found.GetElement.return_value = target
        root.FindAll.return_value = found
        reader = Mock()
        reader.focused_element.return_value = root
        reader.runtime_key.return_value = "dialog-root"
        current = AccessibleNode("a", "Frequency", Role.SLIDER, "reaper", window_title="FX: ReaEQ",
                                 automation_id="100", class_name="Slider", value="880 Hz")
        reader.element_to_node.side_effect = lambda el: focus_node if el is root else current
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=5):
            rt._reaper_dialog_now(reader, "monitor_save", 12, 5)
            rt._reaper_dialog_now(reader, "monitor_read", 12, 5)
            self.assertIn("880 Hz", rt.say.call_args.args[0])
            reader.runtime_key.return_value = "different-dialog"
            rt._reaper_dialog_now(reader, "monitor_read", 12, 5)
            self.assertIn("No monitor control", rt.say.call_args.args[0])
        reader.set_focus_to.assert_not_called()
        reader.activate.assert_not_called()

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
        self.assertIsNone(route("kasa+tab"))
        self.assertIsNone(route("kasa+pagedown"))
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


    def test_lua_mixer_and_parameter_review_with_mocked_reaper(self):
        # Execute the actual companion in Lua, with a fake DAW and no mailbox I/O.
        lua = ctypes.CDLL(ctypes.util.find_library("lua5.4"))
        lua.luaL_newstate.restype = ctypes.c_void_p
        lua.luaL_openlibs.argtypes = (ctypes.c_void_p,)
        lua.luaL_loadstring.argtypes = (ctypes.c_void_p, ctypes.c_char_p)
        lua.lua_pcallk.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_longlong, ctypes.c_void_p)
        lua.lua_tolstring.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p)
        lua.lua_tolstring.restype = ctypes.c_char_p
        lua.lua_close.argtypes = (ctypes.c_void_p,)
        code = r"""
local selected, project, now, playing, count, envelopes, override = "a", "project", 1, 0, 1, 0, -1
local values = {D_VOL=1, D_PAN=0, I_AUTOMODE=0, I_PANMODE=3}
local ext, deferred, changes, undo, guid = "", nil, 0, 0, "effect1"
local repeat_setting, item_count, marker_count = 0, 1, 2
local fxvalue, fxwrites, revision, step, is_toggle = .25, 0, 0, 0, false
local ident, enabled, offline, fxenv = "param-id", true, false, false
reaper = {
  RecursiveCreateDirectory=function() end, time_precise=function() return now end,
  GetExtState=function() return ext end, SetExtState=function(_,_,v) ext=v end,
  DeleteExtState=function() ext="" end, atexit=function() end,
  defer=function(f) deferred=f end,
  EnumProjects=function() return project end, GetSelectedTrack2=function() return selected end,
  GetTrackName=function(t) return true, t end, GetTrackGUID=function(t) return "guid-"..t end,
  GetMediaTrackInfo_Value=function(_,k) return values[k] or 0 end,
  GetPlayStateEx=function() return playing end, CountSelectedTracks2=function() return count end,
  EnumProjectMarkers3=function(_,i)
    assert(i<=100)
    if i>=marker_count then return 0 end
    if i==0 then return 1,false,1,0,"Start",7 end
    return 1,true,2,6,"Chorus",i+10
  end,
  TimeMap_GetTimeSigAtTime=function(_,t) if t==2 then return 4,4,120 else return 3,4,130 end end,
  GetMasterTrack=function() return "master" end, GetParentTrack=function() return nil end,
  GetTrackNumSends=function(_,cat) if cat==1 then return 2 else return 1 end end,
  GetTrackSendName=function(_,i) return true,({ "Headphones 1/2", "Speakers 3/4", "Reverb" })[i+1] end,
  GetTrackReceiveName=function(_,i) assert(i==0); return true,"Vocal" end,
  GetTrackSendInfo_Value=function(_,cat,i,k)
    if k=="D_VOL" then return cat==-1 and .5 or 1 end
    if k=="B_MUTE" then return cat==1 and i==1 and 1 or 0 end
    if k=="I_SENDMODE" then return cat==0 and 3 or 0 end
    error("unexpected property")
  end,
  GetSetRepeatEx=function(_,v) assert(v==-1); return repeat_setting end,
  GetCursorPositionEx=function() return 2 end, GetPlayPositionEx=function() return 7 end,
  format_timestr_pos=function(t) return tostring(t) end, GetProjectName=function() return "Test" end,
  GetSet_LoopTimeRange2=function(_,set,loop,_,_,seek) assert(not set and not seek); if loop then return 4,9 end; return 1,3 end,
  CountSelectedMediaItems=function() return item_count end,
  GetSelectedMediaItem=function(_,i) assert(i<20); return i end,
  GetActiveTake=function() return "take" end, GetTakeName=function() return "Audio" end,
  GetMediaItem_Track=function() return "a" end,
  GetMediaItemInfo_Value=function(_,k) return ({D_POSITION=3,D_LENGTH=4,B_MUTE=1,C_LOCK=1})[k] or 0 end,
  GetMediaItemTakeInfo_Value=function() return 1 end,
  CountTracks=function() return 1 end, GetTrack=function() return "a" end,
  CountTrackEnvelopes=function() return envelopes end, GetGlobalAutomationOverride=function() return override end,
  Undo_BeginBlock2=function() end, Undo_EndBlock2=function() undo=undo+1 end,
  SetMediaTrackInfo_Value=function(_,k,v) changes=changes+1; values[k]=v; return true end,
  TrackList_AdjustWindows=function() end, UpdateArrange=function() end,
  TrackFX_GetCount=function() return 3 end,
  TrackFX_GetNumParams=function(_,i) assert(i>=0 and i<3); return ({2,0,1})[i+1] end,
  TrackFX_GetFXGUID=function(_,i) return guid..i end, TrackFX_GetFXName=function(_,i) return true,"FX"..i end,
  TrackFX_GetParamName=function(_,_,i) return true,"Param"..i end,
  TrackFX_GetFormattedParamValue=function(_,i,j) return i~=2, "440 Hz" end,
  TrackFX_GetParamNormalized=function() return fxvalue end,
  TrackFX_GetParamIdent=function() return true,ident end,
  TrackFX_GetParamFromIdent=function(_,_,id) return id==ident and 0 or -1 end,
  TrackFX_GetParameterStepSizes=function() return true,step,0,0,is_toggle end,
  TrackFX_GetEnabled=function() return enabled end, TrackFX_GetOffline=function() return offline end,
  GetProjectStateChangeCount=function() return revision end,
  GetFXEnvelope=function(_,_,_,create) assert(not create); return fxenv and "envelope" or nil end,
  TrackFX_SetParamNormalized=function(_,_,i,v) assert(i==0); fxvalue=v; fxwrites=fxwrites+1; revision=revision+1; return true end,
  TrackFX_FormatParamValueNormalized=function(_,_,_,v) return true,string.format("%.1f units",v*100) end
}
io.open=function() return nil end
do
""" + Path(reaper.__file__).with_name("reaper_bridge.lua").read_text() + r"""
end
local execute
for i=1,20 do
  local name,value=debug.getupvalue(deferred,i)
  if name=="execute" then execute=value; break end
end
assert(execute)
assert(execute("volume_up"):find("refused"))
assert(execute("mixer"):find("0.0 decibels"))
assert(execute("volume_up"):find("1.0 decibels"))
assert(changes==1 and undo==1)
assert(execute("volume_up"):find("refused"))
execute("mixer"); selected="b"; assert(execute("pan_left"):find("refused")); selected="a"
execute("mixer"); playing=1; assert(execute("volume_down"):find("refused")); playing=0
execute("mixer"); now=22; assert(execute("pan_right"):find("refused"))
execute("mixer"); values.D_VOL=.5; assert(execute("volume_up"):find("refused"))
envelopes=1; assert(execute("mixer"):find("Read only")); envelopes=0
count=2; assert(execute("mixer"):find("Read only")); count=1
override=4; assert(execute("mixer"):find("Read only")); override=-1
execute("mixer"); values.I_PANMODE=6; assert(execute("pan_left"):find("not supported")); values.I_PANMODE=3
execute("mixer"); assert(execute("pan_right"):find("5 percent right"))
assert(changes==2 and undo==2)
assert(execute("param_first"):find("Param0, 440 Hz"))
assert(execute("param_next"):find("Param1, 440 Hz"))
assert(execute("param_next"):find("25.0 percent of parameter range"))
assert(execute("param_next"):find("Last exposed"))
assert(execute("param_prev"):find("Param1, 440 Hz"))
guid="replacement"; assert(execute("param_read"):find("selection changed"))
assert(changes==2 and undo==2)
assert(execute("transport")=="Transport: Stopped. Repeat off.")
playing=5; repeat_setting=1; assert(execute("transport")=="Transport: Recording. Repeat on.")
playing=6; assert(execute("transport")=="Transport: Recording paused. Repeat on.")
assert(execute("position"):find("Edit cursor 2") and execute("position"):find("Play position 7"))
assert(execute("status"):find("Recording paused"))
playing=0; assert(not execute("position"):find("Play position"))
assert(execute("selection"):find("duration 2.000 seconds") and execute("selection"):find("duration 5.000 seconds"))
assert(execute("items"):find("Audio") and execute("items"):find("length 4.000 seconds") and execute("items"):find("locked"))
item_count=21; assert(execute("items"):find("First 20")); item_count=0; assert(execute("items"):find("No media"))
assert(execute("armed"):find("No record armed")); values.I_RECARM=1; assert(execute("armed"):find("Track 1"))
assert(changes==2 and undo==2)
assert(execute("markers"):find("Marker 7, Start"))
assert(execute("markers"):find("Region 11, Chorus") and execute("markers"):find("contains edit cursor"))
marker_count=101; assert(execute("markers"):find("First 100")); marker_count=0
assert(execute("markers"):find("No project markers")); marker_count=2
assert(execute("tempo"):find("120.00 BPM, 4 over 4",1,true))
assert(not execute("tempo"):find("Play position"))
playing=1; assert(execute("tempo"):find("130.00 BPM, 3 over 4",1,true)); playing=0
values.B_MAINSEND=1
local route=execute("routing")
assert(route:find("Master send: enabled",1,true))
assert(route:find("Track send 1, Reverb",1,true) and route:find("post effects",1,true))
assert(route:find("Receive 1, Vocal",1,true) and route:find("-6.0 decibels",1,true))
assert(route:find("Hardware output 1, Headphones 1/2",1,true))
assert(route:find("Hardware output 2, Speakers 3/4, 0.0 decibels, muted",1,true))
selected="master"; assert(not execute("routing"):find("Master send")); selected="a"
count=2; assert(execute("routing"):find("Select exactly one")); count=1
assert(changes==2 and undo==2 and fxwrites==0)

-- The effect edit is separate from read-only review. Preview never writes.
execute("param_first")
assert(execute("param_apply"):find("not prepared"))
assert(execute("param_prepare"):find("Edit ready"))
assert(execute("param_apply"):find("No changed value"))
execute("param_prepare")
assert(execute("param_preview_up"):find("26.0 units"))
assert(execute("param_fine_down"):find("25.9 units"))
assert(fxwrites==0 and undo==2 and fxvalue==.25)
assert(execute("transport"):find("Stopped")) -- monitoring cannot cancel the transaction
assert(execute("param_apply"):find("Applied"))
assert(fxwrites==1 and undo==3 and math.abs(fxvalue-.259)<1e-9)
assert(execute("param_apply"):find("not prepared"))
execute("param_prepare"); execute("param_preview_up")
assert(execute("param_cancel"):find("canceled")); assert(execute("param_apply"):find("not prepared"))
execute("param_prepare"); execute("param_preview_up"); revision=revision+1
assert(execute("param_apply"):find("refused"))
execute("param_prepare"); execute("param_preview_up"); fxvalue=.40
assert(execute("param_apply"):find("refused"))
execute("param_prepare"); execute("param_preview_up"); playing=1
assert(execute("param_apply"):find("refused")); playing=0
execute("param_prepare"); execute("param_preview_up"); selected="b"
assert(execute("param_apply"):find("refused")); selected="a"
execute("param_prepare"); execute("param_preview_up"); now=now+31
assert(execute("param_apply"):find("expired"))
execute("param_prepare"); execute("param_preview_up"); execute("param_next")
assert(execute("param_apply"):find("not prepared")); execute("param_first")
step=.1; assert(execute("param_prepare"):find("read only")); step=0
offline=true; assert(execute("param_prepare"):find("offline")); offline=false
enabled=false; assert(execute("param_prepare"):find("bypassed")); enabled=true
fxenv=true; assert(execute("param_prepare"):find("automation envelope")); fxenv=false
ident=":bypass"; assert(execute("param_prepare"):find("stable identity")); ident="param-id"
assert(fxwrites==1 and undo==3)
is_toggle=true; fxvalue=0; execute("param_prepare")
assert(execute("param_preview_up"):find("100.0 units"))
assert(execute("param_apply"):find("Applied")); assert(fxvalue==1 and fxwrites==2 and undo==4)
"""
        state = lua.luaL_newstate()
        self.assertTrue(state)
        try:
            lua.luaL_openlibs(state)
            self.assertEqual(lua.luaL_loadstring(state, code.encode()), 0, lua.lua_tolstring(state, -1, None))
            self.assertEqual(lua.lua_pcallk(state, 0, 0, 0, 0, None), 0, lua.lua_tolstring(state, -1, None))
        finally:
            lua.lua_close(state)
