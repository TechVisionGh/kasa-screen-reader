from dataclasses import replace
from threading import Event
from types import SimpleNamespace as NS

from kasa_sr.enterprise.word_feedback import (
    LatestWork, SHORTCUTS, WordSnapshot, confirmation, read_word_snapshot,
)
from kasa_sr.platform_win.keyboard_hook import ChordTracker, VK_CONTROL


def sample(**changes):
    values = dict(document=b"one", selection=(1, 4, 8), section=1, length=15,
                  sample_start=0, sample=b"hash", undo=True, redo=False,
                  saved=False, tables=1, sections=1, shapes=0,
                  facts={"bold": "Bold off.", "font_name": "Font Calibri.",
                         "align": "Aligned left.", "paper": "Paper size A4.",
                         "orientation": "Portrait orientation.", "top": "Top margin 2.54 centimeters.",
                         "table": "Table, 2 rows, 3 columns.", "zoom": "Zoom 100 percent."},
                  table_anchor=(1, 0), selection_type=2)
    values.update(changes)
    return WordSnapshot(**values)


def word(**font):
    content = "private example body"
    table = NS(Range=NS(Start=2), Rows=NS(Count=3), Columns=NS(Count=4))
    doc = NS(FullName="private path", Saved=True, Path="folder",
             Content=NS(End=len(content)), Range=lambda start, end: NS(Text=content[start:end]),
             Tables=NS(Count=1), Sections=NS(Count=1), Shapes=NS(Count=0),
             InlineShapes=NS(Count=0), TrackRevisions=False)
    sel = NS(StoryType=1, Start=4, End=8, Type=2,
             Font=NS(**font), ParagraphFormat=NS(Alignment=3, LineSpacingRule=2, OutlineLevel=1),
             PageSetup=NS(Orientation=1, PaperSize=7, TopMargin=72, LeftMargin=36,
                          PageWidth=842, PageHeight=595, TextColumns=NS(Count=2)),
             Style=NS(NameLocal="Heading 1"),
             Range=NS(ListFormat=NS(ListType=2), HighlightColorIndex=7),
             Information=lambda item: 1 if item == 2 else True if item == 12 else None,
             Tables=lambda index: table)
    return NS(ActiveWindow=NS(Hwnd=41, View=NS(Zoom=NS(Percentage=120), ShowAll=True,
                                              ShowFieldCodes=False, ShowHiddenText=False)),
              ActiveDocument=doc, Selection=sel, Options=NS(MeasurementUnit=1,
                    CheckSpellingAsYouType=True, CheckGrammarAsYouType=False,
                    AutoFormatAsYouTypeApplyBulletedLists=True),
              CommandBars=NS(GetEnabledMso=lambda name: name == "Undo"))


def read(app, **kwargs):
    return read_word_snapshot(41, get_app=lambda: app, **kwargs)


def test_snapshot_actual_format_values_and_settings():
    state = read(word(Bold=-1, Italic=0, Underline=3, Name="Arial", Size=14.0, Color=255))
    assert confirmation("bold", state) == "Bold on."
    assert confirmation("italic", state) == "Italic off."
    assert confirmation("underline", state) == "Double underline on."
    assert confirmation("align", state) == "Justified."
    assert confirmation("spacing", state) == "Double line spacing."
    assert confirmation("list", state) == "Bulleted list."
    assert confirmation("font_size", state) == "Font size 14 points."
    assert confirmation("save", state) == "Document is saved."
    assert state.facts["font_name"] == "Font Arial."
    assert state.facts["color"] == "Font color red."
    assert state.facts["highlight"] == "Highlight yellow."
    assert state.facts["orientation"] == "Landscape orientation."
    assert state.facts["paper"] == "Paper size A4."
    assert state.facts["top"] == "Top margin 2.54 centimeters."
    assert state.facts["left"] == "Left margin 1.27 centimeters."
    assert state.facts["style"] == "Style Heading 1."
    assert state.facts["outline"] == "Heading level 1."
    assert state.facts["table"] == "Table, 3 rows, 4 columns."
    assert state.facts["columns"] == "2 text columns."
    assert state.facts["tracking"] == "Track changes off."
    assert state.facts["zoom"] == "Zoom 120 percent."
    assert state.undo is True and state.redo is False
    assert "private example body" not in repr(state)
    assert "private path" not in repr(state)


def test_mixed_unknown_and_wrong_window():
    assert confirmation("bold", read(word(Bold=9999999))) == "Bold mixed."
    assert confirmation("bold", read(word(Bold=True))) == "Bold state unavailable."
    assert confirmation("bold", read(word())) == "Bold state unavailable."
    app = word(Bold=-1)
    app.ActiveWindow.Hwnd = 99
    assert read(app) is None
    assert read(word(Bold=-1), valid=lambda: False) is None


