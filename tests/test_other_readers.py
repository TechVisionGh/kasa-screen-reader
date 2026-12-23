import unittest

from kasa_sr.core.other_readers import ReaderWatch, running_reader
from kasa_sr.core.settings import UserSettings as Settings
from kasa_sr.core.settings_menu import CATEGORIES
from kasa_sr.platform_win.keyboard_hook import ChordTracker

VK_INSERT, VK_H, VK_SHIFT = 0x2D, 0x48, 0x10


class OtherReaderTests(unittest.TestCase):
    def test_finds_running_screen_readers(self):
        self.assertEqual(running_reader(["explorer.exe", "NVDA.exe"]), "NVDA")
        self.assertEqual(running_reader(["jfw.exe"]), "JAWS")
        self.assertEqual(running_reader(["Narrator.exe"]), "Narrator")
        self.assertIsNone(running_reader(["chrome.exe", "zoomtext.exe"]))

    def test_each_change_is_said_once(self):
        watch = ReaderWatch()
        self.assertIsNone(watch.update(["explorer.exe"]))
        sleep = watch.update(["nvda.exe"])
        self.assertIn("NVDA is running", sleep)
        self.assertIn("going to sleep", sleep)
        self.assertIsNone(watch.update(["nvda.exe"]))
        self.assertIsNone(watch.update(["explorer.exe"]))  # NVDA restarting: gone for one check only
        self.assertIsNone(watch.update(["nvda.exe"]))
        self.assertIsNone(watch.update(["explorer.exe"]))
        wake = watch.update(["explorer.exe"])
        self.assertIn("Kasa is back", wake)
        self.assertIn("NVDA", wake)
        self.assertIsNone(watch.update([]))

    def test_setting_is_on_by_default_and_in_the_menu(self):
        self.assertTrue(Settings().sleep_for_other_readers)
        names = [name for _, items in CATEGORIES for name, _ in items]
        self.assertIn("sleep_for_other_readers", names)


class StandbyKeyTests(unittest.TestCase):
    def tracker(self):
        t = ChordTracker(lambda g: True)
        self.asleep = False
        t.standby = lambda: self.asleep
        return t

    def test_every_key_reaches_the_other_screen_reader(self):
        t = self.tracker()
        self.asleep = True
        for vk in (VK_INSERT, VK_H):
            self.assertEqual(t.on_key(vk, True), (False, None, None))
            self.assertEqual(t.on_key(vk, False), (False, None, None))

    def test_a_key_held_before_standby_finishes_its_release(self):
        t = self.tracker()
        swallow, _, _ = t.on_key(VK_INSERT, True)  # Kasa key down while awake
        self.assertTrue(swallow)
        self.asleep = True
        swallow, _, _ = t.on_key(VK_INSERT, False)
        self.assertTrue(swallow)  # its up never reaches the app without its down

    def test_waking_forgets_stale_modifiers(self):
        t = self.tracker()
        t.on_key(VK_SHIFT, True)
        self.asleep = True
        t.on_key(VK_SHIFT, False)  # released while asleep: the tracker never saw it
        self.asleep = False
        t.wake()
        self.assertEqual(t.mods, set())
        self.assertIsNone(t.kasa_down)
