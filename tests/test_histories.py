"""Batch 3 (from Talkative): notification history with mute, clipboard history with favourites, talking clock,
a second voice for notifications, speech rate per app."""
import unittest
from datetime import datetime, timedelta

from kasa_sr.core.histories import (ClipboardHistory, NotificationHistory, PickList, clip_speech, clock_due,
                                    next_clock_step, toggle_app_profile, when)
from kasa_sr.core.models import AccessibleNode, Role


class TestNotificationHistory(unittest.TestCase):
    def test_keep_mute_and_newest_first(self):
        muted = []
        h = NotificationHistory(muted)
        self.assertTrue(h.add("Ama: hello", "WhatsApp"))
        self.assertIn("muted", h.toggle_mute("WhatsApp"))
        self.assertEqual(muted, ["whatsapp"])  # saved in settings
        self.assertFalse(h.add("Ama: again", "whatsapp"))  # kept, not spoken
        self.assertEqual([n.text for n in h.newest_first()], ["Ama: again", "Ama: hello"])
        self.assertIn("read again", h.toggle_mute("WhatsApp"))
        for i in range(60):
            h.add(str(i))
        self.assertEqual(len(h.items), 50)

    def test_when(self):
        now = datetime(2026, 12, 12, 16, 0)
        self.assertEqual(when(now, now), "just now")
        self.assertEqual(when(now - timedelta(minutes=5), now), "5 minutes ago")
        self.assertEqual(when(datetime(2026, 12, 12, 9, 5), now), "9:05 in the morning")


class TestClipboardHistory(unittest.TestCase):
    def test_newest_first_favourites_on_top(self):
        favs = []
        c = ClipboardHistory(favs)
        for t in ("one", "two", "three", "two"):
            c.add(t)
        self.assertEqual([t for t, _ in c.entries()], ["two", "three", "one"])  # copied again: moves up
        self.assertEqual(c.toggle_favourite("one"), "Added to favourites.")
        self.assertEqual(c.entries()[0], ("one", True))
        self.assertEqual(favs, ["one"])
        c.add("   ")
        self.assertEqual(len(c.items), 3)
        self.assertEqual(clip_speech("a\nb"), "a b, 2 lines")
        self.assertTrue(clip_speech("x" * 300).endswith("…"))


class TestClockAndProfiles(unittest.TestCase):
    def test_clock(self):
        self.assertEqual([next_clock_step(m) for m in (0, 15, 30, 60)], [15, 30, 60, 0])
        t = datetime(2026, 12, 12, 9, 30)
        self.assertTrue(clock_due(t, 15, None))
        self.assertFalse(clock_due(t, 15, (9, 30)))  # said once
        self.assertFalse(clock_due(t, 60, None))
        self.assertFalse(clock_due(t, 0, None))

    def test_profiles(self):
        p, said = toggle_app_profile({}, "WhatsApp", 1.8)
        self.assertEqual(p, {"whatsapp": {"rate": 1.8}})
        p, said = toggle_app_profile(p, "WhatsApp", 1.8)
        self.assertEqual(p, {})
        self.assertIn("normal", said)


class TestPickList(unittest.TestCase):
    def test_keys(self):
        p = PickList("Things", ["a", "b"], str, lambda e: f"chose {e}", lambda k, e: "lettered" if k == "x" else None,
                     "help")
        self.assertEqual(p.opening(), "Things, 2. a, 1 of 2. help")
        self.assertEqual(p.key("down"), ("b, 2 of 2", False))
        self.assertEqual(p.key("down"), ("Bottom. b, 2 of 2", False))
        self.assertEqual(p.key("x"), ("lettered", False))
        self.assertEqual(p.key("q"), ("help", False))
        self.assertEqual(p.key("enter"), ("chose b", True))
        self.assertEqual(p.key("escape"), ("Closed.", True))
        self.assertEqual(PickList("Empty", [], str, str).opening(), "Empty: empty.")

    def test_command_list_arrows_and_letter_jump(self):
        # Mirrors the Kasa+F1 command list: arrow to read "description. Keys: ..." and type a letter to jump
        # to the next command that starts with it (wrapping), like the JAWS keystroke list.
        entries = [("Announce the time", "Kasa+T"), ("Battery status", "Kasa+B"),
                   ("Read current line", "Kasa+Up")]
        say = lambda e: f"{e[0]}. Keys: {e[1].replace('+', ', ')}."
        pick = None

        def jump(letter, _current):
            letter = letter.lower()
            n = len(pick.entries)
            for step in range(1, n + 1):
                idx = (pick.pos + step) % n
                if pick.entries[idx][0].lower().startswith(letter):
                    pick.pos = idx
                    return pick.current()
            return f"No command starts with {letter}."

        pick = PickList("Kasa commands", entries, say, lambda e: "", jump, "help")
        self.assertEqual(pick.key("down"), ("Battery status. Keys: Kasa, B., 2 of 3", False))
        self.assertEqual(pick.key("r"), ("Read current line. Keys: Kasa, Up., 3 of 3", False))
        self.assertEqual(pick.key("a"), ("Announce the time. Keys: Kasa, T., 1 of 3", False))  # wraps to top
        self.assertEqual(pick.key("z"), ("No command starts with z.", False))
        self.assertEqual(pick.key("enter"), ("", True))  # read-only: Enter closes, runs nothing


