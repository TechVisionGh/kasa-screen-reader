"""Synthetic UIA fixtures: no commercial DAW or Windows installation required."""
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

from kasa_sr.apps.studio_review import ReviewItem, SECTIONS, ordered, section_for, value_text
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
               "CurrentIsKeyboardFocusable": adapter.FOCUSABLE, "CurrentHasKeyboardFocus": adapter.FOCUSED}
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
            rt._studio_review_start.assert_called_once()
            rt._studio_review_start.reset_mock()
            rt._focus_state.return_value = True, False
            self.assertIn("protected", rt._studio_review_request())
            rt._studio_review_start.assert_not_called()
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10), \
             patch("kasa_sr.platform_win.uia_adapter.foreground_process_id", return_value=42), \
             patch("kasa_sr.platform_win.uia_adapter.process_name", return_value="chrome"):
            self.assertIn("currently available", rt._studio_review_request())
            rt._studio_review_start.assert_not_called()


    def test_runtime_opens_pick_with_category_jumps_and_cancels_stale_result(self):
        import threading
        from kasa_sr.platform_win.runtime import WindowsRuntime
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt._stop = threading.Event()
        rt.sr = NS(speech=NS(asleep=False))
        rt.mode = "app"
        rt._focus_state = Mock(return_value=(False, False))
        rt.say = Mock()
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


if __name__ == "__main__":
    unittest.main()
