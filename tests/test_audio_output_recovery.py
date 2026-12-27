import unittest

from kasa_sr.platform_win import audio_sessions


class TestAudioOutputRecovery(unittest.TestCase):
    def test_fingerprint_returns_a_string(self):
        # Off Windows (no comtypes) it returns the sentinel, never raising.
        self.assertIsInstance(audio_sessions.default_render_fingerprint(), str)

    def test_audio_thread_accepts_output_change_callback(self):
        calls = []
        t = audio_sessions.AudioThread(lambda: False, lambda m: None,
                                       on_output_changed=lambda: calls.append(1))
        self.assertIsNotNone(t)
        self.assertEqual(calls, [])  # not called until a real change is seen on the audio thread

    def test_change_detection_requires_confirmation_and_ignores_transient_failures(self):
        tracker = audio_sessions.OutputChangeTracker()
        self.assertFalse(tracker.update("none"))
        self.assertFalse(tracker.update("speaker+headset"))
        self.assertFalse(tracker.update("none"))
        self.assertFalse(tracker.update("speaker+headset"))
        self.assertFalse(tracker.update("speaker"))
        self.assertTrue(tracker.update("speaker"))
        self.assertFalse(tracker.update("speaker"))
        self.assertFalse(tracker.update("speaker+headset"))
        self.assertTrue(tracker.update("speaker+headset"))

    def test_starting_without_audio_can_recover_when_device_appears(self):
        tracker = audio_sessions.OutputChangeTracker()
        self.assertFalse(tracker.update("none"))
        self.assertFalse(tracker.update("none"))
        self.assertFalse(tracker.update("speaker"))
        self.assertTrue(tracker.update("speaker"))

    def test_all_active_endpoints_affect_fingerprint_even_when_defaults_unchanged(self):
        from types import SimpleNamespace
        from unittest.mock import Mock, patch
        speaker = SimpleNamespace(GetId=lambda: "speaker")
        headset = SimpleNamespace(GetId=lambda: "headset")
        endpoints = [speaker, headset]
        provider = Mock()
        provider.GetDefaultAudioEndpoint.return_value = speaker
        provider.EnumAudioEndpoints.return_value = SimpleNamespace(
            GetCount=lambda: len(endpoints), Item=lambda i: endpoints[i])
        com = Mock()
        com.CoCreateInstance.return_value = provider
        with patch.multiple(audio_sessions, create=True, comtypes=com,
                            CLSID_MMDeviceEnumerator=1, IMMDeviceEnumerator=2, CLSCTX_ALL=23,
                            E_RENDER=0, DEVICE_STATE_ACTIVE=1, _take_string=lambda raw: raw):
            initial = audio_sessions.default_render_fingerprint()
            endpoints.reverse()
            self.assertEqual(audio_sessions.default_render_fingerprint(), initial)
            endpoints.remove(headset)
            self.assertNotEqual(audio_sessions.default_render_fingerprint(), initial)


if __name__ == "__main__":
    unittest.main()
