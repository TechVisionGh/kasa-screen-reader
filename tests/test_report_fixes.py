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


class TestSharedPictureService(unittest.TestCase):
    def router(self, key=None, http=None):
        from kasa_sr.ai.providers import AIRouter

        def no_ollama(url, body, headers, timeout):
            if "11434" in url:
                raise OSError("no ollama")
            return http(url, body, headers, timeout) if http else {"text": "a cat"}
        return AIRouter(key_loader=lambda p: key, http=no_ollama, community_url="https://svc/v1/describe")

    def test_pictures_use_the_shared_service_without_a_key(self):
        from kasa_sr.ai.providers import KasaServiceProvider
        p = self.router().choose("WhatsApp.Root", picture=True)
        self.assertIsInstance(p, KasaServiceProvider)
        self.assertEqual(p.ask("describe", b"\x89PNG"), "a cat")

    def test_never_for_screens_protected_or_private(self):
        r = self.router()
        self.assertIsNone(r.choose("chrome", picture=False))
        self.assertIsNone(r.choose("chrome", protected=True, picture=True))
        self.assertIsNone(r.choose("chrome", private_mode=True, picture=True))

    def test_own_key_wins_and_service_errors_are_spoken(self):
        from kasa_sr.ai.providers import GeminiProvider, KasaServiceProvider
        r = self.router(key="k")
        r.cloud_provider, r.cloud_for_pictures = "gemini", True
        self.assertIsInstance(r.choose("chrome", picture=True), GeminiProvider)
        svc = KasaServiceProvider("https://svc", http=lambda *a: {"error": "The shared picture service is busy today."})
        with self.assertRaises(RuntimeError) as ctx:
            svc.ask("describe", b"x")
        self.assertIn("busy today", str(ctx.exception))
