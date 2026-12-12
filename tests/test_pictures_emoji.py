"""Emoji spoken by name, pictures found inside messages and links, and the AI router's picture rule."""
import unittest

from kasa_sr.ai.media_focus import main_picture, media_kind, with_kind, worth_looking
from kasa_sr.ai.providers import AIRouter
from kasa_sr.speech.emoji_speech import speak_emoji
from kasa_sr.speech.text_cleanup import clean_for_speech


class TestEmoji(unittest.TestCase):
    def test_names_and_sequences(self):
        self.assertEqual(clean_for_speech("Thanks 👍🏾"), "Thanks thumbs up, medium dark skin tone")
        self.assertEqual(clean_for_speech("🇬🇭 Black Stars"), "Ghana flag, Black Stars")
        self.assertIn("family man woman girl", clean_for_speech("👨‍👩‍👧"))
        self.assertEqual(clean_for_speech("❤️"), "red heart")  # not "heavy black heart"

    def test_repeats_are_counted(self):
        self.assertEqual(clean_for_speech("Haha 😂😂😂 ok"), "Haha 3 face with tears of joy, ok")
        self.assertEqual(clean_for_speech("❤️ ❤️"), "2 red heart")

    def test_off_and_plain_text(self):
        self.assertEqual(clean_for_speech("😂 ok", emoji=False), "ok")
        self.assertEqual(speak_emoji("plain words, café"), "plain words, café")
        self.assertEqual(clean_for_speech("© 2026"), "© 2026")


class TestPictures(unittest.TestCase):
    def test_kind_from_words(self):
        self.assertEqual(media_kind("Kofi Sticker 12:30"), "Sticker")
        self.assertEqual(media_kind("GIF 9:01 PM"), "GIF")
        self.assertEqual(media_kind("Missed video call"), "")
        self.assertEqual(media_kind("Hello there"), "")

    def test_where_to_look(self):
        self.assertTrue(worth_looking("region", (0, 0, 600, 220)))
        self.assertFalse(worth_looking("edit", (0, 0, 600, 220)))
        self.assertFalse(worth_looking("region", (0, 0, 1900, 1000)))  # the whole screen: no
        self.assertFalse(worth_looking("list item", (0, 0, 40, 40)))

    def test_main_picture_skips_avatars(self):
        pics = [("", (0, 0, 49, 49)), ("", (60, 0, 190, 190)), ("", (60, 900, 300, 300))]
        self.assertEqual(main_picture(pics, inside=(0, 0, 600, 300)), ("", (60, 0, 190, 190)))
        self.assertIsNone(main_picture([("", (0, 0, 40, 40))]))

    def test_kind_in_description(self):
        self.assertEqual(with_kind("Image may contain a cat waving", "Sticker"), "Sticker may contain a cat waving")
        self.assertEqual(with_kind("Image may contain a cat", ""), "Image may contain a cat")

    def test_cloud_only_for_pictures_when_allowed(self):
        r = AIRouter(key_loader=lambda p: "k", http=lambda *a: {"models": []})
        self.assertIsNone(r.choose("WhatsApp.Root", picture=True))
        r.cloud_for_pictures = True
        self.assertIsNotNone(r.choose("WhatsApp.Root", picture=True))
        self.assertIsNone(r.choose("WhatsApp.Root", picture=False))  # whole screen: still per app
        self.assertIsNone(r.choose("WhatsApp.Root", protected=True, picture=True))


class TestUpdateProgress(unittest.TestCase):
    def test_quarters(self):
        import hashlib, io
        from unittest import mock
        from kasa_sr.core import updater
        data = b"x" * 400000
        info = updater.UpdateInfo("9.9.9", "https://example.invalid/k.exe", hashlib.sha256(data).hexdigest()) \
            if hasattr(updater, "UpdateInfo") else None
        if info is None:
            self.skipTest("no UpdateInfo")
        resp = io.BytesIO(data)
        resp.headers = {"Content-Length": str(len(data))}
        resp.__enter__ = lambda s=resp: s
        cm = mock.MagicMock()
        cm.__enter__.return_value = resp
        seen = []
        with mock.patch("urllib.request.urlopen", return_value=cm):
            path = updater.download(info, progress=seen.append)
        import os
        os.remove(path)
        self.assertEqual(seen, [25, 50, 75])


if __name__ == "__main__":
    unittest.main()
