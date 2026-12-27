"""Power and network notifications retain state across failures and announce only changes."""
import threading
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace

from kasa_sr.core.calm import BatteryWatcher
from kasa_sr.core.status import (
    Battery, Network, NetworkSnapshot, NetworkWatcher, read_network_snapshot,
)
from kasa_sr.core.settings import UserSettings
from kasa_sr.speech.speech_engine import SpeechPriority


class BatteryTransitions(unittest.TestCase):
    def test_unknown_percentage_does_not_hide_charger_changes(self):
        watcher = BatteryWatcher()
        self.assertIsNone(watcher.update(Battery(None, False)))
        self.assertEqual(watcher.update(Battery(None, True)), "Charger connected.")
        self.assertIsNone(watcher.update(Battery(None, None)))
        self.assertIsNone(watcher.update(None))
        self.assertEqual(watcher.update(Battery(73, False)), "Charger removed, battery 73 percent.")
        self.assertIsNone(watcher.update(Battery(73, False)))

    def test_first_known_state_is_baseline_not_a_fake_transition(self):
        watcher = BatteryWatcher()
        watcher.update(Battery(60, None))
        self.assertIsNone(watcher.update(Battery(60, True)))

    def test_charger_event_is_not_overwritten_at_threshold(self):
        watcher = BatteryWatcher()
        watcher.update(Battery(99, False))
        self.assertEqual(watcher.update(Battery(100, True)),
                         "Charger connected, battery 100 percent. Battery 100 percent, unplug the charger.")
        self.assertIsNone(watcher.update(Battery(100, True)))


class NetworkTransitions(unittest.TestCase):
    def test_disconnect_and_reconnect_without_duplicate_or_failed_query(self):
        w = NetworkWatcher()
        wifi = Network("Phone hotspot", "Wi-Fi", True)
        self.assertIsNone(w.update(NetworkSnapshot((wifi,))))
        self.assertIsNone(w.update(None))
        self.assertEqual(w.update(NetworkSnapshot(())),
                         "Wi-Fi disconnected from Phone hotspot. Internet connection lost.")
        self.assertIsNone(w.update(NetworkSnapshot(())))
        self.assertEqual(w.update(NetworkSnapshot((wifi,))),
                         "Wi-Fi connected to Phone hotspot. Internet connection restored.")

    def test_internet_can_fail_without_wifi_disconnecting(self):
        w = NetworkWatcher()
        w.update(NetworkSnapshot((Network("Home", "Wi-Fi", True),)))
        self.assertIsNone(w.update(NetworkSnapshot((Network("Home", "Wi-Fi", None),))))
        self.assertEqual(w.update(NetworkSnapshot((Network("Home", "Wi-Fi", False),))),
                         "Internet connection lost.")
        self.assertEqual(w.update(NetworkSnapshot((Network("Home", "Wi-Fi", True),))),
                         "Internet connection restored.")

    def test_ethernet_keeps_internet_during_wifi_loss(self):
        w = NetworkWatcher()
        eth = Network("LAN", "Ethernet", True)
        wifi = Network("WiFi", "Wi-Fi", True)
        w.update(NetworkSnapshot((eth, wifi)))
        self.assertEqual(w.update(NetworkSnapshot((eth,))), "Wi-Fi disconnected from WiFi.")

    def test_hotspot_state_is_explicit_and_unknown_does_not_imply_off(self):
        w = NetworkWatcher()
        self.assertIsNone(w.update(NetworkSnapshot((), False)))
        self.assertEqual(w.update(NetworkSnapshot((), True)), "Mobile hotspot on.")
        self.assertIsNone(w.update(NetworkSnapshot((), None)))
        self.assertIsNone(w.update(NetworkSnapshot((), True)))
        self.assertEqual(w.update(NetworkSnapshot((), False)), "Mobile hotspot off.")

    def test_snapshot_uses_windows_state_and_bounded_query(self):
        with patch("kasa_sr.core.status.sys.platform", "win32"), patch("subprocess.run",
              return_value=Mock(stdout='{"profiles":[],"hotspot":"On"}')) as run:
            self.assertEqual(read_network_snapshot(), NetworkSnapshot((), True))
            self.assertEqual(run.call_args.kwargs["timeout"], 4)
        with patch("kasa_sr.core.status._query_networks", return_value={"profiles": [], "hotspot":"InTransition"}):
            self.assertEqual(read_network_snapshot(), NetworkSnapshot((), None))


class RuntimeRouting(unittest.TestCase):
    def test_alerts_enabled_by_default_and_previous_lane_replaced(self):
        from kasa_sr.platform_win.runtime import WindowsRuntime
        sr = SimpleNamespace(settings=UserSettings(), speech=Mock())
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.sr, rt._stop = sr, threading.Event()
        self.assertTrue(sr.settings.network_alerts)
        rt._system_status_speak("Charger removed.", "power", True)
        sr.speech.drop_from.assert_called_once_with("kasa-system-power")
        sr.speech.speak.assert_called_once_with("Charger removed.", priority=SpeechPriority.DIRECT_REQUEST,
                                               app_name="kasa-system-power")
        sr.speech.reset_mock()
        rt._system_status_speak("Charger connected.", "power", False)
        rt._other_reader = "NVDA"
        rt._system_status_speak("Internet connection lost.", "network", True)
        sr.speech.speak.assert_not_called()
        sr.speech.drop_from.assert_not_called()