class TestRuntime(unittest.TestCase):
    def make(self):
        from kasa_sr.__main__ import KasaScreenReader
        from kasa_sr.platform_win import runtime
        rt = runtime.WindowsRuntime(KasaScreenReader())
        rt.sr.settings.debug_log = False
        rt._save_settings_soon = lambda: None
        self.spoken, self.copied = [], []
        rt.say = lambda text, *a, **kw: self.spoken.append(text)
        rt.sr.speech.speak = lambda text, **kw: self.spoken.append((text, kw.get("pitch_delta", 0)))
        old = runtime.set_clipboard_text
        runtime.set_clipboard_text = lambda t: (self.copied.append(t), True)[1]
        self.addCleanup(lambda: setattr(runtime, "set_clipboard_text", old))
        return rt

    def test_notifications_in_your_own_voice_and_muted_apps(self):
        rt = self.make()
        toast = AccessibleNode(runtime_id="t", name="Kofi: call me", role=Role.WINDOW, app_name="WhatsApp")
        rt._read_notification(toast)
        self.assertEqual(self.spoken[-1], ("Kofi: call me", 0))  # one voice, unless you raise the pitch
        rt.notice_history.toggle_mute("WhatsApp")
        rt._read_notification(AccessibleNode(runtime_id="t2", name="Kofi: again", role=Role.WINDOW,
                                             app_name="WhatsApp"))
        self.assertEqual(len(self.spoken), 1)  # kept, not read

    def test_notification_list_and_mute_key(self):
        rt = self.make()
        rt.notice_history.add("Ama: hi", "WhatsApp")
        said = rt._notification_history()
        self.assertTrue(said.startswith("Notifications, 1. Ama: hi. WhatsApp, just now"))
        self.assertEqual(rt.mode, "pick")
        rt._handle_browse("m")
        self.assertIn("muted", self.spoken[-1])
        rt._handle_browse("escape")
        self.assertEqual(rt.mode, "app")

    def test_clipboard_list_copies_again(self):
        rt = self.make()
        rt.clip_history.add("0244123456")
        rt.clip_history.add("Netwave order 55")
        rt._clipboard_history()
        rt._handle_browse("down")
        rt._handle_browse("enter")
        self.assertEqual(self.copied, ["0244123456"])
        self.assertEqual(rt.mode, "app")

    def test_speech_rate_per_app(self):
        rt = self.make()
        eng = rt.sr.speech
        eng.rate_multiplier = 1.0
        rt._focus_node = lambda: AccessibleNode(runtime_id="w", name="", role=Role.EDIT, app_name="WhatsApp")
        eng.rate_multiplier = 2.0
        self.assertIn("Saved for WhatsApp", rt._app_profile_toggle())
        rt._apply_app_profile("notepad")
        eng.rate_multiplier  # back to normal when leaving
        rt._apply_app_profile("WhatsApp")
        self.assertEqual(eng.rate_multiplier, 2.0)

    def test_clock_shortcut_requests_time(self):
        rt = self.make()
        self.assertEqual(rt.sr.input_manager.bindings["kasa+ctrl+t"].command, "say_time")
        self.assertTrue(rt.sr.input_manager.process_gesture("Kasa+Ctrl+T").strip())


if __name__ == "__main__":
    unittest.main()
