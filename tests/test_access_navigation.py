"""Model-based Access navigation tests; never opens a real database."""
import sys
import threading
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

from kasa_sr.core.input_manager import InputManager, canonical_gesture
from kasa_sr.enterprise.access_navigation import review_access_fields, focus_access_field
from kasa_sr.platform_win.runtime import WindowsRuntime


class Field:
    def __init__(self, name, index, **kwargs):
        self.__dict__.update(dict(Name=name, ControlType=109, Section=0, Visible=True, Enabled=True,
                                  TabStop=True, TabIndex=index, Locked=False, ControlSource=name, InputMask=""))
        self.__dict__.update(kwargs)
        self.Controls = lambda _: NS(Caption=self.Name + " label")
        self.SetFocus = Mock()

    @property
    def Value(self):
        raise AssertionError("must not read raw record data")

    @property
    def Text(self):
        raise AssertionError("navigation must not read record data")


class Controls:
    def __init__(self, fields):
        self.fields = fields

    @property
    def Count(self):
        return len(self.fields)

    def __call__(self, i):
        return self.fields[i]


def fixture():
    first, second = Field("Customer", 2), Field("Amount", 0, Locked=True)
    form = NS(Name="Orders", hWnd=654, CurrentView=1, Visible=True, Dirty=False, NewRecord=False,
              CurrentRecord=7, Bookmark=b"abc", Section=lambda i: NS(Visible=True))
    form.Controls = Controls([first, second])
    app = NS(hWndAccessApp=100, CurrentProject=NS(FullName="C:/Private/Database.accdb"),
             Screen=NS(ActiveForm=form, ActiveControl=first))
    for control in (first, second):
        control.Parent = form
        control.SetFocus.side_effect = lambda ctl=control: setattr(app.Screen, "ActiveControl", ctl)
    return app, form, first, second


def scan(app):
    return review_access_fields(100, lambda: True, lambda: app)


class NativeAccessNavigationTests(unittest.TestCase):
    def test_reads_tab_order_label_role_lock_and_focused_no_values(self):
        app, form, first, second = fixture()
        rec, fields, limited = scan(app)
        self.assertFalse(limited)
        self.assertEqual(rec.record, 7)
        self.assertEqual([f.control_name for f in fields], ["Amount", "Customer"])
        self.assertIn("Amount label, text box, tab position 1, read only", fields[0].speech())
        self.assertTrue(fields[1].focused)
        self.assertNotIn("Database.accdb", repr(fields))
        self.assertNotIn("abc", repr(fields))
        first.SetFocus.assert_not_called()
        second.SetFocus.assert_not_called()

    def test_refuses_unknown_dirty_new_unbound_wrong_window_and_design(self):
        for key, value in (("Dirty", None), ("Dirty", True), ("NewRecord", True), ("Bookmark", None),
                           ("CurrentView", 0), ("CurrentView", 2), ("CurrentView", True),
                           ("Visible", False), ("CurrentRecord", 0)):
            app, form, first, second = fixture()
            setattr(form, key, value)
            self.assertIsNone(scan(app)[0], key)
            second.SetFocus.assert_not_called()
        app, form, first, second = fixture()
        self.assertIsNone(review_access_fields(101, lambda: True, lambda: app)[0])
        self.assertIsNone(review_access_fields(100, lambda: False, lambda: app)[0])

    def test_excludes_hidden_nested_masked_credential_and_unsupported_fields(self):
        app, form, first, second = fixture()
        cases = [dict(Visible=False), dict(Enabled=False), dict(TabStop=False), dict(Section=1),
                 dict(InputMask="Password"), dict(InputMask=None), dict(ControlSource="PasswordHash"),
                 dict(ControlType=104), dict(Locked=None), dict(Parent=NS(Name="Tab page", hWnd=999)),
                 dict(Name="txtPIN")]
        for index, flags in enumerate(cases, 4):
            name = flags.pop("Name", f"Field{index}")
            item = Field(name, index, **flags)
            if "Parent" not in flags:
                item.Parent = form
            form.Controls.fields.append(item)
        _, fields, _ = scan(app)
        self.assertEqual([f.control_name for f in fields], ["Amount", "Customer"])
        for field in form.Controls.fields:
            field.SetFocus.assert_not_called()

    def test_confirmed_focus_one_call_no_record_mutation(self):
        app, form, first, second = fixture()
        selected = scan(app)[1][0]
        self.assertEqual(focus_access_field(100, selected, lambda: True, lambda: app), "focused")
        second.SetFocus.assert_called_once_with()
        self.assertEqual(form.CurrentRecord, 7)
        self.assertFalse(form.Dirty)
        self.assertEqual(form.Bookmark, b"abc")
        first.SetFocus.assert_not_called()

    def test_refuses_stale_record_bookmark_db_focus_unlock_and_duplicate(self):
        for change in (
            lambda a, f, c, d: setattr(f, "Bookmark", b"other"),
            lambda a, f, c, d: setattr(f, "CurrentRecord", 8),
            lambda a, f, c, d: setattr(f, "Dirty", True),
            lambda a, f, c, d: setattr(a.CurrentProject, "FullName", "C:/Other.accdb"),
            lambda a, f, c, d: setattr(a.Screen, "ActiveControl", d),
            lambda a, f, c, d: setattr(d, "Enabled", False),
            lambda a, f, c, d: setattr(d, "Locked", False),
            lambda a, f, c, d: f.Controls.fields.append(d),
            lambda a, f, c, d: f.Controls.fields.extend([NS()] * 300),
        ):
            app, form, first, second = fixture()
            selected = scan(app)[1][0]
            change(app, form, first, second)
            self.assertEqual(focus_access_field(100, selected, lambda: True, lambda: app), "stale")
            second.SetFocus.assert_not_called()

    def test_uncertain_focus_no_retry_if_events_move_record_or_return_error(self):
        for error in (False, True):
            app, form, first, second = fixture()
            selected = scan(app)[1][0]
            def changed():
                form.CurrentRecord = 8
                if error:
                    raise RuntimeError("event error")
                app.Screen.ActiveControl = second
            second.SetFocus.side_effect = changed
            self.assertEqual(focus_access_field(100, selected, lambda: True, lambda: app), "unconfirmed")
            second.SetFocus.assert_called_once_with()

    def test_binding_available_all_profiles(self):
        for profile in ("standard", "classic", "navigator"):
            for layout in ("desktop", "laptop"):
                manager = InputManager()
                manager.apply_profile(profile, layout)
                key = canonical_gesture("Kasa+Alt+Shift+G")
                self.assertEqual(manager.bindings[key].command, "access_field_navigation")
                self.assertNotIn(key, manager.profile_keys)


