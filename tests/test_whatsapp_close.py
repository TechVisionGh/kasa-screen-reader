"""Ctrl+W in WhatsApp: Escape is sent only after Ctrl is released (Ctrl+Escape opens the Start menu), and Kasa
says "Chat closed" only once the chat really closed."""
import ctypes
import time
import unittest

from kasa_sr.apps.whatsapp import WhatsAppMonitor


class FakeUser32:
    def __init__(self, ctrl_held_s, on_escape):
        self.release_at = time.monotonic() + ctrl_held_s
        self.events = []
        self.on_escape = on_escape

    def GetAsyncKeyState(self, vk):
        return 0x8000 if vk == 0x11 and time.monotonic() < self.release_at else 0

    def keybd_event(self, vk, scan, flags, extra):
        ctrl = time.monotonic() < self.release_at
        self.events.append((vk, flags, ctrl))
        if vk == 0x1B and flags == 0:
            self.on_escape()


class TestCloseChat(unittest.TestCase):
    def run_close(self, escapes_needed, ctrl_held_s=0.1):
        state = {"escapes": 0}
        spoken = []
        user32 = FakeUser32(ctrl_held_s, lambda: state.__setitem__("escapes", state["escapes"] + 1))
        had = hasattr(ctypes, "WinDLL")
        old = getattr(ctypes, "WinDLL", None)
        ctypes.WinDLL = lambda name: user32
        try:
            m = WhatsAppMonitor(speak=lambda text, urgent: spoken.append(text), log=lambda s: None,
                                settings=lambda: None, foreground_app=lambda: "WhatsApp",
                                composer_focused=lambda: state["escapes"] < escapes_needed,
                                show_lines=lambda *a: None)
            m._cmd_close_chat()
        finally:
            if had:
                ctypes.WinDLL = old
            else:
                del ctypes.WinDLL
        return user32.events, spoken

    def test_waits_for_ctrl_then_closes(self):
        events, spoken = self.run_close(escapes_needed=2, ctrl_held_s=0.15)
        self.assertTrue(all(not ctrl for vk, flags, ctrl in events), "no Escape while Ctrl is held")
        self.assertEqual(spoken, ["Chat closed."])

    def test_sends_one_more_escape_when_needed(self):
        events, spoken = self.run_close(escapes_needed=3)
        self.assertEqual(sum(1 for vk, f, c in events if vk == 0x1B and f == 0), 3)
        self.assertEqual(spoken, ["Chat closed."])

    def test_says_so_when_it_did_not_close(self):
        events, spoken = self.run_close(escapes_needed=99)
        self.assertEqual(spoken, ["The chat is still open. Press Escape."])


if __name__ == "__main__":
    unittest.main()
