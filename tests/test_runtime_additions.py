import tempfile
import threading
import time
import unittest
from pathlib import Path

from kasa_sr.core.barrier_log import BarrierLog
from kasa_sr.core.input_manager import InputManager, canonical_gesture
from kasa_sr.core.models import AccessibleNode, Role
from kasa_sr.core.settings import UserSettings, load_settings, save_settings
from kasa_sr.enterprise.access_db import locate_sql_error
from kasa_sr.enterprise.terminal_ide import TerminalReviewBuffer
from kasa_sr.core.security import SecurityManager
from kasa_sr.platform_win.keyboard_hook import VK_CAPITAL, VK_INSERT, VK_LCONTROL, VK_LSHIFT, ChordTracker
from kasa_sr.platform_win.uia_adapter import WindowsAccessibilityAdapter
from kasa_sr.speech.amount_verify import number_to_words, verify_amount
from kasa_sr.speech.backends import BackendWorker, ConsoleBackend, SpeechBackend
from kasa_sr.speech.ghana_lexicon import GhanaSpeechLexicon, PunctuationLevel
from kasa_sr.speech.speech_engine import SpeechEngine, SpeechPriority, UtteranceStatus


class HangingBackend(SpeechBackend):
    name = "hang"

    def speak(self, text, rate, pitch):
        time.sleep(5)

    def cancel(self):
        pass


class TestSpeechEngineFixes(unittest.TestCase):
    def test_lower_priority_never_wipes_urgent_alert(self):
        e = SpeechEngine()
        alert = e.speak("Session expires in 30 seconds", priority=SpeechPriority.URGENT_ALERT)
        bg = e.speak("Background sync complete", priority=SpeechPriority.BACKGROUND)
        self.assertEqual(alert.status, UtteranceStatus.SPOKEN)
        self.assertEqual(bg.status, UtteranceStatus.DEFERRED)
        self.assertIs(e.current_utterance, alert)

    def test_review_policy_holds_low_priority(self):
        e = SpeechEngine()
        e.lower_priority_policy = "review"
        e.speak("Reading", priority=SpeechPriority.KEYBOARD_NAV)
        held = e.speak("Chat: hello", priority=SpeechPriority.BACKGROUND)
        self.assertEqual(held.status, UtteranceStatus.HELD_FOR_REVIEW)
        self.assertEqual(len(e.deferred_queue), 0)
        self.assertTrue(e.search_history("hello"))

    def test_backend_receives_speech_and_deferred_plays_after_idle(self):
        console = ConsoleBackend(stream=None)
        e = SpeechEngine()
        e.attach_backends([lambda: console])
        e.speak("First", priority=SpeechPriority.KEYBOARD_NAV)
        deadline = time.monotonic() + 2
        while "First" not in console.spoken and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertIn("First", console.spoken)
        e.worker.close()

    def test_watchdog_recovers_from_hung_synth(self):
        console = ConsoleBackend(stream=None)
        e = SpeechEngine()
        e.attach_backends([HangingBackend, lambda: console])
        e.worker.hang_timeout_s = 0.2
        e.speak("This will hang", priority=SpeechPriority.DIRECT_REQUEST)
        time.sleep(0.4)
        msg = e.check_health()
        self.assertIsNotNone(msg)
        # First hang: the same voice is restarted, because a fresh copy usually works.
        self.assertEqual(e.worker.backend_name, "hang")
        e.worker.hang_timeout_s = 0.2
        e.finish_current()
        e.speak("This hangs again", priority=SpeechPriority.DIRECT_REQUEST)
        time.sleep(0.4)
        self.assertIsNotNone(e.check_health())
        # The same voice hung twice in a row: Kasa moves on to the next one.
        self.assertEqual(e.worker.backend_name, "console")
        e.finish_current()
        e.speak("Back again", priority=SpeechPriority.DIRECT_REQUEST)
        deadline = time.monotonic() + 2
        while "Back again" not in console.spoken and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertIn("Back again", console.spoken)
        e.worker.close()

    def test_rate_and_history_review(self):
        e = SpeechEngine()
        self.assertIn("percent", e.adjust_rate(0.1))
        e.speak("one", priority=SpeechPriority.KEYBOARD_NAV)
        e.speak("two", priority=SpeechPriority.KEYBOARD_NAV)
        self.assertIn("two", e.review_history(-1))
        self.assertIn("one", e.review_history(-1))

    def test_punctuation_levels_differ(self):
        lex = GhanaSpeechLexicon()
        text = "a@b (x): y"
        outs = {lv: lex.normalize(text, punctuation=lv).spoken_text for lv in PunctuationLevel}
        self.assertNotIn("at", outs[PunctuationLevel.NONE].split())
        self.assertIn("at", outs[PunctuationLevel.SOME])
        self.assertNotIn("paren", outs[PunctuationLevel.SOME])
        self.assertIn("left paren", outs[PunctuationLevel.MOST])
        self.assertEqual(len(set(outs.values())), 3)  # MOST == ALL for this text is fine


