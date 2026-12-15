"""Keyboard profiles stage 3: the JAWS and NVDA commands Kasa could not do before, now working."""
import unittest

from kasa_sr.core.keyboard_profiles import QUICK_NAV_CHANGES, ROWS
from kasa_sr.platform_win.keyboard_hook import ChordTracker, VK_INSERT
from kasa_sr.reading import browse_buffer
from kasa_sr.reading.browse_buffer import BrowseBuffer, BrowseItem
from kasa_sr.speech.speech_engine import SpeechEngine, SpeechPriority, UtteranceStatus


def page():
    items = [
        BrowseItem("link", "Home"), BrowseItem("link", "News", states=["visited"]), BrowseItem("link", "Shop"),
        BrowseItem("heading", "Welcome", level=1),
        BrowseItem("text", "This is the first long paragraph of the page, after the menu.", key="p1"),
        BrowseItem("text", "A quoted line from someone else.", key="q1", starts=["block quote"]),
        BrowseItem("separator"),
        BrowseItem("landmark", "main", level=80002),
        BrowseItem("text", "Story one, a whole article worth reading today.", key="a1", starts=["article"]),
        BrowseItem("heading", "Deep", level=8),
        BrowseItem("edit", "Name"), BrowseItem("checkbox", "Agree", states=["not checked"]),
        BrowseItem("button", "Send"),
    ]
    for n, it in enumerate(items):
        it.line = n
    return BrowseBuffer(items)


class QuickKeys(unittest.TestCase):
    def setUp(self):
        browse_buffer.PROFILE_QUICK_NAV.clear()

    def tearDown(self):
        browse_buffer.PROFILE_QUICK_NAV.clear()

    def test_nvda_letters(self):
        b = page()
        self.assertEqual(b.quick_nav("v")[0].name, "News")       # visited link
        self.assertEqual(b.quick_nav("u")[0].name, "Shop")       # unvisited link
        b.index = 0
        self.assertIn("first long paragraph", b.quick_nav("n")[1])  # text after the links
        self.assertIn("quoted", b.quick_nav("q")[1])
        self.assertEqual(b.quick_nav("s")[1], "separator")
        self.assertEqual(b.quick_nav("8")[0].name, "Deep")       # heading level 8
        b.index = 0
        self.assertIn("first long paragraph", b.quick_nav("p")[1])

    def test_jaws_letters_in_kasa_classic(self):
        browse_buffer.PROFILE_QUICK_NAV.update(QUICK_NAV_CHANGES["classic"])
        b = page()
        self.assertIn("article", b.quick_nav("o")[1])            # article
        b.index = 0
        self.assertEqual(b.quick_nav("q")[0].kind, "landmark")   # main region
        b.index = 0
        self.assertEqual(b.quick_nav("d")[0].kind, "heading")    # different element after the links
        b.index = 0
        self.assertEqual(b.quick_nav("s")[0].name, "News")       # same kind as the link you are on
        self.assertEqual(b.quick_nav("s")[0].name, "Shop")
        self.assertIsNone(b.quick_nav("s")[0])                   # no more links
        self.assertEqual(b.quick_nav("-")[1], "separator")

    def test_first_and_last_form_field(self):
        b = page()
        self.assertEqual(b.jump_to("form field")[0].name, "Name")
        self.assertEqual(b.jump_to("form field", last=True)[0].name, "Send")


def table():
    items = []
    for r in range(3):
        for c in range(3):
            it = BrowseItem("text", f"r{r}c{c}")
            it.cell = (0, r, c)
            items.append(it)
    return BrowseBuffer(items)


class Tables(unittest.TestCase):
    def test_edges(self):
        b = table()
        b.index = 4  # row 1, column 1
        self.assertIn("r1c0", b.cell_edge("first column")[1])
        b.index = 4
        self.assertIn("r1c2", b.cell_edge("last column")[1])
        b.index = 4
        self.assertIn("r0c1", b.cell_edge("first row")[1])
        b.index = 4
        self.assertIn("r2c1", b.cell_edge("last row")[1])

    def test_whole_row_and_column(self):
        b = table()
        b.index = 4
        self.assertEqual(b.row_or_column(False), ["r1c0", "r1c1", "r1c2"])
        self.assertEqual(b.row_or_column(True), ["r0c1", "r1c1", "r2c1"])

    def test_outside_a_table(self):
        self.assertEqual(page().cell_edge("first row")[1], "Not in a table.")


