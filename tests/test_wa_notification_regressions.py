import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from kasa_sr.apps import chat_format as fmt
from kasa_sr.apps.chat_rows import hide_sender_number, row_message
from kasa_sr.apps.chat_tracker import Message, Tracker
from kasa_sr.apps.whatsapp import CachedNode, WhatsAppMonitor, parse_pane


def n(name="", kind=50026, cls="", aid="", children=()):
    return CachedNode(None, name, kind, cls, aid, list(children))


class SenderNames(unittest.TestCase):
    def test_named_contact_with_parenthesised_number(self):
        self.assertEqual(hide_sender_number("Ama Mensah (+233 24 123 4567): hello"),
                         "Ama Mensah: hello")
        self.assertEqual(hide_sender_number("Ama Mensah (+233 24 123 4567): hello", False),
                         "Ama Mensah (+233 24 123 4567): hello")

    def test_sender_metadata_and_message_numbers(self):
        self.assertEqual(fmt.clean_sender("Ama Mensah +233 24 123 4567"), "Ama Mensah")
        self.assertEqual(fmt.clean_sender("+233 24 123 4567"), "+233 24 123 4567")
        self.assertEqual(hide_sender_number("Call +233 24 123 4567 now"), "Call +233 24 123 4567 now")

    def test_media_caption_does_not_repeat_sender_number(self):
        m = Message("m", "Ama Mensah +233 24 123 4567 photo Nice picture 10:15", True,
                    sender="Ama Mensah +233 24 123 4567", media_kind="image")
        self.assertNotIn("+233", fmt.media_announcement(m))


class Delivery(unittest.TestCase):
    def test_pending_rows_wait_for_confirmation_then_speak_once(self):
        t = Tracker()
        base = Message("old", "Earlier", True)
        pending = row_message("new", "You hello 10:15 pending", "message-out")
        sent = row_message("new", "You hello 10:15 sent", "message-out")
        self.assertEqual(pending.delivery_status, "pending")
        self.assertEqual(sent.delivery_status, "sent")
        update = lambda rows: t.update("pane", rows, 1, continuity="chat",
                                       outgoing_announcement=fmt.confirmed_outgoing_announcement)
        update([base])
        update([base, pending])
        self.assertFalse(t.pending)
        update([base, sent])
        self.assertEqual(list(t.pending), ["You sent: hello"])
        t.pending.clear()
        update([base, sent])
        self.assertFalse(t.pending)

    def test_no_confirmation_when_missing_or_failed(self):
        for label in ("You: hello 10:15", "You hello 10:15 failed"):
            self.assertEqual(fmt.confirmed_outgoing_announcement(row_message("x", label, "message-out")), "")

    def test_provider_icon_is_confirmation_not_the_word_in_message(self):
        m = row_message("x", "You: hello 10:15", "message-out", controls=["msg-check"])
        self.assertEqual(fmt.confirmed_outgoing_announcement(m), "You sent: hello")
        m = row_message("y", "You: msg-check 10:15", "message-out", texts=["msg-check"])
        self.assertEqual(fmt.confirmed_outgoing_announcement(m), "")

    def test_rebuilt_pending_row_can_be_confirmed(self):
        t = Tracker()
        old = Message("old", "Old", True)
        pending = row_message("p", "You hello 10:15 pending", "message-out")
        sent = row_message("s", "You hello 10:15 sent", "message-out")
        def update(rows):
            t.update("pane", rows, 1, continuity="chat",
                     outgoing_announcement=fmt.confirmed_outgoing_announcement,
                     recent_outgoing=lambda m: not m.incoming)
        update([old])
        update([old, pending])
        update([sent])
        self.assertEqual(list(t.pending), ["You sent: hello"])


class Activity(unittest.TestCase):
    def test_verified_chat_list_preview_fallback(self):
        pane = n(children=[
            n(children=[n("Other Group, typing…", 50007), n("Ama, recording audio…", 50007)]),
            n(aid="chat-header", children=[n("Ama", 50020)]),
            n(children=[n("Ama: hello 10:15", 50007, "focusable-list-item")]),
            n(children=[n("Type a message", 50004)])
        ])
        self.assertEqual(parse_pane(pane)[1], ("recording", ""))

    def test_rejected_activity_is_retried_while_current(self):
        speak = Mock(side_effect=[False, True])
        m = WhatsAppMonitor(speak, Mock(), Mock(), lambda: "WhatsApp.Root", lambda: False, Mock())
        m.pane_key = "pane"
        st = SimpleNamespace()
        m._process("Ama", ("recording", "Ama"), [], st, False)
        m._process("Ama", ("recording", "Ama"), [], st, False)
        m._process("Ama", ("recording", "Ama"), [], st, False)
        self.assertEqual(speak.call_count, 2)
        speak.assert_called_with("Ama is recording audio.", True)

    def test_runtime_active_gate_reports_rejection_not_success(self):
        from kasa_sr.platform_win.runtime import WindowsRuntime
        rt = WindowsRuntime.__new__(WindowsRuntime)
        rt.sr = SimpleNamespace(settings=SimpleNamespace(notifications_wait_for_typing=True), speech=Mock())
        rt.sr.speech.typing_or_active.return_value = True
        self.assertFalse(rt._chat_speak("Ama is recording audio.", True))
        rt.sr.speech.speak.assert_not_called()
        rt.sr.speech.typing_or_active.return_value = False
        self.assertTrue(rt._chat_speak("Ama is recording audio.", True))
        rt.sr.speech.speak.assert_called_once()
