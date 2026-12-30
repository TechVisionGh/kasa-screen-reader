"""Regression: horizontally aligned web controls are separate arrow-key stops."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from kasa_sr.reading.browse_buffer import (
    BUTTON, CHECKBOX, EDIT, LINK, RADIO, TEXT, BrowseBuffer, BrowseItem, group_lines,
)
from kasa_sr.reading.browse_select import BrowseCaret


def item(kind, name, left=0, width=40, top=20, **kwargs):
    return BrowseItem(kind, name, key=f"{kind}:{name}", rect=(left, top, width, 20), **kwargs)


class SeparateReadingLines(unittest.TestCase):
    def test_social_login_links_are_independent_up_down_and_enter_targets(self):
        items = [item(LINK, name, i * 45) for i, name in enumerate(
            ("Sign in", "Google", "Facebook", "Instagram"))]
        group_lines(items)
        b = BrowseBuffer(items)
        expected = [f"{name} link" for name in ("Sign in", "Google", "Facebook", "Instagram")]
        self.assertEqual(b.say_all_from_here(), expected)
        self.assertEqual(b.top()[1], expected[0])
        self.assertIs(b.line_action_item(), items[0])
        for i in range(1, len(items)):
            self.assertEqual(b.move(1)[1], expected[i])
            self.assertIs(b.line_action_item(), items[i])
            self.assertEqual(b.line_bounds(i), (i, i))
        for i in reversed(range(len(items) - 1)):
            self.assertEqual(b.move(-1)[1], expected[i])
            self.assertIs(b.line_action_item(), items[i])

    def test_in_all_modes_multiple_actions_never_share_a_line(self):
        kinds = (LINK, BUTTON, EDIT, CHECKBOX, RADIO, LINK)
        for mode in ("text", "controls", "off"):
            with self.subTest(mode=mode):
                items = [item(kind, str(i), i * 45) for i, kind in enumerate(kinds)]
                group_lines(items, 0, mode)
                self.assertEqual([it.line for it in items], list(range(1, len(items) + 1)))

    def test_interleaved_prose_cannot_bridge_two_actions(self):
        items = [item(TEXT, "Continue with", 0, 78), item(LINK, "Google", 83),
                 item(TEXT, "or", 128, 12), item(LINK, "Facebook", 145)]
        group_lines(items)
        b = BrowseBuffer(items)
        self.assertEqual(b.line_bounds(0), (0, 2))
        self.assertIs(b.line_action_item(), items[1])
        self.assertEqual(b.move(1)[1], "Facebook link")
        self.assertIs(b.line_action_item(), items[3])

    def test_genuine_inline_link_survives_as_sentence(self):
        items = [item(TEXT, "Read the", 0), item(LINK, "guide", 44),
                 item(TEXT, "for details.", 89, 65)]
        group_lines(items)
        b = BrowseBuffer(items)
        self.assertEqual(b.line_speech(), "Read the guide link for details.")
        self.assertIs(b.line_action_item(), items[1])

    def test_control_label_mode_keeps_unique_target(self):
        items = [item(TEXT, "Email", 0), item(EDIT, "Email address", 45),
                 item(BUTTON, "Continue", 90)]
        group_lines(items, mode="controls")
        b = BrowseBuffer(items)
        self.assertIs(b.line_action_item(), items[1])
        self.assertEqual(b.move(1)[1], "Continue button")
        self.assertIs(b.line_action_item(), items[2])

    def test_clickable_provider_text_and_cell_or_protected_boundaries(self):
        items = [item(TEXT, "Sign in", 0, starts=["clickable"]),
                 item(TEXT, "Google", 45, starts=["clickable"]),
                 item(LINK, "Facebook", 90),
                 item(EDIT, "Password", 135, protected=True, value="private"),
                 item(TEXT, "Cell", 180, cell=(0, 1, 1)), item(TEXT, "Next", 225)]
        group_lines(items, mode="controls")
        self.assertEqual([it.line for it in items], list(range(1, len(items) + 1)))
        b = BrowseBuffer(items)
        self.assertIs(b.line_action_item(), items[0])
        self.assertNotIn("private", " ".join(b.say_all_from_here()))

    def test_large_gaps_coincident_rectangles_and_semantic_blocks_do_not_join(self):
        for second in (item(LINK, "Remote column", 180), item(LINK, "Overlap", 0),
                       item(LINK, "New paragraph", 45, starts=["paragraph"])):
            items = [item(TEXT, "Separate", 0), second]
            group_lines(items)
            self.assertNotEqual(items[0].line, items[1].line)

    def test_copy_and_shift_line_selection_keep_choices_separate(self):
        items = [item(LINK, name, i * 45) for i, name in enumerate(("Google", "Facebook", "Instagram"))]
        group_lines(items)
        b = BrowseBuffer(items)
        caret = BrowseCaret(lambda: [it.speech() for it in b.items], b.line_bounds)
        caret.select_all()
        self.assertEqual(caret.selected_text(), "Google link\nFacebook link\nInstagram link")
        caret.place(0)
        self.assertEqual(caret.line(1, select=True), ("Facebook link", True))
        self.assertEqual(caret.pos, (1, 0))

    def test_browser_adapter_builds_independent_lines_from_cached_uia(self):
        from kasa_sr.platform_win.uia_adapter import UIAReader

        class Element:
            def __init__(self, i, name, ctype, rect):
                self.i = i
                self.props = {30003: ctype, 30005: name, 30001: rect, 30010: True}

            def GetCachedPropertyValue(self, pid):
                return self.props.get(pid)

            def GetRuntimeId(self):
                return [42, self.i]

        items = [Element(i, name, ctype, (i * 46, 30, 40, 20))
                 for i, (name, ctype) in enumerate(
                     (("Sign in", 50005), ("Google", 50005), ("Facebook", 50000),
                      ("Instagram", 50005)))]
        root = SimpleNamespace(CurrentName="Sign in",
                               GetRuntimeId=lambda: [42, 100],
                               GetCurrentPropertyValue=lambda _pid: "https://example.test/login",
                               FindAllBuildCache=lambda *args: SimpleNamespace(
                                   Length=len(items), GetElement=lambda i: items[i]))
        reader = UIAReader.__new__(UIAReader)
        reader._uia = Mock()
        reader.line_length = 100
        with patch.dict("kasa_sr.reading.browse_buffer.SMART_NAV", {"mode": "controls"}):
            b = reader.build_browse_buffer(root)
        self.assertEqual(b.say_all_from_here(), ["Sign in link", "Google link", "Facebook button", "Instagram link"])
        self.assertEqual([x.rect for x in b.items], [e.props[30001] for e in items])
        self.assertEqual([b.line_bounds(i) for i in range(len(items))], [(i, i) for i in range(len(items))])


if __name__ == "__main__":
    unittest.main()
