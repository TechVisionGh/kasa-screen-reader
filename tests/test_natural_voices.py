import hashlib
import io
import os
import tarfile
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from kasa_sr.core.addons import PackFile, install_files, installed_files
from kasa_sr.platform_win.wave_out import SilentOut
from kasa_sr.speech import natural_voices as nv
from kasa_sr.speech.natural_backend import NaturalSpeaker


def fake_synth(delay=0.0, rate=1000):
    calls = []

    def synth(voice, text, speed):
        calls.append(text)
        time.sleep(delay)
        return [0.1] * int(rate * 0.05), rate  # 50 ms of audio per sentence

    synth.calls = calls
    return synth


class TestNaturalSpeaker(unittest.TestCase):
    def make(self, synth):
        outs = []

        def factory(rate):
            out = SilentOut(rate)
            outs.append(out)
            return out

        speaker = NaturalSpeaker(nv.VOICES[0], output_factory=factory, synthesize=synth)
        self.addCleanup(speaker.close)
        return speaker, outs

    def test_speaks_sentence_by_sentence_and_reports_busy_until_heard(self):
        synth = fake_synth()
        speaker, _ = self.make(synth)
        speaker.speak("One. Two! Three?")
        self.assertTrue(speaker.busy())
        self.assertTrue(speaker.wait(timeout=5))
        self.assertEqual(synth.calls, ["One.", "Two!", "Three?"])
        self.assertFalse(speaker.busy())

    def test_stop_is_immediate_and_late_sentences_are_never_played(self):
        synth = fake_synth(delay=0.2)
        speaker, outs = self.make(synth)
        speaker.speak("First sentence. Second sentence. Third sentence.")
        time.sleep(0.05)  # the first sentence is being made
        speaker.stop()
        self.assertFalse(any(out.busy() for out in outs))
        time.sleep(0.4)
        self.assertEqual(synth.calls, ["First sentence."])  # nothing after the stop was even made
        self.assertFalse(any(out.busy() for out in outs))   # and the sentence in progress was not played late
        self.assertFalse(speaker.busy())

    def test_new_phrase_replaces_old_one_but_after_queues(self):
        synth = fake_synth(delay=0.05)
        speaker, _ = self.make(synth)
        speaker.speak("Old one. Old two. Old three.")
        speaker.speak("New.")
        speaker.speak("Then this.", after=True)
        speaker.wait(timeout=5)
        self.assertNotIn("Old three.", synth.calls)
        self.assertEqual(synth.calls[-2:], ["New.", "Then this."])

    def test_wait_gives_up_when_canceled(self):
        speaker, _ = self.make(fake_synth(delay=0.3))
        speaker.speak("A long reply. With more.")
        self.assertFalse(speaker.wait(canceled=lambda: True))
        self.assertFalse(speaker.busy())

    def test_synthesis_error_never_leaves_kasa_waiting(self):
        def broken(voice, text, speed):
            raise RuntimeError("model missing")

        speaker, _ = self.make(broken)
        speaker.speak("Hello.")
        self.assertFalse(speaker.wait(timeout=2))


class TestHelpers(unittest.TestCase):
    def test_sentences_are_short_enough_to_start_fast(self):
        long = "word " * 200
        pieces = nv.sentences("Hi there. " + long)
        self.assertEqual(pieces[0], "Hi there.")
        self.assertTrue(all(len(p) <= 220 for p in pieces))

    def test_rate_mapping_and_pcm(self):
        self.assertAlmostEqual(nv.rate_to_speed(0), 1.0)
        self.assertAlmostEqual(nv.rate_to_speed(10), 3.0)
        self.assertAlmostEqual(nv.rate_to_speed(-10), 1 / 3, places=2)
        self.assertEqual(nv.to_pcm16([1.0, -1.0, 2.0], 100), b"\xff\x7f\x01\x80\xff\x7f")
        self.assertEqual(nv.to_pcm16([1.0], 0), b"\x00\x00")

    def test_voice_lookup_and_licensed_default_choices(self):
        self.assertEqual(nv.find_voice("emma").speaker, 7)
        self.assertEqual(nv.find_voice(nv.DEFAULT_ASSISTANT).model, "kokoro")
        self.assertEqual(nv.find_voice(nv.DEFAULT_READING).model, "piper")
        for part in nv.PARTS.values():
            for item in part:
                self.assertTrue(item.url.startswith("https://"))
                self.assertRegex(item.sha256, r"\A[0-9a-f]{64}\Z")


class TestArchivePacks(unittest.TestCase):
    def test_archive_unpacks_safely_and_marks_each_file(self):
        data = io.BytesIO()
        with tarfile.open(fileobj=data, mode="w:bz2") as archive:
            for name, body in (("voice/model.onnx", b"m"), ("voice/espeak-ng-data/x", b"e"), ("../escape", b"bad")):
                info = tarfile.TarInfo(name)
                info.size = len(body)
                archive.addfile(info, io.BytesIO(body))
            link = tarfile.TarInfo("voice/link")
            link.type, link.linkname = tarfile.SYMTYPE, "/etc/passwd"
            archive.addfile(link)
        body = data.getvalue()
        with tempfile.TemporaryDirectory() as temp:
            item = PackFile("voice", "https://example.invalid/v.tar.bz2", hashlib.sha256(body).hexdigest(),
                            len(body), "archive")

            def downloader(_item):
                path = os.path.join(temp, "dl")
                Path(path).write_bytes(body)
                return path

            pack = Path(temp) / "pack"
            install_files(pack, (item,), lambda m: None, lambda: False, downloader)
            self.assertTrue((pack / "voice" / "model.onnx").is_file())
            self.assertTrue((pack / "voice" / "espeak-ng-data" / "x").is_file())
            self.assertFalse((Path(temp) / "escape").exists())
            self.assertFalse((pack / "voice" / "link").exists())
            self.assertTrue(installed_files(pack, (item,)))
            calls = []
            install_files(pack, (item,), lambda m: None, lambda: False, lambda i: calls.append(i))
            self.assertEqual(calls, [])  # already there: nothing downloaded again


if __name__ == "__main__":
    unittest.main()


class TestWakePhrase(unittest.TestCase):
    def test_wake_phrase_and_request_in_one_breath(self):
        from kasa_sr.speech.natural_listen import wake_words
        self.assertEqual(wake_words("Hello Kasa"), "")
        self.assertEqual(wake_words("Hey, Casa, what time is it?"), "what time is it")
        self.assertEqual(wake_words("hello assistant"), "")
        self.assertIsNone(wake_words("Kasa is a screen reader"))
        self.assertIsNone(wake_words("I like hello kitty"))

