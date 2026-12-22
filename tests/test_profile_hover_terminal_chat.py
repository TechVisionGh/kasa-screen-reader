import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from kasa_sr.__main__ import KasaScreenReader
from kasa_sr.core.input_manager import InputManager
from kasa_sr.core.models import AccessibleNode, Role
from kasa_sr.platform_win.runtime import WindowsRuntime
from kasa_sr.reading.browse_buffer import BrowseBuffer, BrowseItem


class TestBatch93(unittest.TestCase):
    def setUp(self):
        self.rt = WindowsRuntime(KasaScreenReader())
        self.rt.say = Mock()
        self.rt._key_event_sequence = 0

    def test_classic_hover_binding_both_layouts(self):
        for layout in ("desktop", "laptop"):
            im = InputManager()
            handler = Mock(return_value="")
            im.register_handler("hover_browse_item", handler)
            im.apply_profile("classic", layout)
            im.process_gesture("Kasa+Ctrl+Enter")
            handler.assert_called_once()

    def hover_setup(self):
        doc = SimpleNamespace(CurrentName="Page")
        el = SimpleNamespace(CurrentIsPassword=False, CurrentIsOffscreen=False)
        item = BrowseItem("link", "Menu", key="item", handle=el, starts=["mouse over"])
        self.rt.mode = "browse"
        self.rt.buffer = BrowseBuffer([item], doc_key="doc|Page")
        self.rt._focus_state = lambda: (False, False)
        self.rt._browser_transition_active = lambda: False
        reader = Mock()
        reader.web_document_for_focus.return_value = (doc, el)
        reader.runtime_key.side_effect = lambda obj: "doc" if obj is doc else "item" if obj is el else "other"
        reader.rect_of.return_value = (0, 0, 20, 20)
        reader.element_at_point.return_value = el
        return item, reader

    def test_hover_moves_without_click(self):
        item, reader = self.hover_setup()
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10), \
             patch("kasa_sr.platform_win.mouse.pointer_target_is_safe", return_value=True), \
             patch("kasa_sr.platform_win.mouse.move", return_value=True) as move, \
             patch("kasa_sr.platform_win.mouse.click") as click:
            self.rt._hover_browse_now(reader, self.rt.buffer, item, 10, self.rt._key_event_sequence)
        move.assert_called_once_with(10, 10)
        click.assert_not_called()

    def test_hover_rejects_wrong_document_or_new_key(self):
        item, reader = self.hover_setup()
        seq = self.rt._key_event_sequence
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10), \
             patch("kasa_sr.platform_win.mouse.pointer_target_is_safe", return_value=True), \
             patch("kasa_sr.platform_win.mouse.move") as move:
            self.rt.buffer.doc_key = "different"
            self.rt._hover_browse_now(reader, self.rt.buffer, item, 10, seq)
            self.rt.buffer.doc_key = "doc|Page"
            self.rt._key_event_sequence += 1
            self.rt._hover_browse_now(reader, self.rt.buffer, item, 10, seq)
        move.assert_not_called()

    def test_whatsapp_same_window_chat_change_cancels_close(self):
        self.rt.hook = Mock()
        self.rt.hook.u32.GetAsyncKeyState.return_value = 0
        self.rt.chat = Mock(pane_key="old", title="Old chat")
        self.rt._focus_node = Mock(return_value=AccessibleNode("msg", "hi", Role.LIST_ITEM,
                                        "WhatsApp", class_name="focusable-list-item"))
        context = self.rt._wa_close_context()
        self.rt.chat.title = "New chat"
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10):
            self.rt._wa_close_chat(10, requested_context=context)
        self.rt.hook.send_key.assert_not_called()
        self.rt.chat.invalidate.assert_not_called()

    def test_terminal_discards_output_after_focus_change(self):
        self.rt.sr.speech = Mock()
        self.rt.sr.terminal = Mock()
        self.rt._focus_state = lambda: (False, False)
        self.rt._focused_hwnd = 10
        self.rt._terminal_lines = ["previous"]
        reader = Mock(focus_event_count=1)
        reader.visible_text.return_value = "previous\nnew output"
        def caret(*args):
            reader.focus_event_count = 2
            return ""
        reader.read_caret.side_effect = caret
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10):
            self.rt._check_terminal(reader)
            self.assertIsNone(self.rt._terminal_lines)
            self.rt._check_terminal(reader)
        self.assertEqual(self.rt._terminal_lines, ["previous", "new output"])
        self.rt.sr.terminal.append_output_lines.assert_not_called()
        self.rt.sr.speech.speak.assert_not_called()


if __name__ == "__main__":
    unittest.main()
