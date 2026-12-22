import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

from kasa_sr.__main__ import KasaScreenReader
from kasa_sr.core.input_manager import InputManager
from kasa_sr.enterprise.office_com import office_context
from kasa_sr.platform_win.runtime import WindowsRuntime
from kasa_sr.speech.backends import Sapi5Backend
from kasa_sr.speech.speech_engine import SpeechEngine


class TestReviewLanguageWord(unittest.TestCase):
    def test_restricted_review_stays_in_window_and_can_leave(self):
        rt = WindowsRuntime(KasaScreenReader())
        rt.say = Mock()
        rt.sr.input_manager.apply_profile("classic")
        rt.mode = "explore"
        rt._explore_el = "inside"
        reader = Mock()
        reader.element_in_window.side_effect = lambda el, hwnd: el in ("inside", "other") and hwnd == 10
        reader.explore_move.return_value = "outside"
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10):
            rt._classic_restrict_review_now(reader, 10)
            self.assertEqual(rt._classic_review_window, 10)
            rt._explore_key(reader, "right")
            self.assertEqual(rt._explore_el, "inside")
            reader.describe.assert_not_called()
            reader.explore_move.return_value = "other"
            reader.describe.return_value = "another control"
            rt._explore_key(reader, "right")
            self.assertEqual(rt._explore_el, "other")
            rt._explore_key(reader, "escape")
            self.assertEqual(rt._classic_review_window, 0)

    def test_restricted_review_does_not_activate_after_switch(self):
        rt = WindowsRuntime(KasaScreenReader())
        rt.say = Mock()
        rt.mode = "explore"
        rt._explore_el = "old"
        rt._classic_review_window = 10
        reader = Mock()
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=20):
            rt._explore_key(reader, "enter")
        reader.activate.assert_not_called()

    def test_language_shortcut_all_profiles_preserves_windows_live_captions(self):
        for profile in ("standard", "classic", "navigator"):
            for layout in ("desktop", "laptop"):
                im = InputManager()
                handler = Mock(return_value="")
                im.register_handler("select_speech_language", handler)
                im.apply_profile(profile, layout)
                im.process_gesture("Kasa+Ctrl+Alt+L")
                handler.assert_called_once()
                self.assertFalse(im.is_bound("Ctrl+Win+L"))

    def test_sapi_token_metadata_and_unicode_preservation(self):
        backend = Sapi5Backend.__new__(Sapi5Backend)
        token = Mock()
        token.GetDescription.return_value = "Arabic voice"
        token.GetAttribute.return_value = "bad-id;401"
        backend._tokens = [token]
        tags = backend.voice_locales()
        self.assertEqual(tags, {"Arabic voice": "ar-SA"})
        engine = SpeechEngine()
        engine.worker = Mock(voice_locale_tags=tags, voice_names=list(tags),
                             backend_name="sapi5", selected_voice="Arabic voice")
        raw = "مرحبا بالعالم 10/12/2026"
        self.assertEqual(engine._normalize(raw, "").spoken_text, raw)
        engine.worker.selected_voice = None
        self.assertNotEqual(engine._normalize(raw, "").spoken_text, raw)
        self.assertIn("Arabic", engine.language_voice_choices()[0][0])

    def test_voice_choice_rejects_replaced_worker(self):
        engine = SpeechEngine()
        first = Mock(voice_locale_tags={"French": "fr-FR"}, voice_names=["French"])
        engine.worker = first
        self.assertIn("requested", engine.select_language_voice("French", first))
        first.select_voice.assert_called_once_with(("French",))
        engine.worker = Mock(voice_locale_tags={"French": "fr-FR"}, voice_names=["French"])
        self.assertIn("changed", engine.select_language_voice("French", first))
        engine.worker.select_voice.assert_not_called()

    def word_fixture(self):
        rng = NS(Start=2, End=6, Revisions=NS(Count=2),
                 SpellingErrors=NS(Count=1), GrammaticalErrors=NS(Count=0))
        sel = NS(Start=2, End=6, Range=NS(Duplicate=rng))
        word = NS(ActiveWindow=NS(Hwnd=10), ActiveDocument=NS(FullName="Example.docx"), Selection=sel)
        return word, rng

    def test_word_context_reports_only_selection_counts(self):
        word, rng = self.word_fixture()
        words = office_context("winword", lambda: word, expected_hwnd=10)
        self.assertIn("selected text", words)
        self.assertIn("tracked changes: 2", words)
        self.assertIn("spelling errors: 1", words)
        self.assertIn("grammar errors: 0", words)

    def test_word_context_rejects_changed_selection(self):
        word, rng = self.word_fixture()
        class Changes:
            @property
            def Count(self):
                word.Selection.Start = 8
                return 2
        rng.Revisions = Changes()
        words = office_context("winword", lambda: word, expected_hwnd=10)
        self.assertIn("changed or is unavailable", words)
        self.assertNotIn("tracked changes: 2", words)
        self.assertIn("unavailable", office_context("winword", lambda: word, expected_hwnd=20))


if __name__ == "__main__":
    unittest.main()
