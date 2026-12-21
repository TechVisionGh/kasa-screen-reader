"""Kasa Bridge: VirtualDJ for every edition (Network Control needs a Pro licence)."""
import os
import tempfile
import unittest
from pathlib import Path

from kasa_sr.apps.virtualdj import (KEYS, bridge_info, install_bridge, install_message, not_connected_message,
                                    virtualdj_folders)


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
            target = os.path.join(docs, "VirtualDJ", "Plugins64", "AutoStart", "Kasa Bridge.dll")
            self.assertTrue(os.path.isfile(target))
            self.assertEqual(install_bridge(source, folders), "current")
            with open(source, "wb") as f:
                f.write(b"MZ bridge v2")
            self.assertEqual(install_bridge(source, folders), "installed")
            with open(target, "rb") as f:
                self.assertEqual(f.read(), b"MZ bridge v2")

    def test_nothing_to_do_without_virtualdj_or_plugin(self):
        self.assertEqual(install_bridge("/no/such/KasaBridge.dll", ["/x"]), "missing")
        with tempfile.TemporaryDirectory() as root:
            source = os.path.join(root, "KasaBridge.dll")
            open(source, "wb").close()
            self.assertEqual(install_bridge(source, []), "not found")

    def test_found_in_appdata_local_like_virtualdj_2021_and_later(self):
        # The user's PC: VirtualDJ in AppData\Local\VirtualDJ with database.xml, nothing in Documents.
        with tempfile.TemporaryDirectory() as root:
            local = os.path.join(root, "Local")
            os.makedirs(os.path.join(local, "VirtualDJ", "Plugins64", "AutoStart"))
            open(os.path.join(local, "VirtualDJ", "database.xml"), "w").close()
            docs = os.path.join(root, "Documents")
            os.makedirs(docs)
            folders = virtualdj_folders(docs, "", local)
            self.assertEqual(folders, [os.path.join(local, "VirtualDJ")])
            source = os.path.join(root, "KasaBridge.dll")
            with open(source, "wb") as f:
                f.write(b"MZ")
            self.assertEqual(install_bridge(source, folders), "installed")
            self.assertTrue(os.path.isfile(os.path.join(local, "VirtualDJ", "Plugins64", "AutoStart",
                                                        "Kasa Bridge.dll")))

    def test_copy_failure_is_reported(self):
        with tempfile.TemporaryDirectory() as root:
            vdj = os.path.join(root, "VirtualDJ")
            os.makedirs(vdj)
            open(os.path.join(vdj, "Plugins64"), "w").close()  # a file where the folder should be: cannot copy
            source = os.path.join(root, "KasaBridge.dll")
            open(source, "wb").close()
            self.assertEqual(install_bridge(source, [vdj]), "failed")
            self.assertIn("Close VirtualDJ", install_message("failed"))

    def test_user_can_install_it_with_a_key(self):
        self.assertEqual(KEYS["Kasa+Alt+I"], ("install", 0))
        self.assertIn("Alt plus I", not_connected_message("offline", 47810, "current"))
        self.assertIn("did not find", not_connected_message("offline", 47810, "not found"))

    def test_message_explains_restart_not_pro(self):
        said = not_connected_message("offline", 47810)
        self.assertIn("Kasa Bridge", said)
        self.assertIn("free", said)


if __name__ == "__main__":
    unittest.main()


class TestFreeEdition(unittest.TestCase):
    """VirtualDJ's free edition loads plugins only from SoundEffect, and its master effects at every start."""

    def vdj(self, root, master="<masterEffects />"):
        folder = os.path.join(root, "VirtualDJ")
        os.makedirs(folder)
        with open(os.path.join(folder, "settings.xml"), "w", encoding="utf-8") as f:
            f.write("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<settings>\n\t\t" + master + "\n</settings>\n")
        source = os.path.join(root, "KasaBridge.dll")
        with open(source, "wb") as f:
            f.write(b"MZ")
        return folder, source

    def test_installed_as_sound_effect_and_master_effect(self):
        from kasa_sr.apps.virtualdj import BRIDGE_EFFECT
        with tempfile.TemporaryDirectory() as root:
            folder, source = self.vdj(root)
            self.assertEqual(install_bridge(source, [folder]), "installed")
            for sub in ("SoundEffect", "AutoStart"):
                self.assertTrue(os.path.isfile(os.path.join(folder, "Plugins64", sub, "Kasa Bridge.dll")))
            text = (Path(folder) / "settings.xml").read_text(encoding="utf-8")
            self.assertIn(f"<masterEffects>{BRIDGE_EFFECT}</masterEffects>", text)
            self.assertTrue(os.path.isfile(os.path.join(folder, "settings.xml.kasa-backup")))
            self.assertEqual(install_bridge(source, [folder]), "current")

    def test_keeps_the_users_master_effects(self):
        with tempfile.TemporaryDirectory() as root:
            folder, source = self.vdj(root, "<masterEffects>Echo</masterEffects>")
            install_bridge(source, [folder])
            self.assertIn("<masterEffects>Echo,Kasa Bridge</masterEffects>",
                          (Path(folder) / "settings.xml").read_text(encoding="utf-8"))

    def test_waits_for_virtualdj_to_close_before_touching_its_settings(self):
        with tempfile.TemporaryDirectory() as root:
            folder, source = self.vdj(root)
            self.assertEqual(install_bridge(source, [folder], vdj_running=True), "close virtualdj")
            self.assertIn("<masterEffects />", (Path(folder) / "settings.xml").read_text(encoding="utf-8"))
            self.assertIn("Close VirtualDJ", install_message("close virtualdj"))
            self.assertEqual(install_bridge(source, [folder]), "installed")

    def test_full_master_slots_are_left_alone(self):
        with tempfile.TemporaryDirectory() as root:
            folder, source = self.vdj(root, "<masterEffects>Echo,Flanger,Reverb</masterEffects>")
            self.assertEqual(install_bridge(source, [folder]), "full")
            self.assertIn("full", install_message("full"))


class TestBridgeName(unittest.TestCase):
    def test_file_named_like_its_master_effect_and_old_copy_removed(self):
        # 20 December: installed as KasaBridge.dll but listed as "Kasa Bridge" in the master effects; never reached
        from kasa_sr.apps.virtualdj import BRIDGE_EFFECT, BRIDGE_NAME
        self.assertEqual(BRIDGE_NAME, BRIDGE_EFFECT + ".dll")
        with tempfile.TemporaryDirectory() as root:
            folder = os.path.join(root, "VirtualDJ")
            old = os.path.join(folder, "Plugins64", "SoundEffect", "KasaBridge.dll")
            os.makedirs(os.path.dirname(old))
            open(old, "wb").close()
            open(os.path.join(folder, "database.xml"), "w").close()
            source = os.path.join(root, "src.dll")
            with open(source, "wb") as f:
                f.write(b"MZ")
            install_bridge(source, [folder])
            self.assertFalse(os.path.exists(old))
            self.assertTrue(os.path.isfile(os.path.join(folder, "Plugins64", "SoundEffect", BRIDGE_NAME)))

    def test_bridge_log_tail(self):
        from kasa_sr.apps.virtualdj import bridge_log_tail
        with tempfile.TemporaryDirectory() as root:
            self.assertEqual(bridge_log_tail(root), "")
            os.makedirs(os.path.join(root, "KasaScreenReader"))
            with open(os.path.join(root, "KasaScreenReader", "vdj-bridge-log.txt"), "w") as f:
                f.write("a\nb\n\nc\n")
            self.assertEqual(bridge_log_tail(root, 2), "b | c")
