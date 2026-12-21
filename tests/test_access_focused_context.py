"""Access COM contracts tested with fake native objects, without a production database."""
import sys
import threading
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

from kasa_sr.enterprise.office_com import AccessTracker, office_context, access_focused_context
from kasa_sr.platform_win.runtime import WindowsRuntime


class Field:
    def __init__(self, **kwargs):
        self.__dict__.update(dict(Name="AmountBox", ControlSource="Amount", Visible=True,
                                  Enabled=True, ControlType=109, InputMask=""))
        self.__dict__.update(kwargs)
        self.Controls = lambda _: NS(Caption="Amount due")
        self.text_reads = 0
        self.value_reads = 0
        self.text = "GHS 1,250.50"
        self.value = -1

    @property
    def Text(self):
        self.text_reads += 1
        return self.text

    @property
    def Value(self):
        self.value_reads += 1
        return self.value

    def SetFocus(self):
        raise AssertionError("Access review must not change focus")


def application(field, **kwargs):
    form = NS(Name="Orders", CurrentView=1, CurrentRecord=7, Dirty=True, NewRecord=False, FilterOn=True)
    form.__dict__.update(kwargs)
    return NS(hWndAccessApp=100, Screen=NS(ActiveControl=field, ActiveForm=form))


class AccessFocusedContextTests(unittest.TestCase):
    def test_reads_display_not_raw_value_and_does_not_modify(self):
        field = Field()
        app = application(field)
        words = office_context("msaccess", lambda: app, expected_hwnd=100, include_display=True)
        for phrase in ("Orders", "Field Amount due", "Bound field Amount", "Record 7", "Unsaved record changes",
                       "Filter active", "Displayed text: GHS 1,250.50"):
            self.assertIn(phrase, words)
        self.assertEqual(field.text_reads, 1)
        self.assertEqual(field.value_reads, 0)
        field.text = ""
        self.assertIn("Displayed text is blank", access_focused_context(app, 100))

    def test_credentials_masked_hidden_or_unknown_not_read(self):
        for kwargs in ({"Name": "txtPIN"}, {"ControlSource": "PasswordHash"}, {"InputMask": "Password"},
                       {"InputMask": None}, {"Visible": False}, {"Enabled": False},
                       {"ControlType": 104}, {"ColumnHidden": True}):
            field = Field(**kwargs)
            words = access_focused_context(application(field), 100)
            self.assertNotIn("GHS 1,250.50", words, kwargs)
            self.assertEqual(field.text_reads, 0, kwargs)
            self.assertEqual(field.value_reads, 0, kwargs)

    def test_checked_unchecked_null_and_unknown_native_states(self):
        for raw, expected in ((True, "State: checked"), (-1, "State: checked"),
                              (False, "State: not checked"), (0, "State: not checked"),
                              (None, "indeterminate"), (3, "Check state unavailable")):
            field = Field(ControlType=106)
            field.value = raw
            self.assertIn(expected, access_focused_context(application(field), 100), raw)
            self.assertEqual(field.text_reads, 0)

    def test_datasheet_current_position_and_selected_rectangle(self):
        field = Field()
        app = application(field, CurrentView=2, SelTop=7, SelLeft=4, SelWidth=0, SelHeight=0)
        self.assertIn("Data column 3", access_focused_context(app, 100))
        view = app.Screen.ActiveForm
        view.SelWidth, view.SelHeight = 3, 4
        field.text_reads = 0
        words = access_focused_context(app, 100)
        self.assertIn("Selection starts at row 7, data column 3", words)
        self.assertEqual(field.text_reads, 0)
        app.Screen.ActiveForm = None
        app.Screen.ActiveDatasheet = view
        self.assertIn("Selection starts", access_focused_context(app, 100))

    def test_new_record_and_no_partial_dao_count(self):
        class Form:
            Name = "Orders"
            CurrentView = 1
            CurrentRecord = 3
            NewRecord = False
            @property
            def RecordsetClone(self):
                raise AssertionError("Do not query or enumerate a potentially remote recordset")
        app = NS(hWndAccessApp=100, Screen=NS(ActiveControl=Field(), ActiveForm=Form()))
        tracker = AccessTracker(lambda: app)
        self.assertEqual(tracker.info("Amount", expected_hwnd=100).suffix, "record 3")
        self.assertIsNone(tracker.info("Amount", expected_hwnd=100))
        app.Screen.ActiveForm.NewRecord = True
        self.assertEqual(tracker.info("Amount", expected_hwnd=100).suffix, "new record")
        # Native datasheet context is also tracked with no form.
        app.Screen.ActiveDatasheet = NS(Name="Items", CurrentRecord=9, CurrentView=2)
        app.Screen.ActiveForm = None
        self.assertEqual(tracker.info("Amount", expected_hwnd=100).suffix, "record 9")

    def test_stale_record_discards_display_and_other_window_is_not_read(self):
        class MovingField(Field):
            @property
            def Text(self):
                app.Screen.ActiveForm.CurrentRecord = 8
                return "Do not speak stale amount"
        field = MovingField()
        app = application(field)
        self.assertNotIn("Do not speak", access_focused_context(app, 100))
        self.assertIn("changed", access_focused_context(app, 999))
        self.assertIn("changed", access_focused_context(app, 100, lambda: False))

    def test_design_view_not_read_and_expression_not_spoken(self):
        field = Field(ControlSource="=SomePrivateExpression()")
        self.assertNotIn("SomePrivateExpression", access_focused_context(application(field), 100))
        field.text_reads = 0
        self.assertIn("unavailable", access_focused_context(application(field, CurrentView=0), 100))
        self.assertEqual(field.text_reads, 0)


