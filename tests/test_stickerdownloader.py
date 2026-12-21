import unittest
from util.stickerdownloader import extract_product_id, parse_product_meta, sanitize_sticker_name


class TestStickerDownloaderMeta(unittest.TestCase):
    def test_extract_product_id_valid(self):
        self.assertEqual(
            extract_product_id("https://store.line.me/stickershop/product/12345/zh-Hant"),
            "12345",
        )
        self.assertEqual(
            extract_product_id("  https://store.line.me/stickershop/product/999999  "),
            "999999",
        )

    def test_extract_product_id_invalid(self):
        self.assertIsNone(extract_product_id(""))
        self.assertIsNone(extract_product_id("https://store.line.me/home/zh-Hant"))
        self.assertIsNone(extract_product_id("https://example.com/stickershop/product/123"))
        self.assertIsNone(extract_product_id("https://store.line.me/stickershop/product/abc"))

    def test_parse_static_stickers_and_order(self):
        meta = {
            "title": {"zh_TW": "測試貼圖", "en": "Test"},
            "hasAnimation": False,
            "stickerResourceType": "STATIC",
            "stickers": [{"id": 300}, {"id": 100}, {"id": 200}],
        }
        title, urls = parse_product_meta(meta)
        self.assertEqual(title, "測試貼圖")
        self.assertEqual(
            urls,
            [
                "https://stickershop.line-scdn.net/stickershop/v1/sticker/300/android/sticker.png",
                "https://stickershop.line-scdn.net/stickershop/v1/sticker/100/android/sticker.png",
                "https://stickershop.line-scdn.net/stickershop/v1/sticker/200/android/sticker.png",
            ],
        )

    def test_parse_animation_stickers(self):
        meta = {
            "title": {"en": "Anim Pack"},
            "hasAnimation": True,
            "stickerResourceType": "ANIMATION",
            "stickers": [{"id": 1}],
        }
        title, urls = parse_product_meta(meta)
        self.assertEqual(title, "Anim Pack")
        self.assertEqual(
            urls,
            ["https://stickershop.line-scdn.net/stickershop/v1/sticker/1/android/sticker_animation.png"],
        )

    def test_parse_popup_sound_stickers(self):
        meta = {
            "title": {},
            "hasAnimation": False,
            "stickerResourceType": "POPUP_SOUND",
            "stickers": [{"id": 42}],
        }
        title, urls = parse_product_meta(meta)
        self.assertEqual(title, "LineSticker")
        self.assertEqual(
            urls,
            ["https://stickershop.line-scdn.net/stickershop/v1/sticker/42/android/sticker_popup.png"],
        )


class TestSanitizeStickerName(unittest.TestCase):
    def test_chinese_and_alnum(self):
        self.assertEqual(sanitize_sticker_name("「收到！」 OK~ 123"), "收到OK123")

    def test_truncates_to_15_chars(self):
        self.assertEqual(sanitize_sticker_name("一二三四五六七八九十一二三四五六七八"), "一二三四五六七八九十一二三四五")

    def test_windows_reserved_names_rejected(self):
        for name in ("CON", "con", "NUL", "PRN", "AUX", "COM1", "com9", "LPT1", "lpt9"):
            self.assertEqual(sanitize_sticker_name(name), "", f"Expected empty for {name}")

    def test_empty_or_punctuation_only(self):
        self.assertEqual(sanitize_sticker_name(""), "")
        self.assertEqual(sanitize_sticker_name("   !!!???...  "), "")


if __name__ == "__main__":
    unittest.main()
