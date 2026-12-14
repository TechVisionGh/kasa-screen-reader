import unittest
from types import SimpleNamespace

from kasa_sr.core.access_recovery import ProfileTarget, apply_label, describe_access, export_profile, import_profile
from kasa_sr.core.models import AccessibleNode, Role, SemanticOrigin
from kasa_sr.core.security import SecurityManager
from kasa_sr.enterprise.terminal_ide import BlockKind, TerminalReviewBuffer
from kasa_sr.vision_comm.pdf_ocr import embedded_page_lines


class TestAccessRecovery(unittest.TestCase):
    def test_label_resolves_after_restart_only_on_matching_screen(self):
        source = AccessibleNode("old", "", Role.BUTTON, "School", "Admissions", automation_id="save")
        target = ProfileTarget.from_node(source)
        profiles = {target.screen: {"labels": {target.control: "Save admission"}}}
        refocused = AccessibleNode("new", "", Role.BUTTON, "SCHOOL", "Admissions", automation_id="save")
        self.assertTrue(apply_label(refocused, profiles, {}))
        self.assertEqual(refocused.get_property_origin("name"), SemanticOrigin.USER_PROFILE)
        refocused.window_title = "Fees"
        self.assertFalse(apply_label(refocused, profiles, {}))
        profiles[target.screen]["disabled"] = True
        self.assertFalse(apply_label(source, profiles, {}))

    def test_profiles_are_declarative_and_refuse_cross_screen_imports(self):
        node = AccessibleNode("old", "", Role.BUTTON, "School", "Admissions", automation_id="save")
        target = ProfileTarget.from_node(node)
        labels = {target.control: "Save"}
        shared = export_profile(target, labels)
        self.assertEqual(import_profile(shared, target), labels)
        node.window_title = "Fees"
        with self.assertRaisesRegex(ValueError, "different screen"):
            import_profile(shared, ProfileTarget.from_node(node))
        with self.assertRaises(ValueError):
            import_profile(export_profile(target, {"run executable": "Save"}), target)

    def test_protected_field_has_no_profile_or_spoken_value(self):
        node = AccessibleNode("1", "secret", Role.PASSWORD_EDIT, "School", "Admissions",
                              automation_id="password", value="secret")
        self.assertIsNone(ProfileTarget.from_node(node))
        self.assertNotIn("secret", describe_access(node))
        self.assertFalse(apply_label(node, {}, {"School": {node.label_key(): "secret"}}))

    def test_terminal_error_and_prompt_results_keep_source_line_numbers(self):
        buffer = TerminalReviewBuffer(SecurityManager())
        buffer.append_output_lines(["PS C:\\Work> run", "loading", "Error: missing file"])
        self.assertEqual(buffer.review_blocks(BlockKind.ERROR), [(3, "Error: missing file")])
        self.assertEqual(buffer.review_blocks(BlockKind.PROMPT), [(1, "PS C:\\Work> run")])

    def test_text_layer_used_only_on_text_only_pages_with_usable_text(self):
        page = SimpleNamespace(images=[], extract_text=lambda: "Title\n\nBody")
        self.assertEqual(embedded_page_lines(page), ["Title", "", "Body"])
        page.images = ["scan.png"]
        self.assertEqual(embedded_page_lines(page), [])
        page.images = []
        page.extract_text = lambda: "\ufffd"
        self.assertEqual(embedded_page_lines(page), [])

    def test_live_region_from_previous_browser_document_is_discarded(self):
        import time
        from collections import deque
        from unittest.mock import Mock
        from kasa_sr.platform_win.runtime import WindowsRuntime

        runtime = WindowsRuntime.__new__(WindowsRuntime)
        runtime._live_document = "current"
        runtime._live_events = deque([(0, "old message", False, "old", time.monotonic()),
                                     (0, "current message", False, "current", time.monotonic())])
        runtime._focus_state = Mock(return_value=(False, False))
        speech = Mock()
        runtime.sr = SimpleNamespace(speech=speech)
        reader = SimpleNamespace(live_document_key=lambda src: src, runtime_key=lambda src: src)
        runtime._drain_live_regions(reader)
        speech.speak.assert_called_once()
        self.assertEqual(speech.speak.call_args.args[0], "current message")
        runtime._set_live_document("another")
        speech.drop_from.assert_called_once_with("Browser live region: current")

    def test_fallback_speech_does_not_overwrite_preferred_synthesizer(self):
        from types import SimpleNamespace
        from kasa_sr.__main__ import KasaScreenReader

        reader = KasaScreenReader()
        reader.settings.speech_driver = "eloquence"
        reader.settings.system_voice = "Reed"
        reader.speech.worker = SimpleNamespace(backend_name="sapi5")
        reader.speech.system_voice_override = "Microsoft David"
        captured = reader.capture_settings()
        self.assertEqual(captured.speech_driver, "eloquence")
        self.assertEqual(captured.system_voice, "Reed")

    def test_saving_settings_from_profile_keeps_global_rate_and_punctuation(self):
        from kasa_sr.__main__ import KasaScreenReader
        from kasa_sr.platform_win.runtime import WindowsRuntime
        from kasa_sr.speech.ghana_lexicon import PunctuationLevel

        reader = KasaScreenReader()
        runtime = WindowsRuntime(reader)
        reader.speech.rate_multiplier = 1.3
        reader.speech.punctuation = PunctuationLevel.SOME
        reader.settings.app_profiles = {"terminal": {"rate": 1.7, "punctuation": "all"}}
        runtime._apply_app_profile("Terminal")
        self.assertEqual(reader.speech.punctuation, PunctuationLevel.ALL)
        self.assertEqual(reader.capture_settings().punctuation, "some")
        self.assertEqual(reader.settings.rate_multiplier, 1.3)
        runtime._apply_app_profile("Notepad")
        self.assertEqual(reader.speech.rate_multiplier, 1.3)
        self.assertEqual(reader.speech.punctuation, PunctuationLevel.SOME)
