"""Non-modal, local-OCR screen review snapshot with an independent text caret."""
from .browse_buffer import BrowseBuffer, BrowseItem, TEXT
from .browse_select import BrowseCaret
from .reading_tools import phonetic, spell, word_at
from ..core.typing_echo import speakable_char


class ScreenReview:
    def __init__(self, target, lines, token=None):
        self.target = target
        self.token = token
        self.buffer = BrowseBuffer([BrowseItem(TEXT, line.text, key=str(i), handle=line.center)
                                    for i, line in enumerate(lines)], title="Screen review")
        self.caret = BrowseCaret(lambda: [item.name for item in self.buffer.items])
        self.mark = None
        self.selected = None

    def move(self, unit, step, edge=""):
        c = self.caret
        if edge in ("top", "bottom", "start", "end"):
            last = edge in ("bottom", "end")
            text, _ = c.edge(last, whole_page=edge in ("top", "bottom"))
            # Review cursor is on an actual character, not the insertion point beyond the end.
            if last:
                c.place(c.pos[0], max(0, len(text) - 1))
            if edge in ("start", "end"):
                text = speakable_char(text[-1:] if last else text[:1])
        else:
            method = c.char if unit == "char" else c.word if unit == "word" else c.line
            text, moved = method(step)
            if unit == "char" and moved:
                text = speakable_char(text)
        self.buffer.index = c.pos[0]
        return text or "blank"

    def current(self, unit, presses=1):
        i, pos = self.caret.pos
        text = self.buffer.items[i].name
        if unit == "word":
            text = word_at(text, pos)
        elif unit == "char":
            text = text[pos:pos+1]
            if presses >= 3 and text:
                return f"{ord(text)} decimal, {ord(text):X} hexadecimal"
            return (phonetic(text) if presses == 2 else speakable_char(text)) or "blank"
        if presses >= 3:
            return ", ".join(phonetic(c) for c in text[:120] if not c.isspace())
        return (spell(text) if presses == 2 else text) or "blank"
