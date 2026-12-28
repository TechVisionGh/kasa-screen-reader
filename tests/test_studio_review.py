"""Synthetic UIA fixtures: no commercial DAW or Windows installation required."""
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

from kasa_sr.apps.studio_review import (ADJUSTMENT_PROFILES, NumericRange, ReviewDeadline, ReviewItem, SECTIONS, PRO_TOOLS_SECTIONS,
                                         RESOLVE_SECTIONS, ordered, review_profile, section_for, value_text)
from kasa_sr.core.input_manager import InputManager, canonical_gesture
from kasa_sr.platform_win import studio_review as adapter


class Element:
    def __init__(self, key, name, role, *children, **flags):
        self.props = {adapter.RUNTIME: (1, key), adapter.PID: 42, adapter.TYPE: role,
                      adapter.NAME: name, adapter.OFFSCREEN: False, adapter.PASSWORD: False,
                      adapter.FOCUSABLE: True, adapter.ENABLED: True, adapter.FOCUSED: False}
        self.props.update({getattr(adapter, k.upper()): v for k, v in flags.items()})
        self.children = children
        self.SetFocus = Mock(side_effect=lambda: self.props.update({adapter.FOCUSED: True}))
        self.Invoke = Mock()
        self.GetCurrentPattern = Mock()
        self.BuildUpdatedCache = Mock(return_value=self)

    def GetCachedPropertyValue(self, prop):
        return self.props.get(prop)

    def GetCachedPropertyValueEx(self, prop, ignore_default):
        assert ignore_default
        return self.props.get(prop)

    def GetCachedChildren(self):
        return NS(Length=len(self.children), GetElement=lambda i: self.children[i])

    def GetRuntimeId(self):
        return self.props[adapter.RUNTIME]

    def __getattr__(self, name):
        ids = {"CurrentProcessId": adapter.PID, "CurrentName": adapter.NAME,
               "CurrentControlType": adapter.TYPE, "CurrentIsPassword": adapter.PASSWORD,
               "CurrentIsOffscreen": adapter.OFFSCREEN, "CurrentIsEnabled": adapter.ENABLED,
               "CurrentIsKeyboardFocusable": adapter.FOCUSABLE, "CurrentHasKeyboardFocus": adapter.FOCUSED,
               "CachedLabeledBy": adapter.LABELED_BY}
        if name not in ids:
            raise AttributeError(name)
        return self.props.get(ids[name])


def reader_for(*children):
    root = Element(0, "Cubase", 50032, *children)
    cache = NS(AddProperty=Mock())
    reader = NS(_uia=NS(ElementFromHandle=Mock(return_value=root),
                       CreateCacheRequest=Mock(return_value=cache), ControlViewCondition=object()))
    return reader, root


