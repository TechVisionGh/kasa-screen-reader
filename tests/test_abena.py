import base64
import io
import json
import unittest
import wave

from kasa_sr.speech import abena_backend as ab


def wav_b64(samples=800, rate=24000):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(b"\x01\x00" * samples)
    return base64.b64encode(buf.getvalue()).decode()


class Out:
    def __init__(self):
        self.played = []

    def play(self, pcm):
        self.played.append(pcm)

    def busy(self):
        return False

    def stop(self):
        pass

    def close(self):
        pass


class Abena(unittest.TestCase):
    def make(self, http):
        out = Out()
        return ab.AbenaBackend("k", "Kofi, Twi, male", http=http, output_factory=lambda rate: out, check=False), out

    def test_voice_names_and_speed(self):
        self.assertEqual(ab.voice_id("Kofi, Twi, male"), "kofi_twi_medium")
        self.assertEqual(ab.voice_id("abena_twi_high"), "abena_twi_high")
        self.assertEqual(ab.rate_to_speed(0), 1.0)
        self.assertEqual(ab.rate_to_speed(10), 2.0)
        self.assertEqual(ab.rate_to_speed(-10), 0.5)

    def test_long_text_is_cut(self):
        parts = ab.pieces("a " * 600)
        self.assertTrue(all(len(p) <= ab.MAX_TEXT for p in parts))

    def test_request_cache_and_key(self):
        calls = []

        def http(url, body, headers, timeout):
            calls.append((url, json.loads(body), headers))
            return {"status": "success", "audio_base64": wav_b64()}
        b, out = self.make(http)
        b.fetch("Akwaaba", 1.0)
        b.fetch("Akwaaba", 1.0)  # second time from the cache: no credits spent
        self.assertEqual(len(calls), 1)
        url, body, headers = calls[0]
        self.assertTrue(url.endswith("/tts/synthesize/"))
        self.assertEqual(body, {"text": "Akwaaba", "voice": "kofi_twi_medium", "speed": 1.0})
        self.assertEqual(headers["Authorization"], "Bearer k")
        self.assertIn("Idempotency-Key", headers)

    def test_no_credits_falls_back(self):
        said = []
        ab.ON_FAILURE = said.append
        try:
            def http(url, body, headers, timeout):
                raise ab.AbenaError(402, "not enough credits")
            b, _ = self.make(http)
            b._run(b._gen, "Akwaaba", 0)
            self.assertEqual(len(said), 1)
            self.assertIn("credits", said[0])
        finally:
            ab.ON_FAILURE = None


if __name__ == "__main__":
    unittest.main()
