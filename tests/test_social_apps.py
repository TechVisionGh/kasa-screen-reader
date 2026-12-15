"""Which social app is in front: desktop programs, or a browser tab's title."""
import unittest
from types import SimpleNamespace as NS

from kasa_sr.apps.social import which_app


class TestWhichApp(unittest.TestCase):
    def test_desktop_programs(self):
        self.assertEqual(which_app("Telegram.exe", "Telegram"), "telegram")
        self.assertEqual(which_app("Messenger", "Messenger"), "messenger")

    def test_browser_tabs(self):
        self.assertEqual(which_app("chrome", "(3) Messenger | Facebook"), "messenger")
        self.assertEqual(which_app("msedge", "Instagram"), "instagram")
        self.assertEqual(which_app("chrome", "Home / X"), "x")
        self.assertEqual(which_app("firefox", "TikTok - Make Your Day"), "tiktok")
        self.assertEqual(which_app("chrome", "Telegram Web"), "telegram")

    def test_other_windows(self):
        self.assertIsNone(which_app("chrome", "Kasa Screen Reader: free screen reader"))
        self.assertIsNone(which_app("notepad", "Telegram notes.txt"))
        self.assertIsNone(which_app("chrome", "Malcolm X biography"))


class TestLayoutHasNoWords(unittest.TestCase):
    def test_layout_lists_parts_never_names(self):
        from kasa_sr.platform_win.uia_adapter import UIAReader
        reader = UIAReader.__new__(UIAReader)

        def node(props, kids=()):
            return NS(GetCachedPropertyValue=props.get,
                      GetCachedChildren=lambda: NS(Length=len(kids), GetElement=lambda i: kids[i]))
        message = node({30003: 50007, 30005: "Secret plans for Saturday", 30101: "row", 30001: (0, 0, 100, 40)})
        log = node({30003: 50008, 30101: "log", 30135: 1, 30005: ""}, [message])
        root = node({30003: 50030, 30005: "Chats"}, [log])
        reader._uia = NS(CreateCacheRequest=lambda: NS(AddProperty=lambda p: None, TreeScope=0))
        root.BuildUpdatedCache = lambda cr: root
        lines = reader.layout_of(root)
        self.assertEqual(len(lines), 3)
        self.assertIn("role=log live=1", lines[1])
        self.assertIn("name=25", lines[2])
        self.assertNotIn("Secret", "\n".join(lines))


if __name__ == "__main__":
    unittest.main()
