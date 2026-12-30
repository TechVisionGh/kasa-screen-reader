"""Browse mode W (spelling errors), Z (divisions) and semicolon (mouse over elements), read from the page (0.55.33)."""
import unittest

from kasa_sr.reading.browse_buffer import PROFILE_QUICK_NAV
from test_profile_web_navigation import build


class WebExtras(unittest.TestCase):
    def setUp(self):
        previous = dict(PROFILE_QUICK_NAV)
        self.addCleanup(lambda: (PROFILE_QUICK_NAV.clear(), PROFILE_QUICK_NAV.update(previous)))
        PROFILE_QUICK_NAV.clear()

    def page(self):
        b, _ = build([
            {30003: 50020, 30005: "Start"},
            {30003: 50026, 30005: ""},                                        # a div
            {30003: 50020, 30005: "Inside the division"},
            {30003: 50005, 30005: "Products", 30102: "haspopup=menu"},        # opens a menu
            {30003: 50020, 30005: "recieve", 30102: "invalid=spelling"},      # spelling error
            {30003: 50020, 30005: "they is", 30102: "invalid=grammar"},
        ])
        return b

    def test_spelling_errors(self):
        b = self.page()
        item, words = b.quick_nav("w")
        self.assertEqual(words, "Spelling error. recieve")
        item, words = b.quick_nav("w")
        self.assertEqual(words, "Grammar error. they is")
        self.assertEqual(b.quick_nav("w")[1], "No next spelling error.")

    def test_division_and_mouse_over(self):
        b = self.page()
        item, words = b.quick_nav("z")
        self.assertIn("Inside the division", words)
        item, words = b.quick_nav(";")
        self.assertTrue(words.startswith("Mouse over element. Products"))

    def test_profile_keys(self):
        from kasa_sr.core.keyboard_profiles import QUICK_NAV_CHANGES
        self.assertEqual(QUICK_NAV_CHANGES["navigator"]["w"], ("spelling error", None))
        self.assertEqual(QUICK_NAV_CHANGES["classic"]["z"], ("division", None))
        self.assertEqual(QUICK_NAV_CHANGES["classic"][";"], ("mouse over", None))


if __name__ == "__main__":
    unittest.main()


class SayAllSteering(unittest.TestCase):
    def test_keys_per_profile(self):
        from kasa_sr.core.say_all_keys import skip_action
        self.assertEqual(skip_action("classic", "browse:left"), "back")
        self.assertEqual(skip_action("classic", "browse:up"), "faster")
        self.assertEqual(skip_action("standard", "browse:right"), "forward")
        self.assertIsNone(skip_action("standard", "browse:down"))   # Down still stops and reads the next line
        self.assertIsNone(skip_action("navigator", "browse:left"))  # NVDA: any key stops say all

    def test_paragraph_steps_skip_wrapped_lines(self):
        from kasa_sr.core.say_all_keys import paragraph_step
        from kasa_sr.reading.browse_buffer import BrowseItem
        items = [BrowseItem("text", "One", key="a"), BrowseItem("text", "one more", key="a#1"),
                 BrowseItem("text", "Two", key="b"), BrowseItem("text", "Three", key="c")]
        self.assertEqual(paragraph_step(items, 0, 1), 2)
        self.assertEqual(paragraph_step(items, 3, -1), 2)
        self.assertEqual(paragraph_step(items, 2, -1), 0)
        self.assertEqual(paragraph_step(items, 3, 1), 3)


class ListColumns(unittest.TestCase):
    def test_columns_with_headers(self):
        from kasa_sr.core.list_columns import column_words, pair_columns
        cols = pair_columns([("", "Report.docx"), ("", "12/12/2026"), ("", "")], ["Name", "Date modified", "Size"], "")
        self.assertEqual(column_words(cols, 2), "Date modified: 12/12/2026")
        self.assertEqual(column_words(cols, 3), "Size: blank")
        self.assertEqual(column_words(cols, 5), "No column 5. This list has 3 columns.")
        self.assertEqual(column_words([], 1), "Not in a list with columns.")
        self.assertEqual(pair_columns([], [], "Inbox"), [("", "Inbox")])

    def test_keys_in_every_profile(self):
        from kasa_sr.core.input_manager import InputManager
        from kasa_sr.core.keyboard_profiles import ROWS
        self.assertEqual(InputManager().bindings["kasa+ctrl+0"].command, "list_column_10")
        for profile in ("classic", "navigator"):
            self.assertTrue([r for r in ROWS if r.profile == profile and r.command == "list_column_3"
                             and r.status == "implemented"], profile)


