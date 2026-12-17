"""Regression tests exercising the actual cached UIA browse-buffer builder and profile shortcuts."""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

from kasa_sr.core.models import AccessibleNode, Role
from kasa_sr.core.keyboard_profiles import QUICK_NAV_CHANGES
from kasa_sr.platform_win.uia_adapter import UIAReader
from kasa_sr.reading.browse_buffer import BrowseBuffer, BrowseItem, PROFILE_QUICK_NAV
from test_profile_application_keys import runtime


def build(records):
    reader = UIAReader.__new__(UIAReader)
    cached_ids = []
    reader._uia = NS(CreateCacheRequest=lambda: NS(AddProperty=cached_ids.append), ContentViewCondition=object())
    reader.skip_sponsored = False
    elements = []
    for i, props in enumerate(records):
        elements.append(NS(GetRuntimeId=lambda i=i: (i+1,), GetCachedPropertyValue=props.get))
    doc = NS(FindAllBuildCache=lambda *_: NS(Length=len(elements), GetElement=elements.__getitem__),
             GetRuntimeId=lambda: (900,), CurrentName="Test document")
    return reader.build_browse_buffer(doc), cached_ids


class WebNavigation(unittest.TestCase):
    def setUp(self):
        previous = dict(PROFILE_QUICK_NAV)
        self.addCleanup(lambda: (PROFILE_QUICK_NAV.clear(), PROFILE_QUICK_NAV.update(previous)))
        PROFILE_QUICK_NAV.clear()

    def test_real_uia_grid_availability_not_expand_collapse(self):
        b, props = build([
            {30003:50036,30005:"Sales"},
            {30003:50020,30005:"First",30029:True,30064:0,30065:0},
            {30003:50020,30005:"Second",30029:True,30064:0,30065:1},
            {30003:50020,30005:"Not a cell",30028:True,30064:0,30065:2},
        ])
        self.assertIn(30029,props)
        self.assertNotIn(30028,props)
        self.assertEqual(b.items[1].cell,(0,0,0))
        self.assertEqual(b.items[2].cell,(0,0,1))
        self.assertIsNone(b.items[3].cell)
        b.index=1
        self.assertIn("Second",b.move_cell(0,1)[1])

    def test_clickable_and_annotation_use_provider_metadata_and_reverse(self):
        b, props = build([
            {30003:50020,30005:"Ordinary text"},
            {30003:50025,30005:"Open details",30031:True,30010:True},
            {30003:50025,30005:"Disabled",30031:True,30010:False},
            {30003:50020,30005:"Reviewer comment",30118:True},
            {30003:50020,30005:"Edited passage",30101:"insertion"},
            {30003:50005,30005:"Documentation"},
        ])
        self.assertIn(30031,props)
        self.assertIn(30118,props)
        PROFILE_QUICK_NAV.update(QUICK_NAV_CHANGES["classic"])
        self.assertIn("Open details",b.quick_nav("/")[1])
        self.assertIn("Documentation",b.quick_nav("/")[1])
        self.assertIn("Open details",b.quick_nav("/",True)[1])
        PROFILE_QUICK_NAV.clear()
        PROFILE_QUICK_NAV.update(QUICK_NAV_CHANGES["navigator"])
        self.assertIn("Reviewer comment",b.quick_nav("a")[1])
        self.assertIn("Edited passage",b.quick_nav("a")[1])
        self.assertIn("Reviewer comment",b.quick_nav("a",True)[1])

    def test_line_jump_counts_inline_elements_as_one(self):
        rt=runtime("classic",AccessibleNode("page","Page",Role.DOCUMENT,"chrome"))
        rt.mode="browse"
        b=rt.buffer=BrowseBuffer([BrowseItem("text","First",line=0),
            BrowseItem("link","inline",line=0),BrowseItem("heading","Second",line=1),
            BrowseItem("text","Third")])
        self.assertEqual(b.line_starts(),[0,2,3])
        self.assertIn("Second",rt._classic_jump_line(b,"2"))
        self.assertEqual(b.index,2)
        self.assertIn("1 to 3",rt._classic_jump_line(b,"99"))
        self.assertEqual(b.index,2)

    def test_element_details_and_protected_items(self):
        rt=runtime("classic",AccessibleNode("page","Page",Role.DOCUMENT,"chrome"))
        rt.mode="browse"
        rt.buffer=BrowseBuffer([BrowseItem("text","Value",cell=(0,1,2),starts=["clickable"]),
            BrowseItem("edit","Secret",value="private",protected=True)])
        self.assertIn("Role: text",rt._classic_element_info(True))
        self.assertIn("Row 2, column 3",rt._classic_element_info(True))
        rt.buffer.index=1
        self.assertEqual(rt._classic_element_info(True),"Protected input.")

    def test_jump_prompt_rejects_rebuilt_page(self):
        rt=runtime("classic",AccessibleNode("page","Page",Role.DOCUMENT,"chrome"))
        rt.mode="browse"
        rt.buffer=BrowseBuffer([BrowseItem("text","Old")])
        def ask(*_):
            rt.buffer=BrowseBuffer([BrowseItem("text","New")])
            return "1"
        rt._ask_user=ask
        with patch("kasa_sr.platform_win.winevents.foreground_window",return_value=10), \
             patch("kasa_sr.platform_win.runtime.threading.Thread",side_effect=lambda **kw:NS(start=kw["target"])):
            rt._classic_jump_line_request()
        self.assertIn("page changed",rt.say.call_args.args[0])
        rt._request.assert_not_called()


if __name__=="__main__":
    unittest.main()
