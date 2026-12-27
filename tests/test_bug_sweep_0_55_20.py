"""Bug sweep 0.55.20: problems found in a member's own Kasa log and in a review of speech, browsers and the
assistant. Each test is one real problem that must stay fixed."""
import threading
import time
import unittest

from kasa_sr.core import browser_tabs
from kasa_sr.speech.assistant_commands import interpret_request


class WhatsAppStartRetry(unittest.TestCase):
    """19 December: at sign in Windows answered the first UI Automation call with "Unspecified error", and
    WhatsApp chat reading stayed off for the whole session."""

    def make(self):
        from kasa_sr.apps.whatsapp import WhatsAppMonitor
        logs = []
        monitor = WhatsAppMonitor(lambda *a: None, logs.append, lambda: None, lambda: "", lambda: False,
                                  lambda *a: None)
        return monitor, logs

    def test_tries_again_until_it_starts(self):
        monitor, logs = self.make()
        answers = iter([False, False, True])
        looped = threading.Event()
        monitor._start_uia = lambda: next(answers)
        monitor._loop = looped.set
        monitor._stop.wait = lambda seconds: False  # no real waiting in the test
        monitor._run()
        self.assertTrue(looped.is_set())

    def test_stopping_kasa_ends_the_retries(self):
        monitor, logs = self.make()
        calls = []
        monitor._start_uia = lambda: calls.append(1) or False
        monitor._loop = lambda: self.fail("must not run without UI Automation")
        monitor._stop.set()
        monitor._run()
        self.assertEqual(len(calls), 1)

    def test_gives_up_after_the_last_retry(self):
        monitor, logs = self.make()
        calls = []
        monitor._start_uia = lambda: calls.append(1) or False
        monitor._loop = lambda: self.fail("must not run without UI Automation")
        monitor._stop.wait = lambda seconds: False
        monitor._run()
        self.assertEqual(len(calls), 7)


class OneListOfBrowsers(unittest.TestCase):
    """Four lists of browsers disagreed: Brave, Opera, Vivaldi and Arc were missing from the focus check."""

    def test_every_list_is_the_shared_one(self):
        from kasa_sr.apps import social
        from kasa_sr.core import terminals
        from kasa_sr.platform_win.uia_adapter import UIAReader
        self.assertIs(social.BROWSERS, browser_tabs.BROWSERS)
        self.assertEqual(set(terminals.HELPER_ENGINES), set(browser_tabs.WEB_ENGINES))
        self.assertEqual(set(UIAReader.WEB_HOST_PROCESSES), set(browser_tabs.WEB_ENGINES))

    def test_common_browsers_are_known(self):
        for exe in ("chrome.exe", "msedge", "Firefox.exe", "brave", "opera", "vivaldi", "arc", "chromium",
                    "librewolf", "waterfox", "floorp", "zen"):
            self.assertTrue(browser_tabs.is_browser(exe), exe)
        self.assertIn("msedgewebview2", browser_tabs.WEB_ENGINES)
        self.assertFalse(browser_tabs.is_browser("msedgewebview2"))
        self.assertFalse(browser_tabs.is_browser("notepad"))

    def test_tab_titles_lose_the_browser_name(self):
        self.assertEqual(browser_tabs.tab_title("Inbox (3) - Gmail - Vivaldi"), "Inbox (3) - Gmail")
        self.assertEqual(browser_tabs.tab_title("News - LibreWolf"), "News")
        self.assertEqual(browser_tabs.tab_title("Calm - Zen"), "Calm - Zen")  # "Zen" alone is a word, not a browser

    def test_firefox_family_private_window(self):
        self.assertEqual(browser_tabs.classify(0x50, {"Ctrl", "Shift"}, "librewolf.exe"),
                         ("new private window", True))


class AssistantHearsEverydayWords(unittest.TestCase):
    def test_pause_is_never_paste(self):
        # Saying "pause" for the music pasted the clipboard into the text box.
        self.assertEqual(interpret_request("pause"), "pc_play_pause")
        self.assertEqual(interpret_request("pause it"), "pc_play_pause")
        self.assertEqual(interpret_request("paste"), "edit_paste")

    def test_short_everyday_requests(self):
        cases = {"play": "pc_play_pause", "turn it up": "pc_volume_up", "turn it down": "pc_volume_down",
                 "refresh": "pc_reload", "minimize": "pc_minimize", "open bluetooth": "pc_bluetooth_settings",
                 "thank you": "cancel", "thanks": "cancel",
                 "open wi-fi settings": "pc_wifi_settings",  # the dash split "wi-fi" so it never matched
                 "send whatsapp message": "whatsapp_voice_send",
                 "send a message on WhatsApp": "whatsapp_voice_send"}
        for said, intent in cases.items():
            self.assertEqual(interpret_request(said), intent, said)

    def test_sending_still_needs_a_clear_request(self):
        for said in ("send", "send it", "send the message", "yes send it", "delete all my files",
                     "open notepad and delete everything"):
            self.assertIsNone(interpret_request(said), said)


