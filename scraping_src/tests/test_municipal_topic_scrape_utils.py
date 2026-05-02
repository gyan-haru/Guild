import csv
import tempfile
import unittest
from unittest.mock import patch

from saga_scraping.municipal_topic_scrape_utils import (
    LIVING_KEYWORDS,
    PROCUREMENT_KEYWORDS,
    TOPIC_CONFIGS,
    append_topic_csv,
    build_discord_message,
    build_topic_record,
    dedupe_records,
    extract_candidate_links_from_html,
    is_relevant_for_group,
    load_existing_ids,
    normalize_url,
    send_discord_notifications,
)


class MunicipalTopicScrapeUtilsTest(unittest.TestCase):
    def test_extract_candidate_links_filters_by_keyword_and_domain(self) -> None:
        html = """
        <html>
          <body>
            <main id="mainBlock">
              <a href="/main/597.html">入札情報</a>
              <a href="/main/12345.html">佐賀市空き家バンク制度</a>
              <a href="/main/file.pdf">入札公告PDF</a>
              <a href="https://example.com/other">入札外部サイト</a>
            </main>
          </body>
        </html>
        """

        urls = extract_candidate_links_from_html(
            html,
            source_url="https://www.city.saga.lg.jp/main/25.html",
            keywords=LIVING_KEYWORDS,
        )

        self.assertIn("https://www.city.saga.lg.jp/main/25.html", urls)
        self.assertIn("https://www.city.saga.lg.jp/main/12345.html", urls)
        self.assertNotIn("https://www.city.saga.lg.jp/main/file.pdf", urls)
        self.assertNotIn("https://example.com/other", urls)

    def test_is_relevant_for_group_uses_keywords(self) -> None:
        self.assertTrue(
            is_relevant_for_group(
                group_slug="procurement",
                title="公募型プロポーザルのお知らせ",
                body="事業者を募集します。",
                keywords=PROCUREMENT_KEYWORDS,
            )
        )
        self.assertTrue(
            is_relevant_for_group(
                group_slug="living",
                title="空き家バンク制度について",
                body="移住支援情報を掲載しています。",
                keywords=LIVING_KEYWORDS,
            )
        )
        self.assertFalse(
            is_relevant_for_group(
                group_slug="living",
                title="イベント情報",
                body="市民向けの催しです。",
                keywords=LIVING_KEYWORDS,
            )
        )
        self.assertFalse(
            is_relevant_for_group(
                group_slug="procurement",
                title="【審査結果】業務委託公募型プロポーザル",
                body="審査結果を掲載します。",
                keywords=PROCUREMENT_KEYWORDS,
            )
        )
        self.assertFalse(
            is_relevant_for_group(
                group_slug="living",
                title="空き家対策室",
                body="担当部署の一覧です。",
                keywords=LIVING_KEYWORDS,
            )
        )

    def test_normalize_url_canonicalizes_scheme_and_main_php(self) -> None:
        self.assertEqual(
            normalize_url("http://www.city.ogi.lg.jp/main.php/20852.html"),
            "https://www.city.ogi.lg.jp/main/20852.html",
        )

    def test_dedupe_records_prefers_longer_body(self) -> None:
        first = build_topic_record(
            municipality="佐賀市",
            group_label="調達/プロポーザル",
            source_url="https://example.com/source",
            page_url="https://example.com/item",
            title="入札情報",
            update_date="2026-04-09",
            body="短い本文",
        )
        second = build_topic_record(
            municipality="佐賀市",
            group_label="調達/プロポーザル",
            source_url="https://example.com/source",
            page_url="https://example.com/item",
            title="入札情報",
            update_date="2026-04-09",
            body="より詳しい本文です。より詳しい本文です。",
        )

        deduped = dedupe_records([first, second])
        self.assertEqual(len(deduped), 1)
        self.assertIn("より詳しい本文", deduped[0]["本文"])

    def test_append_topic_csv_and_load_existing_ids(self) -> None:
        record = build_topic_record(
            municipality="小城市",
            group_label="移住/空き家",
            source_url="https://example.com/source",
            page_url="https://example.com/item",
            title="移住支援金",
            update_date="2026-04-09",
            body="県外からの移住者に対する支援金制度です。",
        )

        with tempfile.TemporaryDirectory() as tmp_dir:
            path = f"{tmp_dir}/ogi_iju_akiya.csv"
            append_topic_csv([record], path)
            ids = load_existing_ids(path)

            with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.DictReader(handle))

            self.assertEqual(len(rows), 1)
            self.assertEqual(ids, {record["id"]})

    def test_build_discord_message_contains_expected_fields(self) -> None:
        record = build_topic_record(
            municipality="佐賀市",
            group_label="調達/プロポーザル",
            source_url="https://example.com/source",
            page_url="https://example.com/item",
            title="公募型プロポーザルのお知らせ",
            update_date="2026-04-09",
            body="委託事業者を募集します。",
        )
        message = build_discord_message(record)
        self.assertIn("佐賀市", message)
        self.assertIn("調達/プロポーザル", message)
        self.assertIn("公募型プロポーザル", message)
        self.assertIn("https://example.com/item", message)

    @patch("saga_scraping.municipal_topic_scrape_utils.requests.post")
    def test_send_discord_notifications_skips_placeholder(self, mock_post) -> None:
        record = build_topic_record(
            municipality="唐津市",
            group_label="移住/空き家",
            source_url="https://example.com/source",
            page_url="https://example.com/item",
            title="空き家バンク制度",
            update_date="2026-04-09",
            body="移住者向け住まい情報です。",
        )
        send_discord_notifications([record], "https://example.invalid/webhooks/test")
        mock_post.assert_not_called()

    def test_topic_configs_have_webhook_envs(self) -> None:
        webhook_envs = {
            config.procurement.webhook_env
            for config in TOPIC_CONFIGS.values()
        } | {
            config.living.webhook_env
            for config in TOPIC_CONFIGS.values()
        }
        self.assertEqual(len(webhook_envs), len(TOPIC_CONFIGS) * 2)


if __name__ == "__main__":
    unittest.main()
