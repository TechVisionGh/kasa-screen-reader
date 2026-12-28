"""Kasa stays awake after idle: a silent stream keeps the sound device on, and Kasa and its voice helper opt out
of Windows 11's efficiency mode."""
import unittest

from kasa_sr.platform_win.awake import KeepAudioAwake, RATE, silence, stay_responsive


class TestAwake(unittest.TestCase):
    def test_silence_is_silent_pcm(self):
        data = silence(0.5)
        self.assertEqual(len(data), RATE)  # 0.5 s of 16-bit mono
        self.assertEqual(set(data), {0})

    def test_live_keep_awake_writes_only_zero_pcm_and_releases_device(self):
        import ctypes
        from unittest.mock import Mock, patch

        awake = KeepAudioAwake()
        winmm = Mock()
        written = []

        def open_device(handle, *_args):
            handle._obj.value = 1
            return 0

        def write_buffer(_handle, pointer, _size):
            hdr = pointer._obj
            written.append(ctypes.string_at(hdr.lpData, hdr.dwBufferLength))
            awake.stop()
            return 0

        winmm.waveOutOpen.side_effect = open_device
        winmm.waveOutPrepareHeader.return_value = 0
        winmm.waveOutWrite.side_effect = write_buffer
        with patch.object(ctypes, "WinDLL", return_value=winmm, create=True):
            awake._run()
        self.assertEqual(written, [silence(0.5)])
        self.assertEqual(set(written[0]), {0})
        winmm.waveOutReset.assert_called_once()
        winmm.waveOutUnprepareHeader.assert_called_once()
        winmm.waveOutClose.assert_called_once()

    def test_stream_recovers_from_ended_buffers_and_resume_gaps(self):
        self.assertFalse(KeepAudioAwake.stream_needs_reopen(0x10, 10, 0.25, False))
        self.assertTrue(KeepAudioAwake.stream_needs_reopen(0x01, 10, 0.25, False))
        self.assertTrue(KeepAudioAwake.stream_needs_reopen(0x10, 10, 2.5, False))
        self.assertTrue(KeepAudioAwake.stream_needs_reopen(0x10, 10, 0.25, True))

    def test_harmless_where_not_windows(self):
        import sys
        if sys.platform != "win32":
            self.assertFalse(stay_responsive())

    def test_setting_on_by_default(self):
        from kasa_sr.core.settings import UserSettings
        self.assertTrue(UserSettings().keep_audio_awake)


if __name__ == "__main__":
    unittest.main()
