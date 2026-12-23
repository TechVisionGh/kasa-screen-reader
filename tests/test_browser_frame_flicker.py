import unittest

from kasa_sr.core.browser_tabs import is_browser_frame_flicker as flick


class BrowserFrameFlickerTests(unittest.TestCase):
    def test_chrome_empty_frame_is_a_flicker(self):
        self.assertTrue(flick("chrome", "region", "Chrome_WidgetWin_1", ""))
        self.assertTrue(flick("chrome", "unknown", "", ""))
        self.assertTrue(flick("chrome", "window", "", ""))
        self.assertTrue(flick("msedge", "region", "Chrome_WidgetWin_1", ""))

    def test_real_page_controls_are_not_flickers(self):
        self.assertFalse(flick("chrome", "heading", "html-h2 xdj266r", ""))     # has a page class
        self.assertFalse(flick("chrome", "region", "Chrome_WidgetWin_1", "Messages"))  # has a name
        self.assertFalse(flick("chrome", "button", "TabStripFlatEdgeButton", ""))      # a real control
        self.assertFalse(flick("chrome", "edit", "", "Address and search bar"))        # named edit

    def test_only_in_browsers(self):
        self.assertFalse(flick("explorer", "region", "", ""))
        self.assertFalse(flick("whatsapp", "unknown", "", ""))
        self.assertFalse(flick("", "region", "", ""))

    def test_render_widget_is_page_content_not_a_frame(self):
        # The actual page render area must not be skipped.
        self.assertFalse(flick("chrome", "document", "Chrome_RenderWidgetHostHWND", ""))


class FirefoxFrameTests(unittest.TestCase):
    def test_firefox_frame_is_a_flicker(self):
        self.assertTrue(flick("firefox", "window", "MozillaWindowClass", ""))

    def test_firefox_page_content_not_skipped(self):
        self.assertFalse(flick("firefox", "heading", "html-h2", ""))