class SpeechModes(unittest.TestCase):
    def test_cycle_and_silence(self):
        sp = SpeechEngine()
        self.assertEqual(sp.cycle_speech_mode(), "on demand")
        self.assertTrue(sp.silenced(SpeechPriority.KEYBOARD_NAV))
        self.assertFalse(sp.silenced(SpeechPriority.DIRECT_REQUEST))
        self.assertEqual(sp.cycle_speech_mode(), "off")
        self.assertTrue(sp.silenced(SpeechPriority.DIRECT_REQUEST))
        rec = sp.speak("hello", priority=SpeechPriority.DIRECT_REQUEST)
        self.assertEqual(rec.status, UtteranceStatus.SILENCED)
        self.assertEqual(sp.cycle_speech_mode(), "talk")
        self.assertFalse(sp.silenced(SpeechPriority.BACKGROUND))

    def test_sleep_mode_is_quiet_but_the_mode_words_are_said(self):
        sp = SpeechEngine()
        sp.asleep = True
        self.assertEqual(sp.speak("focus", priority=SpeechPriority.KEYBOARD_NAV).status, UtteranceStatus.SILENCED)
        self.assertNotEqual(sp.speak("Sleep mode off.", force=True).status, UtteranceStatus.SILENCED)


class HookKeys(unittest.TestCase):
    def test_table_edges_in_browse_mode(self):
        t = ChordTracker(is_bound=lambda g: False, kasa_vks={VK_INSERT}, mode=lambda: "browse")
        t.on_key(0x11, True)
        t.on_key(0x12, True)
        self.assertEqual(t.on_key(0x24, True)[:2], (True, "browse:cell_home"))

    def test_jaws_punctuation_quick_keys_only_when_the_profile_uses_them(self):
        t = ChordTracker(is_bound=lambda g: False, kasa_vks={VK_INSERT}, mode=lambda: "browse")
        browse_buffer.PROFILE_QUICK_NAV.clear()
        self.assertFalse(t.on_key(0xDE, True)[0])  # apostrophe goes to the page in Kasa Standard
        t.on_key(0xDE, False)
        browse_buffer.PROFILE_QUICK_NAV.update(QUICK_NAV_CHANGES["classic"])
        try:
            self.assertEqual(t.on_key(0xDE, True)[:2], (True, "browse:'"))
        finally:
            browse_buffer.PROFILE_QUICK_NAV.clear()


class Coverage(unittest.TestCase):
    def test_most_reference_commands_now_work(self):
        for profile, layout, least in (("classic", "desktop", 90), ("navigator", "desktop", 110),
                                       ("navigator", "laptop", 110)):
            done = sum(1 for r in ROWS if r.profile == profile and r.layout == layout and r.status == "implemented")
            self.assertGreaterEqual(done, least, (profile, layout))


if __name__ == "__main__":
    unittest.main()


class Containers(unittest.TestCase):
    def test_comma_leaves_a_list_and_shift_comma_goes_to_its_start(self):
        items = [BrowseItem("heading", "News", level=2), BrowseItem("list", "3 items"),
                 BrowseItem("list item", "One"), BrowseItem("list item", "Two"), BrowseItem("list item", "Three"),
                 BrowseItem("text", "After the list, some words.")]
        b = BrowseBuffer(items)
        b.index = 3
        item, said = b.quick_nav(",")
        self.assertEqual(item.name, "After the list, some words.")
        self.assertTrue(said.startswith("After the list."))
        b.index = 4
        self.assertEqual(b.quick_nav(",", backwards=True)[0].kind, "list")

    def test_comma_leaves_a_table(self):
        b = table()
        b.items.append(BrowseItem("text", "Below the table"))
        b.items[-1].line = 99
        for n, it in enumerate(b.items[:-1]):
            it.line = n
        b.index = 4
        self.assertEqual(b.quick_nav(",")[0].name, "Below the table")
        b.index = 4
        self.assertEqual(b.quick_nav(",", backwards=True)[0].name, "r0c0")

    def test_not_in_a_container(self):
        self.assertEqual(page().quick_nav(",")[1], "Not in a list or table.")


class Locations(unittest.TestCase):
    def test_line_and_column(self):
        from kasa_sr.platform_win.uia_adapter import line_and_column
        self.assertEqual(line_and_column("first line\r\nsecond li"), "Line 2, column 10")
        self.assertEqual(line_and_column(""), "Line 1, column 1")


class ClipboardPicture(unittest.TestCase):
    def test_a_copied_bitmap_becomes_png(self):
        import struct
        import zlib
        from kasa_sr.core.clipboard_image import dib_to_png
        width, height = 2, 2
        header = struct.pack("<IiiHHIIiiII", 40, width, height, 1, 24, 0, 0, 0, 0, 0, 0)
        # bottom-up rows of BGR pixels, each row padded to 4 bytes: bottom row blue, top row red
        bottom = bytes((255, 0, 0)) * 2 + b"\0\0"
        top = bytes((0, 0, 255)) * 2 + b"\0\0"
        png = dib_to_png(header + bottom + top)
        self.assertTrue(png.startswith(b"\x89PNG"))
        raw = zlib.decompress(png[png.index(b"IDAT") + 4:png.index(b"IEND") - 8])
        self.assertEqual(raw[1:4], bytes((255, 0, 0)))   # top row first: red
        self.assertEqual(raw[8:11], bytes((0, 0, 255)))  # then blue
        self.assertIsNone(dib_to_png(b"short"))
