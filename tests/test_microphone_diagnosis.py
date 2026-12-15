import unittest

from kasa_sr.platform_win import microphone_check as mc

KEY = mc._CONSENT


def reader(values):
    return lambda root, key: values.get((root, key), "")


class TestDiagnosis(unittest.TestCase):
    def test_desktop_apps_blocked(self):
        said = mc.diagnose(reader({("HKCU", KEY + r"\NonPackaged"): "Deny"}), lambda: (1, "Mic"))
        self.assertEqual(said, mc.PRIVACY_DESKTOP)

    def test_whole_computer_blocked_comes_first(self):
        said = mc.diagnose(reader({("HKLM", KEY): "Deny", ("HKCU", KEY): "Deny"}), lambda: (1, "Mic"))
        self.assertEqual(said, mc.PRIVACY_ALL)

    def test_no_device(self):
        self.assertEqual(mc.diagnose(reader({}), lambda: (0, "")), mc.NO_DEVICE)

    def test_silent_device_is_named(self):
        said = mc.diagnose(reader({("HKCU", KEY): "Allow"}), lambda: (2, "Headset Microphone"))
        self.assertIn("Headset Microphone", said)
        self.assertIn("Sound settings", said)
