"""Eloquence accents are real dialect selections and persist independently of voice shape."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from kasa_sr.core.settings import UserSettings
from kasa_sr.speech.eloquence import DIALECTS, EloquenceBackend, HOST_SCRIPT
from kasa_sr.speech.drivers import factory_for
from kasa_sr.speech.eloquence_dict import build_dictionaries
from kasa_sr.platform_win.runtime import WindowsRuntime


class Dialects(unittest.TestCase):
    def test_settings_choices_have_both_english_accents_and_other_dialects(self):
        st = UserSettings()
        st.eloquence_language = 65537
        rt = SimpleNamespace(ELO_RATE_IDS=WindowsRuntime.ELO_RATE_IDS,
                             ELO_RATE_LABELS=WindowsRuntime.ELO_RATE_LABELS)
        data = WindowsRuntime._eloquence_choices(rt, st)
        self.assertEqual(data["elo_language"], DIALECTS[65537])
        self.assertIn("British English", data["elo_language"])
        self.assertIn("American English", DIALECTS[65536])
        self.assertGreater(len(data["elo_language_ids"]), 2)
        self.assertEqual(dict(zip(data["elo_language_ids"], data["elo_language_labels"])), DIALECTS)

    def test_factory_passes_saved_dialect_and_quality_controls_to_eci(self):
        st = UserSettings()
        st.eloquence_language = 65537
        st.eloquence_sample_rate = 22050
        st.eloquence_head_size = 60
        with patch("kasa_sr.speech.drivers.EloquenceBackend") as backend:
            factory_for("eloquence", st)()
            self.assertEqual(backend.call_args.args[1], 65537)
            self.assertEqual(backend.call_args.kwargs["sample_rate"], 22050)
            self.assertEqual(backend.call_args.kwargs["shape"]["head_size"], 60)

    def test_voice_locales_follow_selected_dialect(self):
        b = EloquenceBackend.__new__(EloquenceBackend)
        b.dialect = 65537
        self.assertEqual(b.voice_locales()["Reed"], "en-GB")
        b.dialect = 65536
        self.assertEqual(b.voice_locales()["Reed"], "en-US")

    def test_british_and_american_dictionaries_have_distinct_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            us = build_dictionaries(Path(tmp), 65536)
            uk = build_dictionaries(Path(tmp), 65537)
            self.assertEqual(us["main"].name, "enumain.dic")
            self.assertEqual(uk["main"].name, "engmain.dic")

    def test_no_silent_american_fallback_for_requested_foreign_dialect(self):
        self.assertIn("eciNewEx(dialect)", HOST_SCRIPT)
        self.assertIn("h == IntPtr.Zero && dialect == 65536", HOST_SCRIPT)
        self.assertIn("ERR Eloquence language unavailable", HOST_SCRIPT)