class TestKeyboardChords(unittest.TestCase):
    def setUp(self):
        self.im = InputManager()
        self.t = ChordTracker(self.im.is_bound, lambda: self.im.keyboard_help_mode, lambda: self.im.pass_through_next)

    def test_kasa_chord_swallowed_and_named(self):
        self.assertEqual(self.t.on_key(VK_CAPITAL, True, now=0)[0], True)
        swallow, gesture, _ = self.t.on_key(0x54, True, now=0.1)  # T
        self.assertTrue(swallow)
        self.assertEqual(gesture, "kasa+t")
        self.assertTrue(self.t.on_key(0x54, False, now=0.15)[0])  # matching key-up swallowed
        self.t.on_key(VK_CAPITAL, False, now=0.2)

    def test_double_tap_capslock_toggles_and_insert_passes(self):
        t = self.t
        t.on_key(VK_CAPITAL, True, now=1.0); t.on_key(VK_CAPITAL, False, now=1.05)
        t.on_key(VK_CAPITAL, True, now=1.2)
        self.assertEqual(t.on_key(VK_CAPITAL, False, now=1.25)[2], "toggle_capslock")
        t.on_key(VK_INSERT, True, now=3.0); t.on_key(VK_INSERT, False, now=3.05)
        t.on_key(VK_INSERT, True, now=3.1)
        self.assertEqual(t.on_key(VK_INSERT, False, now=3.15)[2], "send_insert")

    def test_capslock_accepts_a_slower_second_tap_at_key_down(self):
        self.t.on_key(VK_CAPITAL, True, now=1.0)
        self.t.on_key(VK_CAPITAL, False, now=1.1)
        self.t.on_key(VK_CAPITAL, True, now=1.7)
        self.assertEqual(self.t.on_key(VK_CAPITAL, False, now=1.95)[2], "toggle_capslock")

    def test_intervening_typing_and_kasa_chords_do_not_toggle_caps(self):
        self.t.on_key(VK_CAPITAL, True, now=1.0)
        self.t.on_key(VK_CAPITAL, False, now=1.1)
        self.t.on_key(0x41, True, now=1.2)
        self.t.on_key(VK_CAPITAL, True, now=1.3)
        self.assertIsNone(self.t.on_key(VK_CAPITAL, False, now=1.4)[2])
        self.t.on_key(VK_CAPITAL, True, now=1.5)
        self.assertEqual(self.t.on_key(0x54, True, now=1.6)[1], "kasa+t")
        self.assertIsNone(self.t.on_key(VK_CAPITAL, False, now=1.7)[2])

    def test_caps_lock_sends_a_scan_code_press_and_release(self):
        import ctypes
        from ctypes import wintypes
        from unittest.mock import Mock
        from kasa_sr.platform_win.keyboard_hook import Win32KeyboardHook

        hook = Win32KeyboardHook.__new__(Win32KeyboardHook)
        hook.ctypes, hook.wintypes = ctypes, wintypes
        hook.u32 = Mock()
        hook.u32.MapVirtualKeyW.return_value = 0x3A
        hook.u32.SendInput.return_value = 2
        self.assertTrue(hook.toggle_capslock())
        count, events, size = hook.u32.SendInput.call_args.args
        self.assertEqual(count, 2)
        self.assertEqual(size, ctypes.sizeof(type(events[0])))
        self.assertEqual([(event.event.keyboard.scan, event.event.keyboard.flags) for event in events],
                         [(0x3A, 8), (0x3A, 10)])
        hook.u32.SendInput.return_value = 0
        self.assertFalse(hook.toggle_capslock())

    def test_lock_keys_report_after_release_without_swallowing_windows_events(self):
        from kasa_sr.platform_win.keyboard_hook import VK_NUMLOCK, VK_SCROLL
        tracker = ChordTracker(self.im.is_bound, kasa_vks={VK_INSERT})
        for key in (VK_CAPITAL, VK_NUMLOCK, VK_SCROLL):
            self.assertFalse(tracker.on_key(key, True)[0])
            self.assertEqual(tracker.on_key(key, False), (False, None, f"lock_state:{key}"))
            self.assertEqual(tracker.on_key(key, False, injected=True), (False, None, None))

    def test_keys_from_other_programs_move_the_caret_reading(self):
        """On-screen keyboard, Voice Access, AnyDesk: their arrows are read, never taken as Kasa commands."""
        tracker = ChordTracker(self.im.is_bound, kasa_vks={VK_INSERT}, mode=lambda: "app")
        self.assertEqual(tracker.on_key(0x28, True, injected=True), (False, None, "key:40"))
        self.assertEqual(tracker.on_key(0x24, True, injected=True, injected_mods=frozenset({"Ctrl"})),
                         (False, None, "key:36:ctrl"))
        self.assertEqual(tracker.on_key(0x28, False, injected=True), (False, None, None))  # key up
        self.assertEqual(tracker.on_key(0x41, True, injected=True), (False, None, None))  # letters: no echo
        from kasa_sr.platform_win.keyboard_hook import KASA_KEY_MARK
        self.assertTrue(KASA_KEY_MARK)
        self.assertEqual(tracker.on_key(0x28, True, injected=True, from_kasa=True), (False, None, None))
        self.assertEqual(tracker.on_key(0x28, True, injected=True, injected_mods=frozenset({"Alt"})),
                         (False, None, None))
        browse = ChordTracker(self.im.is_bound, kasa_vks={VK_INSERT}, mode=lambda: "browse")
        self.assertEqual(browse.on_key(0x28, True, injected=True), (False, None, None))

    def test_announces_windows_lock_state(self):
        from unittest.mock import Mock
        from kasa_sr.platform_win.keyboard_hook import VK_NUMLOCK
        from kasa_sr.platform_win.runtime import WindowsRuntime

        runtime = WindowsRuntime.__new__(WindowsRuntime)
        runtime.hook = Mock()
        runtime._stop = Mock()
        runtime._stop.wait.return_value = False
        runtime.say = Mock()
        for key, name in ((VK_CAPITAL, "Caps Lock"), (VK_NUMLOCK, "Num Lock")):
            for is_on, state in ((True, "on"), (False, "off")):
                runtime.hook.lock_key_is_on.return_value = is_on
                runtime._announce_lock_key(key)
                self.assertEqual(runtime.say.call_args.args[0], f"{name} {state}.")

    def test_ordinary_typing_passes_and_ctrl_stops_speech(self):
        self.assertEqual(self.t.on_key(0x41, True, now=0), (False, None, "key:65"))
        self.assertEqual(self.t.on_key(VK_LCONTROL, True, now=0)[2], "stop_speech")
        self.assertEqual(self.t.on_key(0x43, True, now=0), (False, None, None))  # Ctrl+C reaches the app, no echo
        self.assertEqual(self.t.on_key(0x25, True, now=0), (False, None, "key:37:ctrl"))  # Ctrl+Left: word

    def test_shift_tap_pauses_but_shift_letter_does_not(self):
        self.t.on_key(VK_LSHIFT, True, now=0)
        self.assertEqual(self.t.on_key(VK_LSHIFT, False, now=0.1)[2], "pause_resume_speech")
        self.t.on_key(VK_LSHIFT, True, now=1)
        self.t.on_key(0x41, True, now=1.1)
        self.assertIsNone(self.t.on_key(VK_LSHIFT, False, now=1.2)[2])

    def test_pass_through_and_canonical(self):
        self.im.pass_through_next = True
        self.assertFalse(self.t.on_key(0x41, True, now=0)[0])
        self.assertEqual(canonical_gesture("Shift+Kasa+r"), canonical_gesture("Kasa+Shift+R"))


