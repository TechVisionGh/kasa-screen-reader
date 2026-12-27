"""Owner, 27 December: Eloquence unclear; NVDA's IBMTTS driver offers head size, roughness, breathiness,
inflection and sample rate. Kasa offers them too."""
import types
import unittest

from kasa_sr.core.settings import UserSettings as Settings
from kasa_sr.platform_win.runtime import WindowsRuntime
from kasa_sr.speech.drivers import eloquence_shape
from kasa_sr.speech.eloquence import HOST_SCRIPT, SHAPE_PARAMS, rate_code


class Shape(unittest.TestCase):
    def test_defaults_keep_the_voice_and_use_22_khz(self):
        st = Settings()
        self.assertEqual(st.eloquence_sample_rate, 22050)
        self.assertEqual(eloquence_shape(st), {"head_size": -1, "inflection": -1, "roughness": -1, "breathiness": -1})

    def test_eci_codes(self):
        self.assertEqual(SHAPE_PARAMS, {"head_size": 1, "inflection": 3, "roughness": 4, "breathiness": 5})
        self.assertEqual([rate_code(h) for h in (8000, 11025, 22050)], [0, 1, 2])
        self.assertIn('op == "VP"', HOST_SCRIPT)
        self.assertIn("eciSetParam(h, 5, rate)", HOST_SCRIPT)

    def test_dialog_stages_all_construction_options_for_one_restart(self):
        st = Settings()
        rt = types.SimpleNamespace(sr=types.SimpleNamespace(settings=st),
                                   ELO_RATE_IDS=WindowsRuntime.ELO_RATE_IDS)
        draft = {"elo_head_size": 60, "elo_breathiness": 20, "elo_rate": 11025,
                 "elo_inflection": -1, "elo_roughness": -1, "elo_language": 65537}
        previous = WindowsRuntime._stage_eloquence_draft(rt, draft)
        self.assertEqual(st.eloquence_head_size, 60)
        self.assertEqual(st.eloquence_sample_rate, 11025)
        self.assertEqual(st.eloquence_language, 65537)
        self.assertEqual(previous, {"eloquence_head_size": -1, "eloquence_breathiness": -1,
                                    "eloquence_sample_rate": 22050, "eloquence_language": 65536})
        self.assertEqual(WindowsRuntime._stage_eloquence_draft(rt, draft), {})
        for key, value in previous.items():
            setattr(st, key, value)
        self.assertEqual(st.eloquence_language, 65536)