def test_guard_changed_mid_read():
    app = word(Bold=-1)
    def switched(*args):
        app.ActiveWindow.Hwnd = 99
        return NS(Text="other")
    app.ActiveDocument.Range = switched
    assert read(app) is None


def test_large_document_sample_is_bounded_and_aligned():
    app = word()
    requests = []
    app.ActiveDocument.Content.End = 50000
    app.Selection.Start, app.Selection.End = 12000, 12000
    def bounded(start, end):
        requests.append((start, end))
        return NS(Text="x" * (end - start))
    app.ActiveDocument.Range = bounded
    first = read(app)
    app.Selection.Start, app.Selection.End = 12050, 12050
    second = read(app, before=first)
    assert requests[0] == requests[1]
    assert requests[0][1] - requests[0][0] <= 4096
    assert first.sample == second.sample


def test_undo_redo_history_and_actual_edit():
    before = sample()
    after = replace(before, length=12, undo=False, redo=True)
    assert confirmation("undo", after, before=before) == "Change undone."
    assert confirmation("redo", before, before=after) == "Change redone."
    assert confirmation("undo", replace(before, redo=True), before=before) == "Change undone."
    empty = replace(before, undo=False)
    assert confirmation("undo", empty, before=empty) == "Nothing to undo. Nothing changed."
    assert confirmation("undo", before) == "Undo requested. Result not confirmed."
    assert confirmation("undo", before, before=replace(before, document=b"other")) == "Undo requested. Result not confirmed."


def test_repeat_is_not_false_redo():
    before = sample()
    after = replace(before, sample=b"new")
    assert confirmation("redo", after, before=before) == "Last action applied."
    assert confirmation("repeat", after, before=before) == "Last action applied."
    assert confirmation("redo", before, before=before) == "Redo requested. Result not confirmed."


def test_native_snapshot_format_change_counts_as_undo():
    before = sample()
    after = replace(before, facts={**before.facts, "bold": "Bold on."})
    assert confirmation("undo", after, before=before) == "Change undone."
    assert confirmation("undo", replace(after, selection=(1, 9, 10)), before=before) == "Undo requested. Result not confirmed."
    assert confirmation("undo", replace(before, facts={**before.facts, "zoom": "Zoom 90 percent."}), before=before) == "Undo requested. Result not confirmed."


def test_copy_cut_paste_delete():
    before = sample()
    after = replace(before, length=11, selection=(1, 4, 4), selection_type=1)
    assert confirmation("copy", before, before=before, clipboard_before=4, clipboard_after=5) == "Copied to clipboard."
    assert confirmation("copy", before, before=before, clipboard_before=4, clipboard_after=4) == "Copy not confirmed."
    assert confirmation("cut", after, before=before, clipboard_before=4, clipboard_after=5) == "Cut to clipboard."
    assert confirmation("cut", before, before=before, clipboard_before=4, clipboard_after=5) == "Clipboard updated. Cut not confirmed."
    assert confirmation("paste", before, before=after) == "Pasted."
    assert confirmation("delete", after, before=before) == "Deleted."
    assert confirmation("paste", before, before=before) == "Paste requested. Document change not confirmed."
    assert confirmation("delete", before, before=before) == "Delete requested. Document change not confirmed."
    assert confirmation("copy", after, before=after) == "Nothing selected to copy."


def test_same_length_edit_and_unknown_sample():
    before = sample()
    after = replace(before, sample=b"different")
    assert confirmation("paste", after, before=before) == "Pasted."
    assert confirmation("paste", replace(after, sample_start=5), before=before) == "Paste requested. Document change not confirmed."
    assert confirmation("paste", replace(after, sample=None), before=before) == "Paste requested. Document change not confirmed."


def test_ribbon_dialog_font_layout_and_lists():
    before = sample()
    after = replace(before, facts={**before.facts, "bold": "Bold on.",
                                  "font_name": "Font Arial.", "paper": "Paper size A3.",
                                  "orientation": "Landscape orientation.",
                                  "top": "Top margin 1.00 centimeters."})
    words = confirmation("dialog_apply", after, before=before)
    for phrase in ("Settings applied.", "Bold on.", "Font Arial.", "Paper size A3.",
                   "Landscape orientation.", "Top margin 1.00 centimeters."):
        assert phrase in words
    assert confirmation("dialog_apply", before, before=before) == "No monitored document setting change confirmed."
    assert confirmation("ribbon", before, before=before) == ""
    assert confirmation("ribbon", replace(after, document=b"other"), before=before) == ""
    assert confirmation("ribbon", replace(after, selection=(1, 12, 14), section=2), before=before) == ""


