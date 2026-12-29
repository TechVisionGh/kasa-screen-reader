"""Voice clarity and recovery regressions: no physical speaker or commercial runtime needed."""
import math
import threading
import unittest
from unittest.mock import Mock

from kasa_sr.platform_win.wave_out import SilentOut
from kasa_sr.speech import natural_voices as nv
from kasa_sr.speech.eloquence import prepare_for_eci, sanitize_for_eci
from kasa_sr.speech.natural_backend import NaturalSpeaker


class EloquenceText(unittest.TestCase):
    def test_embedded_null_and_controls_do_not_truncate_speech(self):
        self.assertEqual(sanitize_for_eci("Hello\0world\x1fnext\r\nline"), "Hello world next  line")
        self.assertEqual(sanitize_for_eci("of\ufb01ce soft\u00adhyphen A\u200bB\ufeff"), "office softhyphen A B")

    def test_high_speed_keeps_numbers_dialect_and_punctuation(self):
        self.assertEqual(prepare_for_eci("Café,école 1,234 example.com", 8), "Café, école 1,234 example.com")
        self.assertEqual(prepare_for_eci("A,B", 0), "A,B")
        self.assertEqual(prepare_for_eci("`", 8), "'")


class NaturalQuality(unittest.TestCase):
    def test_only_long_initial_padding_trimmed(self):
        short = [0.0] * 60 + [0.1] * 20
        self.assertIs(nv.trim_initial_silence(short, 1000), short)
        padded = [0.0] * 200 + [0.001] + [0.1] * 30
        cut = nv.trim_initial_silence(padded, 1000)
        self.assertEqual(cut, [0.0] * 40 + [0.001] + [0.1] * 30)
        silent = [0.0] * 700
        self.assertIs(nv.trim_initial_silence(silent, 1000), silent)

    def test_bad_pcm_is_reported_instead_of_played_at_full_scale(self):
        for value in (math.nan, math.inf, -math.inf):
            with self.assertRaises(ValueError):
                nv.to_pcm16([0.1, value])

    def test_volume_change_does_not_poison_cache(self):
        speaker = None
        def synth(voice, text, speed):
            speaker.volume = 20
            return [0.5] * 20, 1000
        speaker = NaturalSpeaker(nv.VOICES[0], output_factory=SilentOut, synthesize=synth)
        self.addCleanup(speaker.close)
        speaker.volume = 100
        pcm, _ = speaker._build(speaker.voice, "Test", 0)
        self.assertEqual(pcm, nv.to_pcm16([0.5] * 20, 100))
        speaker.volume = 100
        self.assertEqual(speaker._build(speaker.voice, "Test", 0)[0], pcm)

    def test_play_failure_discards_output_for_next_key(self):
        broken = Mock()
        broken.play.side_effect = OSError("endpoint gone")
        recovered = SilentOut(1000)
        endpoints = iter((broken, recovered))
        speaker = NaturalSpeaker(nv.VOICES[0], output_factory=lambda rate: next(endpoints),
                                 synthesize=lambda *args: ([0.1] * 20, 1000))
        self.addCleanup(speaker.close)
        first = speaker.speak("First.")
        self.assertFalse(speaker.wait(timeout=2, generation=first))
        broken.close.assert_called_once()
        second = speaker.speak("Second.")
        self.assertTrue(speaker.wait(timeout=2, generation=second))

    def test_only_first_piece_trimmed_and_cache_keeps_distinction(self):
        samples = [0.0] * 200 + [0.1] * 30
        speaker = NaturalSpeaker(nv.VOICES[0], output_factory=SilentOut,
                                 synthesize=lambda *args: (samples, 1000))
        self.addCleanup(speaker.close)
        self.assertEqual(len(speaker._build(speaker.voice, "Test", 0, first=True)[0]), 140)
        self.assertEqual(len(speaker._build(speaker.voice, "Test", 0)[0]), 460)
