"""Reliable power feedback on laptops, desktops and temporarily unavailable providers."""
import ctypes
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from kasa_sr.core.calm import BatteryWatcher
from kasa_sr.core.status import Battery, describe_battery, read_battery


def windows_battery(ac, flags, percent):
    def fill(pointer):
        st = pointer._obj
        st.ACLineStatus = ac
        st.BatteryFlag = flags
        st.BatteryLifePercent = percent
        return 1
    kernel = SimpleNamespace(GetSystemPowerStatus=fill)
    with patch("kasa_sr.core.status.sys.platform", "win32"), \
         patch.object(ctypes, "windll", SimpleNamespace(kernel32=kernel), create=True):
        return read_battery()


class BatteryStatusTests(unittest.TestCase):
    def test_windows_unknown_flag_and_level_does_not_invent_battery(self):
        b = windows_battery(1, 255, 255)
        self.assertIsNone(b.has_battery)
        self.assertEqual(describe_battery(b), "Battery status unknown. AC power connected.")
        self.assertEqual(describe_battery(windows_battery(0, 255, 255)),
                         "Battery status unknown. AC power disconnected.")
        self.assertEqual(describe_battery(windows_battery(255, 255, 255)), "Battery status unknown.")

    def test_unknown_flag_with_valid_percent_is_still_useful(self):
        b = windows_battery(0, 255, 64)
        self.assertTrue(b.has_battery)
        self.assertEqual(describe_battery(b), "Battery 64 percent, on battery.")

    def test_no_battery_overrides_percentage_and_charging_flags(self):
        b = windows_battery(1, 128 | 8, 100)
        self.assertFalse(b.has_battery)
        self.assertIsNone(b.percent)
        self.assertFalse(b.charging)
        self.assertEqual(describe_battery(b), "No battery: running on mains power.")

    def test_desktop_does_not_claim_mains_when_ac_is_not_known_online(self):
        self.assertEqual(describe_battery(windows_battery(255, 128, 255)),
                         "No battery reported. AC power status unknown.")
        self.assertEqual(describe_battery(windows_battery(0, 128, 255)),
                         "No battery reported. AC power disconnected.")

    def test_unknown_desktop_baseline_never_generates_charger_alerts(self):
        w = BatteryWatcher()
        for ac in (1, 0, 1, 255, 0):
            self.assertIsNone(w.update(windows_battery(ac, 255, 255)))
        self.assertIsNone(w.update(windows_battery(1, 128, 255)))

    def test_known_laptop_keeps_confirmed_ac_events_through_unknown_battery_flags(self):
        w = BatteryWatcher()
        w.update(windows_battery(1, 8, 60))
        self.assertEqual(w.update(windows_battery(0, 255, 255)), "Charger removed.")
        self.assertIsNone(w.update(windows_battery(0, 255, 255)))
        self.assertEqual(w.update(windows_battery(1, 255, 255)), "Charger connected.")

    def test_confirmed_battery_removal_clears_stale_charger_state(self):
        w = BatteryWatcher()
        w.update(Battery(70, False))
        self.assertIsNone(w.update(Battery(None, True, has_battery=False)))
        self.assertIsNone(w.update(windows_battery(0, 255, 255)))
        self.assertIsNone(w.update(Battery(70, True)))
        self.assertEqual(w.update(Battery(70, False)), "Charger removed, battery 70 percent.")

    def test_unplug_low_battery_at_initial_plugged_baseline(self):
        w = BatteryWatcher()
        self.assertIsNone(w.update(Battery(5, True)))
        self.assertEqual(w.update(Battery(5, False)),
                         "Charger removed, battery 5 percent. Battery very low, 5 percent. Connect the charger now.")
        self.assertIsNone(w.update(Battery(5, False)))

    def test_known_low_unplugged_start_remains_quiet_until_new_threshold(self):
        w = BatteryWatcher()
        self.assertIsNone(w.update(Battery(19, False)))
        self.assertIsNone(w.update(Battery(18, False)))
        self.assertIn("Battery low, 10 percent", w.update(Battery(10, False)))


if __name__ == "__main__":
    unittest.main()
