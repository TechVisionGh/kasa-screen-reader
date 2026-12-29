from types import SimpleNamespace as NS

from kasa_sr.enterprise.word_feedback import word_feedback, SHORTCUTS
from kasa_sr.platform_win.keyboard_hook import ChordTracker, VK_CONTROL


def word(**font):
    return NS(ActiveWindow=NS(Hwnd=41), ActiveDocument=NS(Saved=True, Path="folder"),
              Selection=NS(Font=NS(**font), ParagraphFormat=NS(Alignment=3, LineSpacingRule=2),
                           Range=NS(ListFormat=NS(ListType=2))),
              CommandBars=NS(GetEnabledMso=lambda name: name == "Redo"))


def feedback(operation, app, **kwargs):
    return word_feedback(operation, 41, get_app=lambda: app, **kwargs)


def test_actual_format_values():
    assert feedback("bold", word(Bold=-1)) == "Bold on."
    assert feedback("bold", word(Bold=0)) == "Bold off."
    assert feedback("bold", word(Bold=9999999)) == "Bold mixed."
    assert feedback("italic", word(Italic=-1)) == "Italic on."
    assert feedback("underline", word(Underline=3)) == "Double underline on."
    assert feedback("underline", word(Underline=0)) == "Underline off."
    assert feedback("align", word()) == "Justified."
    assert feedback("spacing", word()) == "Double line spacing."
    assert feedback("list", word()) == "Bulleted list."
    assert feedback("font_size", word(Size=14.0)) == "Font size 14 points."
    assert feedback("save", word()) == "Document is saved."


def test_no_guessed_success_or_wrong_window():
    assert feedback("undo", word()) == "Undo requested. Result not confirmed. Redo available."
    assert feedback("redo", word()) == "Redo requested. Result not confirmed."
    assert feedback("bold", word(Bold=True)) == ""  # non-Word state
    app = word(Bold=-1)
    app.ActiveWindow.Hwnd = 99
    assert feedback("bold", app) == ""
    assert feedback("bold", word(Bold=-1), valid=lambda: False) == ""
    assert feedback("bold", word()) == ""


def test_shortcut_observes_without_consuming_and_keeps_other_apps_native():
    active = True
    def observe(gesture):
        return "word_feedback:" + SHORTCUTS[gesture] if active and gesture in SHORTCUTS else None
    tracker = ChordTracker(lambda _: False, native_observer=observe)
    tracker.on_key(VK_CONTROL, True)
    assert tracker.on_key(0x42, True) == (False, None, "word_feedback:bold")
    assert tracker.on_key(0x42, False) == (False, None, None)
    assert tracker.on_key(0x5A, True) == (False, None, "word_feedback:undo")
    tracker.on_key(0x5A, False)
    active = False
    assert tracker.on_key(0x5A, True) == (False, None, "edit:mutation")