class AccessNavigationRuntimeTests(unittest.TestCase):
    def runtime(self):
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt._stop = threading.Event()
        rt.sr = NS(speech=NS(asleep=False))
        rt.mode = "app"
        rt._focus_state = Mock(return_value=(False, False))
        rt._key_event_sequence = 1
        rt._keyboard_profile_epoch = 0
        rt.say, rt.log = Mock(), Mock()
        return rt

    def test_only_works_in_access_and_private_session(self):
        rt = self.runtime()
        rt._access_field_navigation_start = Mock(return_value="")
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=100), \
             patch("kasa_sr.platform_win.uia_adapter.foreground_process_id", return_value=42), \
             patch("kasa_sr.platform_win.uia_adapter.process_name", return_value="MSACCESS.EXE") as name:
            self.assertEqual(rt._access_field_navigation_request(), "")
            rt._access_field_navigation_start.assert_called_once_with(100, 42)
            rt._access_field_navigation_start.reset_mock()
            name.return_value = "excel.exe"
            self.assertIn("Open a Microsoft Access form", rt._access_field_navigation_request())
            name.return_value = "msaccess.exe"
            rt.sr.speech._viewer_path = "transcript"
            self.assertIn("transcript", rt._access_field_navigation_request())
            rt._access_field_navigation_start.assert_not_called()

    def test_preview_confirmation_navigation_expiry_and_modified_key(self):
        rt = self.runtime()
        app, form, first, second = fixture()
        rec, entries, partial = scan(app)
        com = NS(CoInitialize=Mock(), CoUninitialize=Mock())
        clock = Mock(return_value=100)
        def inline(*args, target, **kwargs):
            return NS(start=target)
        with patch.dict(sys.modules, {"pythoncom": com}), \
             patch("kasa_sr.platform_win.winevents.foreground_window", return_value=100), \
             patch("kasa_sr.platform_win.uia_adapter.foreground_process_id", return_value=42), \
             patch("kasa_sr.platform_win.runtime.threading.Thread", side_effect=inline), \
             patch("kasa_sr.platform_win.runtime.time.monotonic", clock), \
             patch("kasa_sr.enterprise.access_navigation._get_active", return_value=app):
            rt._access_field_navigation_start(100, 42)
            pick = rt._pick
            self.assertIn("Customer label", pick.current())
            self.assertIn("was focused", pick.key("enter")[0])
            pick.key("up")
            self.assertIn("Preview moving focus to Amount label", pick.key("enter")[0])
            rt._handle_browse("shift+y")
            self.assertIn("No active", pick.key("y")[0])
            pick.key("x")
            pick.key("down")
            self.assertIn("No active", pick.key("y")[0])
            pick.key("up")
            pick.key("x")
            clock.return_value = 131
            self.assertIn("No active", pick.key("y")[0])
            second.SetFocus.assert_not_called()
            pick.key("enter")
            self.assertTrue(pick.key("y")[1])
            second.SetFocus.assert_called_once_with()
            self.assertIn("confirms focus", rt.say.call_args.args[0])
            self.assertNotIn("Customer", str(rt.log.call_args_list))
            self.assertNotIn("Database", str(rt.log.call_args_list))
            com.CoInitialize.assert_called()
            self.assertEqual(com.CoInitialize.call_count, com.CoUninitialize.call_count)

    def test_watchdog_retains_worker_until_provider_returns(self):
        rt = self.runtime()
        clock = Mock(return_value=100)
        pending = []
        def defer(*args, target, **kwargs):
            return NS(start=lambda: pending.append(target))
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=100), \
             patch("kasa_sr.platform_win.uia_adapter.foreground_process_id", return_value=42), \
             patch("kasa_sr.platform_win.runtime.threading.Thread", side_effect=defer), \
             patch("kasa_sr.platform_win.runtime.time.monotonic", clock):
            rt._access_field_navigation_start(100, 42)
            clock.return_value = 105
            rt._watch_studio_review()
            self.assertIn("timed out", rt.say.call_args.args[0])
            self.assertIn("still busy", rt._access_field_navigation_start(100, 42))
            self.assertEqual(len(pending), 1)
            pending.pop()()
            self.assertFalse(rt._studio_review_lock.locked())
            self.assertEqual(rt._watch_health().snapshot()["access_field_navigation"].failures, 1)


if __name__ == "__main__":
    unittest.main()