class StudioReviewTests(unittest.TestCase):
    def test_exposed_channel_context_and_states(self):
        gain1 = Element(2, "Volume", 50015, value="-6 dB")
        gain2 = Element(4, "Volume", 50015, range=0)
        mute = Element(5, "Mute", 50002, toggle=0)
        track1 = Element(1, "Vocals", 50007, gain1, selected=True)
        track2 = Element(3, "Guitar", 50007, gain2, mute)
        reader, _ = reader_for(Element(6, "Track list", 50008, track1, track2))
        found, limited = adapter.scan(reader, 100, 42, lambda: True)
        self.assertFalse(limited)
        items = [item for item, _ in found]
        self.assertEqual(len(items), 5)
        self.assertIn("Vocals, Volume, slider, -6 dB", items[1].speech())
        self.assertIn("Guitar, Volume, slider, 0", items[3].speech())
        self.assertIn("not checked", items[4].speech())
        self.assertIn("selected", items[0].speech())
        self.assertNotIn("checked", items[1].speech())
        self.assertEqual(ordered(items)[0].section, SECTIONS[0])
        self.assertEqual(section_for("Record Enable", ("Track",)), SECTIONS[1])
        self.assertEqual(section_for("Play", ("Transport",)), SECTIONS[2])

    def test_pro_tools_and_resolve_categories_and_values(self):
        fader = Element(1, "Volume", 50015, range=-6.0)
        clip = Element(2, "Lead vocal", 50007, selected=True)
        reader, _ = reader_for(Element(3, "Clip list", 50008, clip),
                               Element(4, "Mix window", 50026, fader),
                               Element(5, "Transport", 50026, Element(6, "Record", 50000)))
        found, _ = adapter.scan(reader, 100, 42, lambda: True, program="protools")
        items = ordered(item for item, _ in found)
        self.assertEqual([item.section for item in items], list(PRO_TOOLS_SECTIONS[:3]))
        self.assertIn("Lead vocal, list item, selected", items[0].speech())
        self.assertIn("Volume, slider, -6", items[1].speech())
        self.assertEqual(review_profile("protools").keys["r"], PRO_TOOLS_SECTIONS[2])
        self.assertEqual(section_for("Record Enable", ("Track",), "protools"), PRO_TOOLS_SECTIONS[1])
        self.assertTrue(adapter.focus_item(reader, 100, 42, items[0], lambda: True))
        clip.Invoke.assert_not_called()
        reader, _ = reader_for(Element(7, "Media Pool", 50026, Element(8, "Interview", 50007)),
                               Element(9, "Timeline", 50026, Element(10, "Play", 50000)),
                               Element(11, "Inspector", 50026, Element(12, "Opacity", 50015, value="75%")))
        found, _ = adapter.scan(reader, 100, 42, lambda: True, program="resolve")
        items = ordered(item for item, _ in found)
        self.assertEqual([item.section for item in items], list(RESOLVE_SECTIONS[:3]))
        self.assertIn("Opacity, slider, 75%", items[2].speech())
        self.assertEqual(review_profile("resolve").keys["b"], RESOLVE_SECTIONS[0])
        self.assertEqual(review_profile("resolve").keys["t"], RESOLVE_SECTIONS[1])
        self.assertEqual(review_profile("resolve").keys["i"], RESOLVE_SECTIONS[2])

    def test_contextual_static_labels_are_read_only_not_dropped_or_invented(self):
        clip_title = Element(1, "Interview.mov", 50020, focusable=False)
        timecode = Element(2, "00:01:02:03", 50020, focusable=False)
        arbitrary = Element(3, "About the project", 50020, focusable=False)
        reader, _ = reader_for(Element(4, "Media Pool", 50026, clip_title),
                               Element(5, "Timeline", 50026, timecode), arbitrary)
        found, _ = adapter.scan(reader, 100, 42, lambda: True, program="resolve")
        items = [item for item, _ in found]
        self.assertEqual([item.name for item in items], ["Interview.mov", "00:01:02:03"])
        for item in items:
            self.assertIn("review only", item.speech())
            self.assertIn("text", item.speech())
            self.assertFalse(item.can_focus)
            self.assertFalse(adapter.focus_item(reader, 100, 42, item, lambda: True))
        clip_title.SetFocus.assert_not_called()
        timecode.SetFocus.assert_not_called()
        self.assertEqual([item.name for item, _ in adapter.scan(reader, 100, 42, lambda: True)[0]], ["00:01:02:03"])

    def test_all_daw_profiles_read_explicit_linked_plugin_parameters_without_actions(self):
        for program in ("cubase", "fl", "protools", "ableton", "studioone", "reaper", "resolve", "cakewalk", "virtualdj"):
            with self.subTest(program=program):
                label = Element(1, "Cutoff frequency", 50020, focusable=False)
                slider = Element(2, "", 50015, labeled_by=label, range=440, range_min=20,
                                 range_max=20000, range_step=1, range_read_only=False)
                reader, _ = reader_for(Element(3, "VST plug-in", 50026, label, slider))
                items = [item for item, _ in adapter.scan(reader, 100, 42, lambda: True, program=program)[0]]
                result = next(i for i in items if i.role == 50015)
                self.assertIn("Cutoff frequency, slider, linked label, 440", result.speech())
                self.assertIn("review only", result.speech())
                self.assertFalse(result.can_focus)
                self.assertFalse(result.can_adjust)
                self.assertFalse(result.can_toggle)
                self.assertFalse(adapter.focus_item(reader, 100, 42, result, lambda: True))
                slider.SetFocus.assert_not_called()
                slider.GetCurrentPattern.assert_not_called()

    def test_studio_linked_label_rejects_foreign_hidden_duplicate_and_secret_targets(self):
        for invalid in ("foreign", "hidden", "duplicate", "secret", "outside"):
            label = Element(1, "Secret key" if invalid == "secret" else "Cutoff", 50020, focusable=False)
            if invalid == "foreign": label.props[adapter.PID] = 99
            if invalid == "hidden": label.props[adapter.OFFSCREEN] = True
            slider = Element(2, "", 50015, labeled_by=label, range=440)
            children = [slider] if invalid == "outside" else [slider, label]
            if invalid == "duplicate": children.append(Element(1, "Duplicate", 50020))
            reader, _ = reader_for(*children)
            items = [item for item, _ in adapter.scan(reader, 100, 42, lambda: True, program="cubase")[0]]
            self.assertFalse(any(i.role == 50015 for i in items), invalid)
            slider.SetFocus.assert_not_called()
            slider.GetCurrentPattern.assert_not_called()

    def test_virtualdj_fallback_review_never_adjusts_decks(self):
        label = Element(1, "BPM", 50020, focusable=False)
        mixer = Element(2, "Crossfader", 50015, range=0, range_min=-1, range_max=1, range_step=.1, range_read_only=False)
        reader, _ = reader_for(Element(3, "Deck 1", 50026, label), mixer)
        items = [item for item, _ in adapter.scan(reader, 100, 42, lambda: True, program="virtualdj")[0]]
        self.assertEqual([i.section for i in items], ["Decks and playback", "Mixer and effects"])
        self.assertFalse(any(i.can_adjust or i.can_toggle for i in items))
        from kasa_sr.apps.studio_review import STUDIO_VISUAL_PROFILES
        self.assertEqual(STUDIO_VISUAL_PROFILES["virtualdj_visual"], "virtualdj")

    def test_deadline_reports_once_and_only_a_new_success_recovers(self):
        from kasa_sr.core.watchdog import WatchdogHealth
        clock = Mock(return_value=0)
        health = WatchdogHealth(Mock(), clock=clock)
        report = lambda ok, reason: health.record("studio_review_protools", ok, reason)
        attempt = ReviewDeadline(4, report, clock=clock)
        self.assertFalse(attempt.check())
        clock.return_value = 4
        self.assertTrue(attempt.check())
        self.assertFalse(attempt.check())
        attempt.finish(True)
        self.assertEqual(health.snapshot()["studio_review_protools"].state, "failed")
        self.assertEqual(health.snapshot()["studio_review_protools"].failures, 1)
        retry = ReviewDeadline(8, report, clock=clock)
        retry.finish(True)
        self.assertFalse(retry.check())
        self.assertEqual(health.snapshot()["studio_review_protools"].recoveries, 1)

    def test_unavailable_and_unknown_do_not_invent_state(self):
        item = ReviewItem((1,), 50002, "Mute", enabled=False, focusable=True)
        self.assertFalse(item.can_focus)
        self.assertIn("unavailable", item.speech())
        self.assertNotIn("checked", item.speech())
        self.assertEqual(value_text(None, float("nan")), "")
        self.assertEqual(value_text(None, False), "")
        self.assertEqual(value_text(None, 12.5), "12.5")

    def test_protected_foreign_and_hidden_subtrees_are_not_exposed(self):
        secret = Element(1, "password ABC", 50004, password=True, value="secret")
        foreign = Element(2, "foreign control", 50000, pid=99)
        hidden = Element(3, "hidden group", 50026, Element(4, "hidden child", 50000), offscreen=True)
        unknown = Element(5, "possibly protected", 50004, password=None, value="secret2")
        live = Element(6, "Play", 50000)
        reader, _ = reader_for(secret, foreign, hidden, unknown, live)
        found, _ = adapter.scan(reader, 100, 42, lambda: True)
        self.assertEqual([item.name for item, _ in found], ["Play"])

    def test_limit_and_stale_window(self):
        reader, _ = reader_for(*[Element(i, str(i), 50000) for i in range(1, 12)])
        found, limited = adapter.scan(reader, 100, 42, lambda: True, limit=3)
        self.assertEqual(len(found), 3)
        self.assertTrue(limited)
        self.assertEqual(adapter.scan(reader, 100, 42, lambda: False), ([], False))
        self.assertEqual(adapter.scan(reader, 100, 99, lambda: True), ([], False))

    def test_focus_never_invokes_and_rechecks_control(self):
        button = Element(1, "Record", 50000)
        reader, _ = reader_for(button)
        item = adapter.scan(reader, 100, 42, lambda: True)[0][0][0]
        self.assertTrue(adapter.focus_item(reader, 100, 42, item, lambda: True))
        button.SetFocus.assert_called_once()
        button.Invoke.assert_not_called()
        button.GetCurrentPattern.assert_not_called()
        button.SetFocus.reset_mock()
        button.props[adapter.NAME] = "Delete track"
        self.assertFalse(adapter.focus_item(reader, 100, 42, item, lambda: True))
        button.SetFocus.assert_not_called()

    def test_focus_rejects_duplicate_and_unavailable(self):
        a = Element(1, "Volume", 50015)
        b = Element(1, "Volume", 50015)
        reader, _ = reader_for(a, b)
        item = adapter.scan(reader, 100, 42, lambda: True)[0][0][0]
        self.assertFalse(adapter.focus_item(reader, 100, 42, item, lambda: True))
        a.SetFocus.assert_not_called()
        b.SetFocus.assert_not_called()
        reader, _ = reader_for(a)
        a.props[adapter.ENABLED] = False
        self.assertFalse(adapter.focus_item(reader, 100, 42, item, lambda: True))
        a.SetFocus.assert_not_called()

    def test_no_profile_key_is_overwritten(self):
        key = canonical_gesture("Kasa+Alt+Shift+J")
        for profile in ("standard", "classic", "navigator"):
            for layout in ("desktop", "laptop"):
                im = InputManager()
                im.apply_profile(profile, layout)
                self.assertEqual(im.bindings[key].command, "studio_review")
                self.assertNotIn(key, im.profile_keys)
                self.assertEqual(im.bindings[canonical_gesture("Kasa+Alt+J")].command,
                                 "open_community")

    def test_native_daw_keys_are_not_remapped_by_profiles(self):
        from kasa_sr.apps.studio import PROGRAMS
        from kasa_sr.core.models import AccessibleNode, Role
        from test_profile_application_keys import runtime
        names = {"cubase": "Cubase15", "fl": "FL64", "protools": "ProTools",
                 "ableton": "Ableton Live 12", "studioone": "Studio One", "cakewalk": "SONAR",
                 "resolve": "Resolve", "reaper": "REAPER", "capcut": "CapCut"}
        for profile in ("standard", "classic", "navigator"):
            for layout in ("desktop", "laptop"):
                for program in PROGRAMS:
                    if program.key == "virtualdj":
                        continue  # its opt-in guarded two-deck workflow has separate tests
                    app = names[program.key]
                    rt = runtime(profile, AccessibleNode("a", "Track", Role.LIST_ITEM, app))
                    rt.sr.input_manager.apply_profile(profile, layout)
                    rt.mode = "app"
                    with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10):
                        for key in ("space", "up", "down", "left", "right", "ctrl+s", "ctrl+tab", "f3", "f5", "f6", "f7", "f9", "shift+tab"):
                            self.assertIsNone(rt._app_key(key), (profile, layout, app, key))
                            self.assertFalse(rt.sr.input_manager.is_bound(key), (profile, layout, app, key))

    def test_request_is_scoped_and_cancels_protected(self):
        from kasa_sr.platform_win.runtime import WindowsRuntime
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.sr = NS(speech=NS(asleep=False))
        rt.mode = "app"
        rt._focus_state = Mock(return_value=(False, False))
        rt._studio_review_start = Mock(return_value="")
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10), \
             patch("kasa_sr.platform_win.uia_adapter.foreground_process_id", return_value=42), \
             patch("kasa_sr.platform_win.uia_adapter.process_name", return_value="Cubase15"):
            self.assertEqual(rt._studio_review_request(), "")
            rt._studio_review_start.assert_called_once_with(10, 42, "Cubase and Nuendo control review", program="cubase")
            rt._studio_review_start.reset_mock()
            rt._focus_state.return_value = True, False
            self.assertIn("protected", rt._studio_review_request())
            rt._studio_review_start.assert_not_called()
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10), \
             patch("kasa_sr.platform_win.uia_adapter.foreground_process_id", return_value=42), \
             patch("kasa_sr.platform_win.uia_adapter.process_name", return_value="chrome"):
            rt._focus_state.return_value = False, False
            self.assertEqual(rt._studio_review_request(), "")
            rt._studio_review_start.assert_called_once_with(10, 42, "Window control review", program="workplace")


    def test_request_supports_pro_tools_and_resolve_without_a_keyboard_profile_change(self):
        from kasa_sr.platform_win.runtime import WindowsRuntime
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.sr = NS(speech=NS(asleep=False))
        rt.mode = "app"
        rt._focus_state = Mock(return_value=(False, False))
        rt._studio_review_start = Mock(return_value="")
        for name, key, title in (("ProTools.exe", "protools", "Pro Tools"),
                                 ("Resolve.exe", "resolve", "DaVinci Resolve")):
            with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10), \
                 patch("kasa_sr.platform_win.uia_adapter.foreground_process_id", return_value=42), \
                 patch("kasa_sr.platform_win.uia_adapter.process_name", return_value=name):
                self.assertEqual(rt._studio_review_request(), "")
                rt._studio_review_start.assert_called_with(10, 42, title + " control review", program=key)
                rt.secure = True
                self.assertIn("protected", rt._studio_review_request())
                rt.secure = False

    def test_workplace_and_studio_extensions(self):
        from kasa_sr.apps.studio_review import WORK_SECTIONS, ABLETON_SECTIONS
        email = Element(1, "Subscriber number", 50004, value="0240000000")
        secret = Element(2, "PIN", 50004, value="do not read")
        hidden = Element(3, "Hidden", 50004, value="do not read", offscreen=True)
        passwd = Element(4, "Login", 50004, value="do not read", password=True)
        unknown = Element(5, "Unknown protection", 50004, password=None)
        button = Element(6, "Submit transaction", 50000)
        status = Element(7, "Invalid branch code", 50020, focusable=False)
        cell = Element(8, "Amount", 50029, value="120.50")
        reader, _ = reader_for(email, secret, hidden, passwd, unknown, button, status, cell)
        for program in ("access", "office", "workplace"):
            items = [i for i, _ in adapter.scan(reader, 100, 42, lambda: True, program=program)[0]]
            self.assertEqual([i.name for i in items], ["Subscriber number", "Submit transaction", "Invalid branch code", "Amount"])
            self.assertEqual([i.section for i in items], [WORK_SECTIONS[0], WORK_SECTIONS[2], WORK_SECTIONS[3], WORK_SECTIONS[1]])
            self.assertTrue(adapter.focus_item(reader, 100, 42, items[1], lambda: True))
            button.Invoke.assert_not_called()
            self.assertFalse(items[2].can_focus)
            self.assertNotIn("do not read", " ".join(i.speech() for i in items))
        reader, _ = reader_for(Element(9, "Session", 50026, Element(10, "Vocals", 50007)),
                               Element(11, "Devices", 50026, Element(12, "Gain", 50015, range=-3)),
                               Element(13, "Transport", 50026, Element(14, "Play", 50000)))
        found, _ = adapter.scan(reader, 100, 42, lambda: True, program="ableton")
        self.assertEqual([i.section for i, _ in found], list(ABLETON_SECTIONS[:3]))

    def test_banking_and_telecom_review_never_moves_focus(self):
        from kasa_sr.apps.studio_review import BANK_SECTIONS, TELECOM_SECTIONS
        fields = [
            Element(1, "Account holder", 50004, value="Demo customer"),
            Element(2, "Available balance", 50020, value="100.00", focusable=False),
            Element(3, "Submit transfer", 50000),
            Element(4, "Pending", 50020, focusable=False),
            Element(5, "Password: demo secret", 50020),
            Element(6, "OTP", 50026, Element(7, "123456", 50020)),
            Element(8, "Record grid", 50028),
        ]
        reader, _ = reader_for(*fields)
        items = [i for i, _ in adapter.scan(reader, 100, 42, lambda: True, program="banking")[0]]
        self.assertEqual([i.section for i in items], [BANK_SECTIONS[i] for i in (0, 1, 2, 4, 3)])
        self.assertEqual(section_for("Balance", ("Customer",), "banking"), BANK_SECTIONS[1])
        self.assertNotIn("demo secret", " ".join(i.speech() for i in items))
        self.assertNotIn("123456", " ".join(i.speech() for i in items))
        for item in items:
            self.assertFalse(item.can_focus)
            self.assertIn("review only", item.speech())
            self.assertFalse(adapter.focus_item(reader, 100, 42, item, lambda: True))
        for field in fields:
            field.SetFocus.assert_not_called()
            field.Invoke.assert_not_called()
        fields = [
            Element(10, "Subscriber", 50004),
            Element(11, "SIM activation", 50000),
            Element(12, "Billing amount", 50020, value="10"),
            Element(13, "Open case", 50000),
            Element(14, "Request failed", 50020),
            Element(15, "CVV", 50020, value="999"),
        ]
        reader, _ = reader_for(*fields)
        items = [i for i, _ in adapter.scan(reader, 100, 42, lambda: True, program="telecom")[0]]
        self.assertEqual([i.section for i in items], list(TELECOM_SECTIONS[:5]))
        self.assertTrue(all(not i.can_focus for i in items))
        for field in fields:
            field.SetFocus.assert_not_called()
            field.Invoke.assert_not_called()
        forced = ReviewItem((1,), 50000, "Submit", enabled=True, focusable=True, program="banking")
        self.assertFalse(forced.can_focus)
        self.assertIn("review only", forced.speech())

    def test_business_review_resolves_only_explicit_foreground_labels_and_headers(self):
        label = Element(10, "Subscriber number", 50020, focusable=False)
        edit = Element(11, "", 50004, labeled_by=label, value="0240000000", read_only=False)
        column = Element(12, "Balance", 50035, focusable=False)
        row = Element(13, "Demo account", 50035, focusable=False)
        cell = Element(14, "", 50029, grid_row=0, grid_column=2,
                       row_headers=(row,), column_headers=(column,), value="100.00", read_only=True)
        grid = Element(15, "History", 50028, column, row, cell)
        reader, _ = reader_for(label, edit, grid)
        for program in ("banking", "telecom"):
            found, _ = adapter.scan(reader, 100, 42, lambda: True, program=program)
            items = {i.key[-1]: i for i, _ in found}
            self.assertEqual(items[11].name, "Subscriber number")
            self.assertIn("0240000000, editable", items[11].speech())
            self.assertEqual(items[14].grid_position, (1, 3))
            spoken = items[14].speech()
            self.assertIn("row 1, column 3", spoken)
            self.assertIn("row header Demo account", spoken)
            self.assertIn("column header Balance", spoken)
            self.assertIn("100.00, read only", spoken)
            self.assertFalse(items[14].can_focus)
        self.assertFalse(cell.SetFocus.called)
        self.assertFalse(cell.Invoke.called)
        ordinary = adapter.scan(reader, 100, 42, lambda: True, program="cubase")[0]
        self.assertTrue(all(i.grid_position is None for i, _ in ordinary))

    def test_business_review_never_guesses_grid_coordinates_or_editability(self):
        a = Element(1, "Other", 50029, grid_row=False, grid_column=0, read_only=1)
        b = Element(2, "Elsewhere", 50029, grid_row=0, grid_column=0)
        c = Element(3, "Result", 50025, focusable=False, grid_row=0, grid_column=0)
        reader, _ = reader_for(Element(4, "", 50028, a, c), b)
        items = {i.key[-1]: i for i, _ in adapter.scan(reader, 100, 42, lambda: True, program="telecom")[0]}
        self.assertIsNone(items[1].grid_position)
        self.assertIsNone(items[1].read_only)
        self.assertIsNone(items[2].grid_position)
        self.assertIn("data item", items[1].speech())
        self.assertNotIn("editable", items[1].speech())
        self.assertEqual(items[3].grid_position, (1, 1))
        self.assertEqual(items[3].section, "Records and tables")

    def test_business_review_rejects_unsafe_relationships_and_credential_ids(self):
        pin = Element(1, "Enter mobile PIN", 50020)
        external = Element(2, "External label", 50020)
        hidden = Element(3, "Hidden label", 50020, offscreen=True)
        safe_label = Element(4, "Amount", 50020)
        duplicate1 = Element(5, "First", 50020)
        duplicate2 = Element(5, "Second", 50020)
        fields = (
            Element(11, "Unmarked", 50004, labeled_by=pin, value="private1"),
            Element(12, "", 50004, labeled_by=external, value="private2"),
            Element(13, "", 50004, labeled_by=hidden, value="private3"),
            Element(14, "", 50004, automation_id="customerPIN", value="private4"),
            Element(15, "Code", 50004, automation_id="otp_code", value="private5"),
            Element(16, "", 50004, labeled_by=duplicate1, value="private6"),
            Element(17, "Cell", 50029, column_headers=(pin,), value="private7"),
            Element(18, "", 50004, labeled_by=safe_label, value="42"),
            Element(19, "", 50026, Element(20, "Child", 50020, value="private8"), labeled_by=pin),
        )
        reader, _ = reader_for(pin, hidden, safe_label, duplicate1, duplicate2, *fields)
        for program in ("banking", "telecom"):
            items = [i for i, _ in adapter.scan(reader, 100, 42, lambda: True, program=program)[0]]
            self.assertNotIn("private", " ".join(i.speech() for i in items))
            self.assertIn("42", " ".join(i.speech() for i in items))
            self.assertTrue(all(not i.can_focus for i in items))
        self.assertNotIn("External label", " ".join(i.speech() for i in items))

    def test_ableton_scene_browser_and_provider_status_are_not_guessed(self):
        from kasa_sr.apps.studio_review import ABLETON_SECTIONS
        scene = Element(1, "Scene 2", 50007, item_status="Queued", selected=True)
        loop = Element(2, "Loop", 50002, toggle=1)
        sample = Element(3, "Instrument Rack", 50024, expand_state=0, selected=False)
        invalid = Element(4, "Unknown", 50024, expand_state=False, item_status=123)
        sample_status = Element(5, "", 50020, focusable=False, item_status="Preview playing")
        reader, _ = reader_for(scene, loop, Element(7,"Browser",50026,sample,invalid,sample_status))
        found, _ = adapter.scan(reader, 100, 42, lambda: True, program="ableton")
        items = {i.key[-1]: i for i, _ in found}
        self.assertEqual(items[1].section, ABLETON_SECTIONS[3])
        self.assertIn("Queued", items[1].speech())
        self.assertEqual(items[2].section, ABLETON_SECTIONS[3])
        self.assertEqual(items[3].section, ABLETON_SECTIONS[4])
        self.assertIn("collapsed", items[3].speech())
        self.assertIn("not selected", items[3].speech())
        self.assertNotIn("collapsed", items[4].speech())
        self.assertFalse(items[4].item_status)
        self.assertIn("Preview playing", items[5].speech())
        self.assertEqual(review_profile("ableton").keys["s"], ABLETON_SECTIONS[3])
        self.assertEqual(review_profile("ableton").keys["b"], ABLETON_SECTIONS[4])
        generic = adapter.scan(reader, 100, 42, lambda: True, program="workplace")[0]
        self.assertTrue(all(not i.item_status and i.expand_state is None for i, _ in generic))
        self.assertFalse(scene.Invoke.called)
        self.assertFalse(sample.Invoke.called)

    def test_studio_editing_sections_and_explicit_status(self):
        for program, cases in (
            ("fl", (("Piano roll","p"),("Browser","b"),("Pattern 2","c"))),
            ("cubase", (("VST Instruments","i"),("MediaBay","b"),("Gain","m"))),
            ("protools", (("I/O Setup","d"),("Smart Tool","a"),("Bounce Mix","b")))):
            profile = review_profile(program)
            for i,(name,letter) in enumerate(cases):
                el = Element(1,name,50025, item_status="Exposed state", expand_state=0, selected=False)
                reader,_ = reader_for(el)
                found,limited=adapter.scan(reader,100,42,lambda:True,program=program)
                self.assertFalse(limited)
                item=found[0][0]
                self.assertEqual(item.section,profile.keys[letter])
                self.assertEqual(section_for(name,(),program+"_visual"),profile.keys[letter])
                self.assertIn("Exposed state",item.speech())
                self.assertIn("collapsed",item.speech())
                self.assertIn("not selected",item.speech())
                el.Invoke.assert_not_called()
        unknown=Element(2,"Plugin",50025, item_status=None, expand_state=False)
        reader,_=reader_for(unknown)
        item=adapter.scan(reader,100,42,lambda:True,program="fl")[0][0][0]
        self.assertNotIn("collapsed",item.speech())
        self.assertNotIn("not selected",item.speech())

    def test_live_music_sections_and_explicit_values(self):
        from kasa_sr.apps.studio_review import MUSIC_SECTIONS
        controls = [
            Element(1, "Vocal stem", 50002, toggle=1),
            Element(2, "Loop length", 50020, value="4 beats", focusable=False),
            Element(3, "BPM", 50015, range=125),
            Element(4, "Headphone output", 50003, value="USB Audio"),
            Element(5, "Play", 50000),
            Element(6, "Setlist", 50007),
        ]
        reader, _ = reader_for(Element(7, "Deck", 50026, *controls))
        items = [i for i, _ in adapter.scan(reader, 100, 42, lambda: True, program="live_music")[0]]
        self.assertEqual([i.section for i in items], list(MUSIC_SECTIONS[:6]))
        self.assertIn("125", items[2].speech())
        self.assertIn("USB Audio", items[3].speech())
        self.assertNotIn("checked", items[4].speech())
        self.assertEqual(section_for("Quantization", (), "live_music"), MUSIC_SECTIONS[1])

    def test_special_review_gestures_and_manual_dispatch(self):
        from kasa_sr.platform_win.runtime import WindowsRuntime
        for profile in ("standard", "classic", "navigator"):
            for layout in ("desktop", "laptop"):
                im = InputManager()
                im.apply_profile(profile, layout)
                for letter, command in (("B", "banking_review"), ("T", "telecom_review"), ("L", "live_music_review")):
                    key = canonical_gesture("Kasa+Alt+Shift+" + letter)
                    self.assertEqual(im.bindings[key].command, command)
                    self.assertNotIn(key, im.profile_keys)
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.sr = NS(speech=NS(asleep=False))
        rt.mode = "app"
        rt._focus_state = Mock(return_value=(False, False))
        rt._studio_review_start = Mock(return_value="")
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10), \
             patch("kasa_sr.platform_win.uia_adapter.foreground_process_id", return_value=42), \
             patch("kasa_sr.platform_win.uia_adapter.process_name", return_value="chrome"):
            for program, title in (("banking", "Banking"), ("telecom", "Telecommunications"), ("live_music", "Loops and stems")):
                self.assertEqual(rt._studio_review_request(program), "")
                rt._studio_review_start.assert_called_with(10, 42, title + " control review", program=program)
            rt._studio_review_start.reset_mock()
            rt.sr.speech._viewer_path = "transcript.txt"
            for program in ("banking", "telecom"):
                self.assertIn("transcript", rt._studio_review_request(program))
            rt._studio_review_start.assert_not_called()
            rt.sr.speech._viewer_path = None
            rt.secure = True
            self.assertIn("protected", rt._studio_review_request("banking"))
            rt._studio_review_start.assert_not_called()

    def test_capcut_keeps_uncategorized_visible_static_text_and_real_values(self):
        from kasa_sr.apps.studio_review import VIDEO_SECTIONS
        label = Element(1, "holiday.mp4", 50020, focusable=False)
        caption = Element(2, "Auto captions", 50000)
        volume = Element(3, "Volume", 50015, value="82%")
        hidden = Element(4, "Hidden", 50020, offscreen=True, focusable=False)
        reader, _ = reader_for(label, caption, Element(5, "Timeline", 50026, volume), hidden)
        entries = [item for item, _ in adapter.scan(reader, 100, 42, lambda: True, program="capcut")[0]]
        self.assertEqual([i.name for i in entries], ["holiday.mp4", "Auto captions", "Volume"])
        self.assertEqual([i.section for i in entries], [VIDEO_SECTIONS[7], VIDEO_SECTIONS[4], VIDEO_SECTIONS[5]])
        self.assertFalse(entries[0].can_focus)
        self.assertIn("82%", entries[2].speech())
        self.assertTrue(adapter.focus_item(reader, 100, 42, entries[1], lambda: True))
        caption.Invoke.assert_not_called()

    def test_all_new_programs_and_office_dispatch(self):
        from kasa_sr.platform_win.runtime import WindowsRuntime
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.sr = NS(speech=NS(asleep=False))
        rt.mode = "app"
        rt._focus_state = Mock(return_value=(False, False))
        rt._studio_review_start = Mock(return_value="")
        names = (("MSACCESS.EXE", "access", "Microsoft Access"), ("WINWORD", "office", "Word"),
                 ("excel", "office", "Excel"), ("SAPLOGON.exe", "workplace", "Window"),
                 ("CRMClient", "workplace", "Window"), ("reaper.exe", "reaper", "REAPER"),
                 ("Ableton Live 12 Suite", "ableton", "Ableton Live"), ("FL64", "fl", "FL Studio"),
                 ("Studio One", "studioone", "Studio One"), ("VirtualDJ64.exe", "virtualdj", "VirtualDJ"), ("CapCut", "capcut", "CapCut"))
        for name, program, title in names:
            with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=100), \
                 patch("kasa_sr.platform_win.uia_adapter.foreground_process_id", return_value=42), \
                 patch("kasa_sr.platform_win.uia_adapter.process_name", return_value=name):
                self.assertEqual(rt._studio_review_request(), "")
                rt._studio_review_start.assert_called_with(100, 42, title + " control review", program=program)

    def test_access_form_metadata_only(self):
        from kasa_sr.enterprise.office_com import access_form_review
        class Field:
            Visible = True
            Enabled = True
            ControlType = 109
            Name = "Input"
            Controls = lambda self, _: NS(Caption="Customer name")
            @property
            def Value(self):
                raise AssertionError("must not access record values")
            @property
            def ControlSource(self):
                raise AssertionError("must not inspect bound data")
        class Controls:
            Count = 3
            def __call__(self, i):
                return (Field(), NS(Visible=False, ControlType=109), NS(Visible=True, ControlType=104))[i]
        form = NS(Name="Orders", CurrentView=1, Controls=Controls())
        app = NS(hWndAccessApp=100, Screen=NS(ActiveForm=form))
        items, limited = access_form_review(100, lambda: True, lambda: app)
        self.assertFalse(limited)
        self.assertEqual(len(items), 1)
        self.assertIn("Access form definition, Customer name", items[0].speech())
        self.assertFalse(items[0].can_focus)
        self.assertEqual(access_form_review(101, lambda: True, lambda: app), ([], False))
        self.assertEqual(access_form_review(100, lambda: False, lambda: app), ([], False))
        form.CurrentView = 0
        self.assertEqual(access_form_review(100, lambda: True, lambda: app), ([], False))

    def test_watchdog_timeout_does_not_start_another_worker(self):
        import threading
        from kasa_sr.platform_win.runtime import WindowsRuntime
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt._stop = threading.Event()
        rt.sr = NS(speech=NS(asleep=False))
        rt.mode = "app"
        rt._focus_state = Mock(return_value=(False, False))
        rt.say, rt.log = Mock(), Mock()
        rt._key_event_sequence = 1
        rt._keyboard_profile_epoch = 0
        now = Mock(return_value=0)
        pending = []
        def defer(*args, target, **kwargs):
            return NS(start=lambda: pending.append(target))
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=100), \
             patch("kasa_sr.platform_win.uia_adapter.foreground_process_id", return_value=42), \
             patch("kasa_sr.platform_win.uia_adapter.UIAReader") as reader, \
             patch("kasa_sr.platform_win.runtime.threading.Thread", side_effect=defer), \
             patch("kasa_sr.platform_win.runtime.time.monotonic", now):
            rt._studio_review_start(100, 42, "Pro Tools control review", program="protools")
            now.return_value = 5
            rt._watch_studio_review()
            self.assertIn("did not respond in time", rt.say.call_args.args[0])
            self.assertIn("still busy", rt._studio_review_start(100, 42, "Pro Tools control review", program="protools"))
            self.assertEqual(len(pending), 1)
            self.assertEqual(rt._watch_health().snapshot()["studio_review_protools"].state, "failed")
            pending.pop()()
            reader.assert_not_called()
            self.assertFalse(rt._studio_review_lock.locked())
            self.assertIsNone(rt._studio_review_timeout)
            self.assertEqual(rt._watch_health().snapshot()["studio_review_protools"].failures, 1)

    def test_late_provider_result_is_discarded_then_fresh_review_recovers(self):
        import threading
        from kasa_sr.platform_win.runtime import WindowsRuntime
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt._stop = threading.Event()
        rt.sr = NS(speech=NS(asleep=False))
        rt.mode = "app"
        rt._focus_state = Mock(return_value=(False, False))
        rt.say, rt.log = Mock(), Mock()
        rt._key_event_sequence = 1
        rt._keyboard_profile_epoch = 0
        now = Mock(return_value=0)
        rows = [(ReviewItem((1,), 50007, "Clip name", ("Media Pool",),
                            enabled=True, program="resolve"), None)]
        def inline(*args, target, **kwargs):
            return NS(start=target)
        def late(*args, **kwargs):
            now.return_value = 5
            rt._watch_studio_review()
            return rows, False
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=100), \
             patch("kasa_sr.platform_win.uia_adapter.foreground_process_id", return_value=42), \
             patch("kasa_sr.platform_win.uia_adapter.UIAReader"), \
             patch("kasa_sr.platform_win.runtime.threading.Thread", side_effect=inline), \
             patch("kasa_sr.platform_win.runtime.time.monotonic", now), \
             patch("kasa_sr.platform_win.studio_review.scan", side_effect=late) as scan:
            rt._studio_review_start(100, 42, "DaVinci Resolve control review", program="resolve")
            self.assertEqual(rt.mode, "app")
            self.assertEqual(rt._watch_health().snapshot()["studio_review_resolve"].state, "failed")
            scan.side_effect = None
            scan.return_value = rows, False
            rt._studio_review_start(100, 42, "DaVinci Resolve control review", program="resolve")
            self.assertEqual(rt.mode, "pick")
            self.assertIn("Clip name", rt._pick.key("b")[0])
            self.assertIn("No exposed", rt._pick.key("i")[0])
            self.assertEqual(rt._watch_health().snapshot()["studio_review_resolve"].recoveries, 1)
            self.assertNotIn("Clip name", str(rt.log.call_args_list))

    def test_runtime_opens_pick_with_category_jumps_and_cancels_stale_result(self):
        import threading
        from kasa_sr.platform_win.runtime import WindowsRuntime
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt._stop = threading.Event()
        rt.sr = NS(speech=NS(asleep=False))
        rt.mode = "app"
        rt._focus_state = Mock(return_value=(False, False))
        rt.say = Mock()
        rt.log = Mock()
        rt._key_event_sequence = 1
        rt._keyboard_profile_epoch = 0
        rows = [
            (ReviewItem((1,), 50007, "Lead", ("Track list",), enabled=True, focusable=True), None),
            (ReviewItem((2,), 50015, "Fader", ("MixConsole",), value="-3 dB", enabled=True), None),
            (ReviewItem((3,), 50000, "Play", ("Transport",), enabled=True, focusable=True), None),
        ]
        def inline(*args, target, **kwargs):
            return NS(start=target)
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=100), \
             patch("kasa_sr.platform_win.uia_adapter.foreground_process_id", return_value=42), \
             patch("kasa_sr.platform_win.uia_adapter.UIAReader", return_value=Mock()), \
             patch("kasa_sr.platform_win.runtime.threading.Thread", side_effect=inline), \
             patch("kasa_sr.platform_win.studio_review.scan", return_value=(rows, False)):
            rt._studio_review_start(100, 42, "Studio control review")
            self.assertEqual(rt.mode, "pick")
            self.assertIn("Fader", rt._pick.key("m")[0])
            self.assertIn("-3 dB", rt._pick.current())
            self.assertIn("Play", rt._pick.key("r")[0])
            self.assertIn("Lead", rt._pick.key("t")[0])
            self.assertFalse(rt._studio_review_lock.locked())
        rt.mode = "app"
        rt._pick = None
        def stale(*args, **kwargs):
            rt._key_event_sequence += 1
            return rows, False
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=100), \
             patch("kasa_sr.platform_win.uia_adapter.foreground_process_id", return_value=42), \
             patch("kasa_sr.platform_win.uia_adapter.UIAReader", return_value=Mock()), \
             patch("kasa_sr.platform_win.runtime.threading.Thread", side_effect=inline), \
             patch("kasa_sr.platform_win.studio_review.scan", side_effect=stale):
            rt._studio_review_start(100, 42, "Studio control review")
            self.assertEqual(rt.mode, "app")
            self.assertIsNone(rt._pick)


