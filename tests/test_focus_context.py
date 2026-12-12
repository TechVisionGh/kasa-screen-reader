"""NVDA-style focus: say the dialog, group, list or table focus moves into, outermost first; leaving says
nothing; moving inside the same group says nothing extra."""
import unittest

from kasa_sr.core.focus_context import (DATAGRID, GROUP, LIST, TOOLBAR, WINDOW, Container, announce, entered)
from kasa_sr.core.models import AccessibleNode, Role

dialog = Container("w1", WINDOW, "Save As", "#32770")
files = Container("l1", LIST, "Files")
details = Container("g1", GROUP, "Payment details")
layout = Container("g2", GROUP, "")  # an unnamed layout group


class TestEntered(unittest.TestCase):
    def test_only_new_containers_outermost_first(self):
        self.assertEqual(entered([dialog], [dialog, files]), [files])
        self.assertEqual(entered([], [dialog, files]), [dialog, files])
        self.assertEqual(entered([dialog, files], [dialog]), [])  # leaving says nothing

    def test_what_is_said(self):
        self.assertEqual(announce([], [dialog, files], window_title="Notepad"), "Save As dialog, Files list")
        self.assertEqual(announce([dialog], [dialog, files]), "Files list")
        self.assertEqual(announce([dialog, files], [dialog, files]), "")  # moving inside the list
        self.assertEqual(announce([], [layout, details]), "Payment details grouping")
        self.assertEqual(announce([], [Container("t", TOOLBAR, "")]), "")
        self.assertEqual(announce([], [Container("d", DATAGRID, "Orders", item_count=12)]), "Orders table, 12 items")

    def test_no_repeats_of_what_is_said_anyway(self):
        # The dialog is the window itself (its title is said already), and a group named like the item.
        self.assertEqual(announce([], [Container("w", WINDOW, "Settings", "#32770")], window_title="Settings"), "")
        self.assertEqual(announce([], [Container("g", GROUP, "OK")], focus_name="OK"), "")
        self.assertEqual(announce([], [Container("g", GROUP, "x" * 200)]), "")
        self.assertEqual(announce([], [Container("w", WINDOW, "Main")]), "")  # not a dialog


class FakeReader:
    def __init__(self, nodes, chains):
        self.nodes, self.chains = list(nodes), list(chains)
        self.last_error, self.deep_source, self.last_focus_el, self.last_application_role = None, "", None, False

    def focused_node(self):
        return self.nodes.pop(0) if self.nodes else None

    def focus_containers(self, el=None):
        return self.chains.pop(0) if self.chains else []

    @staticmethod
    def is_silent_container(*a):
        return False

    @staticmethod
    def dialog_text():
        return ""


class TestRuntimeSaysWhereYouAre(unittest.TestCase):
    def test_entering_a_dialog_list_then_moving_inside(self):
        from kasa_sr.__main__ import KasaScreenReader
        from kasa_sr.platform_win.runtime import WindowsRuntime
        rt = WindowsRuntime(KasaScreenReader())
        rt.sr.settings.debug_log = False
        rt.sr.settings.announce_window_changes = False
        spoken = []
        rt.say = lambda text, *a, **kw: spoken.append(text)
        rt.sr.speech.speak = lambda text, **kw: spoken.append(text)
        rt._java_focus = lambda: None
        rt._notifications_in_front = lambda: False
        rt._first_announce = False
        rt._loop_state = {"last_id": None, "last_value": None, "last_node": None, "next_terminal": 0.0}

        def n(rid, name, role):
            return AccessibleNode(runtime_id=rid, name=name, role=role, app_name="notepad", window_title="Notepad",
                                  framework_id="Win32")
        reader = FakeReader([n("a", "report.txt", Role.LIST_ITEM), n("b", "notes.txt", Role.LIST_ITEM)],
                            [[dialog, files], [dialog, files]])
        rt._focus_iteration(reader, rt.sr.event_pipeline)
        rt._focus_iteration(reader, rt.sr.event_pipeline)
        self.assertTrue(spoken[0].startswith("Save As dialog, Files list, report.txt"), spoken)
        self.assertTrue(spoken[1].startswith("notes.txt"), spoken)  # same list: only the item

    def test_context_failure_never_silences_the_item(self):
        from kasa_sr.__main__ import KasaScreenReader
        from kasa_sr.platform_win.runtime import WindowsRuntime
        rt = WindowsRuntime(KasaScreenReader())
        rt.sr.settings.debug_log = False
        spoken = []
        rt.say = lambda text, *a, **kw: spoken.append(text)
        rt.sr.speech.speak = lambda text, **kw: spoken.append(text)
        rt._java_focus = lambda: None
        rt._first_announce = False
        rt._loop_state = {"last_id": None, "last_value": None, "last_node": None, "next_terminal": 0.0}

        class Broken(FakeReader):
            def focus_containers(self, el=None):
                raise RuntimeError("program froze")
        node = AccessibleNode(runtime_id="z", name="OK", role=Role.BUTTON, app_name="x", window_title="X",
                              framework_id="Win32")
        rt._focus_iteration(Broken([node], []), rt.sr.event_pipeline)
        self.assertTrue(any("OK" in s for s in spoken), spoken)


if __name__ == "__main__":
    unittest.main()