class TestTypingEchoAndVoices(unittest.TestCase):
    def test_character_and_word_echo(self):
        from kasa_sr.core.typing_echo import TypingEcho
        e = TypingEcho()
        self.assertEqual([e.on_char(c).speak for c in "Hi"], ["H", "i"])
        self.assertEqual(e.on_char(" ").speak, "Hi")
        self.assertEqual(e.on_char("o").speak, "o")
        self.assertEqual(e.on_char(",").speak, "o comma")
        e.echo_characters = False
        self.assertIsNone(e.on_char("x").speak)
        self.assertEqual(e.on_char(".").speak, "x")

    def test_backspace_speaks_deleted_char_and_password_never_reveals(self):
        from kasa_sr.core.typing_echo import TypingEcho, VK_BACK
        e = TypingEcho()
        e.on_char("a"); e.on_char("b")
        self.assertEqual(e.on_nav(VK_BACK).speak, "b")
        # Hidden fields say "star" (as NVDA does) so you know a key landed, but never the character itself.
        self.assertEqual(e.on_char("s", protected=True).speak, "star")
        self.assertEqual(e.on_nav(VK_BACK, protected=True).speak, "star deleted")

    def test_caret_units_for_navigation(self):
        from kasa_sr.core.typing_echo import (TypingEcho, UNIT_CHARACTER, UNIT_LINE, UNIT_WORD,
                                                  VK_DOWN, VK_LEFT, VK_RETURN, speakable_text)
        e = TypingEcho()
        self.assertEqual(e.on_nav(VK_LEFT).caret_unit, UNIT_CHARACTER)
        self.assertEqual(e.on_nav(VK_LEFT, ctrl=True).caret_unit, UNIT_WORD)
        self.assertEqual(e.on_nav(VK_DOWN).caret_unit, UNIT_LINE)
        self.assertIsNone(e.on_nav(VK_DOWN, editable=False).caret_unit)
        e.on_char("o"); e.on_char("k")
        self.assertEqual(e.on_nav(VK_RETURN).speak, "ok")
        self.assertEqual(speakable_text("\r"), "blank")
        self.assertEqual(speakable_text(" "), "space")
        self.assertEqual(speakable_text("Hello world\r"), "Hello world")

    def test_slots_skip_uninstalled_voices_and_system_voice_picker(self):
        e = SpeechEngine()
        e.worker = type("W", (), {"voice_names": ["Microsoft David Desktop", "Microsoft Zira Desktop",
                                                  "Microsoft Mark"], "select_voice": lambda self, h: None})()
        seen = {e.cycle_preset() for _ in range(12)}
        self.assertTrue(any("Mensah" in s for s in seen))
        self.assertFalse(any("George" in s or "Hazel" in s for s in seen))  # not installed here
        self.assertIn("Voice 1 of 3", e.cycle_system_voice())
        self.assertIn("Voice 2 of 3", e.cycle_system_voice())
        self.assertEqual(e.system_voice_override, "Microsoft Zira Desktop")

    def test_rate_moves_one_sapi_step(self):
        e = SpeechEngine()
        base = e._effective_rate()
        e.adjust_rate(+1)
        self.assertEqual(e._effective_rate(), base + 1)
        for _ in range(30):
            msg = e.adjust_rate(+1)
        self.assertIn("Maximum", msg)
        self.assertEqual(e._effective_rate(), 10)


