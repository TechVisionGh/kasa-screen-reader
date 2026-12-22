"""Read-only workplace review, Akan speech input and safer drag regressions."""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

from kasa_sr.__main__ import KasaScreenReader
from kasa_sr.apps.business_review import BusinessReviewPick
from kasa_sr.apps.studio_review import ReviewItem
from kasa_sr.core.keyboard_profiles import ROWS
from kasa_sr.core.input_manager import InputManager
from kasa_sr.platform_win.runtime import WindowsRuntime
from kasa_sr.reading.browse_buffer import BrowseBuffer, BrowseItem
from kasa_sr.speech.backends import Sapi5Backend
from kasa_sr.speech.speech_engine import SpeechEngine
from kasa_sr.speech.text_cleanup import clean_for_speech


class TestWorkplaceAndLanguage(unittest.TestCase):
    def test_workplace_summary_distinguishes_blank_and_unknown(self):
        items = [ReviewItem((1,), 50004, "Amount", required=True, explicit_blank=True, data_valid=False),
                 ReviewItem((2,), 50004, "Name", required=True, data_valid=None),
                 ReviewItem((3,), 50004, "Optional", explicit_blank=True)]
        pick = BusinessReviewPick("Review", items, lambda item: item.name, Mock())
        words, _ = pick.key("u")
        self.assertIn("2 marked required", words)
        self.assertIn("1 explicitly blank required", words)
        self.assertIn("1 reported invalid", words)
        self.assertIn("1 required with unknown validity", words)
        self.assertIn("Amount", pick.key("j")[0])
        pick.on_enter.assert_not_called()

    def test_verified_akan_voice_metadata_and_unicode(self):
        token = Mock()
        token.GetDescription.return_value = "Akan voice"
        token.GetAttribute.return_value = "ak-GH"
        sapi = Sapi5Backend.__new__(Sapi5Backend)
        sapi._tokens = [token]
        self.assertEqual(sapi.voice_locales(), {"Akan voice": "ak-GH"})
        engine = SpeechEngine()
        engine.worker = Mock(voice_locale_tags=sapi.voice_locales(), voice_names=["Akan voice"],
                             selected_voice="Akan voice", backend_name="sapi5")
        self.assertIn("Akan", engine.language_voice_choices()[0][0])
        text = "Ɛte sɛn? Mɛkɔ."
        self.assertEqual(engine._normalize(text, "").spoken_text, text)
        self.assertEqual(clean_for_speech("English, ɛ́ ɔ", preserve_akan=True), "English, ɛ́ ɔ")

    def test_catalogue_alternative_keys_are_real_and_windows_keys_not_taken(self):
        alternatives = {"drag_and_drop": "Kasa+Ctrl+Shift+G", "cycle_live_regions": "Kasa+Ctrl+Shift+L",
                        "select_speech_language": "Kasa+Ctrl+Alt+L"}
        rows = [r for r in ROWS if r.status == "alternative key"]
        self.assertEqual(len(rows), 6)
        for row in rows:
            im = InputManager()
            im.apply_profile(row.profile, row.layout)
            handler = Mock(return_value="")
            im.register_handler(row.command, handler)
            self.assertIn(alternatives[row.command], row.description)
            self.assertFalse(im.is_bound(row.gesture))
            im.process_gesture(alternatives[row.command])
            handler.assert_called_once()


class TestGuardedDrag(unittest.TestCase):
    def setUp(self):
        self.rt = WindowsRuntime(KasaScreenReader())
        self.rt.mode = "browse"
        self.rt.buffer = BrowseBuffer([BrowseItem("button", "Source", key="source", rect=(10, 10, 20, 20)),
                                       BrowseItem("button", "Destination", key="destination", rect=(50, 50, 20, 20))])
        self.rt._focus_state = Mock(return_value=(False, False))
        self.rt._keyboard_focus_is_current = Mock(return_value=True)
        self.rt.say = Mock()

    def test_source_retired_on_window_change(self):
        with patch("kasa_sr.platform_win.winevents.foreground_window", side_effect=[10, 20]), \
             patch.object(self.rt, "_browser_transition_active", return_value=False), \
             patch("kasa_sr.platform_win.mouse.pointer_target_is_safe", return_value=True), \
             patch("kasa_sr.platform_win.runtime.threading.Thread") as thread:
            self.assertIn("Marked", self.rt._drag_and_drop())
            self.rt.buffer.index = 1
            self.assertIn("canceled", self.rt._drag_and_drop())
            thread.assert_not_called()

    def test_live_identity_check_rejects_password(self):
        reader = Mock()
        reader.element_at_point.return_value = NS(CurrentIsPassword=True, CurrentIsOffscreen=False)
        self.assertFalse(self.rt._drag_target_matches(reader, (20, 20), "source"))
        reader.runtime_key.assert_not_called()

    def test_drag_releases_native_button_after_failed_move(self):
        u32 = Mock()
        self.rt.hook = Mock()
        with patch("ctypes.WinDLL", create=True, return_value=u32), \
             patch("kasa_sr.platform_win.mouse.pointer_target_is_safe", return_value=True), \
             patch("kasa_sr.platform_win.mouse.point_in_foreground_window", return_value=True), \
             patch("kasa_sr.platform_win.mouse.move", side_effect=[True, False]), \
             patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10), \
             patch("kasa_sr.platform_win.runtime.time.sleep"):
            self.rt._drag_now(10, (10, 10), (20, 20), lambda: True)
        self.assertEqual([call.args[0] for call in u32.mouse_event.call_args_list], [2, 4])
        self.rt.hook.send_key.assert_called_once_with(27)
