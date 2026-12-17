"""Contextual JAWS-compatible table keys exercise hook, browser cursor and selection."""
import unittest
from unittest.mock import patch
from kasa_sr.core.models import AccessibleNode, Role
from kasa_sr.core.keyboard_profiles import ROWS
from kasa_sr.platform_win.keyboard_hook import ChordTracker, VK_LWIN, VK_MENU, VK_CONTROL, VK_SHIFT
from kasa_sr.reading.browse_buffer import BrowseBuffer, BrowseItem
from test_profile_application_keys import runtime


def table():
    return BrowseBuffer([BrowseItem("table", "Sales", key="tbl"),
        BrowseItem("text", "A", cell=(0,0,0), key="a"),
        BrowseItem("text", "B", cell=(0,0,1), key="b"),
        BrowseItem("text", "C", cell=(0,2,0), key="c"),
        BrowseItem("text", "D", cell=(0,2,2), key="d"),
        BrowseItem("text", "wrapped D", key="d#1"),
        BrowseItem("text", "Outside", key="outside")], doc_key="doc")


class ClassicTableKeys(unittest.TestCase):
    def rt(self, profile="classic"):
        rt = runtime(profile, AccessibleNode("page", "Page", Role.DOCUMENT, "chrome"))
        rt.buffer, rt.mode = table(), "browse"
        return rt

    def tracker(self, rt):
        im = rt.sr.input_manager
        return ChordTracker(im.is_bound, mode=rt._keyboard_mode, intercept=rt._intercept_key,
                            layer_capture=im.capture_layer_key, layer_pending=lambda: bool(im.pending_layer))

    def test_win_chords_only_inside_classic_table(self):
        for layout in ("desktop","laptop"):
            rt = self.rt()
            rt.sr.input_manager.apply_profile("classic", layout)
            tracker = self.tracker(rt)
            tracker.on_key(VK_LWIN, True)
            self.assertEqual(tracker.on_key(0xBC, True)[:2], (True,"browse:table_read_row"))
            self.assertTrue(tracker.on_key(0xBC,False)[0])
            tracker.on_key(VK_MENU,True)
            for _ in range(2):
                self.assertEqual(tracker.on_key(0x28,True)[:2], (True,"browse:table_move_down"))
            tracker.on_key(0x28,False)
            rt.buffer.index = 6
            self.assertFalse(tracker.on_key(0x28,True)[0])
            tracker.on_key(0x28,False)
            rt.buffer.index = 1
            rt.sr.input_manager.apply_profile("navigator",layout)
            self.assertFalse(tracker.on_key(0x28,True)[0])

    def test_select_table_from_heading_without_copying_outside(self):
        rt = self.rt()
        tracker = self.tracker(rt)
        self.assertEqual(tracker.on_key(0x77,True)[:2],(True,"browse:table_select"))
        rt._handle_browse("table_select")
        caret = rt._browse_caret(rt.buffer)
        self.assertIn("wrapped D",caret.selected_text())
        self.assertNotIn("Outside",caret.selected_text())
        self.assertFalse(tracker.on_key(0x77,False)[1])
        rt.buffer.index = 6
        self.assertFalse(tracker.on_key(0x77,True)[0])

    def test_sparse_row_and_column_reads_and_movement(self):
        rt = self.rt()
        rt.buffer.index = 1
        self.assertEqual(rt._classic_table_command("table_read_row"), "A. B")
        self.assertIn("Row 3",rt._classic_table_command("table_move_down"))
        self.assertEqual(rt.buffer.index,3)
        self.assertIn("Column 2",rt._classic_table_command("table_move_right"))
        self.assertEqual(rt.buffer.index,2)
        self.assertIn("Column 3",rt._classic_table_command("table_move_right"))
        self.assertEqual(rt.buffer.index,4)
        self.assertEqual(rt._classic_table_command("table_read_column"),"D wrapped D")
        self.assertIn("Edge",rt._classic_table_command("table_move_down"))

    @patch("kasa_sr.platform_win.winevents.foreground_window",return_value=10)
    def test_jump_and_return_and_rebuild_guard(self, fg):
        rt = self.rt()
        rt.buffer.index=1
        self.assertIn("Jump to table cell",rt._classic_table_command("table_jump"))
        rt._handle_browse("down")
        rt._handle_browse("enter")
        self.assertEqual(rt.buffer.index,2)
        self.assertIn("column 1",rt._classic_table_command("table_return"))
        self.assertEqual(rt.buffer.index,1)
        rt._classic_table_command("table_jump")
        rt.buffer = table()
        rt._handle_browse("enter")
        self.assertIn("table changed",rt.say.call_args.args[0])

    def test_layer_help_and_shift_numpad5(self):
        rt = self.rt()
        im=rt.sr.input_manager
        im.process_gesture("Kasa+Space")
        im.process_gesture("t")
        self.assertIn("shift+numpad5",im.process_gesture("?"))
        im.capture_layer="classic.table"
        tr=self.tracker(rt)
        tr.on_key(VK_SHIFT,True)
        self.assertEqual(tr.on_key(0x0C,True,extended=False)[:2],(True,"shift+numpad5"))
        self.assertTrue(any(r.status=="implemented" and r.gesture=="Kasa+Space T ?" for r in ROWS))

    def test_window_change_discards_previous_cell_and_navigator_object(self):
        from test_profile_object_mouse import ObjectReader, runtime as object_runtime
        rt, reader = object_runtime(), ObjectReader()
        rt._navigator_flat(reader, True)
        self.assertEqual(rt._explore_el,"save")
        rt._classic_table_previous = ("old",)
        rt._close_transient_mode("window switch")
        self.assertIsNone(rt._classic_table_previous)
        self.assertIsNone(rt._explore_el)
        self.assertEqual(rt._navigator_review_mode,"auto")
        rt._navigator_start(reader)
        self.assertEqual(rt._explore_el,"edit")

    def test_protected_focus_keeps_windows_shortcut_native(self):
        rt=self.rt()
        rt._focus_state.return_value=(True, True)
        tr=self.tracker(rt)
        tr.on_key(VK_LWIN,True)
        self.assertFalse(tr.on_key(0xBC,True)[0])


if __name__=="__main__":
    unittest.main()
