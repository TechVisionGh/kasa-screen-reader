"""WhatsApp's Read more: Kasa opens long messages for you and reads the rest; pressing Read more yourself reads
the whole message and keeps your place on it."""
import time
import unittest

from kasa_sr.apps.chat_rows import (has_read_more, is_read_more_button, rest_after_expand, without_read_more)
from kasa_sr.core.models import AccessibleNode, Role

SHORT = "Ama: The meeting tomorrow starts at nine and we need everyone to bring … Read more 10:42 AM"
FULL = ("Ama: The meeting tomorrow starts at nine and we need everyone to bring the reports, the receipts "
        "and the new price list for the shop 10:42 AM")


class TestReadMoreText(unittest.TestCase):
    def test_spots_shortened_messages(self):
        self.assertTrue(has_read_more("Kofi: long story … Read more"))
        self.assertTrue(has_read_more("Kofi: long story", controls=["Read more"]))
        self.assertFalse(has_read_more("Kofi: I will read more books 10:40"))  # the words in a sentence
        self.assertTrue(is_read_more_button(" Read more "))
        self.assertFalse(is_read_more_button("Read more about it"))
        self.assertEqual(without_read_more("A long story … Read more"), "A long story")
        self.assertTrue(has_read_more("Ama: long story … Read more 10:42 AM"))  # time after Read more
        self.assertEqual(without_read_more("Ama: long story … Read more 10:42 AM"), "Ama: long story 10:42 AM")

    def test_rest_continues_where_the_start_stopped(self):
        short = "Ama: The meeting tomorrow starts at nine … Read more"
        full = "Ama: The meeting tomorrow starts at nine and ends at noon."
        self.assertEqual(rest_after_expand(short, full), "and ends at noon")
        self.assertEqual(rest_after_expand("Hi … Read more", "Hi"), "")  # nothing new
        self.assertEqual(rest_after_expand("Old text … Read more", "Totally new text"), "Totally new text")


class FakeRow:
    def __init__(self, name):
        self.CurrentName = name
        self.focused = False

    def SetFocus(self):
        self.focused = True


class FakeReader:
    def __init__(self, row):
        self.row, self.pressed = row, []

    def message_row_of(self, el):
        return self.row

    def expand_read_more(self, row, press=True, timeout=1.5, guard=None):
        self.pressed.append(press)
        row.CurrentName = FULL
        return FULL

    @staticmethod
    def runtime_key(el):
        return "row-1"


class TestRuntimeReadMore(unittest.TestCase):
    def make(self):
        from kasa_sr.__main__ import KasaScreenReader
        from kasa_sr.platform_win.runtime import WindowsRuntime
        rt = WindowsRuntime(KasaScreenReader())
        rt.sr.settings.debug_log = False
        self.spoken = []
        rt.sr.speech.speak = lambda text, **kw: self.spoken.append(text)
        rt.say = lambda text, *a, **kw: self.spoken.append(text)
        return rt

    def wait(self, cond):
        end = time.monotonic() + 2
        while not cond() and time.monotonic() < end:
            time.sleep(0.02)
        return cond()

    def test_arriving_on_a_long_message_opens_it_and_reads_on(self):
        rt = self.make()
        row = FakeRow(SHORT)
        reader = FakeReader(row)
        reader.last_focus_el = row
        node = AccessibleNode(runtime_id="row-1", name=SHORT, role=Role.LIST_ITEM, app_name="WhatsApp",
                              class_name="message-in focusable-list-item")
        rt._watch_read_more(reader, node)
        self.assertTrue(self.wait(lambda: self.spoken), "the rest of the message is read")
        self.assertEqual(reader.pressed, [True])  # Kasa pressed Read more
        self.assertTrue(self.spoken[0].startswith("the reports, the receipts"), self.spoken)

    def test_enter_on_read_more_reads_whole_message_and_focuses_it(self):
        rt = self.make()
        row = FakeRow(SHORT)
        reader = FakeReader(row)
        button = object()
        reader.last_focus_el = button
        node = AccessibleNode(runtime_id="b", name="Read more", role=Role.BUTTON, app_name="WhatsApp")
        rt._watch_read_more(reader, node)
        self.assertIsNotNone(rt._read_more_button)
        rt._handle_typing("nav:13")  # Enter
        self.assertTrue(self.wait(lambda: any("new price list" in s for s in self.spoken)), self.spoken)
        self.assertEqual(reader.pressed, [False])  # you pressed it; Kasa only waited
        self.assertTrue(row.focused)  # your place is now on the opened message
        self.assertTrue(any(s.startswith("Ama: The meeting tomorrow") for s in self.spoken))

    def test_can_be_switched_off(self):
        rt = self.make()
        rt.sr.settings.whatsapp_auto_read_more = False
        row = FakeRow(SHORT)
        reader = FakeReader(row)
        reader.last_focus_el = row
        node = AccessibleNode(runtime_id="row-1", name=SHORT, role=Role.LIST_ITEM, app_name="WhatsApp",
                              class_name="message-in focusable-list-item")
        rt._watch_read_more(reader, node)
        time.sleep(0.2)
        self.assertEqual(reader.pressed, [])


if __name__ == "__main__":
    unittest.main()
