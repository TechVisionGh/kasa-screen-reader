"""0.56.83, senior engineering decisions 2 and 3: typing over speech, adaptive notification timing, and key to
sound measured with percentiles."""
import time
import unittest
from unittest.mock import Mock

from kasa_sr.speech import backends
from kasa_sr.speech.speech_engine import SpeechEngine, SpeechPriority as P, UtteranceStatus as S


def engine(quiet=0.15):
    e = SpeechEngine()
    e.worker = Mock()
    e.worker.is_healthy.return_value = True
    e.typing_quiet_s = quiet
    e.AFTER_USER_SPEECH_S = 0.05
    return e


def wait_for(check, timeout=2.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(0.02)
    return False


class TypingOverSpeech(unittest.TestCase):
    def test_urgent_alert_finishes_and_only_the_newest_letter_waits(self):
        e = engine()
        alert = e.speak("Battery critically low", P.URGENT_ALERT)
        for letter in "abc":
            self.assertTrue(e.stop_for_typing())
            e.speak(letter, P.KEYBOARD_NAV, key_feedback=True)
        self.assertIs(e.current_utterance, alert)
        waiting = [r.original_text for r in e.deferred_queue]
        self.assertEqual(waiting, ["c"])  # never seconds behind your typing
        e.worker.cancel.assert_not_called()

    def test_reading_stops_by_default_and_can_be_kept(self):
        e = engine()
        e.speak("A long passage", P.CONTINUOUS_READING)
        self.assertTrue(e.stop_for_typing())
        self.assertIsNone(e.current_utterance)
        e2 = engine()
        e2.typing_over_reading = "keep"
        reading = e2.speak("A long passage", P.CONTINUOUS_READING)
        self.assertFalse(e2.stop_for_typing())  # the letter is not said over it
        self.assertIs(e2.current_utterance, reading)


class NotificationScheduler(unittest.TestCase):
    def test_default_pause_is_800_ms(self):
        self.assertEqual(SpeechEngine().typing_quiet_s, 0.8)

    def test_waits_for_speech_you_asked_for(self):
        e = engine()
        e.AFTER_USER_SPEECH_S = 0.4
        e.stop_for_typing()
        notice = e.speak("Ama: hello", P.DIRECT_REQUEST, hold_while_typing=True)
        e.speak("Documents, list item", P.DIRECT_REQUEST)  # you moved: this is heard first
        time.sleep(0.25)  # typing pause (0.15 s) is over, but not 0.4 s after your own speech
        self.assertIn(notice, e._typing_held)
        # then it is queued after what is sounding, never cutting it off
        self.assertTrue(wait_for(lambda: notice in e.deferred_queue))

    def test_three_notices_become_one_summary(self):
        e = engine()
        e.stop_for_typing()
        for text in ("Ama: hi", "Kofi: are you there", "Esi: call me"):
            e.speak(text, P.DIRECT_REQUEST, hold_while_typing=True)
        self.assertTrue(wait_for(lambda: e.current_utterance is not None))
        said = e.current_utterance.original_text
        self.assertTrue(said.startswith("Three new notifications. Latest: Esi: call me."), said)
        self.assertIn("Kasa plus Shift plus N", said)

    def test_summarize_setting_starts_at_two(self):
        e = engine()
        e.summarize_at = 2
        e.stop_for_typing()
        e.speak("Ama: hi", P.DIRECT_REQUEST, hold_while_typing=True)
        e.speak("Kofi: hello", P.DIRECT_REQUEST, hold_while_typing=True)
        self.assertTrue(wait_for(lambda: e.current_utterance is not None))
        self.assertTrue(e.current_utterance.original_text.startswith("Two new notifications"))

    def test_old_notice_is_left_to_the_history(self):
        e = engine()
        e.stop_for_typing()
        notice = e.speak("Old news", P.DIRECT_REQUEST, hold_while_typing=True)
        notice.started -= 200  # held for over two minutes
        self.assertTrue(wait_for(lambda: notice.status == S.HELD_FOR_REVIEW))
        self.assertIsNone(e.current_utterance)


class KeyToSound(unittest.TestCase):
    def test_report_has_percentiles_of_key_to_sound(self):
        e = engine()
        lines = []
        e.on_typing_report = lines.append
        for delay in (0.02, 0.03, 0.04):
            key = time.monotonic()
            e.stop_for_typing()
            e.note_key_latency(0.005, key_at=key)
            backends.audio_onset(key + delay)
        self.assertTrue(wait_for(lambda: lines))
        self.assertIn("key to first audio median 30 ms", lines[0])
        self.assertIn("99th", lines[0])
        self.assertIn("(3 measured)", lines[0])


if __name__ == "__main__":
    unittest.main()


class WaitWhileUsingTheComputer(unittest.TestCase):
    """0.56.85 (owner): like NVDA and JAWS, an announcement waits until you stop typing or using the computer."""

    def test_any_key_keeps_announcements_waiting(self):
        e = engine(quiet=0.3)
        e.note_activity()  # an arrow key, not typing
        chat = e.speak("Ama: are you there", P.KEYBOARD_NAV, hold_while_typing=True)
        self.assertIn(chat, e._typing_held)
        for _ in range(3):
            time.sleep(0.15)
            e.note_activity()
        self.assertIn(chat, e._typing_held)
        self.assertTrue(wait_for(lambda: e.current_utterance is chat))

    def test_idle_computer_hears_it_at_once(self):
        e = engine(quiet=0.3)
        chat = e.speak("Ama: are you there", P.KEYBOARD_NAV, hold_while_typing=True)
        self.assertIs(e.current_utterance, chat)


class SummariesSayWhere(unittest.TestCase):
    """0.56.87, senior review decision 2: summaries name the source when Kasa knows it, never guess a sender."""

    def summary(self, notices, private=False):
        e = engine()
        e.summary_includes_message = not private
        recs = []
        for text, source, chat in notices:
            r = e.speak(text, P.DIRECT_REQUEST, hold_while_typing=False)
            r.notice_source, r.conversation = source, chat
            recs.append(r)
        return e.notice_summary(recs)

    def test_one_chat(self):
        s = self.summary([("Ama: hi", "whatsapp", "Kasa Testing")] * 3)
        self.assertTrue(s.startswith("Three new messages in Kasa Testing. Latest: Ama: hi."), s)

    def test_several_chats(self):
        s = self.summary([("a", "whatsapp", "Ama"), ("b", "whatsapp", "Kofi"), ("c", "whatsapp", "Ama"),
                          ("d", "whatsapp", "Esi"), ("e", "whatsapp", "Kofi")])
        self.assertTrue(s.startswith("Five new messages from three conversations."), s)

    def test_mixed_sources(self):
        s = self.summary([("a", "whatsapp", "Ama"), ("b", "whatsapp", "Ama"), ("Battery low", "notification", "")])
        self.assertTrue(s.startswith("Two WhatsApp messages and one other notification."), s)

    def test_private_summary_has_no_message_words(self):
        s = self.summary([("Ama: my PIN is 1234", "whatsapp", "Ama")] * 2, private=True)
        self.assertNotIn("1234", s)


class NoticeRules(unittest.TestCase):
    def test_cut_off_twice_is_not_restarted_again(self):
        e = engine()
        notice = e.speak("Kofi: meeting moved", P.DIRECT_REQUEST, hold_while_typing=True)
        e.stop_for_typing()  # first cut: held again, said whole later
        self.assertIn(notice, e._typing_held)
        e._typing_held.clear()
        e._start_record(notice)
        e.stop_for_typing()  # second cut: left to the history
        self.assertEqual(notice.status, S.HELD_FOR_REVIEW)
        self.assertNotIn(notice, e._typing_held)

    def test_say_all_is_not_interrupted(self):
        e = engine()
        e.stop_for_typing()
        notice = e.speak("Ama: hi", P.DIRECT_REQUEST, hold_while_typing=True)
        e.reading_session_active = True
        time.sleep(0.5)
        self.assertIn(notice, e._typing_held)
        e.reading_session_active = False
        self.assertTrue(wait_for(lambda: e.current_utterance is notice, timeout=3))

    def test_stop_speech_silences_waiting_notices(self):
        e = engine()
        e.stop_for_typing()
        notice = e.speak("Urgent: server down", P.URGENT_ALERT, hold_while_typing=True)
        e.stop(clear_pending=True)
        self.assertEqual(notice.status, S.HELD_FOR_REVIEW)
        self.assertEqual(e._typing_held, [])


class NavigationReport(unittest.TestCase):
    """0.56.89 (directive section 12): navigation speech and speech stopping are measured, like typing."""

    def test_navigation_and_stop_times(self):
        e = engine()
        e.NAV_REPORT_EVERY = 3
        lines = []
        e.on_navigation_report = lines.append
        for delay in (0.04, 0.05, 0.06):
            key = time.perf_counter()
            e.note_nav_key(key)
            backends.cancel_done(0.012)
            backends.audio_onset(key + delay)
        self.assertEqual(len(lines), 1)
        self.assertIn("navigation report: 3 keys, key to first audio median 50 ms", lines[0])
        self.assertIn("speech stopped median 12 ms", lines[0])

    def test_typing_is_not_counted_as_navigation(self):
        e = engine()
        e.NAV_REPORT_EVERY = 1
        lines = []
        e.on_navigation_report = lines.append
        key = time.perf_counter()
        e.note_key_latency(0.001, key_at=key)
        backends.audio_onset(key + 0.02)
        self.assertEqual(lines, [])
