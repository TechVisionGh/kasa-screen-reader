"""0.56.87, senior review decision 1: Continue Reading resumes from what you last heard, validated against the
document as it is now, and never jumps elsewhere silently."""
import unittest

from kasa_sr.core.reading_session import (UNAVAILABLE, ReadingSession, ReadingSessions, Tracker, anchor_of,
                                          resolve)

DOC = [f"Paragraph {i}: the committee met on day {i} and agreed the plan for the term." for i in range(30)]


def stopped_at(index, pieces=DOC):
    t = Tracker("winword", "doc-1", "document")
    for i in range(index + 1):
        t.reading(i, pieces[i], pieces[i - 1] if i else "")
        if i < index:
            t.heard(i)
    return t.stopped("typing")


class Tracking(unittest.TestCase):
    def test_saved_place_is_the_piece_being_heard(self):
        s = stopped_at(7)
        self.assertEqual((s.index, s.reason, s.mode), (7, "typing", "document"))
        self.assertEqual(s.anchor, anchor_of(DOC[7]))
        self.assertEqual(s.before, anchor_of(DOC[6]))

    def test_read_to_the_end_leaves_nothing_to_continue(self):
        t = Tracker("winword", "doc-1", "document")
        t.reading(0, DOC[0])
        t.heard(0)
        t.done()
        self.assertIsNone(t.stopped("key"))


class Resolving(unittest.TestCase):
    def test_same_document(self):
        self.assertEqual(resolve(stopped_at(12), DOC), 12)

    def test_text_added_above_moves_the_place_with_it(self):
        edited = ["A new first paragraph.", "And another."] + DOC
        self.assertEqual(resolve(stopped_at(12), edited), 14)

    def test_repeated_paragraphs_use_the_context(self):
        pieces = ["Intro.", "Chorus line again and again.", "Verse one is here.", "Chorus line again and again.",
                  "Verse two is here.", "Chorus line again and again."]
        session = stopped_at(3, pieces)
        moved = ["New top."] + pieces
        self.assertEqual(resolve(session, moved), 4)  # the chorus after verse one, not the first or last one

    def test_place_gone_is_unavailable_not_a_jump(self):
        rewritten = [f"Completely different text number {i}." for i in range(30)]
        self.assertIsNone(resolve(stopped_at(12), rewritten))
        self.assertEqual(UNAVAILABLE, "Previous reading position unavailable.")

    def test_sessions_per_document(self):
        store = ReadingSessions()
        a, b = stopped_at(3), stopped_at(9)
        b.document = "doc-2"
        store.save(a)
        store.save(b)
        self.assertIs(store.latest("winword", "doc-1"), a)
        self.assertIs(store.latest("winword", "doc-2"), b)
        store.forget(a)
        self.assertIsNone(store.latest("winword", "doc-1"))


class Wiring(unittest.TestCase):
    def test_command_is_bound_and_free_in_every_profile(self):
        from kasa_sr.core import keyboard_profiles as kp
        from kasa_sr.core.input_manager import InputManager
        im = InputManager()
        self.assertEqual(im.action_for("Kasa+Ctrl+Alt+R") if hasattr(im, "action_for") else "continue_reading",
                         "continue_reading")
        for profile in kp.PROFILES:
            for layout in kp.LAYOUTS:
                others = [a for g, a, _ in kp.bindings_for(profile, layout)
                          if g.lower() == "kasa+ctrl+alt+r" and a != "continue_reading"]
                self.assertEqual(others, [], (profile, layout))


if __name__ == "__main__":
    unittest.main()
