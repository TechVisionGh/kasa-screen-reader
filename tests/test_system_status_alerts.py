"""Power and network notifications retain state across failures and announce only changes."""
import threading
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace

from kasa_sr.core.calm import BatteryWatcher
from kasa_sr.core.status import (
    Battery, Network, NetworkSnapshot, NetworkWatcher, read_network_snapshot,
    snapshot_from_connectivity, combine_network_snapshots, read_native_network_snapshot,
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


class NativeNetworkTransitions(unittest.TestCase):
    def test_flags_are_explicit_and_dual_stack(self):
        self.assertEqual(snapshot_from_connectivity(0),
                         NetworkSnapshot((), profiles_known=False, connected=False, internet=False))
        for flags in (0x01, 0x02, 0x20, 0x200):
            s = snapshot_from_connectivity(flags)
            self.assertTrue(s.connected)
            self.assertFalse(s.internet)
        for flags in (0x40, 0x400, 0x440, 0x773):
            s = snapshot_from_connectivity(flags)
            self.assertTrue(s.connected)
            self.assertTrue(s.internet)
        for flags in (None, True, -1, 0x800, "0"):
            self.assertIsNone(snapshot_from_connectivity(flags))

    def test_disconnect_reconnect_when_detailed_query_fails(self):
        w = NetworkWatcher()
        online = snapshot_from_connectivity(0x40)
        offline = snapshot_from_connectivity(0)
        wifi = NetworkSnapshot((Network("Home", "Wi-Fi", True),))
        self.assertIsNone(w.update(combine_network_snapshots(online, wifi)))
        self.assertIsNone(w.update(None))
        self.assertEqual(w.update(combine_network_snapshots(offline, None)),
                         "Network disconnected. Internet connection lost.")
        self.assertIsNone(w.update(combine_network_snapshots(offline, wifi)))  # stale
        self.assertIsNone(w.update(combine_network_snapshots(offline, NetworkSnapshot(()))))
        self.assertEqual(w.update(combine_network_snapshots(online, None)),
                         "Network connected. Internet connection restored.")
        self.assertIsNone(w.update(combine_network_snapshots(online, NetworkSnapshot(()))))
        self.assertIsNone(w.update(combine_network_snapshots(online, wifi)))
        self.assertIsNone(w.update(combine_network_snapshots(online, wifi)))

    def test_native_link_stays_connected_when_internet_fails(self):
        w = NetworkWatcher()
        wifi_online = NetworkSnapshot((Network("Home", "Wi-Fi", True),))
        wifi_local = NetworkSnapshot((Network("Home", "Wi-Fi", False),))
        online, local = snapshot_from_connectivity(0x40), snapshot_from_connectivity(0x20)
        w.update(combine_network_snapshots(online, wifi_online))
        self.assertEqual(w.update(combine_network_snapshots(local, wifi_online)), "Internet connection lost.")
        self.assertIsNone(w.update(combine_network_snapshots(local, wifi_local)))
        self.assertEqual(w.update(combine_network_snapshots(online, wifi_local)), "Internet connection restored.")
        self.assertIsNone(w.update(combine_network_snapshots(online, wifi_online)))

    def test_named_wifi_loss_with_ethernet_is_not_total_loss(self):
        w = NetworkWatcher()
        online = snapshot_from_connectivity(0x40)
        eth, wifi = Network("LAN", "Ethernet", True), Network("Home", "Wi-Fi", True)
        w.update(combine_network_snapshots(online, NetworkSnapshot((eth, wifi), False)))
        self.assertIsNone(w.update(online))
        self.assertEqual(w.update(combine_network_snapshots(online, NetworkSnapshot((eth,), True))),
                         "Wi-Fi disconnected from Home. Mobile hotspot on.")

    def test_unknown_native_falls_back_to_profiles_and_hotspot(self):
        w = NetworkWatcher()
        wifi = NetworkSnapshot((Network("Home", "Wi-Fi", True),), False)
        self.assertIsNone(w.update(combine_network_snapshots(None, wifi)))
        self.assertEqual(w.update(combine_network_snapshots(None, NetworkSnapshot((), True))),
                         "Wi-Fi disconnected from Home. Internet connection lost. Mobile hotspot on.")
        self.assertIsNone(w.update(combine_network_snapshots(None, None)))

    def test_native_reader_calls_com_and_releases_even_on_failure(self):
        import sys
        com, client = Mock(), Mock()
        client.Dispatch.return_value.GetConnectivity.return_value = 0x40
        modules = {"pythoncom": com, "win32com": SimpleNamespace(client=client), "win32com.client": client}
        with patch("kasa_sr.core.status.sys.platform", "win32"), patch.dict(sys.modules, modules):
            self.assertTrue(read_native_network_snapshot().internet)
            com.CoInitialize.assert_called_once()
            com.CoUninitialize.assert_called_once()
            client.Dispatch.return_value.GetConnectivity.side_effect = OSError("unavailable")
            self.assertIsNone(read_native_network_snapshot())
            self.assertEqual(com.CoUninitialize.call_count, 2)


class RuntimeRouting(unittest.TestCase):
    def test_fast_worker_announces_both_transitions_while_details_are_blocked(self):
        from kasa_sr.platform_win.runtime import WindowsRuntime
        sr = SimpleNamespace(settings=UserSettings(), speech=Mock())
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.sr, rt._stop = sr, threading.Event()
        rt._network_watcher = NetworkWatcher()
        detail_entered, release_detail, announced = threading.Event(), threading.Event(), threading.Event()
        spoken = []
        rt._watch_health = lambda: SimpleNamespace(guard=lambda _name, check: check())
        def slow_detail():
            detail_entered.set()
            release_detail.wait(8)
            return None
        def capture(text, **kwargs):
            spoken.append(text)
            if len(spoken) >= 2:
                announced.set()
        sr.speech.speak.side_effect = capture
        values = iter([0x40, 0, 0x40])
        def native():
            return snapshot_from_connectivity(next(values, 0x40))
        with patch("kasa_sr.core.status.read_native_network_snapshot", side_effect=native), \
             patch("kasa_sr.core.status.read_network_snapshot", side_effect=slow_detail):
            thread = threading.Thread(target=rt._network_status_worker, daemon=True)
            thread.start()
            try:
                self.assertTrue(detail_entered.wait(2))
                self.assertTrue(announced.wait(6), spoken)
                self.assertEqual(spoken, ["Network disconnected. Internet connection lost.",
                                          "Network connected. Internet connection restored."])
            finally:
                rt._stop.set()
                release_detail.set()
                thread.join(2)
            self.assertFalse(thread.is_alive())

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
