"""Fixes from the two December reports: formatting on request, dropping the chat you left."""
import unittest

from kasa_sr.reading.formatting import describe


class TestFormatting(unittest.TestCase):
    def test_words(self):
        self.assertEqual(describe(font="Calibri", size=11.0, weight=700, style="Heading 1", align=1),
                         "Heading 1, Calibri, 11 point, bold, centred")
        self.assertEqual(describe(), "No formatting information here.")
        self.assertEqual(describe(weight=400, italic=True, underline=1), "italic, underlined")


class TestDropChat(unittest.TestCase):
    def test_drops_only_that_source(self):
        from kasa_sr.speech.speech_engine import SpeechEngine, SpeechPriority, UtteranceRecord, UtteranceStatus
        eng = SpeechEngine.__new__(SpeechEngine)
        import threading
        from collections import deque
        eng._lock = threading.RLock()
        eng.deferred_queue = deque(maxlen=100)
        eng.current_utterance = None
        mk = lambda i, app: UtteranceRecord(i, "t", "t", SpeechPriority.KEYBOARD_NAV, UtteranceStatus.QUEUED
                                            if hasattr(UtteranceStatus, "QUEUED") else list(UtteranceStatus)[0],
                                            "v", "d", app_name=app)
        eng.deferred_queue.extend([mk(1, "WhatsApp"), mk(2, "WhatsApp.Root"), mk(3, "WhatsApp")])
        self.assertEqual(eng.drop_from("WhatsApp"), 2)
        self.assertEqual([r.app_name for r in eng.deferred_queue], ["WhatsApp.Root"])


if __name__ == "__main__":
    unittest.main()


class TestListItemWords(unittest.TestCase):
    def test_desktop_icon_has_no_grid_or_half_check(self):
        from kasa_sr.core.models import AccessibleNode, Role, State, TableCellInfo
        node = AccessibleNode(runtime_id="1", name="Kasa Screen Reader", role=Role.LIST_ITEM,
                              states=State.SELECTED | State.MIXED)
        try:
            node.table_cell = TableCellInfo(row=1, column=11)
        except TypeError:
            pass
        said = node.to_summary()
        self.assertIn("Kasa Screen Reader", said)
        self.assertNotIn("partially checked", said)
        self.assertNotIn("column", said)
