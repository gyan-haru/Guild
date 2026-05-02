import csv
import os
import tempfile
import unittest
from unittest import mock

from saga_scraping.press_release_utils import (
    MUNICIPAL_PRESS_FIELDNAMES,
    append_press_csv,
    BODY_PLACEHOLDER,
    detect_press_topics,
    enrich_press_record,
    extract_detail_page,
    is_same_domain_url,
    prtimes_enabled,
    summarize_article_text,
    text_mentions_keyword,
)


class PressReleaseUtilsTestCase(unittest.TestCase):
    def test_is_same_domain_url_rejects_external_domain(self):
        self.assertTrue(
            is_same_domain_url(
                "https://www.city.saga-kashima.lg.jp/main/30511.html",
                "https://www.city.saga-kashima.lg.jp/uploaded/attachment/1.pdf",
            )
        )
        self.assertFalse(
            is_same_domain_url(
                "https://www.city.saga-kashima.lg.jp/main/30511.html",
                "https://prtimes.jp/main/html/rd/p/000000001.000000001.html",
            )
        )

    def test_text_mentions_keyword_requires_exact_municipality_name(self):
        self.assertTrue(text_mentions_keyword("佐賀県鹿島市でイベントを開催", "鹿島市"))
        self.assertFalse(text_mentions_keyword("鹿嶋市でイベントを開催", "鹿島市"))
        self.assertFalse(text_mentions_keyword("鹿島建設が発表", "鹿島市"))

    def test_prtimes_enabled_by_default(self):
        with mock.patch.dict("os.environ", {}, clear=True):
            self.assertTrue(prtimes_enabled())

    def test_prtimes_can_be_disabled_via_env(self):
        with mock.patch.dict("os.environ", {"ENABLE_MUNICIPAL_PRTIMES": "0"}, clear=True):
            self.assertFalse(prtimes_enabled())

    def test_summarize_article_text_skips_metadata(self):
        text = """
        更新日 2026年4月8日
        担当課 政策部
        空き家バンクの登録物件を募集しています。移住希望者とのマッチングを進めます。
        """

        self.assertEqual(
            summarize_article_text(text),
            "空き家バンクの登録物件を募集しています。移住希望者とのマッチングを進めます。",
        )

    def test_detect_press_topics_finds_proposal_and_migration_themes(self):
        topics = detect_press_topics(
            "公募型プロポーザルの実施について",
            "空き家バンクと移住定住の相談会を開催します。",
        )

        self.assertIn("コンペ・プロポーザル", topics)
        self.assertIn("空き家", topics)
        self.assertIn("移住", topics)

    def test_enrich_press_record_adds_summary_and_topic_flags(self):
        record = {
            "id": "123",
            "url": "https://example.jp/news/123",
            "title": "空き家バンク登録者募集",
            "update_date": "2026年4月8日",
            "body": BODY_PLACEHOLDER,
        }

        with mock.patch(
            "saga_scraping.press_release_utils.extract_detail_page",
            return_value=("空き家バンク登録者を募集します。移住定住相談も受け付けます。", "2026年4月8日"),
        ):
            enriched = enrich_press_record(record)

        self.assertEqual(
            enriched["summary"],
            "空き家バンク登録者を募集します。移住定住相談も受け付けます。",
        )
        self.assertEqual(enriched["is_akiya_related"], "1")
        self.assertEqual(enriched["is_iju_related"], "1")
        self.assertEqual(enriched["source_type"], "official")

    def test_append_press_csv_upgrades_old_header(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "press_test.csv")
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=["id", "url", "title", "update_date", "body"])
                writer.writeheader()
                writer.writerow(
                    {
                        "id": "old-1",
                        "url": "https://example.jp/old",
                        "title": "旧記事",
                        "update_date": "2026年4月8日",
                        "body": "旧本文",
                    }
                )

            append_press_csv(
                [
                    {
                        "id": "new-1",
                        "url": "https://example.jp/new",
                        "title": "新記事",
                        "update_date": "2026年4月9日",
                        "body": "新本文",
                        "summary": "新しい要約",
                        "topics": "コンペ・プロポーザル",
                        "search_topics": "観光,教育",
                        "action_type": "proposal",
                        "is_proposal_related": "1",
                        "is_akiya_related": "0",
                        "is_iju_related": "0",
                        "source_type": "official",
                    }
                ],
                path,
            )

            with open(path, "r", newline="", encoding="utf-8") as handle:
                reader = csv.DictReader(handle)
                rows = list(reader)

            self.assertEqual(reader.fieldnames, MUNICIPAL_PRESS_FIELDNAMES)
            self.assertEqual(rows[0]["id"], "old-1")
            self.assertEqual(rows[1]["summary"], "新しい要約")
            self.assertEqual(rows[1]["action_type"], "proposal")

    def test_append_press_csv_strips_nul_bytes_from_values(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "press_test.csv")

            append_press_csv(
                [
                    {
                        "id": "new-1",
                        "url": "https://example.jp/new",
                        "title": "新記事",
                        "update_date": "2026年4月9日",
                        "body": "本文\x00です",
                        "summary": "要約\x00です",
                        "topics": "",
                        "search_topics": "",
                        "action_type": "general",
                        "is_proposal_related": "0",
                        "is_akiya_related": "0",
                        "is_iju_related": "0",
                        "source_type": "official",
                    }
                ],
                path,
            )

            with open(path, "rb") as handle:
                raw_bytes = handle.read()
            self.assertNotIn(b"\x00", raw_bytes)

            with open(path, "r", newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))

            self.assertEqual(rows[0]["body"], "本文です")
            self.assertEqual(rows[0]["summary"], "要約です")

    def test_extract_detail_page_skips_pdf_response(self):
        response = mock.Mock()
        response.raise_for_status.return_value = None
        response.headers = {"Content-Type": "application/pdf"}
        response.content = b"%PDF-1.7 binary"

        with mock.patch("saga_scraping.press_release_utils.requests.get", return_value=response):
            body, update_date = extract_detail_page("https://example.jp/file.pdf")

        self.assertEqual(body, "")
        self.assertEqual(update_date, "")


if __name__ == "__main__":
    unittest.main()
