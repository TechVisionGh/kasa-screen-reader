"""Synthetic UIA and screen OCR regression tests, independent of CapCut installation."""
import queue
import threading
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

from kasa_sr.apps.capcut_visual import visible_area, visual_entries, revalidated_point
from kasa_sr.apps.studio_review import VIDEO_SECTIONS, review_profile, section_for
from kasa_sr.core.input_manager import InputManager, canonical_gesture
from kasa_sr.platform_win.runtime import WindowsRuntime
from kasa_sr.vision_comm.windows_ocr import OcrLine, WindowsOcr


class CapCutVisualTests(unittest.TestCase):
    def test_crop_window_on_negative_monitor_and_offscreen(self):
        self.assertEqual(visible_area((1, -1500, -20, 2000, 1000), (-1280, 0, 3200, 1080)),
                         (-1280, 0, 1780, 980))
        self.assertIsNone(visible_area((1, 3000, 0, 100, 100), (0, 0, 1000, 1000)))

    def test_task_categories_and_exact_recognized_text(self):
        cases = [("Import", "b"), ("00:01:03", "t"), ("Split", "t"), ("Opacity", "i"),
                 ("New project", "p"), ("Auto captions", "c"), ("Voiceover", "a"),
                 ("Export", "e"), ("A filename without a category.mp4", "o")]
        profile = review_profile("capcut_visual")
        for name, letter in cases:
            self.assertEqual(section_for(name, (), "capcut"), profile.keys[letter])
            self.assertEqual(section_for(name, (), "capcut_visual"), profile.keys[letter])
        self.assertEqual(section_for("Volume", ("Timeline",), "capcut"), profile.keys["a"])
        entries, limited = visual_entries(
            [OcrLine("Export", 880, 20, 50, 20), OcrLine("Hello there", 20, 700, 60, 20),
             OcrLine("Export", 20, 20, 30, 20), OcrLine("Outside", 1200, 30, 30, 20)],
            (0, 0, 1000, 900))
        self.assertFalse(limited)
        self.assertEqual([i.name for i in entries], ["Export", "Export", "Hello there"])
        self.assertIn("top left", entries[0].speech())
        self.assertIn("top right", entries[1].speech())
        self.assertIn("bottom left", entries[2].speech())
        self.assertTrue(all(not i.can_focus for i in entries))
        self.assertNotIn("button", entries[0].speech())
        self.assertTrue(visual_entries([OcrLine("A", 10, 10, 10, 10), OcrLine("B", 30, 10, 10, 10)],
                                       (0, 0, 100, 100), limit=1)[1])

    def test_key_available_in_all_profiles_without_overwrite(self):
        gesture = canonical_gesture("Kasa+Alt+Shift+E")
        for profile in ("standard", "classic", "navigator"):
            for layout in ("desktop", "laptop"):
                im = InputManager()
                im.apply_profile(profile, layout)
                self.assertEqual(im.bindings[gesture].command, "capcut_visual_review")
                self.assertNotIn(gesture, im.profile_keys)
                self.assertEqual(im.bindings[canonical_gesture("Kasa+Alt+Shift+C")].command,
                                 "describe_camera_picture")

    def test_request_only_from_supported_studio_and_video_apps(self):
        rt = self.runtime()
        rt._studio_review_start = Mock(return_value="")
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=100), \
             patch("kasa_sr.platform_win.uia_adapter.foreground_process_id", return_value=42), \
             patch("kasa_sr.platform_win.uia_adapter.process_name", return_value="CapCut.exe") as app:
            self.assertEqual(rt._studio_review_request("capcut_visual"), "")
            rt._studio_review_start.assert_called_once_with(
                100, 42, "CapCut visible text control review", program="capcut_visual")
            rt._studio_review_start.reset_mock()
            for name, key, title in (("FL64.exe","fl","FL Studio"), ("Cubase15.exe","cubase","Cubase"),
                                     ("Nuendo15.exe","cubase","Nuendo"), ("ProTools.exe","protools","Pro Tools"),
                                     ("Ableton Live 12 Suite.exe","ableton","Ableton Live"),
                                     ("Studio One.exe","studioone","Studio One"), ("Resolve.exe","resolve","DaVinci Resolve"),
                                     ("reaper64.exe","reaper","REAPER")):
                app.return_value = name
                self.assertEqual(rt._studio_review_request("capcut_visual"), "")
                rt._studio_review_start.assert_called_once_with(100,42,title+" visible text control review",program=key+"_visual")
                rt._studio_review_start.reset_mock()
            app.return_value = "chrome"
            self.assertIn("Open CapCut", rt._studio_review_request("capcut_visual"))
            rt._studio_review_start.assert_not_called()
            app.return_value = "CapCut.exe"
            rt._focus_state.return_value = (True, False)
            self.assertIn("protected", rt._studio_review_request("capcut_visual"))
            rt._studio_review_start.assert_not_called()

    @staticmethod
    def runtime():
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt._stop = threading.Event()
        rt.sr = NS(speech=NS(asleep=False))
        rt.mode = "app"
        rt._focus_state = Mock(return_value=(False, False))
        rt.say, rt.log = Mock(), Mock()
        rt._key_event_sequence = 1
        rt._keyboard_profile_epoch = 0
        return rt

    def test_visual_review_does_not_require_uia_and_discards_stale_scan(self):
        rt = self.runtime()
        lines = [OcrLine("Import", 20, 20, 60, 20), OcrLine("Auto captions", 300, 40, 80, 20),
                 OcrLine("Export", 900, 20, 70, 20)]
        ocr = Mock()
        ocr.recognize.return_value = lines
        rt._get_ocr = Mock(return_value=ocr)
        def inline(*args, target, **kwargs):
            return NS(start=target)
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=100), \
             patch("kasa_sr.platform_win.uia_adapter.foreground_process_id", return_value=42), \
             patch("kasa_sr.vision_comm.windows_ocr.foreground_window_rect", return_value=(100, 0, 0, 1000, 900)) as bounds, \
             patch("kasa_sr.vision_comm.windows_ocr.virtual_screen_rect", return_value=(0, 0, 1000, 900)), \
             patch("kasa_sr.platform_win.runtime.threading.Thread", side_effect=inline), \
             patch("kasa_sr.platform_win.uia_adapter.UIAReader") as reader, \
             patch("kasa_sr.vision_comm.windows_ocr.click_at") as click, \
             patch("kasa_sr.platform_win.mouse.pointer_target_is_safe", return_value=True), \
             patch("kasa_sr.platform_win.mouse.move", return_value=True) as move:
            rt._studio_review_start(100, 42, "CapCut visible text", program="capcut_visual")
            self.assertEqual(rt.mode, "pick")
            reader.assert_not_called()
            self.assertIn("Auto captions", rt._pick.key("c")[0])
            self.assertIn("Export", rt._pick.key("e")[0])
            self.assertEqual(rt._pick.key("enter"), ("", True))
            move.assert_called_once_with(935,30)
            self.assertIn("No click sent", str(rt.say.call_args_list))
            click.assert_not_called()
            self.assertNotIn("Auto captions", str(rt.log.call_args_list))
            bounds.return_value = (100, 0, 0, 900, 900)
            self.assertFalse(rt._pick.review_scope())
            rt.mode, rt._pick = "app", None
            def stale(*args, **kwargs):
                rt._key_event_sequence += 1
                return lines
            ocr.recognize.side_effect = stale
            rt._studio_review_start(100, 42, "CapCut visible text", program="capcut_visual")
            self.assertEqual(rt.mode, "app")
            self.assertIsNone(rt._pick)

    def test_revalidate_exact_line_at_same_location_and_refuse_ambiguous_or_moved(self):
        area = (-500, 0, 1000, 900)
        lines = [OcrLine("Piano roll", -480, 20, 80, 20),
                 OcrLine("Piano roll", 20, 20, 80, 20),
                 OcrLine("Clipped", -510, 20, 40, 20)]
        items, _ = visual_entries(lines, area, program="fl_visual")
        selected = next(i for i in items if i.name == "Piano roll" and i.column == 0)
        self.assertEqual(selected.section, review_profile("fl").keys["p"])
        self.assertEqual(revalidated_point(selected, lines, area), (-440,30))
        self.assertEqual(revalidated_point(selected, [OcrLine("Piano roll", -479,21,80,20)], area),(-439,31))
        self.assertIsNone(revalidated_point(selected, [OcrLine("Different", -480,20,80,20)], area))
        self.assertIsNone(revalidated_point(selected, [lines[0], lines[0]], area))
        self.assertIsNone(revalidated_point(selected, [OcrLine("Piano roll", -460,20,80,20)], area))
        self.assertIsNone(revalidated_point(selected, lines, (-400,0,1000,900)))
        clipped = next(i for i in items if i.name == "Clipped")
        self.assertIsNone(clipped.bounds)
        self.assertIsNone(revalidated_point(clipped, lines, area))
        self.assertFalse(selected.can_focus)
        self.assertNotIn("button", selected.speech())

    def test_studio_visual_pointer_only_after_fresh_ocr_same_window(self):
        rt = self.runtime()
        lines = [OcrLine("Piano roll", 20,20,80,20), OcrLine("Browser", 300,20,80,20)]
        ocr = Mock()
        ocr.recognize.return_value = lines
        rt._get_ocr = Mock(return_value=ocr)
        def inline(*args, target, **kwargs):
            return NS(start=target)
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=100), \
             patch("kasa_sr.platform_win.uia_adapter.foreground_process_id", return_value=42), \
             patch("kasa_sr.vision_comm.windows_ocr.foreground_window_rect",return_value=(100,0,0,1000,900)), \
             patch("kasa_sr.vision_comm.windows_ocr.virtual_screen_rect", return_value=(0,0,1000,900)), \
             patch("kasa_sr.platform_win.runtime.threading.Thread", side_effect=inline), \
             patch("kasa_sr.platform_win.uia_adapter.UIAReader") as reader, \
             patch("kasa_sr.platform_win.mouse.pointer_target_is_safe",return_value=True) as safe, \
             patch("kasa_sr.platform_win.mouse.move",return_value=True) as move, \
             patch("kasa_sr.platform_win.mouse.click") as click:
            def open_review():
                rt.mode,rt._pick = "app",None
                ocr.recognize.side_effect = None
                ocr.recognize.return_value = lines
                rt._studio_review_start(100,42,"FL Studio visible text",program="fl_visual")
                self.assertIn("Piano roll",rt._pick.key("p")[0])
            open_review()
            self.assertEqual(rt._pick.key("enter"), ("",True))
            self.assertEqual(ocr.recognize.call_count,2)
            safe.assert_called_once_with(100,(60,30))
            move.assert_called_once_with(60,30)
            self.assertIn("No click sent",str(rt.say.call_args_list))
            click.assert_not_called()
            reader.assert_not_called()
            move.reset_mock()
            open_review()
            ocr.recognize.return_value = [OcrLine("Piano roll", 100,20,80,20)]
            rt._pick.key("enter")
            move.assert_not_called()
            open_review()
            safe.return_value = False
            rt._pick.key("enter")
            move.assert_not_called()
            open_review()
            rt._mouse_held = {"left"}
            self.assertIn("cannot be located safely", rt._pick.key("enter")[0])
            move.assert_not_called()
            rt._mouse_held = set()
            open_review()
            safe.return_value = True
            def stale(*args,**kwargs):
                rt._key_event_sequence+=1
                return lines
            ocr.recognize.side_effect = stale
            rt._pick.key("enter")
            move.assert_not_called()
            click.assert_not_called()

    def test_unlabelled_capcut_reused_bounds_read_fresh_and_cancel_stale(self):
        rt = self.runtime()
        rt._stop = Mock()
        rt._stop.wait.return_value = False
        rt.sr.speech.speak = Mock()
        rect = (10, 20, 90, 30)
        rt._focus_node = Mock(return_value=NS(runtime_id=(1,), app_name="CapCut",
                                              bounds=NS(left=10, top=20, width=90, height=30)))
        rt._unlabelled_cache = {("CapCut", rect): "Old label"}
        ocr = Mock()
        rt._get_ocr = Mock(return_value=ocr)
        ocr.recognize.return_value = [OcrLine("New label", 10, 20, 60, 20)]
        rt._read_unlabelled((1,), rect, "CapCut", 1)
        self.assertEqual(rt.sr.speech.speak.call_args.args[0], "New label")
        rt.sr.speech.speak.reset_mock()
        def stale(*args, **kwargs):
            rt._key_event_sequence += 1
            return [OcrLine("Newer label", 10, 20, 60, 20)]
        ocr.recognize.side_effect = stale
        rt._read_unlabelled((1,), rect, "CapCut", 1)
        rt.sr.speech.speak.assert_not_called()

    def test_ocr_timeout_poisoned_old_helper_cannot_supply_late_result(self):
        ocr = WindowsOcr.__new__(WindowsOcr)
        ocr.max_dimension = 2048
        ocr._lock = threading.Lock()
        ocr._lines = Mock()
        ocr._lines.get.side_effect = queue.Empty
        ocr._proc = Mock()
        ocr.close = Mock()
        with self.assertRaisesRegex(RuntimeError, "timed out"):
            ocr.recognize(0, 0, 100, 100, timeout=0.01)
        self.assertTrue(ocr._broken)
        ocr.close.assert_called_once()
        with self.assertRaisesRegex(RuntimeError, "must restart"):
            ocr.recognize(0, 0, 100, 100)
        ocr._proc.stdin.write.assert_called_once()
        rt = self.runtime()
        rt._ocr = ocr
        rt._ocr_init_lock = threading.Lock()
        with patch("kasa_sr.vision_comm.windows_ocr.WindowsOcr") as factory:
            self.assertIs(rt._get_ocr(), factory.return_value)
            factory.assert_called_once()


if __name__ == "__main__":
    unittest.main()
