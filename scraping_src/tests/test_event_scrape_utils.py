import unittest

from saga_scraping.event_scrape_utils import (
    extract_actual_url,
    infer_municipality,
    is_social_url,
    should_keep_search_result,
)


class EventScrapeUtilsTestCase(unittest.TestCase):
    def test_infer_municipality_uses_exact_city_name(self):
        self.assertEqual(infer_municipality("旭ヶ岡公園桜まつり", "鹿島市", ""), "鹿島市")
        self.assertEqual(infer_municipality("祐徳門前春まつり", "嬉野市", ""), "嬉野市")

    def test_extract_actual_url_decodes_duckduckgo_redirect(self):
        raw_url = (
            "https://duckduckgo.com/l/?uddg="
            "https%3A%2F%2Fwww.asobo-saga.jp%2Fevents%2Fdetail%2F123"
        )
        self.assertEqual(
            extract_actual_url(raw_url),
            "https://www.asobo-saga.jp/events/detail/123",
        )

    def test_should_keep_search_result_rejects_non_event_guides(self):
        self.assertFalse(
            should_keep_search_result(
                title="Instagram ハッシュタグ運用完全ガイド",
                snippet="佐賀市の集客方法と運用方法を解説",
                url="https://example.com/guide",
                region="佐賀市",
                social_only=False,
            )
        )

    def test_should_keep_search_result_accepts_social_event_result(self):
        self.assertTrue(
            should_keep_search_result(
                title="佐賀市さくらまつり",
                snippet="4月6日に開催。佐賀市でマルシェとライブを実施",
                url="https://www.instagram.com/p/abc123/",
                region="佐賀市",
                social_only=True,
            )
        )
        self.assertTrue(is_social_url("https://www.instagram.com/p/abc123/"))


if __name__ == "__main__":
    unittest.main()
