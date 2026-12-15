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


class TestFocusAndCaret(unittest.TestCase):
    def test_cached_event_expires_when_foreground_window_changes(self):
        from time import monotonic
        from types import SimpleNamespace
        from unittest.mock import patch
        from kasa_sr.platform_win.uia_adapter import UIAReader

        reader = UIAReader.__new__(UIAReader)
        reader._event_el = object()
        reader._event_time = monotonic()
        reader._event_hwnd = 10
        current = object()
        reader._uia = SimpleNamespace(GetFocusedElement=lambda: current)
        reader._is_host = lambda element: False

        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=10):
            self.assertIs(reader.focused_element(), reader._event_el)
        with patch("kasa_sr.platform_win.winevents.foreground_window", return_value=20):
            self.assertIs(reader.focused_element(), current)
            self.assertIsNone(reader._event_el)

    def test_protected_caret_clears_previous_picture_results(self):
        from types import SimpleNamespace
        from kasa_sr.core.typing_echo import UNIT_LINE
        from kasa_sr.platform_win.uia_adapter import UIAReader

        reader = UIAReader.__new__(UIAReader)
        reader.last_caret_pictures = [("previous picture", (0, 0, 10, 10))]
        reader.focused_element = lambda: SimpleNamespace(CurrentIsPassword=True)
        self.assertIsNone(reader.read_caret(UNIT_LINE))
        self.assertEqual(reader.last_caret_pictures, [])

    def test_browse_buffer_reads_blank_lines_and_distinct_short_text(self):
        from types import SimpleNamespace
        from kasa_sr.platform_win.uia_adapter import UIAReader

        reader = UIAReader.__new__(UIAReader)
        reader._uia = SimpleNamespace(
            CreateCacheRequest=lambda: SimpleNamespace(AddProperty=lambda prop: None),
            ContentViewCondition=object(),
        )
        def element(index, control_type, name):
            props = {reader._P_TYPE: control_type, reader._P_NAME: name}
            return SimpleNamespace(GetRuntimeId=lambda: (index,), GetCachedPropertyValue=props.get)

        elements = [element(1, 50005, "View reports"), element(2, 50020, "View reports"),
                    element(3, 50020, "reports"), element(4, 50020, "First\r\n\r\nSecond")]
        doc = SimpleNamespace(
            FindAllBuildCache=lambda *args: SimpleNamespace(Length=len(elements), GetElement=elements.__getitem__),
            GetRuntimeId=lambda: (10,), CurrentName="Test document",
        )
        buffer = reader.build_browse_buffer(doc)
        self.assertEqual([item.speech() for item in buffer.items],
                         ["View reports link", "reports", "First", "blank", "Second"])

    def test_web_controls_use_labels_and_skip_only_graphics_inside_actions(self):
        from types import SimpleNamespace as NS
        from kasa_sr.platform_win.uia_adapter import UIAReader

        reader = UIAReader.__new__(UIAReader)
        parents = {}
        reader._uia = NS(CreateCacheRequest=lambda: NS(AddProperty=lambda prop: None),
                         ContentViewCondition=object(),
                         ControlViewWalker=NS(GetParentElement=lambda node: parents.get(node.GetRuntimeId())))

        def element(index, control_type, name="", extra=None):
            props = {30003: control_type, 30005: name, **(extra or {})}
            return NS(GetRuntimeId=lambda: (index,), GetCachedPropertyValue=props.get,
                      CurrentControlType=control_type)

        copy = element(1, 50000, extra={30013: "Copy"})
        nested = element(2, 50006)
        unnamed = element(3, 50000)
        named_icon = element(4, 50006, "Share")
        standalone = element(5, 50006)
        meaningful = element(6, 50006, "Photo of the venue")
        parents.update({(2,): copy, (4,): unnamed, (6,): copy})
        attached = element(7, 50000, extra={30018: NS(CurrentName="More actions")})
        nodes = [copy, nested, unnamed, named_icon, standalone, meaningful, attached]
        doc = NS(FindAllBuildCache=lambda *args: NS(Length=len(nodes), GetElement=nodes.__getitem__),
                 GetRuntimeId=lambda: (10,), CurrentName="Actions")
        self.assertEqual([item.speech() for item in reader.build_browse_buffer(doc).items],
                         ["Copy button", "Share button", "graphic unlabelled", "graphic Photo of the venue", "More actions button"])

    def test_link_wrapped_around_a_button_is_one_link(self):
        from types import SimpleNamespace as NS
        from kasa_sr.platform_win.uia_adapter import UIAReader

        reader = UIAReader.__new__(UIAReader)
        reader.line_length = 0
        parents = {}
        reader._uia = NS(CreateCacheRequest=lambda: NS(AddProperty=lambda prop: None),
                         ContentViewCondition=object(),
                         ControlViewWalker=NS(GetParentElement=lambda node: parents.get(node.GetRuntimeId())))

        def element(index, control_type, name=""):
            props = {30003: control_type, 30005: name}
            return NS(GetRuntimeId=lambda: (index,), GetCachedPropertyValue=props.get,
                      CurrentControlType=control_type)

        link = element(1, 50005)
        login = element(2, 50000, "Log in")
        signup = element(3, 50000, "Get started")  # a real button, not inside the link
        heading = element(4, 50020, "Buy data at the lowest prices in Ghana")
        heading.GetCachedPropertyValue = {30003: 50020, 30005: heading.GetCachedPropertyValue(30005),
                                          30173: 80051}.get
        styled = element(5, 50020, "lowest prices")
        parents.update({(2,): link})
        nodes = [link, login, signup, heading, styled]
        doc = NS(FindAllBuildCache=lambda *args: NS(Length=len(nodes), GetElement=nodes.__getitem__),
                 GetRuntimeId=lambda: (10,), CurrentName="Netwave")
        items = reader.build_browse_buffer(doc).items
        self.assertEqual([(i.kind, i.name) for i in items], [("link", "Log in"), ("button", "Get started"),
                                                             ("heading", "Buy data at the lowest prices in Ghana")])

    def test_kasa_secret_dialog_masks_typing_before_focus_updates(self):
        from types import SimpleNamespace
        from kasa_sr.core.models import AccessibleNode, Role
        from kasa_sr.platform_win.runtime import WindowsRuntime

        runtime = WindowsRuntime.__new__(WindowsRuntime)
        runtime.sr = SimpleNamespace(security=SimpleNamespace(private_mode=False))
        runtime._loop_state = {"last_node": AccessibleNode("old", "Previous field", Role.EDIT)}
        self.assertEqual(runtime._focus_state(), (False, True))
        runtime._secret_box_open = True
        self.assertEqual(runtime._focus_state(), (True, True))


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