class NaturalVoicePause(unittest.TestCase):
    """Shift said "Speech paused" with a natural voice, but the voice kept talking."""

    def speaker(self):
        from kasa_sr.platform_win.wave_out import SilentOut
        from kasa_sr.speech.natural_backend import NaturalSpeaker
        voice = type("Voice", (), {"model": "test", "speaker": 0, "name": "test"})()
        return NaturalSpeaker(voice, output_factory=SilentOut,
                              synthesize=lambda v, text, speed: ([0.0] * 8000, 16000))  # half a second

    def test_pause_holds_and_resume_finishes(self):
        sp = self.speaker()
        sp.speak("One. Two.")
        time.sleep(0.15)
        sp.pause()
        time.sleep(1.3)
        self.assertTrue(sp.busy(), "paused speech must wait, not run out")
        sp.resume()
        deadline = time.monotonic() + 3
        while sp.busy() and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertFalse(sp.busy())

    def test_new_speech_is_not_left_paused(self):
        sp = self.speaker()
        sp.speak("One.")
        time.sleep(0.1)
        sp.pause()
        sp.speak("Two.")
        deadline = time.monotonic() + 3
        while sp.busy() and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertFalse(sp.busy())


class ListeningNeverSticks(unittest.TestCase):
    """Overlapping assistant turns could leave navigation speech silenced until Kasa restarted."""

    def test_overlapping_turns_end_unsilenced(self):
        from kasa_sr.platform_win.runtime import WindowsRuntime
        from kasa_sr.speech.speech_engine import SpeechEngine

        engine = SpeechEngine()
        runtime = WindowsRuntime.__new__(WindowsRuntime)
        runtime.sr = type("SR", (), {"speech": engine})()
        runtime.log = lambda *a: None
        inner_started, release = threading.Event(), threading.Event()

        def slow_listen(prompt, **kwargs):
            inner_started.set()
            release.wait(2)
            return ""

        turn = runtime._assistant_turn_listener(slow_listen)
        quick = runtime._assistant_turn_listener(lambda prompt, **kwargs: "")
        t = threading.Thread(target=turn, args=("first",))
        t.start()
        inner_started.wait(2)
        quick("second")
        self.assertTrue(engine.assistant_listening, "still listening in the first turn")
        release.set()
        t.join(2)
        self.assertFalse(engine.assistant_listening)


class EloquenceStopNeverFails(unittest.TestCase):
    """Control on a helper that had just died raised an error and the whole voice had to restart."""

    def test_cancel_pause_resume_on_a_dead_helper(self):
        from kasa_sr.speech.eloquence import EloquenceBackend

        class DeadProc:
            def poll(self):
                return 1

        import threading
        backend = EloquenceBackend.__new__(EloquenceBackend)
        backend._request_lock = threading.Lock()
        backend._request_id = 0
        backend._request_sink = None
        backend._error = None
        backend._proc = DeadProc()
        backend._speaking = True
        backend.cancel()
        backend.pause()
        backend.resume()
        self.assertFalse(backend._speaking)
        with self.assertRaises(RuntimeError):
            backend.is_speaking()  # a dead helper is a recovery condition, not successful playback

    def test_broken_pipe_is_quiet(self):
        from kasa_sr.speech.eloquence import EloquenceBackend

        class BrokenPipe:
            def write(self, data):
                raise BrokenPipeError()

            def flush(self):
                pass

        class LiveProc:
            stdin = BrokenPipe()

            def poll(self):
                return None

        import threading
        backend = EloquenceBackend.__new__(EloquenceBackend)
        backend._request_lock = threading.Lock()
        backend._request_id = 0
        backend._request_sink = None
        backend._error = None
        backend._proc = LiveProc()
        backend._speaking = True
        backend.cancel()
        self.assertFalse(backend.is_speaking())


if __name__ == "__main__":
    unittest.main()

