"""0.55.22: readability like NVDA and JAWS, and a natural voice that keeps up (owner's log, 19 and 20 December)."""
import time
import unittest

from kasa_sr.core import models
from kasa_sr.core.models import AccessibleNode, Role, State
from kasa_sr.speech import natural_voices as nv


def node(name, role, states=State.NONE, value=None, pos=None, size=None, **kw):
    return AccessibleNode(runtime_id=("t", name), name=name, role=role, app_name="test", window_title="w",
                          value=value, states=states, position_in_set=pos, set_size=size, **kw)


class QuietRolesOnFocus(unittest.TestCase):
    """NVDA's silentRolesOnFocus: 'Documents, 3 of 18', not 'Documents, list item, 3 of 18'."""

    def setUp(self):
        self.sep = models.SUMMARY_SEPARATOR
        models.SUMMARY_SEPARATOR = ", "

    def tearDown(self):
        models.SUMMARY_SEPARATOR = self.sep
        models.set_profile_words("standard")

    def test_list_menu_and_tree_items(self):
        self.assertEqual(node("Documents", Role.LIST_ITEM, pos=3, size=18).to_summary(focus=True), "Documents, 3 of 18")
        self.assertEqual(node("Copy", Role.MENU_ITEM).to_summary(focus=True), "Copy")
        self.assertEqual(node("Music", Role.TREE_ITEM, State.COLLAPSED, pos=2, size=5, tree_level=1)
                         .to_summary(focus=True), "Music, collapsed, 2 of 5, level 1")

    def test_asking_where_you_are_still_says_the_role(self):
        self.assertEqual(node("Documents", Role.LIST_ITEM, pos=3, size=18).to_summary(), "Documents, list item, 3 of 18")

    def test_an_unnamed_item_keeps_its_role(self):
        self.assertEqual(node("", Role.LIST_ITEM, pos=1, size=2).to_summary(focus=True), "list item, 1 of 2")

    def test_controls_keep_their_role(self):
        self.assertEqual(node("OK", Role.BUTTON).to_summary(focus=True), "OK, button")
        self.assertEqual(node("Voice", Role.COMBOBOX, State.COLLAPSED, value="Eloquence").to_summary(focus=True),
                         "Voice, combo box, Eloquence, collapsed")
        self.assertEqual(node("Male", Role.RADIO, State.CHECKED, pos=1, size=2).to_summary(focus=True),
                         "Male, radio button, checked, 1 of 2")

    def test_no_value_for_check_boxes_and_radio_buttons(self):
        # NVDA's silentValuesForRoles: the state says it; a value such as "on" was read twice.
        self.assertEqual(node("Bold", Role.CHECKBOX, State.CHECKED, value="On").to_summary(), "Bold, checkbox, checked")


class ProfileStateWords(unittest.TestCase):
    """NVDA and JAWS both say 'unavailable'; NVDA says 'half checked' and 'read only'."""

    def tearDown(self):
        models.set_profile_words("standard")

    def test_standard_keeps_kasa_words(self):
        models.set_profile_words("standard")
        self.assertIn("disabled", node("Save", Role.BUTTON, State.DISABLED).describe_states())

    def test_navigator_uses_nvda_words(self):
        models.set_profile_words("navigator")
        self.assertEqual(node("Save", Role.BUTTON, State.DISABLED).describe_states(), ["unavailable"])
        self.assertEqual(node("All", Role.CHECKBOX, State.MIXED).describe_states(), ["half checked"])
        self.assertEqual(node("Name", Role.EDIT, State.READONLY).describe_states(), ["read only"])

    def test_classic_uses_jaws_words(self):
        models.set_profile_words("classic")
        self.assertEqual(node("Save", Role.BUTTON, State.DISABLED).describe_states(), ["unavailable"])

    def test_web_pages_use_the_same_words(self):
        from kasa_sr.reading.browse_buffer import BrowseItem, BUTTON
        item = BrowseItem(BUTTON, "Submit", states=["disabled"])
        models.set_profile_words("navigator")
        self.assertEqual(item.speech(), "Submit button unavailable")
        models.set_profile_words("standard")
        self.assertEqual(item.speech(), "Submit button disabled")


class NaturalVoiceKeepsUp(unittest.TestCase):
    def test_threads_follow_the_processor(self):
        self.assertEqual(nv.engine_threads(8), 4)   # Core i5 8365U: 4 cores, 8 threads
        self.assertEqual(nv.engine_threads(4), 2)
        self.assertEqual(nv.engine_threads(2), 2)
        self.assertEqual(nv.engine_threads(32), 4)

    def test_a_phrase_heard_before_is_not_built_again(self):
        from kasa_sr.platform_win.wave_out import SilentOut
        from kasa_sr.speech.natural_backend import NaturalSpeaker
        built = []

        def synth(voice, text, speed):
            built.append(text)
            return [0.0] * 1600, 16000

        voice = type("Voice", (), {"model": "kokoro", "speaker": 0, "name": "test"})()
        sp = NaturalSpeaker(voice, output_factory=SilentOut, synthesize=synth)
        for _ in range(3):
            sp.speak("Send button")
            deadline = time.monotonic() + 2
            while sp.busy() and time.monotonic() < deadline:
                time.sleep(0.02)
        self.assertEqual(built, ["Send button"])

    def test_slow_voices_get_time_to_build(self):
        from kasa_sr.speech.natural_backend import NaturalVoiceBackend
        backend = NaturalVoiceBackend.__new__(NaturalVoiceBackend)
        backend._speaker = type("S", (), {"voice": type("V", (), {"model": "kokoro"})()})()
        self.assertGreater(backend.build_seconds_per_char, 0.1)
        backend._speaker.voice.model = "piper"
        self.assertLess(backend.build_seconds_per_char, 0.05)


if __name__ == "__main__":
    unittest.main()


class SlowVoicesStartSooner(unittest.TestCase):
    """20 December: Kokoro voices took 2 to 4 s to start each phrase on the owner's laptop."""

    def test_first_clause_is_said_on_its_own(self):
        self.assertEqual(nv.first_clause_apart(["Natural Emma, British female, combo box, collapsed"]),
                         ["Natural Emma", "British female, combo box, collapsed"])

    def test_short_phrases_stay_whole(self):
        self.assertEqual(nv.first_clause_apart(["Send, button"]), ["Send, button"])
        self.assertEqual(nv.first_clause_apart(["A long phrase without any comma at all"]),
                         ["A long phrase without any comma at all"])
        self.assertEqual(nv.first_clause_apart([]), [])

    def test_only_kokoro_voices_are_split(self):
        from kasa_sr.platform_win.wave_out import SilentOut
        from kasa_sr.speech.natural_backend import NaturalSpeaker
        for model, expected in (("kokoro", ["Documents folder", "3 of 18 items"]),
                                ("piper", ["Documents folder, 3 of 18 items"])):
            built = []
            voice = type("Voice", (), {"model": model, "speaker": 0, "name": model})()
            sp = NaturalSpeaker(voice, output_factory=SilentOut,
                                synthesize=lambda v, text, speed: (built.append(text), ([0.0] * 160, 16000))[1])
            sp.speak("Documents folder, 3 of 18 items")
            deadline = time.monotonic() + 2
            while sp.busy() and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertEqual(built, expected, model)
