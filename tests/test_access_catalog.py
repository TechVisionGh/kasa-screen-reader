"""Access native catalog tests using a fake foreground COM provider only."""
import sys
import threading
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

from kasa_sr.core.input_manager import InputManager, canonical_gesture
from kasa_sr.enterprise.access_catalog import review_access_objects, select_access_object
from kasa_sr.platform_win.runtime import WindowsRuntime


class Items(list):
    @property
    def Count(self):
        return len(self)

    def __call__(self, index):
        return self[index]


def fixture():
    tables = Items([NS(Name="Orders", Type=0, IsLoaded=False),
                    NS(Name="Customers", Type=0, IsLoaded=False),
                    NS(Name="MSysObjects", Type=0, IsLoaded=False),
                    NS(Name="Hidden table", Type=0, IsLoaded=False)])
    queries = Items([NS(Name="Delete orders", Type=1, IsLoaded=False)])
    forms = Items([NS(Name="Customer entry", Type=2, IsLoaded=False)])
    reports = Items([NS(Name="Monthly report", Type=3, IsLoaded=False)])
    app = NS(hWndAccessApp=100, CurrentData=NS(AllTables=tables, AllQueries=queries),
             CurrentProject=NS(FullName="C:/private/test.accdb", AllForms=forms, AllReports=reports),
             CurrentObjectType=0, CurrentObjectName="Orders",
             GetHiddenAttribute=Mock(side_effect=lambda kind, name: name.startswith("Hidden")),
             DoCmd=NS(SelectObject=Mock(), OpenQuery=Mock(), OpenTable=Mock(),
                      OpenForm=Mock(), OpenReport=Mock(), RunSQL=Mock(), Save=Mock()))
    def select(kind, name, pane):
        assert pane is True
        app.CurrentObjectName, app.CurrentObjectType = name, kind
    app.DoCmd.SelectObject.side_effect = select
    return app


def scan(app, valid=lambda: True):
    return review_access_objects(100, valid, lambda: app)


def select(app, snapshot, item, valid=lambda: True):
    return select_access_object(100, snapshot, item, valid, lambda: app)


class CatalogTests(unittest.TestCase):
    def test_catalog_type_order_open_status_hidden_system_and_path(self):
        app = fixture()
        app.CurrentProject.AllForms[0].IsLoaded = True
        snapshot = scan(app)
        self.assertFalse(snapshot.can_select)
        self.assertEqual([obj.name for obj in snapshot.objects],
                         ["Customers", "Orders", "Delete orders", "Customer entry", "Monthly report"])
        self.assertTrue(snapshot.objects[1].current)
        self.assertIn("form Customer entry, open", snapshot.objects[3].speech())
        self.assertNotIn("private", repr(snapshot))
        app.DoCmd.SelectObject.assert_not_called()

    def test_only_selects_saved_query_not_runs_it(self):
        app = fixture()
        catalog = scan(app)
        self.assertTrue(catalog.can_select)
        self.assertEqual(select(app, catalog, catalog.objects[2]), "selected")
        app.DoCmd.SelectObject.assert_called_once_with(1, "Delete orders", True)
        for name in ("OpenQuery", "OpenTable", "OpenForm", "OpenReport", "RunSQL", "Save"):
            getattr(app.DoCmd, name).assert_not_called()

    def test_no_selection_when_loaded_hidden_loaded_stale_or_unknown(self):
        for change in (
            lambda a: setattr(a.CurrentData.AllTables[0], "IsLoaded", True),
            lambda a: setattr(a.CurrentData.AllTables[-1], "IsLoaded", True),
            lambda a: setattr(a.CurrentData.AllTables[0], "IsLoaded", None),
            lambda a: setattr(a.CurrentProject, "FullName", "C:/other.accdb"),
            lambda a: setattr(a, "CurrentObjectName", "Customers"),
            lambda a: setattr(a, "CurrentObjectName", ""),
            lambda a: setattr(a, "hWndAccessApp", 101),
            lambda a: a.CurrentData.AllTables.append(a.CurrentData.AllTables[0]),
            lambda a: setattr(a.GetHiddenAttribute, "side_effect", lambda k, n: n == "Delete orders"),
            lambda a: setattr(a.GetHiddenAttribute, "side_effect", lambda k, n: None),
            lambda a: a.CurrentProject.AllForms.extend([NS()] * 300),
        ):
            app = fixture()
            catalog = scan(app)
            change(app)
            self.assertEqual(select(app, catalog, catalog.objects[2]), "stale")
            app.DoCmd.SelectObject.assert_not_called()

    def test_already_selected_no_action_and_stale_scope(self):
        app = fixture()
        catalog = scan(app)
        self.assertEqual(select(app, catalog, catalog.objects[1]), "already")
        self.assertEqual(select(app, catalog, catalog.objects[0], lambda: False), "stale")
        self.assertIsNone(scan(app, lambda: False))
        app.DoCmd.SelectObject.assert_not_called()

    def test_unconfirmed_never_retries(self):
        for result in (None, RuntimeError("provider error")):
            app = fixture()
            catalog = scan(app)
            app.DoCmd.SelectObject.side_effect = None if result is None else result
            self.assertEqual(select(app, catalog, catalog.objects[2]), "unconfirmed")
            app.DoCmd.SelectObject.assert_called_once()

    def test_partial_collection_review_does_not_allow_selection(self):
        app = fixture()
        app.CurrentData.AllTables.extend([NS(Name=f"Table{i}", Type=0, IsLoaded=False) for i in range(250)])
        snapshot = scan(app)
        self.assertTrue(snapshot.partial)
        self.assertFalse(snapshot.can_select)
        self.assertLessEqual(len(snapshot.objects), 240)
        self.assertEqual(select(app, snapshot, snapshot.objects[0]), "stale")
        app.DoCmd.SelectObject.assert_not_called()

    def test_key_in_all_profiles_and_layouts(self):
        for profile in ("standard", "classic", "navigator"):
            for layout in ("desktop", "laptop"):
                manager = InputManager()
                manager.apply_profile(profile, layout)
                key = canonical_gesture("Kasa+Alt+Shift+N")
                self.assertEqual(manager.bindings[key].command, "access_object_navigation")
                self.assertNotIn(key, manager.profile_keys)