class TestUIANormalisation(unittest.TestCase):
    def test_role_tables_fixed(self):
        a = WindowsAccessibilityAdapter()
        self.assertEqual(a.normalize_from_raw({"control_type_id": 50037}).role, Role.UNKNOWN)  # TitleBar
        self.assertEqual(a.normalize_from_raw({"control_type_id": 50019}).role, Role.TAB)
        self.assertEqual(a.normalize_from_raw({"control_type_id": 50018}).role, Role.TAB_LIST)
        self.assertEqual(a.normalize_from_raw({"control_type_id": 50032, "is_dialog": True}).role, Role.DIALOG)
        from kasa_sr.core.models import SemanticOrigin
        self.assertEqual(a.normalize_from_raw({"msaa_role_id": 0x29}, SemanticOrigin.MSAA).role, Role.TEXT)
        self.assertEqual(a.normalize_from_raw({"msaa_role_id": 0x19}, SemanticOrigin.MSAA).role, Role.HEADER)
        pw = a.normalize_from_raw({"control_type_id": 50004, "is_password": True, "name": "PIN"})
        self.assertEqual(pw.role, Role.PASSWORD_EDIT)
        self.assertIn("[Protected]", pw.to_summary())


class TestWorkplaceFeatures(unittest.TestCase):
    def test_number_words_and_amount_warnings(self):
        self.assertEqual(number_to_words(1250), "one thousand, two hundred and fifty")
        r = verify_amount("GH₵ 1,250.50")
        self.assertIn("fifty pesewas", r.words)
        self.assertFalse(r.warnings)
        self.assertIn("unusual digit grouping, check the commas", verify_amount("1,25,000").warnings)
        self.assertIn("more than one decimal point", verify_amount("12.5.0").warnings)
        self.assertIn("leading zero", verify_amount("007").warnings)

    def test_barrier_log_round_trip_and_privacy(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "barriers.csv"
            log = BarrierLog(path)
            pw = AccessibleNode("p", "Customer PIN 4421", Role.PASSWORD_EDIT, "CoreBank", is_protected=True)
            e = log.log(pw, sighted_help=True)
            self.assertNotIn("4421", e.step_reached)
            self.assertEqual(e.result, "Fail")
            log.log(AccessibleNode("b", "", Role.BUTTON, "HRPortal"), sighted_help=False)
            reloaded = BarrierLog(path)
            self.assertEqual(len(reloaded.entries), 2)
            self.assertIn("| Sighted help |", reloaded.to_markdown_scorecard())
            self.assertIn("1 needed sighted help", reloaded.summary())

    def test_settings_atomic_save_and_migration(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "settings.json"
            p.write_text('{"version": 1, "nvda_key": "insert", "voice_preset": "studio_ama_editorial"}')
            s = load_settings(p)
            self.assertEqual(s.kasa_keys, "insert")
            self.assertEqual(s.voice_preset, "studio_ama_editorial")
            s.punctuation = "all"
            save_settings(s, p)
            self.assertEqual(load_settings(p).punctuation, "all")

    def test_sql_error_located_on_correct_line(self):
        self.assertEqual(locate_sql_error("SELECT a,\n  zz\nFROM t", "no such column: zz")[:2], (2, 3))
        self.assertEqual(locate_sql_error("SELECT 1", "incomplete input")[2], "not reported by engine")

    def test_terminal_carriage_return_progress(self):
        buf = TerminalReviewBuffer(SecurityManager())
        buf.append_output_lines(["Downloading 10%\rDownloading 55%\rDownloading 100%\r\n"])
        self.assertEqual(buf.logical_lines[-1], "Downloading 100%")
        buf.append_output_lines(["\x1b[?1049h"])
        self.assertTrue(buf.alternate_screen_active)


if __name__ == "__main__":
    unittest.main()


class TestRestartSequence(unittest.TestCase):
    def test_restart_plays_exit_waits_plays_start_then_queues_welcome(self):
        from threading import Lock
        from types import SimpleNamespace
        from unittest.mock import Mock, call, patch
        from kasa_sr.platform_win.runtime import WindowsRuntime
        from kasa_sr.speech.speech_engine import SpeechPriority

        owner = Mock()
        runtime = WindowsRuntime.__new__(WindowsRuntime)
        runtime._speech_restart_lock = Lock()
        runtime._stop = owner.stop
        runtime._stop.wait.return_value = False
        runtime._stop.is_set.return_value = False
        runtime.sr = SimpleNamespace(speech=owner.voice, settings=SimpleNamespace(startup_sound=True))
        runtime._ready_on_time = Mock()
        runtime.log = Mock()
        with patch("kasa_sr.speech.earcons.play", owner.play):
            runtime._restart_speech()
        self.assertEqual(owner.mock_calls, [
            call.voice.stop(clear_pending=True), call.play("exit", wait=True), call.stop.wait(2.0),
            call.play("start", wait=True), call.stop.is_set(), call.voice.restart_speech(),
            call.voice.speak("Loading Kasa Screen Reader, please wait.", priority=SpeechPriority.URGENT_ALERT),
            call.voice.speak("Welcome back. Kasa is ready.", priority=SpeechPriority.URGENT_ALERT, defer_if_busy=True),
        ])
