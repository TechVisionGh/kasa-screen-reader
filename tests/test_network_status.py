import unittest
from unittest.mock import patch, Mock
from kasa_sr.core.status import parse_network_profiles, describe_networks, read_networks


class NetworkStatusTests(unittest.TestCase):
    def test_wifi_internet_and_local_only_ethernet(self):
        result = parse_network_profiles([
            {"name": "Phone hotspot", "type": 71, "ipv4": "Internet", "ipv6": "NoTraffic"},
            {"name": "Office LAN", "type": 6, "ipv4": "LocalNetwork", "ipv6": "Disconnected"},
            {"name": "Disconnected adapter", "type": 6, "ipv4": "Disconnected", "ipv6": "Disconnected"},
        ])
        self.assertEqual(len(result), 2)
        words = describe_networks(result)
        self.assertIn("Wi-Fi, connected to Phone hotspot, Internet available", words)
        self.assertIn("Ethernet, connected to Office LAN, no internet access reported", words)
        self.assertNotIn("Disconnected adapter", words)

    def test_unknown_not_confused_with_offline_and_no_connection(self):
        self.assertIn("unavailable", describe_networks(None))
        self.assertIn("No active network", describe_networks([]))
        words = describe_networks(parse_network_profiles([{"alias": "Mobile", "type": 243}]))
        self.assertIn("Mobile broadband", words)
        self.assertIn("unknown", words)
        self.assertIsNone(parse_network_profiles({"bad": "shape"}))

    def test_windows_query_parses_unicode_and_has_bounded_timeout(self):
        with patch("kasa_sr.core.status.sys.platform", "win32"), \
             patch("subprocess.run", return_value=Mock(stdout='[{"name":"Akwaaba","type":71,"ipv4":"Internet","ipv6":"NoTraffic"}]')) as run:
            self.assertIn("Akwaaba", describe_networks(read_networks()))
            self.assertEqual(run.call_args.kwargs["timeout"], 4)
            self.assertIn("-NonInteractive", run.call_args.args[0])
        import subprocess
        with patch("kasa_sr.core.status.sys.platform", "win32"), \
             patch("subprocess.run", side_effect=subprocess.TimeoutExpired("powershell", 4)):
            self.assertIsNone(read_networks())
