"""Verified Classic reading commands and Navigator embedded-document routing."""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

from kasa_sr.core.models import AccessibleNode, Role
from kasa_sr.platform_win.keyboard_hook import ChordTracker, VK_CONTROL, VK_MENU, VK_LWIN
from kasa_sr.platform_win.uia_adapter import UIAReader
from kasa_sr.reading.browse_buffer import BrowseBuffer, BrowseItem
from kasa_sr.reading.colours import colour_name, describe_colours
from test_profile_application_keys import runtime


class AdvancedReading(unittest.TestCase):
    def test_colourref_and_unavailable_values(self):
        self.assertEqual(colour_name(0x0000FF),"red")
        self.assertEqual(colour_name(0xFF0000),"blue")
        self.assertEqual(describe_colours(0,0xFFFFFF),"Text colour black, background white.")
        self.assertEqual(colour_name(0x030201),"RGB 1, 2, 3")
        self.assertEqual(describe_colours(True,object()),"")

    def test_provider_colour_attributes_and_password_guard(self):
        reader=UIAReader.__new__(UIAReader)
        el=NS(CurrentIsPassword=False)
        rng=Mock()
        rng.GetAttributeValue.side_effect={40008:0xFF0000,40001:0xFFFFFF}.get
        reader._editing_caret_range=Mock(return_value=rng)
        self.assertEqual(reader.colour_at_caret(el),"Text colour blue, background white.")
        rng.ExpandToEnclosingUnit.assert_called_once_with(0)
        el.CurrentIsPassword=True
        reader._editing_caret_range.reset_mock()
        self.assertEqual(reader.colour_at_caret(el),"")
        reader._editing_caret_range.assert_not_called()

    def test_virtual_control_text_falls_back_only_to_safe_snapshot(self):
        reader=UIAReader.__new__(UIAReader)
        el=NS(CurrentIsPassword=False)
        reader.element_to_node=Mock(return_value=AccessibleNode("1","Enabled",Role.CHECKBOX))
        self.assertIn("Enabled",reader.virtual_control_text(el))
        el.CurrentIsPassword=True
        reader.element_to_node.reset_mock()
        self.assertEqual(reader.virtual_control_text(el),"")
        reader.element_to_node.assert_not_called()

    def test_persistent_rate_chords_only_classic_and_saved_app_profile(self):
        rt=runtime("classic",AccessibleNode("1","Document",Role.DOCUMENT,"word"))
        rt._save_settings_soon=Mock()
        im=rt.sr.input_manager
        for layout in ("desktop","laptop"):
            im.apply_profile("classic",layout)
            self.assertEqual(im.bindings["kasa+ctrl+alt+w"].command,"chat_latest")
            self.assertEqual(im.bindings["kasa+ctrl+alt+shift+w"].command,"chat_focus_messages")
            tr=ChordTracker(im.is_bound)
            for vk in (VK_CONTROL,VK_MENU,VK_LWIN):
                tr.on_key(vk,True)
            for vk,key in ((0x21,"ctrl+alt+win+pageup"),(0x22,"ctrl+alt+win+pagedown")):
                self.assertEqual(tr.on_key(vk,True)[:2],(True,key))
                self.assertTrue(tr.on_key(vk,False)[0])
        rt.sr.speech.rate_multiplier=1
        rt._classic_save_rate(1)
        self.assertGreater(rt.sr.settings.rate_multiplier,1)
        rt._save_settings_soon.assert_called_once()
        rt._profile_app="word"
        rt.sr._speech_profile_base=(1.0,rt.sr.speech.punctuation)
        rt.sr.settings.app_profiles={"word":{"rate":1}}
        self.assertIn("this application",rt._classic_save_rate(1))
        self.assertEqual(rt.sr.settings.app_profiles["word"]["rate"],rt.sr.speech.rate_multiplier)
        self.assertEqual(rt.sr.capture_settings().rate_multiplier,1.0)
        im.apply_profile("navigator","desktop")
        tr=ChordTracker(im.is_bound)
        for vk in (VK_CONTROL,VK_MENU,VK_LWIN):
            tr.on_key(vk,True)
        self.assertFalse(tr.on_key(0x21,True)[0])

    def test_containing_document_uses_nested_or_embedded_context_only(self):
        reader=UIAReader.__new__(UIAReader)
        def e(number,ctype,parent=None,role=""):
            return NS(GetRuntimeId=lambda:(number,),CurrentControlType=ctype,CurrentFrameworkId="Chrome",
                      CurrentIsPassword=False,GetCurrentPropertyValue=lambda _:role,parent=parent)
        outer=e(10,50030)
        ordinary=e(11,50004,outer)
        inner=e(12,50030,outer)
        inner_field=e(13,50004,inner)
        application=e(14,50025,outer,"application")
        reader._uia=NS(ControlViewWalker=NS(GetParentElement=lambda el:el.parent))
        self.assertIsNone(reader.containing_browse_document(ordinary))
        self.assertIs(reader.containing_browse_document(inner_field),outer)
        self.assertIs(reader.containing_browse_document(application),outer)
        inner_field.CurrentIsPassword=True
        self.assertIsNone(reader.containing_browse_document(inner_field))

    @patch("kasa_sr.platform_win.winevents.foreground_window",return_value=10)
    def test_runtime_does_not_use_stale_control_or_replace_new_document(self, fg):
        rt=runtime("classic",AccessibleNode("1","Text",Role.TEXT,"chrome"))
        rt.mode="app"
        rt._key_event_sequence=5
        reader=Mock()
        reader.focused_element.return_value=NS(CurrentIsPassword=False)
        reader.runtime_key.return_value="other"
        rt._profile_control_now(reader,"colour","1",5,None,None,10)
        reader.colour_at_caret.assert_not_called()
        reader.runtime_key.return_value="1"
        reader.colour_at_caret.return_value="Text colour red."
        rt._profile_control_now(reader,"colour","1",5,None,None,10)
        self.assertIn("red",rt.say.call_args.args[0])
        rt.mode="browse"
        old=BrowseBuffer([BrowseItem("text","Old",handle="old")])
        rt.buffer=BrowseBuffer([BrowseItem("text","New")])
        rt._profile_control_now(reader,"virtual","1",5,old.current,old,10)
        reader.virtual_control_text.assert_not_called()

    @patch("kasa_sr.platform_win.winevents.foreground_window",return_value=10)
    def test_containing_request_focuses_only_verified_parent(self, fg):
        rt=runtime("navigator",AccessibleNode("1","Embedded",Role.DOCUMENT,"chrome"))
        rt._key_event_sequence=1
        reader=Mock()
        element=NS(CurrentIsPassword=False)
        reader.focused_element.return_value=element
        reader.runtime_key.return_value="1"
        reader.containing_browse_document.return_value="parent"
        reader.set_focus_to.return_value=True
        rt._profile_control_now(reader,"containing","1",1,None,None,10)
        reader.containing_browse_document.assert_called_once_with(element)
        reader.set_focus_to.assert_called_once_with("parent")
        reader.set_focus_to.reset_mock()
        rt._key_event_sequence=2
        rt._profile_control_now(reader,"containing","1",1,None,None,10)
        reader.set_focus_to.assert_not_called()

if __name__=="__main__":
    unittest.main()
