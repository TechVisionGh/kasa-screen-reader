import unittest
from types import SimpleNamespace as N
from dataclasses import replace
from kasa_sr.enterprise.office_action_feedback import (
    APPS, SHORTCUTS, Snapshot, bounded_sample, changed, confirmation, native_snapshot, token,
)


def snap(**kw):
    return replace(Snapshot("excel","doc","sheet","cell",{"bold":"off"},{"worksheets":1},token("old"),False),**kw)


class Confirmations(unittest.TestCase):
    def test_bold_on_and_off(self):
        before=snap()
        after=replace(before,facts={"bold":"on"})
        self.assertEqual(confirmation("bold",after,before),"Bold on.")
        self.assertEqual(confirmation("bold",before,after),"Bold off.")

    def test_ribbon_diff(self):
        before=snap(facts={"bold":"off","wrap text":"off"})
        after=replace(before,facts={"bold":"on","wrap text":"on"})
        self.assertEqual(confirmation("dialog_apply",after,before),"Settings applied. Bold on. Wrap text on.")

    def test_no_false_apply(self):
        a=snap()
        self.assertEqual(confirmation("dialog_apply",a,a),"")

    def test_other_document(self):
        self.assertEqual(confirmation("bold",snap(document="other"),snap()),"")

    def test_other_selection(self):
        self.assertEqual(confirmation("bold",snap(target="other"),snap()),"")
        self.assertEqual(changed(snap(),snap(target="other",sample=token("new"))),[])

    def test_undo_empty(self):
        a=snap(undo=False)
        self.assertEqual(confirmation("undo",a,a),"Nothing to undo. Nothing changed.")

    def test_undo_unknown_not_empty(self):
        a=snap()
        self.assertEqual(confirmation("undo",a,a),"Undo result not confirmed.")

    def test_undo_verified(self):
        a=snap(undo=True)
        b=replace(a,facts={"bold":"on"})
        self.assertEqual(confirmation("undo",b,a),"Undo applied. Bold on.")

    def test_redo_uncertain_history(self):
        self.assertEqual(confirmation("redo",snap(sample=token("next")),snap()),
                         "Change detected after redo. Selected content changed.")

    def test_copy_clipboard(self):
        self.assertEqual(confirmation("copy",snap(),snap(),2,3),"Copied to clipboard.")
        self.assertEqual(confirmation("copy",snap(),snap(),2,2),"Copy result not confirmed.")

    def test_cut_not_removed(self):
        self.assertEqual(confirmation("cut",snap(),snap(),2,3),"Cut to clipboard; removal not confirmed.")

    def test_paste(self):
        self.assertEqual(confirmation("paste",snap(sample=token("new")),snap()),"Paste: Selected content changed.")

    def test_save(self):
        self.assertEqual(confirmation("save",snap(saved=True),snap()),"Changes saved.")
        self.assertEqual(confirmation("save",snap(),snap()),"Save result not confirmed.")

    def test_record_save(self):
        a=snap(app="msaccess",dirty=True)
        self.assertEqual(confirmation("save record",replace(a,dirty=False),a),"Record saved.")
        self.assertEqual(confirmation("save record",replace(a,dirty=False,target="other"),a),
                         "Save record result not confirmed.")

    def test_ui_only_no_guessed_ribbon(self):
        a=snap(source="uia")
        b=replace(a,facts={"bold":"on"})
        self.assertEqual(confirmation("ribbon",b,a),"")
        self.assertEqual(confirmation("bold",b,a),"Bold on.")

    def test_structure_with_sheet_change(self):
        a=snap()
        b=replace(a,scope="new",counts={"worksheets":2})
        self.assertEqual(confirmation("structure",b,a),"Worksheets: 2, was 1.")

    def test_custom_number_format_does_not_leak(self):
        a=snap(facts={"number format":"custom or other format","_number format":token("secret")})
        b=replace(a,facts={"number format":"custom or other format","_number format":token("other")})
        self.assertEqual(changed(a,b),["Number format custom or other format"])

    def test_oversize(self):
        self.assertIsNone(bounded_sample("x"*1025))
        self.assertIsNone(bounded_sample(list(range(17))))
        self.assertIsNotNone(bounded_sample(((1,"x"),(2,"y"))))

    def test_uia_toggle_observed_not_guessed(self):
        a=snap(source="uia_control",facts={"bold":"off"})
        self.assertEqual(confirmation("ribbon",a),"Bold off.")
        self.assertEqual(confirmation("dialog_apply",a),"")

    def test_native_key_delivery(self):
        from kasa_sr.platform_win.keyboard_hook import ChordTracker, VK_CONTROL
        def observe(gesture):
            op=SHORTCUTS["excel"].get(gesture)
            return "office_feedback:excel:"+op if op else None
        tracker=ChordTracker(lambda _:False,native_observer=observe)
        tracker.on_key(VK_CONTROL,True)
        for vk, expected in ((0x42,"office_feedback:excel:bold|"),
                             (0x5A,"office_feedback:excel:undo|edit:mutation"),
                             (0x56,"office_feedback:excel:paste|paste"),
                             (0x43,"office_feedback:excel:copy|")):
            self.assertEqual(tracker.on_key(vk,True),(False,None,expected))
            self.assertEqual(tracker.on_key(vk,False),(False,None,None))

    def test_shortcuts_are_app_specific(self):
        self.assertEqual(set(APPS),set(SHORTCUTS))
        self.assertEqual(SHORTCUTS["msaccess"]["shift+enter"],"save record")
        self.assertEqual(SHORTCUTS["excel"]["ctrl+2"],"bold")
        self.assertNotIn("ctrl+enter",SHORTCUTS["outlook"])