class OfficeContextRuntimeTests(unittest.TestCase):
    def runtime(self):
        rt = WindowsRuntime.__new__(WindowsRuntime)
        node = NS(app_name="MSACCESS.exe")
        rt._focus_node = Mock(return_value=node)
        rt._focus_state = Mock(return_value=(False, False))
        rt._keyboard_focus_is_current = Mock(return_value=True)
        rt.sr = NS(speech=NS(asleep=False))
        rt._stop = threading.Event()
        rt.log, rt.say = Mock(), Mock()
        rt._key_event_sequence = 3
        return rt

    def test_access_display_request_scoped_and_watchdog_single_worker(self):
        rt = self.runtime()
        now = Mock(return_value=0)
        com = NS(CoInitialize=Mock(), CoUninitialize=Mock())
        worker = []
        def defer(*args, target, **kwargs):
            worker.append(target)
            return NS(start=lambda: None)
        with patch.dict(sys.modules, {"pythoncom": com}), \
             patch("kasa_sr.platform_win.winevents.foreground_window", return_value=100), \
             patch("kasa_sr.platform_win.runtime.threading.Thread", side_effect=defer), \
             patch("kasa_sr.platform_win.runtime.time.monotonic", now), \
             patch("kasa_sr.enterprise.office_com.office_context", return_value="actual display") as context:
            self.assertEqual(rt._office_context_request(), "")
            self.assertIn("still busy", rt._office_context_request())
            self.assertEqual(len(worker), 1)
            worker.pop()()
            self.assertTrue(context.call_args.kwargs["include_display"])
            rt.say.assert_called()
            self.assertFalse(rt._office_context_lock.locked())
            rt.say.reset_mock()
            rt._office_context_request()
            def stalled(*args, **kwargs):
                now.return_value = 5
                rt._watch_studio_review()
                return "stale display"
            context.side_effect = stalled
            worker.pop()()
            self.assertIn("did not respond", str(rt.say.call_args_list))
            self.assertNotIn("stale display", str(rt.say.call_args_list))
            self.assertEqual(rt._watch_health().snapshot()["office_context_msaccess"].state, "failed")
            self.assertFalse(rt._office_context_lock.locked())
            com.CoInitialize.assert_called()
            com.CoUninitialize.assert_called()

    def test_focus_change_or_protected_input_cancels(self):
        rt = self.runtime()
        rt._focus_state.return_value = (True, False)
        self.assertIn("unavailable", rt._office_context_request())
        rt._focus_state.return_value = (False, False)
        worker = []
        def defer(*args, target, **kwargs):
            worker.append(target)
            return NS(start=lambda: None)
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=100), \
             patch("kasa_sr.platform_win.runtime.threading.Thread", side_effect=defer), \
             patch("kasa_sr.enterprise.office_com.office_context") as context:
            rt._office_context_request()
            rt._key_event_sequence += 1
            worker.pop()()
            context.assert_not_called()
            self.assertFalse(rt._office_context_lock.locked())


if __name__ == "__main__":
    unittest.main()