class CatalogRuntimeTests(unittest.TestCase):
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

    def test_scoped_request(self):
        rt = self.runtime()
        rt._access_field_navigation_start = Mock(return_value="")
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=100), \
             patch("kasa_sr.platform_win.uia_adapter.foreground_process_id", return_value=42), \
             patch("kasa_sr.platform_win.uia_adapter.process_name", return_value="MSACCESS.EXE") as name:
            self.assertEqual(rt._access_field_navigation_request(catalog=True), "")
            rt._access_field_navigation_start.assert_called_once_with(100, 42, catalog=True)
            rt._access_field_navigation_start.reset_mock()
            name.return_value = "excel.exe"
            self.assertIn("Access database", rt._access_field_navigation_request(catalog=True))
            name.return_value = "msaccess.exe"
            rt.sr.speech._viewer_path = "transcript"
            self.assertIn("transcript", rt._access_field_navigation_request(catalog=True))
            rt._access_field_navigation_start.assert_not_called()

    def test_pick_groups_confirmation_cancel_expiry_and_private_logging(self):
        rt, app = self.runtime(), fixture()
        com = NS(CoInitialize=Mock(), CoUninitialize=Mock())
        clock = Mock(return_value=100)
        def inline(*args, target, **kwargs):
            return NS(start=target)
        with patch.dict(sys.modules, {"pythoncom": com}), \
             patch("kasa_sr.platform_win.winevents.foreground_window", return_value=100), \
             patch("kasa_sr.platform_win.uia_adapter.foreground_process_id", return_value=42), \
             patch("kasa_sr.platform_win.runtime.threading.Thread", side_effect=inline), \
             patch("kasa_sr.platform_win.runtime.time.monotonic", clock), \
             patch("kasa_sr.enterprise.access_catalog._get_active", return_value=app):
            rt._access_field_navigation_start(100, 42, catalog=True)
            pick = rt._pick
            self.assertIn("Orders", pick.current())
            self.assertIn("Delete orders", pick.key("q")[0])
            self.assertIn("Preview selecting", pick.key("enter")[0])
            rt._handle_browse("shift+y")
            self.assertIn("No active", pick.key("y")[0])
            pick.key("enter")
            pick.key("f")
            self.assertIn("No active", pick.key("y")[0])
            pick.key("q")
            pick.key("x")
            clock.return_value = 131
            self.assertIn("No active", pick.key("y")[0])
            app.DoCmd.SelectObject.assert_not_called()
            pick.key("enter")
            self.assertTrue(pick.key("y")[1])
            app.DoCmd.SelectObject.assert_called_once_with(1, "Delete orders", True)
            self.assertIn("confirms", rt.say.call_args.args[0])
            self.assertNotIn("Orders", str(rt.log.call_args_list))
            self.assertNotIn("private", str(rt.log.call_args_list))
            self.assertEqual(com.CoInitialize.call_count, com.CoUninitialize.call_count)


if __name__ == "__main__":
    unittest.main()