class NativeSliderTests(unittest.TestCase):
    def setup_slider(self, **flags):
        props = dict(range=5.0, range_min=0.0, range_max=10.0, range_step=0.5, range_read_only=False)
        props.update(flags)
        el = Element(1, "Gain", 50015, **props)
        reader, _ = reader_for(el)
        item = adapter.scan(reader, 100, 42, lambda: True)[0][0][0]
        pattern = NS(CurrentValue=5.0, CurrentMinimum=0.0, CurrentMaximum=10.0,
                     CurrentSmallChange=0.5, CurrentIsReadOnly=False)
        pattern.SetValue = Mock(side_effect=lambda v: setattr(pattern, "CurrentValue", v))
        return reader, el, item, pattern

    def test_requires_explicit_finite_writable_range(self):
        for key, value in [("range_read_only", None), ("range_read_only", True), ("range_min", None),
                           ("range_max", float("inf")), ("range_step", 0), ("range_step", True),
                           ("range", float("nan")), ("range", 11), ("enabled", False),
                           ("focusable", False)]:
            with self.subTest(key=key, value=value):
                _, _, item, _ = self.setup_slider(**{key: value})
                self.assertFalse(item.can_adjust)
        self.assertIsNone(NumericRange.from_provider(1, 0, 10 ** 1000, 1, False))
        rng = NumericRange.from_provider(9.8, 0, 10, 0.5, False)
        self.assertEqual(rng.target(1), 10)
        self.assertIsNone(NumericRange.from_provider(10, 0, 10, 1, False).target(1))

    def test_no_adjustment_in_other_profiles_or_conflicting_keys(self):
        reader, _, _, _ = self.setup_slider()
        for program in ("banking", "telecom", "access", "office", "workplace", "live_music", "capcut"):
            rows, _ = adapter.scan(reader, 100, 42, lambda: True, program=program)
            self.assertTrue(rows)
            self.assertFalse(rows[0][0].can_adjust, program)
        for program in ADJUSTMENT_PROFILES:
            self.assertFalse(set("qwy") & review_profile(program).keys.keys())

    def test_single_native_write_and_readback_no_focus_or_invoke(self):
        reader, el, item, pattern = self.setup_slider()
        self.assertIn("adjustable slider", item.speech())
        with patch.object(adapter, "_range_pattern", return_value=pattern):
            self.assertEqual(adapter.adjust_item(reader, 100, 42, item, -1, lambda: True),
                             ("changed", 4.5))
            pattern.SetValue.assert_called_once_with(4.5)
        el.SetFocus.assert_not_called()
        el.Invoke.assert_not_called()

    def test_reject_stale_range_and_live_readonly(self):
        reader, el, item, pattern = self.setup_slider()
        with patch.object(adapter, "_range_pattern", return_value=pattern):
            for prop, changed in [("CurrentValue", 5.1), ("CurrentSmallChange", 1.0),
                                  ("CurrentIsReadOnly", True)]:
                original = getattr(pattern, prop)
                setattr(pattern, prop, changed)
                self.assertEqual(adapter.adjust_item(reader, 100, 42, item, 1, lambda: True),
                                 ("stale", None))
                setattr(pattern, prop, original)
            el.props[adapter.RANGE] = 5.1
            self.assertEqual(adapter.adjust_item(reader, 100, 42, item, 1, lambda: True),
                             ("stale", None))
            pattern.SetValue.assert_not_called()

    def test_reject_duplicate_and_partial_scan(self):
        reader, el, item, pattern = self.setup_slider()
        with patch.object(adapter, "_range_pattern", return_value=pattern), patch.object(adapter, "scan") as scan:
            for rows, partial in [([(item, el), (item, el)], False), ([(item, el)], True)]:
                scan.return_value = rows, partial
                self.assertEqual(adapter.adjust_item(reader, 100, 42, item, 1, lambda: True),
                                 ("stale", None))
            pattern.SetValue.assert_not_called()

    def test_reports_different_value_or_unconfirmed_never_retries(self):
        reader, el, item, pattern = self.setup_slider()
        with patch.object(adapter, "_range_pattern", return_value=pattern):
            pattern.SetValue.side_effect = lambda v: setattr(pattern, "CurrentValue", 5.25)
            self.assertEqual(adapter.adjust_item(reader, 100, 42, item, 1, lambda: True),
                             ("different", 5.25))
            pattern.SetValue.assert_called_once_with(5.5)
            pattern.CurrentValue = 5.0
            pattern.SetValue.reset_mock()
            pattern.SetValue.side_effect = RuntimeError("provider response lost")
            self.assertEqual(adapter.adjust_item(reader, 100, 42, item, 1, lambda: True),
                             ("unconfirmed", None))
            pattern.SetValue.assert_called_once_with(5.5)

    def test_runtime_preview_confirm_navigation_and_expiry(self):
        import threading
        from kasa_sr.platform_win.runtime import WindowsRuntime
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt._stop = threading.Event()
        rt.sr = NS(speech=NS(asleep=False))
        rt.mode = "app"
        rt._focus_state = Mock(return_value=(False, False))
        rt.say, rt.log = Mock(), Mock()
        rt._key_event_sequence = 1
        rt._keyboard_profile_epoch = 0
        reader, el, item, pattern = self.setup_slider()
        clock = Mock(return_value=100)
        def inline(*args, target, **kwargs):
            return NS(start=target)
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=100), \
             patch("kasa_sr.platform_win.uia_adapter.foreground_process_id", return_value=42), \
             patch("kasa_sr.platform_win.uia_adapter.UIAReader", return_value=reader), \
             patch("kasa_sr.platform_win.runtime.threading.Thread", side_effect=inline), \
             patch("kasa_sr.platform_win.runtime.time.monotonic", clock), \
             patch.object(adapter, "_range_pattern", return_value=pattern):
            rt._studio_review_start(100, 42, "Studio control review")
            pick = rt._pick
            self.assertIn("No active", pick.key("y")[0])
            self.assertIn("Preview decrease from 5 to 4.5", pick.key("q")[0])
            rt._handle_browse("shift+y")
            pattern.SetValue.assert_not_called()
            self.assertIn("No active", pick.key("y")[0])
            self.assertIn("Preview decrease from 5 to 4.5", pick.key("q")[0])
            pick.key("down")
            self.assertIn("No active", pick.key("y")[0])
            self.assertIn("Preview increase from 5 to 5.5", pick.key("w")[0])
            clock.return_value = 131
            self.assertIn("No active", pick.key("y")[0])
            pattern.SetValue.assert_not_called()
            self.assertIn("Preview increase", pick.key("w")[0])
            self.assertTrue(pick.key("y")[1])
            pattern.SetValue.assert_called_once_with(5.5)
            self.assertIn("confirmed at 5.5", rt.say.call_args.args[0])
            self.assertNotIn("Gain", str(rt.log.call_args_list))
            self.assertIn("No active", pick.key("y")[0])
            pattern.SetValue.assert_called_once_with(5.5)


