"""Kasa Bridge: VirtualDJ for every edition (Network Control needs a Pro licence)."""
import os
import tempfile
import unittest

from kasa_sr.apps.virtualdj import bridge_info, install_bridge, not_connected_message, virtualdj_folders


class TestKasaBridge(unittest.TestCase):
    def test_bridge_info_is_read_only_when_complete(self):
        with tempfile.TemporaryDirectory() as local:
            self.assertIsNone(bridge_info(local))
            os.makedirs(os.path.join(local, "KasaScreenReader"))
            path = os.path.join(local, "KasaScreenReader", "vdj-bridge.txt")
            with open(path, "w", encoding="utf-8") as f:
                f.write("port=47810\r\ntoken=" + "a" * 48 + "\r\n")
            self.assertEqual(bridge_info(local), (47810, "a" * 48))
            with open(path, "w", encoding="utf-8") as f:
                f.write("port=47810\r\ntoken=short\r\n")
            self.assertIsNone(bridge_info(local))

    def test_installed_into_each_virtualdj_and_kept_current(self):
        with tempfile.TemporaryDirectory() as root:
            docs = os.path.join(root, "Documents")
            os.makedirs(os.path.join(docs, "VirtualDJ"))
            open(os.path.join(docs, "VirtualDJ", "settings.xml"), "w").close()
            os.makedirs(os.path.join(root, "Empty"))
            folders = virtualdj_folders(docs) + virtualdj_folders(os.path.join(root, "Empty"))
            self.assertEqual(folders, [os.path.join(docs, "VirtualDJ")])
            source = os.path.join(root, "KasaBridge.dll")
            with open(source, "wb") as f:
                f.write(b"MZ bridge v1")
            self.assertEqual(install_bridge(source, folders), "installed")
            target = os.path.join(docs, "VirtualDJ", "Plugins64", "AutoStart", "KasaBridge.dll")
            self.assertTrue(os.path.isfile(target))
            self.assertEqual(install_bridge(source, folders), "current")
            with open(source, "wb") as f:
                f.write(b"MZ bridge v2")
            self.assertEqual(install_bridge(source, folders), "installed")
            with open(target, "rb") as f:
                self.assertEqual(f.read(), b"MZ bridge v2")

    def test_nothing_to_do_without_virtualdj_or_plugin(self):
        self.assertEqual(install_bridge("/no/such/KasaBridge.dll", ["/x"]), "none")

    def test_message_explains_restart_not_pro(self):
        said = not_connected_message("offline", 47810)
        self.assertIn("Kasa Bridge", said)
        self.assertIn("free", said)


if __name__ == "__main__":
    unittest.main()
