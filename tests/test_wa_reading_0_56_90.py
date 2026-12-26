"""Second senior review, Batch 2 items 1-3: message identity, reading session mapping, boundary states."""
import unittest

from kasa_sr.apps.wa_reading import (Boundary, MessageSession, boundary_for, boundary_words, find_message,
                                     identity_of, map_position)

LONG = ("Ama: The meeting moved to Friday. Please bring the reports. We start at nine. "
        "Kofi will chair it. Lunch is provided… Read more 10:42")
FULL = ("Ama: The meeting moved to Friday. Please bring the reports. We start at nine. "
        "Kofi will chair it. Lunch is provided by the office. Parking is free. 10:42")


def sentences(text):
    from kasa_sr.reading.reading_tools import sentences as s
    return [p for p in s(text) if p.strip()]


class Identity(unittest.TestCase):
    def test_read_more_keeps_the_identity(self):
        saved = identity_of(LONG, "Team", 3, "rid-1")
        now = identity_of(FULL, "Team", 3, "rid-2")  # WhatsApp rebuilt it: a new runtime id
        self.assertEqual(find_message(saved, [identity_of("Kofi: ok 10:40", "Team", 3), now]), 1)
        self.assertTrue(saved.collapsed)
        self.assertFalse(now.collapsed)

    def test_never_the_first_of_two_equal_matches(self):
        saved = identity_of(LONG, "Team", 3)
        twins = [identity_of(LONG, "Team", 3), identity_of(LONG, "Team", 3)]
        self.assertIsNone(find_message(saved, twins))

    def test_neighbours_tell_twins_apart(self):
        saved = identity_of(LONG, "Team", 3, before_label="Kofi: first 10:30")
        twins = [identity_of(LONG, "Team", 3, before_label="Esi: other 10:20"),
                 identity_of(LONG, "Team", 3, before_label="Kofi: first 10:30")]
        self.assertEqual(find_message(saved, twins), 1)

    def test_other_conversation_or_time_never_matches(self):
        saved = identity_of(LONG, "Team", 3)
        self.assertIsNone(find_message(saved, [identity_of(LONG, "Family", 3)]))
        self.assertIsNone(find_message(saved, [identity_of(LONG, "Team", 4)]))
        self.assertIsNone(find_message(saved, [identity_of(LONG.replace("10:42", "11:05"), "Team", 3)]))


class Mapping(unittest.TestCase):
    def test_continue_after_the_last_heard_sentence(self):
        old = sentences(FULL)
        session = MessageSession(identity_of(FULL, "Team", 3), old, heard=2)
        self.assertEqual(map_position(session, sentences(FULL)), 2)

    def test_mapped_into_the_text_after_read_more(self):
        old = sentences(LONG)
        session = MessageSession(identity_of(LONG, "Team", 3), old, heard=3)
        now = sentences(FULL)
        at = map_position(session, now)
        self.assertEqual(now[at], "Kofi will chair it.")

    def test_cut_sentence_goes_on_after_read_more(self):
        old = sentences(LONG)
        session = MessageSession(identity_of(LONG, "Team", 3), old, heard=len(old))
        now = sentences(FULL)
        self.assertEqual(now[map_position(session, now)], "Parking is free.")

    def test_changed_or_repeated_text_is_unavailable(self):
        session = MessageSession(identity_of(FULL, "Team", 3), sentences(FULL), heard=2)
        self.assertIsNone(map_position(session, ["Something else entirely here.", "And more."]))
        rep = ["Please bring the reports.", "x.", "Please bring the reports.", "y."]
        session = MessageSession(identity_of(FULL, "Team", 3), ["Hi there.", "Please bring the reports."], heard=2)
        self.assertIsNone(map_position(session, rep))

    def test_spoken_prefix_does_not_break_the_first_sentence(self):
        spoken = ["Ama, 10:42, The meeting moved to Friday.", "Please bring the reports.", "We start at nine."]
        session = MessageSession(identity_of(FULL, "Team", 3), spoken, heard=1)
        now = sentences(FULL)
        self.assertEqual(now[map_position(session, now)], "Please bring the reports.")


class Boundaries(unittest.TestCase):
    def test_only_a_verified_edge_is_a_boundary(self):
        for reason in ("expired", "timeout", "too slow", "unreadable", "missing", "too far", "cancelled", ""):
            self.assertEqual(boundary_for(False, reason), Boundary.UNKNOWN, reason)
            self.assertEqual(boundary_words(boundary_for(True, reason)), "")
        self.assertEqual(boundary_words(boundary_for(False, "edge")), "End of messages")
        self.assertEqual(boundary_words(boundary_for(True, "edge")), "Top of loaded messages")

    def test_beginning_of_conversation_needs_evidence(self):
        self.assertEqual(boundary_for(True, "edge"), Boundary.LOADED_TOP)
        self.assertEqual(boundary_for(True, "edge", nothing_older=True), Boundary.CONVERSATION_BEGIN)

    def test_collapsed_message_is_never_complete(self):
        self.assertEqual(boundary_for(False, "edge", within_message=True, collapsed=True), Boundary.UNKNOWN)
        self.assertEqual(boundary_for(False, "edge", within_message=True), Boundary.MESSAGE_END)
        self.assertEqual(boundary_for(True, "edge", within_message=True), Boundary.MESSAGE_BEGIN)
        self.assertEqual(boundary_for(False, "timeout", within_message=True), Boundary.UNKNOWN)


class HelperNeverTakesAFailedCallForAnEdge(unittest.TestCase):
    def test_failed_sibling_call_is_unreadable(self):
        from kasa_sr.platform_win import uia_helper

        class El:
            CurrentControlType = 50026
            CurrentName = "Ama: hello there everyone 10:42"
            CurrentClassName = ""
            CurrentIsKeyboardFocusable = True

            def GetRuntimeId(self):
                return [1, 2]

            def FindFirst(self, *_a):
                return None

            def FindAll(self, *_a):
                class N:
                    Length = 0
                return N()

        class Walker:
            def GetNextSiblingElement(self, _el):
                raise OSError("UIA call failed")

            GetPreviousSiblingElement = GetNextSiblingElement

            def GetParentElement(self, _el):
                return None

        class Uia:
            ControlViewWalker = Walker()

            def CreatePropertyCondition(self, *_a):
                return None

        out = uia_helper.sibling_find(Uia(), El(), False, 1, "", lambda c, r, n: True, 1e18, lambda: False)
        self.assertIsNotNone(out)
        self.assertFalse(out["found"])
        self.assertNotEqual(out["reason"], "edge")


if __name__ == "__main__":
    unittest.main()