class NativeMixerSwitchTests(unittest.TestCase):
    def make_switch(self, name="Mute", role=50002, program="cubase", **flags):
        props = dict(toggle=0, toggle_available=True)
        props.update(flags)
        el = Element(1, name, role, **props)
        reader, _ = reader_for(Element(3, "Vocals", 50026, el))
        item = adapter.scan(reader, 100, 42, lambda: True, program=program)[0][0][0]
        pattern = NS(CurrentToggleState=0)
        pattern.Toggle = Mock(side_effect=lambda: setattr(pattern, "CurrentToggleState", 1))
        return reader, el, item, pattern

    def test_allow_named_mixer_switches_only_when_native_pattern_present(self):
        for name, role in (("Mute", 50002), ("Solo", 50000), ("FX bypass", 50000), ("Track mute", 50002)):
            with self.subTest(name=name):
                _, _, item, _ = self.make_switch(name=name, role=role)
                self.assertTrue(item.can_toggle)
                self.assertIn("adjustable mixer switch", item.speech())
        for name in ("Record", "Record enable", "Delete", "Export", "Mute all except", "Unmute",
                     "Solo safe", "", "Bypass security", "Play"):
            _, _, item, _ = self.make_switch(name=name)
            self.assertFalse(item.can_toggle, name)
        for flags in ({"toggle": 2}, {"toggle": True}, {"toggle": None},
                      {"toggle_available": None}, {"toggle_available": False},
                      {"enabled": False}, {"focusable": False}, {"role": 50025}):
            _, _, item, _ = self.make_switch(**flags)
            self.assertFalse(item.can_toggle, flags)
        for program in ("banking", "telecom", "access", "office", "workplace", "live_music", "capcut"):
            _, _, item, _ = self.make_switch(program=program)
            self.assertFalse(item.can_toggle, program)
        for program in ADJUSTMENT_PROFILES:
            self.assertNotIn("x", review_profile(program).keys)

    def test_one_toggle_call_and_verified_readback_no_focus_or_invoke(self):
        reader, el, item, pattern = self.make_switch()
        with patch.object(adapter, "_toggle_pattern", return_value=pattern):
            self.assertEqual(adapter.toggle_item(reader, 100, 42, item, lambda: True), ("changed", 1))
        pattern.Toggle.assert_called_once_with()
        el.SetFocus.assert_not_called()
        el.Invoke.assert_not_called()

    def test_stale_changed_state_hidden_duplicate_partial_no_write(self):
        reader, el, item, pattern = self.make_switch()
        with patch.object(adapter, "_toggle_pattern", return_value=pattern):
            pattern.CurrentToggleState = 1
            self.assertEqual(adapter.toggle_item(reader, 100, 42, item, lambda: True), ("stale", None))
            pattern.CurrentToggleState = 0
            el.props[adapter.TOGGLE] = 1
            self.assertEqual(adapter.toggle_item(reader, 100, 42, item, lambda: True), ("stale", None))
            el.props[adapter.TOGGLE] = 0
            el.props[adapter.OFFSCREEN] = True
            self.assertEqual(adapter.toggle_item(reader, 100, 42, item, lambda: True), ("stale", None))
            el.props[adapter.OFFSCREEN] = False
            with patch.object(adapter, "scan") as scan:
                for rows, partial in [([(item, el), (item, el)], False), ([(item, el)], True)]:
                    scan.return_value = rows, partial
                    self.assertEqual(adapter.toggle_item(reader, 100, 42, item, lambda: True), ("stale", None))
            pattern.Toggle.assert_not_called()

    def test_mixed_unchanged_and_unknown_results_never_retry(self):
        reader, el, item, pattern = self.make_switch()
        with patch.object(adapter, "_toggle_pattern", return_value=pattern):
            for actual, result in [(2, ("different", 2)), (0, ("different", 0)), (None, ("unconfirmed", None))]:
                pattern.CurrentToggleState = 0
                pattern.Toggle.reset_mock()
                pattern.Toggle.side_effect = lambda: setattr(pattern, "CurrentToggleState", actual)
                self.assertEqual(adapter.toggle_item(reader, 100, 42, item, lambda: True), result)
                pattern.Toggle.assert_called_once_with()
            pattern.CurrentToggleState = 0
            pattern.Toggle.reset_mock()
            pattern.Toggle.side_effect = RuntimeError("provider lost")
            self.assertEqual(adapter.toggle_item(reader, 100, 42, item, lambda: True), ("unconfirmed", None))
            pattern.Toggle.assert_called_once_with()

    def test_runtime_preview_navigation_expiry_and_modified_confirm(self):
        import threading
        from kasa_sr.platform_win.runtime import WindowsRuntime
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt._stop = threading.Event()
        rt.sr = NS(speech=NS(asleep=False))
        rt.mode = "app"
        rt._focus_state = Mock(return_value=(False, False))
        rt.say, rt.log = Mock(), Mock()
        rt._key_event_sequence = 1
        rt._keyboard_profile_epoch = 0
        reader, el, item, pattern = self.make_switch()
        clock = Mock(return_value=100)
        def inline(*args, target, **kwargs):
            return NS(start=target)
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=100) as foreground, \
             patch("kasa_sr.platform_win.uia_adapter.foreground_process_id", return_value=42), \
             patch("kasa_sr.platform_win.uia_adapter.UIAReader", return_value=reader), \
             patch("kasa_sr.platform_win.runtime.threading.Thread", side_effect=inline), \
             patch("kasa_sr.platform_win.runtime.time.monotonic", clock), \
             patch.object(adapter, "_toggle_pattern", return_value=pattern):
            rt._studio_review_start(100, 42, "Studio control review")
            pick = rt._pick
            self.assertIn("X previews one mute", pick.help_text)
            self.assertIn("No active", pick.key("y")[0])
            self.assertIn("expected checked", pick.key("x")[0])
            self.assertIn("Vocals, Mute", pick.key("x")[0])
            rt._handle_browse("shift+y")
            pattern.Toggle.assert_not_called()
            self.assertIn("No active", pick.key("y")[0])
            pick.key("x")
            pick.key("down")
            self.assertIn("No active", pick.key("y")[0])
            pick.key("x")
            clock.return_value = 131
            self.assertIn("No active", pick.key("y")[0])
            pick.key("x")
            foreground.return_value = 101
            self.assertIn("Review window changed", pick.key("y")[0])
            pattern.Toggle.assert_not_called()
            foreground.return_value = 100
            self.assertIn("expected checked", pick.key("x")[0])
            self.assertTrue(pick.key("y")[1])
            pattern.Toggle.assert_called_once_with()
            self.assertIn("state confirmed: checked", rt.say.call_args.args[0])
            self.assertNotIn("Vocals", str(rt.log.call_args_list))
            self.assertIn("No active", pick.key("y")[0])
            pattern.Toggle.assert_called_once_with()


