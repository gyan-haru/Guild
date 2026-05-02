import csv
import datetime as dt
import tempfile
import unittest
from pathlib import Path

from saga_scraping.saga_community_report import (
    extract_deadline_metadata,
    infer_region_from_text,
    is_opportunity,
    is_readable_csv_candidate,
    is_supported_csv,
    load_ecosystem_site,
    load_municipal_living,
    load_municipal_procurement,
    load_proposals,
    read_rows,
)


class SagaCommunityReportTestCase(unittest.TestCase):
    def test_is_supported_csv_accepts_site_csv(self):
        self.assertTrue(is_supported_csv("site_saga_smart.csv"))
        self.assertTrue(is_supported_csv("site_sagajikan.csv"))
        self.assertTrue(is_supported_csv("ogi_procurement.csv"))
        self.assertTrue(is_supported_csv("ogi_iju_akiya.csv"))

    def test_is_readable_csv_candidate_rejects_numbers_package(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "saga_proposals.csv"
            path.write_bytes(b"PK\x03\x04Index/Document.iwa")

            self.assertFalse(is_readable_csv_candidate(path))

    def test_is_readable_csv_candidate_rejects_nul_beyond_first_kilobyte(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "press_karatsu.csv"
            path.write_bytes(b"a" * 1500 + b"\x00" + b"rest")

            self.assertFalse(is_readable_csv_candidate(path))

    def test_read_rows_backs_up_nul_corrupted_csv(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "press_karatsu.csv"
            path.write_bytes(b"id,url,title\n1,https://example.com,ok\n2,https://example.com/bad,\x00broken\n")

            rows = read_rows(path)

            self.assertEqual(rows, [])
            backups = list(Path(tmpdir).glob("press_karatsu.csv.bak.*"))
            self.assertEqual(len(backups), 1)
            self.assertFalse(path.exists())

    def test_infer_region_from_text_detects_city_name(self):
        self.assertEqual(
            infer_region_from_text("【伊万里市】山あいの焼き物の里", "地域の未来を紹介"),
            "伊万里市",
        )
        self.assertEqual(
            infer_region_from_text("佐賀県スマート化センター", "県内事業者向けセミナー"),
            "佐賀県",
        )

    def test_load_ecosystem_site_uses_site_name_as_source_label(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "site_sagajikan.csv"
            with path.open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(
                    handle,
                    fieldnames=["id", "サイト名", "種別", "公開日", "タイトル", "リンク", "要約", "取得日時"],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "id": "site_1",
                        "サイト名": "サガジカン",
                        "種別": "イベント",
                        "公開日": "2026-04-01",
                        "タイトル": "【伊万里市】春のマルシェ",
                        "リンク": "https://www.sagajikan.com/event/5967/",
                        "要約": "伊万里市で開催される地域イベントです。",
                        "取得日時": "2026-04-04T16:00:00",
                    }
                )

            items = load_ecosystem_site(path)
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0]["source_type"], "ecosystem_site")
            self.assertEqual(items[0]["source_label"], "サガジカン")
            self.assertEqual(items[0]["region"], "伊万里市")

    def test_load_proposals_accepts_legacy_department_column(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "saga_proposals.csv"
            with path.open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(
                    handle,
                    fieldnames=[
                        "タイトル",
                        "URL",
                        "部署",
                        "事業の趣旨",
                        "委託上限額",
                        "プロポーザル参加申込締切",
                        "企画提案書等提出締切",
                        "取得日時",
                    ],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "タイトル": "広報業務委託に係る企画コンペを実施します",
                        "URL": "https://example.invalid/proposal",
                        "部署": "政策部 広報広聴課",
                        "事業の趣旨": "広報業務を委託するため、企画コンペを実施します。",
                        "委託上限額": "1,000千円",
                        "プロポーザル参加申込締切": "",
                        "企画提案書等提出締切": "令和8年4月30日",
                        "取得日時": "2026-04-10 12:00:00",
                    }
                )

            items = load_proposals(path)
            self.assertEqual(items[0]["department"], "政策部 広報広聴課")
            self.assertEqual(items[0]["deadline_kind"], "提案書提出締切")
            self.assertGreaterEqual(items[0]["deadline_confidence"], 0.9)

    def test_extract_deadline_metadata_prioritizes_proposal_over_question_deadline(self):
        metadata = extract_deadline_metadata(
            "質問の締切は5月10日です。企画提案書の提出期限は5月18日です。",
            default_year=2026,
        )

        self.assertEqual(metadata["deadline_date"], dt.date(2026, 5, 18))
        self.assertEqual(metadata["deadline_kind"], "提案書提出締切")
        self.assertGreaterEqual(metadata["deadline_confidence"], 0.9)
        self.assertIn("企画提案書", metadata["deadline_evidence"])

    def test_extract_deadline_metadata_does_not_treat_question_about_proposal_as_submission(self):
        metadata = extract_deadline_metadata(
            "質問期限 技術提案書に関する事項 令和8年5月18日(月曜日) "
            "技術提案書提出期限 令和8年5月21日(木曜日)",
            default_year=2026,
        )

        self.assertEqual(metadata["deadline_date"], dt.date(2026, 5, 21))
        self.assertEqual(metadata["deadline_kind"], "提案書提出締切")
        self.assertIn("技術提案書提出期限", metadata["deadline_evidence"])

    def test_extract_deadline_metadata_accepts_spaced_japanese_dates(self):
        metadata = extract_deadline_metadata(
            "企画提案書の提出期限 令和8年4月 20日(月)15時まで",
            default_year=2026,
        )

        self.assertEqual(metadata["deadline_date"], dt.date(2026, 4, 20))
        self.assertEqual(metadata["deadline_kind"], "提案書提出締切")

    def test_load_municipal_procurement_uses_procurement_source_type(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "ogi_procurement.csv"
            with path.open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(
                    handle,
                    fieldnames=["id", "自治体", "区分", "トピック", "タイトル", "URL", "更新日", "要約", "本文", "取得元URL", "取得日時"],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "id": "topic_1",
                        "自治体": "小城市",
                        "区分": "調達/プロポーザル",
                        "トピック": "コンペ・プロポーザル",
                        "タイトル": "【5月18日参加表明締め切り】からつスタートアップ創出業務委託プロポーザルを行います",
                        "URL": "https://www.city.ogi.lg.jp/main/9231.html",
                        "更新日": "2026年4月10日",
                        "要約": "一般競争入札・公募型プロポーザル情報 実施中",
                        "本文": "実施中の公募型プロポーザル情報です。",
                        "取得元URL": "https://www.city.ogi.lg.jp/main/3886.html",
                        "取得日時": "2026-04-10T16:56:13",
                    }
                )

            items = load_municipal_procurement(path, "小城市")
            self.assertEqual(items[0]["source_type"], "municipal_procurement")
            self.assertEqual(items[0]["region"], "小城市")
            self.assertEqual(items[0]["deadline_date"], dt.date(2026, 5, 18))
            self.assertEqual(items[0]["deadline_kind"], "参加表明締切")
            self.assertGreaterEqual(items[0]["deadline_confidence"], 0.8)
            self.assertIn("5月18日", items[0]["deadline_evidence"])
            self.assertTrue(is_opportunity(items[0], today=dt.date(2026, 4, 11)))

    def test_load_municipal_living_uses_living_source_type(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "ogi_iju_akiya.csv"
            with path.open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(
                    handle,
                    fieldnames=["id", "自治体", "区分", "トピック", "タイトル", "URL", "更新日", "要約", "本文", "取得元URL", "取得日時"],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "id": "living_1",
                        "自治体": "小城市",
                        "区分": "移住/空き家",
                        "トピック": "空き家,移住",
                        "タイトル": "空き家バンク登録物件を募集しています",
                        "URL": "https://www.city.ogi.lg.jp/main/20852.html",
                        "更新日": "2026年4月10日",
                        "要約": "空き家バンクの登録募集を行っています。",
                        "本文": "空き家バンクの登録募集を行っています。",
                        "取得元URL": "https://www.city.ogi.lg.jp/main/20850.html",
                        "取得日時": "2026-04-10T12:00:00",
                    }
                )

            items = load_municipal_living(path, "小城市")
            self.assertEqual(items[0]["source_type"], "municipal_living")
            self.assertEqual(items[0]["region"], "小城市")
            self.assertIn("空き家", items[0]["search_topics"])

    def test_is_opportunity_rejects_closed_reference_and_followup_proposals_without_live_deadline(self):
        closed = {
            "source_type": "proposal",
            "title": "広報業務委託に係る企画コンペ結果をお知らせします",
            "summary": "",
            "deadline_date": None,
            "published_date": dt.date(2026, 4, 10),
        }
        followup = {
            "source_type": "proposal",
            "title": "【質問回答】広報業務委託に係るプロポーザルの質問への回答を掲載します",
            "summary": "",
            "deadline_date": None,
            "published_date": dt.date(2026, 4, 10),
        }
        reference = {
            "source_type": "municipal_procurement",
            "title": "鹿島市公募型プロポーザル方式実施要綱",
            "summary": "",
            "deadline_date": None,
            "published_date": dt.date(2026, 4, 10),
        }

        self.assertFalse(is_opportunity(closed, today=dt.date(2026, 4, 11)))
        self.assertFalse(is_opportunity(reference, today=dt.date(2026, 4, 11)))
        self.assertFalse(is_opportunity(followup, today=dt.date(2026, 4, 11)))


if __name__ == "__main__":
    unittest.main()