def test_table_insert_delete_and_row_changes():
    before = sample(tables=0)
    inserted = replace(before, tables=1, selection=(1, 9, 9))
    assert "Table inserted. Table, 2 rows, 3 columns." in confirmation("ribbon", inserted, before=before)
    assert "Table removed." in confirmation("ribbon", before, before=inserted)
    added_row = replace(inserted, selection=(1, 15, 15), facts={**inserted.facts, "table": "Table, 3 rows, 3 columns."})
    assert "Table, 3 rows, 3 columns." in confirmation("ribbon", added_row, before=inserted)


def test_native_shortcut_observation_preserves_existing_actions():
    active = True
    def observe(gesture):
        return "word_feedback:" + SHORTCUTS[gesture] if active and gesture in SHORTCUTS else None
    tracker = ChordTracker(lambda _: False, native_observer=observe)
    tracker.on_key(VK_CONTROL, True)
    for vk, expected in ((0x42, "word_feedback:bold|"), (0x5A, "word_feedback:undo|edit:mutation"),
                         (0x58, "word_feedback:cut|edit:mutation"), (0x56, "word_feedback:paste|paste"),
                         (0x43, "word_feedback:copy|")):
        assert tracker.on_key(vk, True) == (False, None, expected)
        assert tracker.on_key(vk, False) == (False, None, None)
    active = False
    assert tracker.on_key(0x5A, True) == (False, None, "edit:mutation")
    assert tracker.on_key(0x56, True) == (False, None, "paste")


def test_keyboard_help_and_pass_through_unchanged():
    seen = []
    def observe(gesture):
        seen.append(gesture)
        return "word_feedback:bold"
    for tracker in (ChordTracker(lambda _: False, help_mode=lambda: True, native_observer=observe),
                    ChordTracker(lambda _: False, pass_through_armed=lambda: True, native_observer=observe)):
        tracker.on_key(VK_CONTROL, True)
        tracker.on_key(0x42, True)
    assert not seen


def test_latest_work_coalesces_and_keeps_actions_ahead_of_baseline():
    worker = LatestWork()
    started, released, finished = Event(), Event(), Event()
    calls = []
    def blocked():
        started.set()
        assert released.wait(3)
        calls.append("running")
    def final():
        calls.append("latest action")
        finished.set()
    worker.offer(blocked)
    assert started.wait(3)
    worker.offer(lambda: calls.append("old action"), priority=1)
    worker.offer(final, priority=1)
    worker.offer(lambda: calls.append("baseline"))
    released.set()
    assert finished.wait(3)
    assert calls == ["running", "latest action"]


def test_fast_direct_snapshot_reads_only_requested_format_facts():
    state = read(word(Bold=-1, Italic=-1, Size=14), only={"bold"})
    assert state.facts == {"bold": "Bold on."}
    assert not state.complete
    assert state.undo is True
    assert state.sample is not None
    assert confirmation("bold", state) == "Bold on."
    assert read(word(), only=()).facts == {}


def test_word_options_changes_and_extra_insertions():
    state = read(word())
    assert state.facts["spellcheck"] == "Check spelling as you type on."
    assert state.facts["grammar"] == "Check grammar as you type off."
    assert state.facts["marks"] == "Formatting marks on."
    before = replace(state, facts={**state.facts, "spellcheck": "Check spelling as you type off."},
                     extras={"Footnote": 0})
    after = replace(state, extras={"Footnote": 1})
    assert "Check spelling as you type on." in confirmation("dialog_apply", state, before=before)
    assert confirmation("ribbon", after, before=before).startswith("Footnote inserted.")
    assert confirmation("page_break", replace(before, length=before.length + 1), before=before) == "Page break inserted."


def test_shape_selection_is_not_no_selection():
    state = sample(selection=(1, 4, 4), selection_type=8)
    assert state.selected and not state.no_selection
    assert confirmation("copy", state, before=state, clipboard_before=3, clipboard_after=4) == "Copied to clipboard."
    assert confirmation("copy", state, before=state) == "Copy not confirmed."



def load_tests(loader, suite, pattern):
    """Kasa CI uses unittest discovery; include these independent test functions."""
    import unittest
    for name, function in sorted(globals().items()):
        if name.startswith("test_") and callable(function):
            suite.addTest(unittest.FunctionTestCase(function, description=name))
    return suite