class CapCutTimelineTests(unittest.TestCase):
    def fixture(self, *, container_name="Timeline", track_name="Video track 1", name="Interview.mp4",
                selected=False, available=True, role=50007, program="capcut"):
        clip = Element(1, name, role, selected=selected, selection_item_available=available)
        track = Element(2, track_name, 50008, clip)
        timeline = Element(3, container_name, 50026, track)
        clip.props[adapter.SELECTION_CONTAINER] = track
        reader, _ = reader_for(timeline)
        rows, limited = adapter.scan(reader, 100, 42, lambda: True, program=program)
        self.assertFalse(limited)
        item = next(i for i, _ in rows if i.key == (1, 1))
        pattern = NS(CurrentIsSelected=selected, CurrentSelectionContainer=track)
        pattern.Select = Mock(side_effect=lambda: setattr(pattern, "CurrentIsSelected", True))
        return reader, clip, track, item, pattern

    def test_native_timeline_identity_and_state_not_filename_guess(self):
        _, _, _, item, _ = self.fixture(name="Export.mp4")
        self.assertTrue(item.can_select_timeline)
        self.assertEqual(item.section, review_profile("capcut").keys["t"])
        self.assertIn("not selected", item.speech())
        self.assertIn("selection available", item.speech())
        _, _, _, selected, _ = self.fixture(selected=True)
        self.assertTrue(selected.is_timeline_item)
        self.assertFalse(selected.can_select_timeline)
        self.assertIn("selected", selected.speech())
        for kwargs in (dict(container_name="Media"), dict(track_name="Media bin"), dict(available=False),
                       dict(selected=None), dict(selected=0), dict(role=50000), dict(program="resolve")):
            with self.subTest(kwargs=kwargs):
                _, _, _, item, _ = self.fixture(**kwargs)
                self.assertFalse(item.is_timeline_item)
                self.assertFalse(item.can_select_timeline)
        reader, clip, track, item, _ = self.fixture()
        clip.props[adapter.SELECTION_CONTAINER] = Element(7, "Video track 1", 50008)
        item = adapter.scan(reader, 100, 42, lambda: True, program="capcut")[0][0][0]
        self.assertFalse(item.can_select_timeline)

    def test_selection_once_verified_no_activate_focus_or_clip_edit(self):
        reader, clip, _, item, pattern = self.fixture()
        with patch.object(adapter, "_selection_pattern", return_value=pattern):
            self.assertEqual(adapter.select_timeline_item(reader, 100, 42, item, lambda: True), ("changed", True))
        pattern.Select.assert_called_once_with()
        clip.SetFocus.assert_not_called()
        clip.Invoke.assert_not_called()

    def test_stale_item_container_or_partial_scan_never_sends_selection(self):
        reader, clip, track, item, pattern = self.fixture()
        with patch.object(adapter, "_selection_pattern", return_value=pattern):
            pattern.CurrentIsSelected = True
            self.assertEqual(adapter.select_timeline_item(reader, 100, 42, item, lambda: True), ("stale", None))
            pattern.CurrentIsSelected = False
            pattern.CurrentSelectionContainer = Element(9, "Video track 1", 50008)
            self.assertEqual(adapter.select_timeline_item(reader, 100, 42, item, lambda: True), ("stale", None))
            pattern.CurrentSelectionContainer = track
            with patch.object(adapter, "scan") as scan:
                for rows, partial in [([(item, clip), (item, clip)], False), ([(item, clip)], True)]:
                    scan.return_value = rows, partial
                    self.assertEqual(adapter.select_timeline_item(reader, 100, 42, item, lambda: True), ("stale", None))
            pattern.Select.assert_not_called()

    def test_uncertain_selection_or_unselected_result_never_retries(self):
        reader, clip, track, item, pattern = self.fixture()
        with patch.object(adapter, "_selection_pattern", return_value=pattern):
            for after, outcome in [(False, ("different", False)), (None, ("unconfirmed", None))]:
                pattern.Select.reset_mock()
                pattern.CurrentIsSelected = False
                pattern.Select.side_effect = lambda: setattr(pattern, "CurrentIsSelected", after)
                self.assertEqual(adapter.select_timeline_item(reader, 100, 42, item, lambda: True), outcome)
                pattern.Select.assert_called_once_with()
            pattern.CurrentIsSelected = False
            pattern.Select.reset_mock()
            pattern.Select.side_effect = RuntimeError("provider disconnected")
            self.assertEqual(adapter.select_timeline_item(reader, 100, 42, item, lambda: True), ("unconfirmed", None))
            pattern.Select.assert_called_once_with()

    def test_runtime_selection_review_preview_and_confirmation(self):
        import threading
        from kasa_sr.platform_win.runtime import WindowsRuntime
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt._stop = threading.Event()
        rt.sr = NS(speech=NS(asleep=False))
        rt.mode = "app"
        rt._focus_state = Mock(return_value=(False, False))
        rt.say, rt.log = Mock(), Mock()
        rt._key_event_sequence = 1
        rt._keyboard_profile_epoch = 0
        reader, clip, track, item, pattern = self.fixture()
        other = Element(6, "Second clip.mp4", 50007, selected=True,
                        selection_item_available=True, selection_container=track)
        track.children += (other,)
        clock = Mock(return_value=100)
        def inline(*args, target, **kwargs):
            return NS(start=target)
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=100), \
             patch("kasa_sr.platform_win.uia_adapter.foreground_process_id", return_value=42), \
             patch("kasa_sr.platform_win.uia_adapter.UIAReader", return_value=reader), \
             patch("kasa_sr.platform_win.runtime.threading.Thread", side_effect=inline), \
             patch("kasa_sr.platform_win.runtime.time.monotonic", clock), \
             patch.object(adapter, "_selection_pattern", return_value=pattern):
            rt._studio_review_start(100, 42, "CapCut control review", program="capcut")
            pick = rt._pick
            self.assertIn("Exposed selected timeline item 1 of 1", pick.key("s")[0])
            self.assertIn("reported selected already", pick.key("x")[0])
            self.assertIn("Interview.mp4", pick.key("t")[0])
            self.assertIn("replaces the current selection", pick.key("x")[0])
            rt._handle_browse("shift+y")
            self.assertIn("No active", pick.key("y")[0])
            pick.key("x")
            pick.key("s")
            self.assertIn("No active", pick.key("y")[0])
            pick.key("t")
            pick.key("x")
            clock.return_value = 131
            self.assertIn("No active", pick.key("y")[0])
            pattern.Select.assert_not_called()
            pick.key("x")
            self.assertTrue(pick.key("y")[1])
            pattern.Select.assert_called_once_with()
            self.assertIn("confirms the timeline item is selected", rt.say.call_args.args[0])
            self.assertNotIn("Interview", str(rt.log.call_args_list))


if __name__ == "__main__":
    unittest.main()
