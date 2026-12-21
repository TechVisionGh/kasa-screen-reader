"""Audio ducking, sound split, the installer's keyboard profile page, and their keys in every profile (0.56.0)."""
import unittest
from pathlib import Path

from kasa_sr.core.audio_mix import AudioMixer, DUCK_MODES, RELEASE_S, SPLIT_MODES, next_mode
from kasa_sr.core import setup_choices
from kasa_sr.core.settings import UserSettings


class FakeSession:
    def __init__(self, key, pid, volume=1.0, channels=2, system=False):
        self.key, self.pid, self.system = key, pid, system
        self.volume, self.channels, self.ears = volume, channels, (1.0, 1.0)

    def get_volume(self):
        return self.volume

    def set_volume(self, v):
        self.volume = v

    def channel_count(self):
        return self.channels

    def set_channels(self, left, right):
        self.ears = (left, right)


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


def mixer(sessions, own=(1,)):
    clock = Clock()
    m = AudioMixer(lambda: sessions, lambda: set(own), clock=clock)
    return m, clock


class TestDucking(unittest.TestCase):
    def test_other_programs_lowered_while_speaking_and_restored_after(self):
        music, kasa = FakeSession("music", 50, 0.8), FakeSession("kasa", 1, 1.0)
        m, clock = mixer([music, kasa])
        m.set_duck_mode("speech")
        m.tick(True)
        self.assertAlmostEqual(music.volume, 0.2)
        self.assertEqual(kasa.volume, 1.0)  # Kasa's own voice is never lowered
        clock.t += RELEASE_S / 2
        m.tick(False)
        self.assertAlmostEqual(music.volume, 0.2)  # short gap between phrases: no pumping
        clock.t += RELEASE_S
        m.tick(False)
        self.assertAlmostEqual(music.volume, 0.8)

    def test_your_own_change_in_the_mixer_wins(self):
        music = FakeSession("music", 50, 0.8)
        m, clock = mixer([music])
        m.set_duck_mode("speech")
        m.tick(True)
        music.volume = 0.6  # changed by hand while ducked
        clock.t += 5
        m.tick(False)
        self.assertEqual(music.volume, 0.6)

    def test_always_and_off(self):
        music = FakeSession("music", 50, 1.0)
        m, clock = mixer([music])
        m.set_duck_mode("always")
        m.tick(False)
        self.assertAlmostEqual(music.volume, 0.25)
        m.set_duck_mode("off")
        m.tick(False)
        self.assertEqual(music.volume, 1.0)

    def test_system_sounds_and_helpers_left_alone(self):
        system, helper = FakeSession("sys", 4, system=True), FakeSession("eci", 7)
        m, clock = mixer([system, helper], own=(1, 7))
        m.set_duck_mode("always")
        m.tick(False)
        self.assertEqual((system.volume, helper.volume), (1.0, 1.0))

    def test_virtualdj_master_and_headphone_sessions_are_not_ducked_or_split(self):
        master, cue, music = FakeSession("master", 55, .8), FakeSession("cue", 55, .6), FakeSession("other", 50)
        master.live_mix = cue.live_mix = True
        m, clock = mixer([master, cue, music])
        m.set_duck_mode("speech")
        m.set_split_mode("speech_left")
        m.tick(True)
        self.assertEqual((master.volume, cue.volume), (.8, .6))
        self.assertEqual((master.ears, cue.ears), ((1, 1), (1, 1)))
        self.assertEqual(music.volume, .25)
        self.assertEqual(music.ears, (0, 1))

    def test_new_program_ducked_on_rescan_and_close_restores(self):
        sessions = [FakeSession("a", 10)]
        m, clock = mixer(sessions)
        m.set_duck_mode("always")
        m.tick(False)
        sessions.append(FakeSession("b", 11))
        clock.t += 1.5
        m.tick(False)
        self.assertAlmostEqual(sessions[1].volume, 0.25)
        m.close()
        self.assertEqual([s.volume for s in sessions], [1.0, 1.0])


class TestSoundSplit(unittest.TestCase):
    def test_speech_left_others_right_then_off(self):
        music, kasa, mono = FakeSession("m", 50), FakeSession("k", 1), FakeSession("mono", 60, channels=1)
        m, clock = mixer([music, kasa, mono])
        m.set_split_mode("speech_left")
        m.tick(False)
        self.assertEqual(kasa.ears, (1.0, 0.0))
        self.assertEqual(music.ears, (0.0, 1.0))
        self.assertEqual(mono.ears, (1.0, 1.0))
        m.set_split_mode("speech_right")
        m.tick(False)
        self.assertEqual((kasa.ears, music.ears), ((0.0, 1.0), (1.0, 0.0)))
        m.set_split_mode("off")
        m.tick(False)
        self.assertEqual((kasa.ears, music.ears), ((1.0, 1.0), (1.0, 1.0)))

    def test_cycle_order(self):
        self.assertEqual(next_mode(SPLIT_MODES, "off"), "speech_left")
        self.assertEqual(next_mode(DUCK_MODES, "always"), "off")


class TestInstallerProfile(unittest.TestCase):
    def test_installer_page_writes_the_profile_and_kasa_applies_it(self):
        iss = Path(__file__).resolve().parents[1].joinpath("installer", "kasa_sr.iss").read_text(encoding="utf-8")
        self.assertIn('Key: "keyboard_profile"; String: "{code:KeyboardProfile}"', iss)
        self.assertIn("I know NVDA keyboard commands", iss)
        self.assertIn("I know JAWS keyboard commands", iss)
        st = UserSettings()
        changed = setup_choices.apply(st, {"keyboard_profile": "navigator"})
        self.assertEqual(st.keyboard_profile, "navigator")
        self.assertEqual(changed, {"keyboard_profile": "navigator"})
        setup_choices.apply(st, {"keyboard_profile": "nonsense"})
        self.assertEqual(st.keyboard_profile, "navigator")


class TestKeysInEveryProfile(unittest.TestCase):
    def test_ducking_and_split_have_keys_everywhere(self):
        from kasa_sr.core.input_manager import InputManager
        from kasa_sr.core.keyboard_profiles import ROWS
        standard = {b.command for b in InputManager().bindings.values()}
        self.assertIn("cycle_audio_ducking", standard)
        self.assertIn("cycle_sound_split", standard)
        for profile in ("classic", "navigator"):
            for command in ("cycle_audio_ducking", "cycle_sound_split"):
                rows = [r for r in ROWS if r.profile == profile and r.command == command
                        and r.status == "implemented"]
                self.assertTrue(rows, f"{profile} has no key for {command}")


if __name__ == "__main__":
    unittest.main()