class NativeSnapshots(unittest.TestCase):
    def excel(self):
        selection=N(Address="$A$1",CountLarge=1,Areas=N(Count=1),Formula="=1+1",
                    Font=N(Bold=True,Italic=False,Underline=-4142),NumberFormat="0.00",
                    WrapText=False,MergeCells=False,HorizontalAlignment=-4108)
        return N(ActiveWindow=N(Hwnd=123,FreezePanes=False),
                 ActiveWorkbook=N(FullName="private.xlsx",Saved=False,Worksheets=N(Count=1)),
                 ActiveSheet=N(CodeName="Sheet1",AutoFilterMode=False,FilterMode=False,
                               ListObjects=N(Count=0),Shapes=N(Count=0)),
                 Selection=selection,CutCopyMode=0)

    def test_excel_snapshot(self):
        app=self.excel()
        a=native_snapshot("excel",123,lambda:True,lambda _:app)
        self.assertIsNotNone(a)
        self.assertEqual(a.facts["underline"],"off")
        self.assertEqual(a.facts["alignment"],"center")
        self.assertEqual(a.facts["number format"],"number, two decimal places")
        self.assertNotIn("private.xlsx",repr(a))
        self.assertNotIn("=1+1",repr(a))

    def test_wrong_window_and_invalid(self):
        app=self.excel()
        self.assertIsNone(native_snapshot("excel",999,lambda:True,lambda _:app))
        self.assertIsNone(native_snapshot("excel",123,lambda:False,lambda _:app))

    def test_excel_provider_missing_formula_not_empty(self):
        app=self.excel()
        del app.Selection.Formula
        self.assertIsNone(native_snapshot("excel",123,lambda:True,lambda _:app).sample)

    def test_powerpoint_counts_and_format(self):
        shape=N(Id=2,HasTable=False)
        app=N(ActivePresentation=N(FullName="slides.pptx",Saved=True,Slides=N(Count=3)),
              ActiveWindow=N(Hwnd=123,View=N(Slide=N(SlideID=4,Shapes=N(Count=1))),
                    Selection=N(Type=3,ShapeRange=N(Count=1,Item=lambda _:shape),
                                TextRange=N(Start=1,Length=4,Text="test",Font=N(Bold=-1,Italic=0),
                                ParagraphFormat=N(Alignment=2,Bullet=N(Visible=0))))))
        a=native_snapshot("powerpnt",123,lambda:True,lambda _:app)
        self.assertEqual(a.facts["bold"],"on")
        self.assertEqual(a.counts["slides"],3)
        self.assertNotIn("test",repr(a))

    def test_access_metadata_without_values(self):
        class C:
            Name="Customer"
            @property
            def Value(self):
                raise AssertionError("record values must never be read")
        app=N(hWndAccessApp=123,CurrentProject=N(FullName="test.accdb"),
              Screen=N(ActiveControl=C(),ActiveForm=N(CurrentView=1,Name="form",CurrentRecord=2,Dirty=True)))
        a=native_snapshot("msaccess",123,lambda:True,lambda _:app)
        self.assertTrue(a.dirty)
        app.Screen.ActiveControl.Name="txtPassword"
        self.assertIsNone(native_snapshot("msaccess",123,lambda:True,lambda _:app))

    def test_onenote_window_match(self):
        app=N(Windows=N(CurrentWindow=N(WindowHandle=123,CurrentNotebookId="notebook",CurrentPageId="page",FullPageView=True)))
        a=native_snapshot("onenote",123,lambda:True,lambda _:app)
        self.assertEqual(a.facts["full page view"],"on")
        self.assertIsNone(native_snapshot("onenote",124,lambda:True,lambda _:app))

    def test_outlook_does_not_get_com(self):
        self.assertIsNone(native_snapshot("outlook",123,lambda:True,lambda _:self.fail("unexpected COM")))


if __name__ == "__main__":
    unittest.main()
