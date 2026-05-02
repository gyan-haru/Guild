from __future__ import annotations

import unittest

from scripts.import_scraping_csv_to_guild_os import (
    dedupe_items,
    discover_known_scraping_csv_paths,
    parse_budget_amount,
    parse_deadline_at,
    row_to_opportunity_item,
)


class ScrapingImportAdapterTests(unittest.TestCase):
    def test_parse_budget_amount_supports_yen_and_man_yen(self) -> None:
        self.assertEqual(parse_budget_amount("3,000,000円"), 3_000_000)
        self.assertEqual(parse_budget_amount("300万円"), 3_000_000)
        self.assertEqual(parse_budget_amount("1.5億円"), 150_000_000)

    def test_parse_deadline_at_supports_reiwa_and_western_dates(self) -> None:
        self.assertEqual(parse_deadline_at("令和8年5月31日 17時00分"), "2026-05-31T17:00:00+09:00")
        self.assertEqual(parse_deadline_at("2026/05/31 17:00"), "2026-05-31T17:00:00+09:00")

    def test_row_to_opportunity_item_maps_scraper_csv_fields(self) -> None:
        item = row_to_opportunity_item(
            {
                "タイトル": "地域回遊企画プロポーザル",
                "URL": "https://example.com/proposal/1",
                "通知区分": "proposal",
                "検索トピック": "地域 / 観光",
                "事業の趣旨": "地域の回遊を促す企画を募集する。",
                "委託上限額": "300万円",
                "企画提案書等提出締切": "令和8年5月31日",
                "担当部署": "佐賀県 政策部",
                "担当者名": "山田",
                "取得日時": "2026-04-30 12:00:00",
            }
        )

        self.assertIsNotNone(item)
        assert item is not None
        self.assertEqual(item["title"], "地域回遊企画プロポーザル")
        self.assertEqual(item["host"], "佐賀県 政策部")
        self.assertEqual(item["budget_amount"], 3_000_000)
        self.assertEqual(item["deadline_at"], "2026-05-31T23:59:00+09:00")
        self.assertEqual(item["source_url"], "https://example.com/proposal/1")
        self.assertIn("検索トピック: 地域 / 観光", item["requirements_text"])

    def test_row_to_opportunity_item_maps_municipal_event_csv_fields(self) -> None:
        item = row_to_opportunity_item(
            {
                "id": "event_001",
                "市町": "佐賀市",
                "イベント名": "MINIATURE LIFE展2",
                "期間": "2026-03-19〜2026-05-10",
                "場所": "佐賀県立美術館",
                "リンク": "https://example.com/events/1",
                "情報元": "佐賀新聞",
                "要約": "2026-03-19〜2026-05-10 / 【佐賀市】佐賀県立美術館",
                "取得日時": "2026-04-08T17:28:43",
            },
            source_hint="saga_events.csv",
        )

        self.assertIsNotNone(item)
        assert item is not None
        self.assertEqual(item["type"], "event")
        self.assertEqual(item["title"], "MINIATURE LIFE展2")
        self.assertEqual(item["host"], "佐賀市")
        self.assertEqual(item["category"], "event")
        self.assertEqual(item["deadline_at"], "2026-03-19T23:59:00+09:00")
        self.assertIn("場所: 佐賀県立美術館", item["requirements_text"])

    def test_row_to_opportunity_item_maps_press_release_csv_fields(self) -> None:
        item = row_to_opportunity_item(
            {
                "id": "press_001",
                "url": "https://example.com/press/1",
                "title": "市長定例記者会見を実施しました",
                "update_date": "令和8年4月30日",
                "body": "市政に関する発表を行いました。",
                "summary": "市政発表",
                "source_type": "municipal_press",
            },
            source_hint="press_tosu.csv",
        )

        self.assertIsNotNone(item)
        assert item is not None
        self.assertEqual(item["type"], "press_release")
        self.assertEqual(item["host"], "municipal_press")
        self.assertEqual(item["category"], "press_release")
        self.assertIsNone(item["deadline_at"])

    def test_discover_known_scraping_csv_paths_finds_nested_event_files(self) -> None:
        from tempfile import TemporaryDirectory
        from pathlib import Path

        with TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            nested = root / "scraping_data"
            nested.mkdir()
            (root / "saga_proposals.csv").write_text("タイトル,URL\n案件,https://example.com\n", encoding="utf-8")
            (nested / "saga_events.csv").write_text("イベント名,リンク\n催し,https://example.com/e\n", encoding="utf-8")
            (root / "ignored.txt").write_text("ignore", encoding="utf-8")

            paths = discover_known_scraping_csv_paths(root)

        self.assertEqual([path.name for path in paths], ["saga_proposals.csv", "saga_events.csv"])

    def test_dedupe_items_keeps_last_item_for_same_source_url(self) -> None:
        items = [
            {"source_url": "https://example.com/1", "title": "old"},
            {"source_url": "https://example.com/2", "title": "second"},
            {"source_url": "https://example.com/1", "title": "new"},
        ]

        deduped = dedupe_items(items)

        self.assertEqual(len(deduped), 2)
        self.assertEqual(deduped[0]["title"], "new")
        self.assertEqual(deduped[1]["title"], "second")

    def test_row_to_opportunity_item_skips_incomplete_rows(self) -> None:
        self.assertIsNone(row_to_opportunity_item({"タイトル": "", "URL": "https://example.com"}))
        self.assertIsNone(row_to_opportunity_item({"タイトル": "案件", "URL": ""}))


if __name__ == "__main__":
    unittest.main()
