import os
import tempfile
import unittest

from kasa_sr.apps import vdj_mapper as m
from kasa_sr.apps import virtualdj as v
from kasa_sr.core import settings_menu
from kasa_sr.core.settings import UserSettings as Settings
from kasa_sr.core.suggestions import SuggestionReader


def fake(answers):
    return lambda script: answers.get(script)


DECK1 = {
    "deck 1 loaded": "true", "deck 1 play": "true", "deck 1 is_audible": "true",
    "deck 1 get_title": "Jailer", "deck 1 get_artist": "Asa", "deck 1 get_bpm": "124.2",
    "deck 1 get_pitch": "0.8", 'deck 1 get_time "remain"': "185000", "deck 1 loop": "false",
    "deck 1 pfl": "false",
}


class DeckTests(unittest.TestCase):
    def test_summary_uses_only_answers(self):
        text = v.deck_summary(fake(DECK1), 1)
        self.assertEqual(text, "Deck 1, playing, the audience hears it. Asa, Jailer. 124.2 BPM, pitch plus 0.8 "
                               "percent. 3 minutes 5 seconds left.")

    def test_empty_and_silent_deck(self):
        self.assertEqual(v.deck_summary(fake({"deck 2 loaded": "false"}), 2), "Deck 2 is empty.")
        self.assertIn("did not answer", v.deck_summary(fake({}), 3))

    def test_loop_and_headphones(self):
        a = dict(DECK1, **{"deck 1 loop": "true", "deck 1 get_loop": "4", "deck 1 pfl": "true"})
        text = v.deck_summary(fake(a), 1)
        self.assertIn("Loop 4 beats on.", text)
        self.assertIn("In headphones.", text)

    def test_time_and_tempo(self):
        self.assertEqual(v.deck_time(fake(DECK1), 1), "Deck 1, 3 minutes 5 seconds left.")
        self.assertEqual(v.deck_tempo(fake(DECK1), 1), "Deck 1, 124.2 BPM, pitch plus 0.8 percent.")
        self.assertEqual(v.say_pitch(0.0), "pitch at zero")

    def test_browser_short_and_folder(self):
        songs = {"browser_window 'folders'": "false", "get_browsed_artist": "Asa",
                 "get_browsed_title": "Jailer", "get_browsed_bpm": "96"}
        self.assertEqual(v.browsed_short(fake(songs)), "Asa, Jailer, 96 BPM")
        folders = {"browser_window 'folders'": "true", "get_browsed_folder": "Afrobeats"}
        self.assertEqual(v.browsed_short(fake(folders)), "Folder Afrobeats")

    def test_mixer(self):
        a = {"crossfader": "0.5", "master_volume": "0.8", "deck 1 is_audible": "true"}
        self.assertEqual(v.mixer_summary(fake(a)),
                         "Crossfader in the middle, master volume 80 percent, the audience hears deck 1, "
                         "some deck audibility states are unavailable.")

    def test_process_names_and_keys(self):
        self.assertTrue(v.is_virtualdj("virtualdj.exe"))
        self.assertFalse(v.is_virtualdj("vlc"))
        self.assertEqual(v.KEYS["Kasa+1"], ("deck", 1))

    def test_unreachable_message_is_plain(self):
        msg = v.not_connected_message("offline", 80)
        self.assertIn("Kasa Bridge", msg)
        self.assertNotIn("—", msg)


XML = '<mapper device="KEYBOARD" version="800"><map value="SPACE" action="play_pause" /></mapper>'


class MapperTests(unittest.TestCase):
    def test_read_add_change_remove(self):
        self.assertEqual(m.read_mappings(XML), [("SPACE", "play_pause")])
        added = m.set_mapping(XML, "ctrl + f5", "deck 1 load")
        self.assertIn(("CTRL+F5", "deck 1 load"), m.read_mappings(added))
        changed = m.set_mapping(added, "space", "cue")
        self.assertIn(("SPACE", "cue"), m.read_mappings(changed))
        self.assertEqual(m.conflict(m.read_mappings(changed), "Space"), "cue")
        removed, ok = m.remove_mapping(changed, "SPACE")
        self.assertTrue(ok)
        self.assertNotIn("SPACE", [k for k, _ in m.read_mappings(removed)])

    def test_find_save_and_undo(self):
        with tempfile.TemporaryDirectory() as home:
            os.makedirs(os.path.join(home, "Mappers"))
            path = os.path.join(home, "Mappers", "mykeys.xml")
            with open(path, "w") as f:
                f.write(XML)
            self.assertEqual(m.find_mapper_files([home, "/nowhere"]), [path])
            m.save(path, m.set_mapping(XML, "F5", "sync"))
            self.assertIn(("F5", "sync"), m.read_mappings(m._read(path)))
            self.assertTrue(m.restore(path))
            self.assertEqual(m.read_mappings(m._read(path)), [("SPACE", "play_pause")])
            self.assertFalse(m.restore(path))


class SettingsTests(unittest.TestCase):
    def test_virtualdj_line(self):
        st = Settings()
        ls = settings_menu.lines(st)
        line = next(x for x in ls if x.startswith("VirtualDJ connection"))
        self.assertEqual(line, "VirtualDJ connection: port 80")
        self.assertEqual(settings_menu.choose(st, line), "virtualdj")
        self.assertEqual(ls[settings_menu.index_of(ls, "virtualdj")], line)


class SuggestionTests(unittest.TestCase):
    def setUp(self):
        self.t = [0.0]
        self.r = SuggestionReader(clock=lambda: self.t[0])

    def say(self, **kw):
        base = dict(item_name="This PC, System", item_type=50007, item_pid=7, item_is_focus=False,
                    focus_role="edit", focus_pid=7, focus_name="Search box")
        base.update(kw)
        return self.r.to_say(**base)

    def test_start_search_suggestion_is_read(self):
        self.assertEqual(self.say(), "This PC, System")

    def test_repeat_is_dropped_then_allowed(self):
        self.say()
        self.assertIsNone(self.say())
        self.t[0] = 5.0
        self.assertEqual(self.say(), "This PC, System")

    def test_not_when_focus_is_on_the_list_or_another_app(self):
        self.assertIsNone(self.say(focus_role="list item"))
        self.assertIsNone(self.say(item_name="chatgpt.com", focus_pid=9))
        self.assertIsNone(self.say(item_name="x", item_is_focus=True))
        self.assertIsNone(self.say(item_name="Tab 1", item_type=50019))

    def test_chrome_address_suggestion(self):
        self.assertEqual(self.say(item_name="chatgpt.com", focus_role="combobox"), "chatgpt.com")


if __name__ == "__main__":
    unittest.main()
