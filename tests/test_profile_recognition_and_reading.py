"""Layer parsing, cancelled/stale OCR, mouse echo and skim reading regressions."""
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace as NS
from kasa_sr.core.keyboard_catalog import kasa_gesture
from kasa_sr.core.keyboard_profiles import rows_for
from kasa_sr.core.models import AccessibleNode, Role, Bounds
from kasa_sr.reading.browse_buffer import BrowseBuffer, BrowseItem
from kasa_sr.vision_comm.windows_ocr import OcrLine
from test_profile_application_keys import runtime


class ProfileRecognitionTests(unittest.TestCase):
    def rt(self):
        node = AccessibleNode("node", "Control", Role.BUTTON, "chrome", bounds=Bounds(90, 110, 40, 40))
        rt = runtime("classic", node)
        rt.mode = "browse"
        rt.buffer = BrowseBuffer([BrowseItem("text", "Original")])
        rt._get_ocr = Mock()
        rt._get_ocr.return_value.recognize.return_value = [OcrLine("Recognized", 110, 120, 20, 10)]
        return rt

    def test_laptop_layers_canonicalize_and_dispatch(self):
        self.assertEqual(kasa_gesture("CAPS LOCK+SPACEBAR O Q"), "Kasa+Space O Q")
        self.assertEqual(kasa_gesture("CAPS LOCK+SPACEBAR F11"), "Kasa+Space F11")
        for layout in ("desktop","laptop"):
            rt = self.rt()
            im = rt.sr.input_manager
            im.apply_profile("classic",layout)
            commands = {"o q":"cancel_recognition","o c":"ocr_selected_control",
                        "o s":"ocr_entire_screen","e c":"cycle_mouse_echo_unit",
                        "h":"open_speech_history","p b":"describe_clipboard_image"}
            for seq, command in commands.items():
                handler = Mock(return_value="done")
                im.register_handler(command,handler)
                im.process_gesture("Kasa+Space")
                for step in seq.split():
                    im.process_gesture(step)
                handler.assert_called_once()
            self.assertFalse(any(r.status=="needs capability" and r.gesture.startswith("CAPS LOCK+SPACEBAR")
                                 for r in rows_for("classic",layout)))

    @patch("kasa_sr.vision_comm.windows_ocr.foreground_window_rect", return_value=(10,100,100,300,200))
    def test_selected_control_clips_and_is_read_only(self, fg):
        rt=self.rt()
        result=rt._capture_ocr_review("control",node=rt._focus_node())
        self.assertIn("Recognized",result)
        rt._get_ocr.return_value.recognize.assert_called_once_with(100,110,30,40)
        self.assertIsNone(rt.buffer.current.handle)
        self.assertEqual(rt._ocr_capture,(None,None))

    @patch("kasa_sr.vision_comm.windows_ocr.virtual_screen_rect", return_value=(-1920,0,3840,1080))
    @patch("kasa_sr.vision_comm.windows_ocr.foreground_window_rect", return_value=(10,100,100,300,200))
    def test_full_screen_uses_virtual_monitor_bounds_and_no_click(self, fg, full):
        rt=self.rt()
        self.assertIn("Recognized",rt._capture_ocr_review("screen"))
        rt._get_ocr.return_value.recognize.assert_called_once_with(-1920,0,3840,1080)
        self.assertIsNone(rt.buffer.current.handle)

    @patch("kasa_sr.vision_comm.windows_ocr.foreground_window_rect", return_value=(10,100,100,300,200))
    def test_cancel_in_flight_does_not_override_browse_or_announce(self, fg):
        rt=self.rt()
        original=rt.buffer
        def recognize(*_):
            self.assertIn("cancelled",rt._cancel_recognition())
            return [OcrLine("Stale",0,0,1,1)]
        rt._get_ocr.return_value.recognize.side_effect=recognize
        rt._ocr_review()
        self.assertIs(rt.buffer,original)
        rt.say.assert_not_called()
        self.assertFalse(rt._ocr_active)

    @patch("kasa_sr.vision_comm.windows_ocr.foreground_window_rect", return_value=(10,100,100,300,200))
    def test_new_request_invalidates_old_and_preserves_click_for_window(self, fg):
        rt=self.rt()
        stale=rt._begin_recognition()
        current=rt._begin_recognition()
        self.assertEqual(rt._capture_ocr_review(token=stale),"")
        self.assertIn("Recognized",rt._capture_ocr_review(token=current))
        self.assertEqual(rt.buffer.current.handle,(120,125))

    def test_cancel_pending_pdf_and_active_job(self):
        rt=self.rt()
        token=rt._begin_recognition(pdf=True)
        self.assertIn("cancelled",rt._cancel_recognition())
        with patch("kasa_sr.vision_comm.pdf_ocr.PdfReader") as reader:
            rt._read_pdf("file.pdf",token=token)
            reader.assert_not_called()
        job=Mock()
        rt._pdf_job=job
        self.assertIn("Completed pages",rt._cancel_recognition())
        job.stop.assert_called_once()
        self.assertIsNone(rt._pdf_job)

    def test_mouse_echo_cycle_and_protection(self):
        rt=self.rt()
        rt._save_settings_soon=Mock()
        rt.sr.settings.mouse_echo_unit="line"
        self.assertIn("paragraph",rt._cycle_mouse_echo_unit())
        self.assertIn("character",rt._cycle_mouse_echo_unit())
        reader=Mock()
        reader.element_at_point.return_value=NS(CurrentIsPassword=False)
        reader.text_at_point.return_value="space"
        rt.sr.speech=Mock()
        rt._mouse_point(reader,10,20)
        reader.text_at_point.assert_called_once_with(reader.element_at_point.return_value,10,20,"character")
        self.assertEqual(rt.sr.speech.speak.call_args.args[0],"space")
        reader.text_at_point.reset_mock()
        reader.element_at_point.return_value=NS(CurrentIsPassword=True)
        rt._mouse_point(reader,10,20)
        reader.text_at_point.assert_not_called()

    def test_skim_reads_opening_lines_and_stops_on_key(self):
        rt=self.rt()
        rt.buffer=BrowseBuffer([BrowseItem("heading","Heading",key="h"),
            BrowseItem("text","First",key="p",starts=["paragraph"]),
            BrowseItem("text","Continuation",key="p#1"),
            BrowseItem("text","Second paragraph",key="p#2",starts=["paragraph"]),
            BrowseItem("button","Not prose",key="b")])
        rt.sr.speech=Mock()
        rt._wait_spoken=Mock(return_value=True)
        rt._classic_skim_browse(0,rt.buffer)
        self.assertEqual([c.args[0] for c in rt.sr.speech.speak.call_args_list],
                         ["Heading heading","First","Second paragraph"])
        rt.buffer.index=0
        rt.sr.speech.reset_mock()
        rt._wait_spoken.return_value=False
        rt._classic_skim_browse(0,rt.buffer)
        rt.sr.speech.speak.assert_called_once()


if __name__=="__main__":
    unittest.main()
