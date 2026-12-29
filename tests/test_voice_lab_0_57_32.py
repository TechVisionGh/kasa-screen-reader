import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import Mock

from kasa_sr.speech.voice_lab import capture, PROFILES


class VoiceLabTests(unittest.TestCase):
    def test_wav_uses_actual_rate_and_preserves_pcm(self):
        voice = Mock()
        voice.select_voice.return_value = "Reed"
        voice.is_speaking.return_value = False
        voice.test_pcm_result = (2, 1000, 11025)
        voice.captured_pcm = b"\xe8\x03\x18\xfc"
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            result = capture("eci.dll", folder, PROFILES[1], folder, backend=Mock(return_value=voice))
            self.assertEqual(result["requested_hz"], 22050)
            self.assertEqual(result["actual_hz"], 11025)
            with wave.open(str(folder / result["wav"]), "rb") as wav:
                self.assertEqual(wav.getframerate(), 11025)
                self.assertEqual(wav.readframes(2), voice.captured_pcm)
            voice.close.assert_called_once()

    def test_incomplete_capture_does_not_write_wav_and_closes_engine(self):
        voice = Mock()
        voice.select_voice.return_value = "Reed"
        voice.is_speaking.return_value = False
        voice.test_pcm_result = (3, 1000, 11025)
        voice.captured_pcm = b"\x00\x00"
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with self.assertRaisesRegex(RuntimeError, "Invalid"):
                capture("eci.dll", folder, PROFILES[0], folder, backend=Mock(return_value=voice))
            self.assertEqual(list(folder.iterdir()), [])
            voice.close.assert_called_once()
