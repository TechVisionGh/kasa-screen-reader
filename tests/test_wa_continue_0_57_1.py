"""Owner's live test, 27 December 14:57: Continue Reading in a WhatsApp story."""
import types
import unittest

from kasa_sr.apps.wa_reading import MessageSession, identity_of
from kasa_sr.platform_win.runtime import WindowsRuntime

LABEL = ("Olagold: CHAPTER FOURTEEN Sarah sat on the couch. She called him again. Nobody answered the phone. "
         "She waited by the window… Read more 14:19")
FULL = ("Olagold: CHAPTER FOURTEEN Sarah sat on the couch. She called him again. Nobody answered the phone. "
        "She waited by the window until dark. Then she went to her mother's house. Her mother listened. "
        "They called the police. TO BE CONTINUED. 14:19")


def runtime(reason=""):
    from kasa_sr.reading.reading_tools import sentences
    pieces = [p for p in sentences(FULL) if p.strip()]
    r = types.SimpleNamespace(chat=types.SimpleNamespace(rows=[], title="Story"), _wa_chat_generation=1)
    r._wa_message_session = MessageSession(identity_of(LABEL, "Story", 1), pieces, heard=5, expanded=True,
                                           reason=reason)
    r._wa_identity = lambda node, label="": identity_of(label or node.name, "Story", 1)
    r._wa_full_cached = lambda label: ""
    r.read = []
    r._read_message_tracked = lambda node, text, expanded=False, start=0, label="": r.read.append((text, start))
    return r


class ContinueReading(unittest.TestCase):
    def test_pressed_while_reading_continues(self):
        r = runtime(reason="")  # the key itself stopped the reading a moment ago
        said = WindowsRuntime._continue_message(r, types.SimpleNamespace(name=LABEL))
        self.assertEqual(said, "")
        self.assertEqual(len(r.read), 1)

    def test_goes_on_in_the_whole_message_not_the_cut_label(self):
        r = runtime(reason="interrupted")
        WindowsRuntime._continue_message(r, types.SimpleNamespace(name=LABEL))
        text, start = r.read[0]
        self.assertIn("TO BE CONTINUED", text)  # past the first Read more
        from kasa_sr.reading.reading_tools import sentences
        self.assertEqual([p for p in sentences(text) if p.strip()][start], "Her mother listened.")  # sentences 0 to 4 heard
