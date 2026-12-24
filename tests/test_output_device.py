"""Stage-one output-device routing: pick the sound card Kasa's voice plays to (natural voices / Africa-TTS)."""
import unittest

from kasa_sr.platform_win import wave_out


class TestPreferredOutputDevice(unittest.TestCase):
    def setUp(self):
        self._saved = wave_out.preferred_output_device()
        self.addCleanup(lambda: wave_out.set_preferred_output_device(self._saved))

    def test_set_and_read_back(self):
        wave_out.set_preferred_output_device("Speakers (Realtek(R) Audio)")
        self.assertEqual(wave_out.preferred_output_device(), "Speakers (Realtek(R) Audio)")

    def test_empty_restores_default(self):
        wave_out.set_preferred_output_device("Something")
        wave_out.set_preferred_output_device("")
        self.assertEqual(wave_out.preferred_output_device(), "")
        # None is treated as the default too
        wave_out.set_preferred_output_device(None)
        self.assertEqual(wave_out.preferred_output_device(), "")


class TestResolveOutputIndex(unittest.TestCase):
    DEVICES = [("Speakers (Realtek(R) Audio)", 0), ("Line Out (3- Scarlett 18i8 USB)", 1)]

    def setUp(self):
        self._orig = wave_out.list_output_devices
        wave_out.list_output_devices = lambda: list(self.DEVICES)
        self.addCleanup(lambda: setattr(wave_out, "list_output_devices", self._orig))

    def test_empty_name_is_default(self):
        self.assertEqual(wave_out.resolve_output_index(""), wave_out.WAVE_MAPPER)

    def test_exact_match(self):
        self.assertEqual(wave_out.resolve_output_index("Line Out (3- Scarlett 18i8 USB)"), 1)

    def test_prefix_match_when_truncated(self):
        # winmm truncates long names to 31 chars; a stored longer name still resolves by prefix.
        stored = "Line Out (3- Scarlett 18i8 USB) [extra]"
        self.assertEqual(wave_out.resolve_output_index(stored), 1)

    def test_unknown_device_falls_back_to_default(self):
        # The card was unplugged or renamed: never raise, just use the system default.
        self.assertEqual(wave_out.resolve_output_index("USB Headset that is gone"), wave_out.WAVE_MAPPER)


class TestOpenOutputOffWindows(unittest.TestCase):
    def test_silent_out_ignores_device(self):
        import sys
        if sys.platform == "win32":
            self.skipTest("off-Windows behaviour only")
        wave_out.set_preferred_output_device("Line Out (3- Scarlett 18i8 USB)")
        self.addCleanup(lambda: wave_out.set_preferred_output_device(""))
        out = wave_out.open_output(22050)
        self.assertIsInstance(out, wave_out.SilentOut)
        out.close()


if __name__ == "__main__":
    unittest.main()