class AppProfiles(unittest.TestCase):
    def test_old_profiles_keep_your_own_extras(self):
        from kasa_sr.core.app_profiles import extras_to_apply
        base = {"volume": 80, "voice": None, "echo_characters": True, "echo_words": False, "audio_ducking_mode": "off"}
        self.assertEqual(extras_to_apply({"rate": 1.2}, base), base)
        self.assertEqual(extras_to_apply({"volume": 40, "audio_ducking_mode": "always"}, base)["volume"], 40)
        self.assertEqual(extras_to_apply(None, base), base)

    def test_key_in_every_profile(self):
        from kasa_sr.core.keyboard_profiles import ROWS
        for profile in ("classic", "navigator"):
            self.assertTrue([r for r in ROWS if r.profile == profile and r.command == "app_profile"
                             and r.status == "implemented"], profile)


class WebTools(unittest.TestCase):
    def test_smart_navigation_modes(self):
        from kasa_sr.reading.browse_buffer import BrowseItem, group_lines
        row = (10, 100, 50, 20)
        items = [BrowseItem("text", "Search", key="a", rect=row), BrowseItem("edit", "", key="b", rect=(70, 100, 90, 20)),
                 BrowseItem("button", "Go", key="c", rect=(170, 100, 30, 20)),
                 BrowseItem("link", "Help", key="d", rect=(210, 100, 30, 20))]
        group_lines(items, 100, "text")
        self.assertEqual([i.line for i in items], [1, 2, 3, 4])
        group_lines(items, 100, "controls")
        self.assertEqual([i.line for i in items], [1, 1, 2, 3])
        group_lines(items[:1] + items[3:], 100, "off")
        self.assertNotEqual(items[0].line, items[3].line)

    def test_drag_point_and_live_words(self):
        from kasa_sr.core.web_tools import LIVE_MODES, item_point
        self.assertEqual(item_point((10, 20, 100, 40)), (60, 40))
        self.assertIsNone(item_point((10, 20, 0, 40)))
        self.assertEqual(LIVE_MODES, ("all", "alerts", "off"))

    def test_keys_in_every_profile(self):
        from kasa_sr.core.input_manager import InputManager
        from kasa_sr.core.keyboard_profiles import ROWS, QUICK_NAV_CHANGES
        standard = {b.command for b in InputManager().bindings.values()}
        for command in ("cycle_live_regions", "cycle_smart_navigation", "drag_and_drop"):
            self.assertIn(command, standard)
            for profile in ("classic", "navigator"):
                self.assertTrue([r for r in ROWS if r.profile == profile and r.command == command
                                 and r.status == "implemented"], (profile, command))
        self.assertEqual(QUICK_NAV_CHANGES["classic"]["f8"], ("select element", None))


class PictureTools(unittest.TestCase):
    def test_rtf_and_picture_types(self):
        from kasa_sr.vision_comm.picture_files import is_picture, rtf_document
        self.assertTrue(is_picture(r"C:\\x\\Photo.JPG"))
        self.assertFalse(is_picture("notes.txt"))
        doc = rtf_document("Receipt", ["Total {5} GH\u20b5", "back\\slash"])
        self.assertTrue(doc.startswith("{\\rtf1"))
        self.assertIn("Total \\{5\\} GH\\u8373?\\par", doc)
        self.assertIn("back\\\\slash", doc)

    def test_picture_and_magnifier_keys_everywhere(self):
        from kasa_sr.core.input_manager import InputManager
        from kasa_sr.core.keyboard_profiles import ROWS
        standard = {b.command for b in InputManager().bindings.values()}
        for command in ("describe_picture_file", "describe_camera_picture", "picture_to_word",
                        "magnifier_toggle", "magnifier_zoom_in", "sync_view_braille_speech"):
            self.assertIn(command, standard)
            for profile in ("classic", "navigator"):
                self.assertTrue([r for r in ROWS if r.profile == profile and r.command == command
                                 and r.status == "implemented"], (profile, command))


class MathSpeech(unittest.TestCase):
    def test_fraction_power_root(self):
        from kasa_sr.core.math_speech import MathNode as M, equation_words
        x2 = M("superscript", children=[M("mi", "x"), M("mn", "2")])
        frac = M("fraction", children=[M("row", children=[M("mi", "a"), M("mo", "+"), M("mn", "1")]), M("mn", "2")])
        root = M("sqrt", children=[M("mn", "9")])
        eq = M("math", children=[x2, M("mo", "="), frac, M("mo", "\u2212"), root])
        self.assertEqual(equation_words(eq),
                         "math, x squared equals fraction, a plus 1 over 2, end fraction minus square root of 9")
        self.assertEqual(equation_words(M("math", children=[M("msub", children=[M("mi", "x"), M("mi", "i")])])),
                         "math, x sub i")


