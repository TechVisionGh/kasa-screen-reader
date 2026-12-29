"""15 December: slow app and tab switches while Kasa re-read a 3,500-item page; pages that talk after loading;
WhatsApp stickers in groups not described."""
import threading
import time
import unittest
from unittest.mock import Mock

from kasa_sr.ai.media_focus import unlabelled_media
from kasa_sr.platform_win.runtime import WindowsRuntime


def bare():
    rt = WindowsRuntime.__new__(WindowsRuntime)
    rt.log = Mock()
    return rt


class TestBackgroundRefresh(unittest.TestCase):
    def test_refresh_runs_off_the_reading_thread(self):
        rt = bare()
        rt.buffer, rt.mode, rt._rebuilding = object(), "browse", True
        seen, done = [], threading.Event()

        def rebuild(reader, keep_position):
            seen.append(threading.current_thread().name)
            done.set()
        rt._rebuild = rebuild
        started = time.monotonic()
        rt._start_background_rebuild(object())
        self.assertLess(time.monotonic() - started, 0.1)  # returns at once
        self.assertTrue(done.wait(2))
        self.assertEqual(seen, ["kasa-page-refresh"])
        deadline = time.monotonic() + 2
        while rt._rebuilding and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertFalse(rt._rebuilding)

    def test_only_one_refresh_at_a_time(self):
        rt = bare()
        rt._bg_rebuild_running, rt._rebuilding = True, True
        rt._rebuild = Mock()
        rt._start_background_rebuild(object())
        rt._rebuild.assert_not_called()
        self.assertFalse(rt._rebuilding)


class TestPageSettles(unittest.TestCase):
    def test_quiet_after_load_until_a_key(self):
        rt = bare()
        rt._last_key_time = time.monotonic() - 1
        rt._page_loaded_at = time.monotonic()
        self.assertTrue(rt._settling_page())
        rt._last_key_time = time.monotonic() + 0.01
        self.assertFalse(rt._settling_page())

    def test_quiet_ends_after_a_few_seconds(self):
        rt = bare()
        rt._last_key_time = 0.0
        rt._page_loaded_at = time.monotonic() - rt.PAGE_SETTLE_SECONDS - 1
        self.assertFalse(rt._settling_page())


class TestUnlabelledStickers(unittest.TestCase):
    def test_tall_message_with_no_words_is_a_picture(self):
        self.assertEqual(unlabelled_media("WhatsApp.Root", "Kofi Mensah, 11:49 am", (0, 0, 420, 295)),
                         "Sticker or picture")

    def test_text_messages_and_chat_rows_are_left_alone(self):
        self.assertEqual(unlabelled_media("WhatsApp.Root", "Kofi: please send the document tomorrow, 11:49",
                                          (0, 0, 420, 295)), "")
        self.assertEqual(unlabelled_media("WhatsApp.Root", "Kofi, 11:49", (0, 0, 554, 109)), "")
        self.assertEqual(unlabelled_media("chrome", "Kofi, 11:49", (0, 0, 420, 295)), "")


if __name__ == "__main__":
    unittest.main()


class TestKeysWhilePageIsRead(unittest.TestCase):
    def test_keys_go_to_the_page_until_kasa_has_read_it(self):
        from types import SimpleNamespace
        rt = bare()
        rt._keyboard_focus_is_current = lambda: True
        rt.mode, rt.buffer = "browse", None
        self.assertEqual(rt._keyboard_mode(), "app")
        rt.buffer = SimpleNamespace(items=[1])
        self.assertEqual(rt._keyboard_mode(), "browse")


class TestActivateHarder(unittest.TestCase):
    def test_refused_press_falls_back_to_a_click(self):
        from unittest.mock import patch
        from kasa_sr.reading.browse_buffer import BrowseItem
        rt = bare()
        rt.buffer = None
        item = BrowseItem("text", "Open chat", handle=object())
        reader = Mock()
        rt._rect_on_screen = lambda el: (10, 10)
        rt._safe_activation_click = Mock(return_value="clicked")
        with patch.object(time, "sleep"):
            self.assertEqual(rt._activate_harder(reader, item), "clicked")
        rt._safe_activation_click.assert_called_once_with(reader, item.handle, None)

    def test_click_rejects_wrong_hit_target(self):
        from unittest.mock import patch
        from kasa_sr.platform_win import mouse, winevents
        rt = bare()
        rt._rect_on_screen = lambda el: (10, 10)
        target = Mock(CurrentIsOffscreen=False, CurrentIsEnabled=True)
        reader = Mock()
        reader.element_in_window.return_value = True
        reader.same_or_descendant.return_value = False
        with patch.object(winevents, "foreground_window", return_value=1), \
                patch.object(mouse, "pointer_target_is_safe", return_value=True), \
                patch.object(mouse, "click") as click:
            self.assertEqual(rt._safe_activation_click(reader, target), "failed")
            click.assert_not_called()

    def test_click_requires_native_success(self):
        from unittest.mock import patch
        from kasa_sr.platform_win import mouse, winevents
        rt = bare()
        rt._rect_on_screen = lambda el: (10, 10)
        target = Mock(CurrentIsOffscreen=False, CurrentIsEnabled=True)
        reader = Mock()
        reader.element_in_window.return_value = True
        reader.same_or_descendant.return_value = True
        with patch.object(winevents, "foreground_window", return_value=1), \
                patch.object(mouse, "pointer_target_is_safe", return_value=True), \
                patch.object(mouse, "position", return_value=(5, 5)), \
                patch.object(mouse, "move"), patch.object(mouse, "click", return_value=False) as click:
            self.assertEqual(rt._safe_activation_click(reader, target), "failed")
            click.assert_called_once()

    def test_replaced_item_is_pressed_in_a_fresh_copy(self):
        from types import SimpleNamespace
        from kasa_sr.reading.browse_buffer import BrowseItem
        rt = bare()
        old = BrowseItem("button", "Send", handle=object())
        fresh = BrowseItem("button", "Send", handle=object())
        rt._rect_on_screen = lambda el: None if el is old.handle else (5, 5)

        def rebuild(reader, keep_position):
            rt.buffer = SimpleNamespace(current=fresh)
        rt._rebuild = rebuild
        reader = Mock()
        reader.activate.return_value = "invoke"
        self.assertEqual(rt._activate_harder(reader, old), "invoke")
        reader.activate.assert_called_once_with(fresh)


class TestBackspaceByComparing(unittest.TestCase):
    def test_deleted_letters_are_found(self):
        from kasa_sr.platform_win.runtime import deleted_tail
        self.assertEqual(deleted_tail("hello", "hell"), "o")
        self.assertEqual(deleted_tail("x" * 30 + " hello", "y" + "x" * 30 + " hell"), "o")
        self.assertEqual(deleted_tail("hello world", "hello "), "world")
        self.assertEqual(deleted_tail("abc", ""), "abc")
        self.assertEqual(deleted_tail("same", "same"), "")
        self.assertEqual(deleted_tail("abc", None), "")

    def test_unseen_letter_is_said_after_backspace(self):
        from unittest.mock import patch
        rt = bare()
        rt.say = Mock()
        rt._text_before_caret = ("field", "Thank you")
        reader = Mock()
        reader.text_before_caret.return_value = "Thank yo"
        with patch.object(time, "sleep"):
            rt._say_deleted_by_comparing(reader, "field")
        self.assertEqual(rt.say.call_args[0][0], "u")
