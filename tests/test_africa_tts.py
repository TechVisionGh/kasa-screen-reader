import io
import json
import time
import unittest
import wave
from unittest import mock

from kasa_sr.speech import africa_tts_backend as att


def _wav(channels=1, width=2, rate=22050, frames=b"\x01\x00\x02\x00\x03\x00\x04\x00"):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(width)
        w.setframerate(rate)
        w.writeframes(frames)
    return buf.getvalue()


class _Resp:
    def __init__(self, data):
        self._data = data
    def read(self):
        return self._data
    def __enter__(self):
        return self
    def __exit__(self, *a):
        return False


class FakeOut:
    def __init__(self, rate):
        self.rate = rate
        self.played = b""
        self._busy = False
    def play(self, pcm):
        self.played += pcm
        self._busy = True
    def busy(self):
        return self._busy
    def stop(self):
        self._busy = False
    def pause(self):
        pass
    def resume(self):
        pass
    def close(self):
        self._busy = False


class TestWavConversion(unittest.TestCase):
    def test_mono_16bit_passes_through(self):
        pcm, rate = att._wav_to_pcm16_mono(_wav(1, 2, 24000))
        self.assertEqual(rate, 24000)
        self.assertEqual(len(pcm), 8)

    def test_stereo_downmixed_to_mono(self):
        # four stereo frames (2 ch * 2 bytes * 4) -> four mono samples (8 bytes)
        stereo = b"\x10\x00\x20\x00" * 4
        pcm, rate = att._wav_to_pcm16_mono(_wav(2, 2, 16000, stereo))
        self.assertEqual(rate, 16000)
        self.assertEqual(len(pcm), 8)


class TestVoiceListing(unittest.TestCase):
    def test_parses_list_of_dicts_and_strings(self):
        payload = json.dumps({"voices": [
            {"name": "Akuapem Twi, female"}, {"id": "asante_twi_male"}, "Ewe, female",
        ]}).encode()
        with mock.patch.object(att.urllib.request, "urlopen", return_value=_Resp(payload)):
            names = att.list_server_voices("http://127.0.0.1:8766", "")
        self.assertEqual(names, ["Akuapem Twi, female", "asante_twi_male", "Ewe, female"])

    def test_unreachable_returns_empty(self):
        with mock.patch.object(att.urllib.request, "urlopen", side_effect=OSError("refused")):
            self.assertEqual(att.list_server_voices(), [])


class TestBackend(unittest.TestCase):
    def test_construction_fails_fast_when_server_down(self):
        with mock.patch.object(att.urllib.request, "urlopen", side_effect=OSError("refused")):
            with self.assertRaises(OSError):
                att.AfricaTTSBackend(output_factory=lambda r: FakeOut(r))

    def test_speak_synthesizes_and_plays(self):
        outs = []
        def factory(rate):
            o = FakeOut(rate)
            outs.append(o)
            return o
        wav = _wav(1, 2, 22050, b"\x05\x00\x06\x00\x07\x00\x08\x00")

        def fake_urlopen(req, timeout=0.0):
            url = req.full_url if hasattr(req, "full_url") else req
            if url.endswith("/health"):
                return _Resp(b"")
            if url.endswith("/v1/tts"):
                return _Resp(wav)
            return _Resp(b"{}")

        with mock.patch.object(att.urllib.request, "urlopen", side_effect=fake_urlopen):
            b = att.AfricaTTSBackend(lang="twi", output_factory=factory)
            b.speak("Mframa", 0, 0)
            for _ in range(50):
                if outs and outs[-1].played:
                    break
                time.sleep(0.02)
        self.assertTrue(outs and outs[-1].played, "the synthesized audio should reach the output")
        self.assertEqual(outs[-1].rate, 22050)


if __name__ == "__main__":
    unittest.main()