class Braille(unittest.TestCase):
    def test_computer_braille(self):
        from kasa_sr.core.braille_table import CURSOR, char_for_dots, translate
        cells = translate("Ab 1", cursor=1)
        self.assertEqual(cells[0], 0b1000001)            # A: dots 1 and 7
        self.assertEqual(cells[1], 0b11 | CURSOR)        # b with the cursor (dots 7 and 8)
        self.assertEqual(cells[2], 0)
        self.assertEqual(cells[3], 0b10)                 # 1: dot 2
        self.assertEqual(char_for_dots(0b1011), "f")              # dots 1 2 4
        self.assertEqual(char_for_dots(0b11101), "n")    # dots 1 3 4 5
        self.assertEqual(translate("é"), translate("e"))

    def test_view_pans_and_routes(self):
        from kasa_sr.core.braille_view import BrailleView
        v = BrailleView(10)
        v.show("Kasa reads everything you need", cursor=None)
        self.assertEqual(len(v.cells()), 10)
        self.assertIsNone(v.pan(-1))
        self.assertIsNotNone(v.pan(1))
        self.assertEqual(v.route(3), 13)
        v.show("abcdefghijklmnop", cursor=12)
        self.assertEqual(v.offset, 10)


class HidBraille(unittest.TestCase):
    def test_button_map_and_dots(self):
        from kasa_sr.braille_mag.hid_braille import button_map, dots_of
        caps = [(0x41, 0xFA, True, 0x100, 0x100, 10, 49),          # 40 routing keys
                (0x41, 0x01, True, 0x201, 0x208, 50, 57),          # dots 1 to 8
                (0x41, 0x01, False, 0x21A, 0x21A, 58, 58),          # pan left
                (0x09, 0x01, False, 0x01, 0x01, 60, 60)]            # another page: ignored
        m = button_map(caps)
        self.assertEqual(m[10], ("router", 0))
        self.assertEqual(m[49], ("router", 39))
        self.assertEqual(m[52], ("dot3", 0))
        self.assertEqual(m[58], ("panLeft", 0))
        self.assertNotIn(60, m)
        self.assertEqual(dots_of(["dot1", "dot4", "space"]), 0b1001)


class BrailleKeys(unittest.TestCase):
    def test_chords(self):
        from kasa_sr.core.braille_keys import braille_action, word_at
        self.assertEqual(braille_action(["panRight"], []), ("pan", 1))
        self.assertEqual(braille_action([], [5]), ("route", 5))
        self.assertEqual(braille_action(["dot1", "dot2"], []), ("type", "b"))
        self.assertEqual(braille_action(["dot7"], []), ("keys", [0x08]))
        self.assertEqual(braille_action(["space", "dot4"], []), ("keys", [0x28]))
        self.assertEqual(braille_action(["joystickCenter"], []), ("keys", [0x0D]))
        self.assertEqual(word_at("open the door", 6), "the")


class WhatsAppClasslessRows(unittest.TestCase):
    def test_classless_message_row_is_a_message(self):
        from types import SimpleNamespace as NS
        from kasa_sr.core.models import Role
        from kasa_sr.platform_win.runtime import WindowsRuntime
        msg = NS(class_name="", role=Role.REGION, name="Kofi: Are we meeting at the chapel tomorrow? 9:41 AM")
        listing = NS(class_name="", role=Role.REGION, name="a 9:01 AM b 9:02 AM c 9:03 AM d 9:04 AM")
        edit = NS(class_name="", role=Role.EDIT, name="Type a message")
        self.assertTrue(WindowsRuntime._is_wa_message(msg, True))
        self.assertFalse(WindowsRuntime._is_wa_message(msg, False))   # a chat list row: Enter opens the group
        self.assertFalse(WindowsRuntime._is_wa_message(listing, True))
        self.assertFalse(WindowsRuntime._is_wa_message(edit, True))

    def test_conversation_pane(self):
        from kasa_sr.apps.chat_rows import in_conversation_pane
        self.assertFalse(in_conversation_pane(97, 0, 1920))    # chat list (owner's log: left 97)
        self.assertTrue(in_conversation_pane(666, 0, 1920))    # message (owner's log: left 666)
        self.assertFalse(in_conversation_pane(600, 0, 800))    # one pane: unknown, so not
