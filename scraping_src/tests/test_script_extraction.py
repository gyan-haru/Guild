import io
import csv
import datetime
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from saga_scraping.script import (
    add_proposal_link,
    append_to_csv,
    backup_invalid_csv_file,
    build_schedule_calendar_fields,
    build_google_calendar_import_rows,
    build_discord_message_for_item,
    detect_existing_csv_encoding,
    discover_attachment_links_from_html,
    discover_department_list_sources_from_html,
    extract_proposal_schedule_fields,
    extract_zip_text_from_bytes,
    find_budget,
    find_deadline,
    find_purpose,
    format_department_source_line,
    merge_proposal_llm_fields,
    normalize_text,
    should_use_proposal_llm_enrichment,
    summarize_text,
)


class ScriptExtractionTestCase(unittest.TestCase):
    def test_normalize_text_preserves_company_words_with_kanji_numbers(self):
        self.assertEqual(
            normalize_text("一般社団法人ランドスケープコンサルタンツ協会 株式会社電通九州"),
            "一般社団法人ランドスケープコンサルタンツ協会 株式会社電通九州",
        )
        self.assertEqual(normalize_text("令和七年十一月二十日"), "令和7年11月20日")

    def test_find_budget_supports_thousand_yen_units(self):
        text = """
        4 見積条件
        委託上限額 2,196千円（消費税及び地方消費税を含む）
        """

        self.assertEqual(find_budget(text), "2,196千円 (2,196,000円)")

    def test_find_budget_supports_man_yen_units(self):
        text = """
        予定価格
        385万円以内
        """

        self.assertEqual(find_budget(text), "385万円 (3,850,000円)")

    def test_find_budget_ignores_contract_guarantee_noise(self):
        text = """
        契約保証金 契約金額の100分の10以上
        予定価格 12,304千円
        """

        self.assertEqual(find_budget(text), "12,304千円 (12,304,000円)")

    def test_find_budget_handles_keyword_amount_split_across_lines(self):
        text = """
        実施要領
        委託上限額
        3,850,000円（税込）
        """

        self.assertEqual(find_budget(text), "3,850,000円")

    def test_find_deadline_prefers_submission_over_question_deadline(self):
        text = """
        質問書提出期限 令和8年4月5日
        企画提案書等提出期限 令和8年4月20日
        """

        self.assertEqual(
            find_deadline(
                text,
                ["企画提案書等提出締切", "企画提案書提出締切", "提案書提出", "企画書提出"],
            ),
            "令和8年4月20日",
        )

    def test_extract_proposal_schedule_fields_supports_calendar_milestones(self):
        text = """
        質問書提出期限 令和8年4月5日
        オリエンテーション参加申込期限 令和8年4月10日
        オリエンテーション日時 令和8年4月15日 14:00
        参加資格確認申請書等提出期限 令和8年4月20日 必着
        提案書等提出期限 令和8年4月30日 17時まで
        審査会日時 令和8年5月10日 13時30分
        """

        fields = extract_proposal_schedule_fields(text)

        self.assertEqual(fields["オリエンテーション参加申込期限"], "令和8年4月10日")
        self.assertEqual(fields["オリエンテーション日時"], "令和8年4月15日 14:00")
        self.assertEqual(fields["参加資格確認申請書等提出期限"], "令和8年4月20日 必着")
        self.assertEqual(fields["提案書等提出期限"], "令和8年4月30日 17時まで")
        self.assertEqual(fields["審査会日時"], "令和8年5月10日 13時30分")
        self.assertEqual(fields["プロポーザル参加申込締切"], "令和8年4月20日 必着")
        self.assertEqual(fields["企画提案書等提出締切"], "令和8年4月30日 17時まで")

    def test_extract_proposal_schedule_fields_supports_split_label_and_datetime_lines(self):
        text = """
        オリエンテーション
        参加申込期限
        令和8年4月10日
        オリエンテーション日時
        令和8年4月15日
        14:00
        参加資格確認申請書等
        提出期限
        令和8年4月20日
        提案書等提出期限
        令和8年4月30日
        17時まで
        審査会
        令和8年5月10日
        13時30分
        """

        fields = extract_proposal_schedule_fields(text)

        self.assertEqual(fields["オリエンテーション参加申込期限"], "令和8年4月10日")
        self.assertEqual(fields["オリエンテーション日時"], "令和8年4月15日 14:00")
        self.assertEqual(fields["参加資格確認申請書等提出期限"], "令和8年4月20日")
        self.assertEqual(fields["提案書等提出期限"], "令和8年4月30日 17時まで")
        self.assertEqual(fields["審査会日時"], "令和8年5月10日 13時30分")

    def test_build_schedule_calendar_fields_normalizes_google_calendar_columns(self):
        schedule_fields = {
            "オリエンテーション参加申込期限": "令和8年4月10日",
            "オリエンテーション日時": "令和8年4月15日 14:00",
            "参加資格確認申請書等提出期限": "令和8年4月20日 必着",
            "提案書等提出期限": "令和8年4月30日 17時まで",
            "審査会日時": "令和8年5月10日 13時30分",
        }

        calendar_fields = build_schedule_calendar_fields(schedule_fields, default_year=2026)

        self.assertEqual(
            calendar_fields["オリエンテーション参加申込期限_開始日時"],
            "2026-04-10T00:00+09:00",
        )
        self.assertEqual(
            calendar_fields["オリエンテーション参加申込期限_終了日時"],
            "2026-04-11T00:00+09:00",
        )
        self.assertEqual(calendar_fields["オリエンテーション参加申込期限_終日"], "TRUE")
        self.assertEqual(
            calendar_fields["オリエンテーション日時_開始日時"],
            "2026-04-15T14:00+09:00",
        )
        self.assertEqual(
            calendar_fields["オリエンテーション日時_終了日時"],
            "2026-04-15T15:00+09:00",
        )
        self.assertEqual(calendar_fields["オリエンテーション日時_終日"], "FALSE")
        self.assertEqual(
            calendar_fields["提案書等提出期限_開始日時"],
            "2026-04-30T17:00+09:00",
        )
        self.assertEqual(
            calendar_fields["提案書等提出期限_終了日時"],
            "2026-04-30T18:00+09:00",
        )
        self.assertEqual(calendar_fields["提案書等提出期限_終日"], "FALSE")
        self.assertEqual(
            calendar_fields["審査会日時_開始日時"],
            "2026-05-10T13:30+09:00",
        )
        self.assertEqual(
            calendar_fields["審査会日時_終了日時"],
            "2026-05-10T14:30+09:00",
        )
        self.assertEqual(calendar_fields["審査会日時_終日"], "FALSE")

    def test_build_schedule_calendar_fields_supports_era_first_year(self):
        calendar_fields = build_schedule_calendar_fields(
            {"審査会日時": "令和元年5月10日 13時"},
            default_year=2026,
        )

        self.assertEqual(
            calendar_fields["審査会日時_開始日時"],
            "2019-05-10T13:00+09:00",
        )
        self.assertEqual(calendar_fields["審査会日時_終日"], "FALSE")

    def test_build_google_calendar_import_rows_expands_schedule_fields(self):
        record = {
            "タイトル": "案件A",
            "URL": "https://example.com/a",
            "事業の趣旨": "高校生向けの実証事業です。",
            "委託上限額": "100万円",
            "担当部署": "政策部",
            "担当者名": "山田",
            "オリエンテーション参加申込期限": "令和8年4月10日",
            "オリエンテーション日時": "令和8年4月15日 14:00",
            "参加資格確認申請書等提出期限": "令和8年4月20日 必着",
            "提案書等提出期限": "令和8年4月30日 17時まで",
            "審査会日時": "令和8年5月10日 13時30分",
            "取得日時": "2026-04-13 10:00:00",
        }

        rows = build_google_calendar_import_rows(
            [record],
            now=datetime.datetime(2026, 4, 1, 9, 0, tzinfo=datetime.timezone(datetime.timedelta(hours=9))),
        )

        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[0]["Subject"], "オリエンテーション参加申込期限: 案件A")
        self.assertEqual(rows[0]["Start Date"], "04/10/2026")
        self.assertEqual(rows[0]["End Date"], "04/10/2026")
        self.assertEqual(rows[0]["All Day Event"], "True")

        orientation_row = next(row for row in rows if row["Subject"] == "オリエンテーション: 案件A")
        self.assertEqual(orientation_row["Start Time"], "2:00 PM")
        self.assertEqual(orientation_row["End Time"], "3:00 PM")
        self.assertEqual(orientation_row["All Day Event"], "False")
        self.assertIn("案件URL: https://example.com/a", orientation_row["Description"])

    def test_build_google_calendar_import_rows_skips_past_milestones(self):
        record = {
            "タイトル": "案件A",
            "URL": "https://example.com/a",
            "オリエンテーション参加申込期限": "令和8年4月10日",
            "審査会日時": "令和8年5月10日 13時30分",
            "取得日時": "2026-04-13 10:00:00",
        }

        rows = build_google_calendar_import_rows(
            [record],
            now=datetime.datetime(2026, 5, 11, 9, 0, tzinfo=datetime.timezone(datetime.timedelta(hours=9))),
        )

        self.assertEqual(rows, [])

    def test_discover_attachment_links_from_html_finds_embedded_pdf_and_zip(self):
        html = """
        <html>
            <body>
                <iframe src="/viewer/web/viewer.html?file=/uploads/main_guideline.pdf"></iframe>
                <object data="/files/spec.pdf#toolbar=0"></object>
                <a href="/downloads/forms.zip?rev=2">様式一式</a>
            </body>
        </html>
        """

        pdf_links, zip_links = discover_attachment_links_from_html(
            html,
            "https://www.pref.saga.lg.jp/kiji003123456/index.html",
        )

        self.assertEqual(
            pdf_links,
            [
                "https://www.pref.saga.lg.jp/uploads/main_guideline.pdf",
                "https://www.pref.saga.lg.jp/files/spec.pdf",
            ],
        )
        self.assertEqual(zip_links, ["https://www.pref.saga.lg.jp/downloads/forms.zip?rev=2"])

    def test_extract_zip_text_from_bytes_combines_multiple_pdfs(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("募集要領.pdf", b"first")
            archive.writestr("仕様書.pdf", b"second")

        def fake_extract_pdf_text_from_bytes(pdf_bytes, source_name=""):
            if source_name == "募集要領.pdf":
                return "参加申込締切\n令和8年4月10日"
            if source_name == "仕様書.pdf":
                return "企画提案書等提出期限\n令和8年4月20日\n委託上限額\n385万円"
            return ""

        with patch("saga_scraping.script.extract_pdf_text_from_bytes", side_effect=fake_extract_pdf_text_from_bytes):
            combined_text = extract_zip_text_from_bytes(buffer.getvalue(), archive_label="bundle.zip")

        self.assertEqual(
            find_deadline(
                combined_text,
                ["参加申込締切", "参加申込書", "参加資格確認申請書", "入札参加"],
            ),
            "令和8年4月10日",
        )
        self.assertEqual(
            find_deadline(
                combined_text,
                ["企画提案書等提出締切", "企画提案書提出締切", "提案書提出", "企画書提出"],
            ),
            "令和8年4月20日",
        )
        self.assertEqual(find_budget(combined_text), "385万円 (3,850,000円)")

    def test_find_purpose_stops_before_next_section(self):
        text = """
        1 目的
        高校生の県内就職促進に向けて、県内企業の魅力を体感できる機会をつくる。
        2 業務内容
        仕様書のとおり
        """

        self.assertEqual(
            find_purpose(text),
            "高校生の県内就職促進に向けて、県内企業の魅力を体感できる機会をつくる。",
        )

    def test_summarize_text_skips_metadata_lines(self):
        text = """
        記事タイトル
        最終更新日:
        2026年3月27日
        担当者 山田
        県内就職促進のため、高校生向け企業訪問ツアーを企画運営する事業者を募集します。
        """

        self.assertEqual(
            summarize_text(text, title="記事タイトル"),
            "県内就職促進のため、高校生向け企業訪問ツアーを企画運営する事業者を募集します。",
        )

    def test_should_use_proposal_llm_enrichment_when_core_fields_missing(self):
        self.assertTrue(
            should_use_proposal_llm_enrichment(
                purpose_str="",
                budget_str="",
                app_deadline_str="",
                sub_deadline_str="",
                dept_str="",
            )
        )

    def test_should_not_use_proposal_llm_enrichment_when_core_fields_exist(self):
        self.assertFalse(
            should_use_proposal_llm_enrichment(
                purpose_str="高校生向け企業訪問ツアーを企画運営する事業者を募集します。",
                budget_str="385万円 (3,850,000円)",
                app_deadline_str="令和8年4月10日",
                sub_deadline_str="令和8年4月20日",
                dept_str="産業政策課",
            )
        )

    def test_merge_proposal_llm_fields_only_fills_missing_values(self):
        proposal_record = {
            "タイトル": "高校生向け企業訪問ツアーの参加事業者を募集",
            "URL": "https://example.invalid/news/123",
            "事業の趣旨": "",
            "委託上限額": "385万円 (3,850,000円)",
            "プロポーザル参加申込締切": "",
            "企画提案書等提出締切": "令和8年4月20日",
            "担当部署": "",
            "担当者名": "",
            "担当者ID": "",
            "取得日時": "2026-04-07 10:00:00",
        }
        enrichment = {
            "purpose_summary": "高校生の県内就職促進に向けた企業訪問ツアーの運営事業者を募集します。",
            "budget": "999万円",
            "application_deadline": "令和8年4月10日",
            "submission_deadline": "令和8年4月30日",
            "department": "産業政策課",
            "contact_person": "山田",
        }

        merged = merge_proposal_llm_fields(proposal_record, enrichment)

        self.assertEqual(
            merged["事業の趣旨"],
            "高校生の県内就職促進に向けた企業訪問ツアーの運営事業者を募集します。",
        )
        self.assertEqual(merged["委託上限額"], "385万円 (3,850,000円)")
        self.assertEqual(merged["プロポーザル参加申込締切"], "令和8年4月10日")
        self.assertEqual(merged["企画提案書等提出締切"], "令和8年4月20日")
        self.assertEqual(merged["担当部署"], "産業政策課")
        self.assertEqual(merged["担当者名"], "山田")
        self.assertTrue(merged["担当者ID"])

    def test_discovers_department_list_sources_from_organization_html(self):
        html = """
        <div class="class" id="class_181">
            <h2 class="midashi"><a href="list00181.html">政策部</a></h2>
            <ul class="child">
                <li><a href="list00004.html">広報広聴課</a></li>
                <li><a href="list00009.html">危機管理防災課</a></li>
            </ul>
        </div>
        """

        sources = discover_department_list_sources_from_html(html)

        self.assertIn(
            {
                "url": "https://www.pref.saga.lg.jp/list00004.html",
                "source_department": "政策部",
                "source_section": "広報広聴課",
                "source_label": "政策部 広報広聴課",
                "source_type": "department",
            },
            sources,
        )

    def test_add_proposal_link_prefers_department_source(self):
        links_by_url = {}
        url = "https://www.pref.saga.lg.jp/kiji003118422/index.html"
        add_proposal_link(
            links_by_url,
            "令和8年度佐賀県ホームページへの有料バナー広告掲載に係る条件付一般競争入札を行います",
            url,
            {"source_type": "category"},
        )
        add_proposal_link(
            links_by_url,
            "令和8年度佐賀県ホームページへの有料バナー広告掲載に係る条件付一般競争入札を行います",
            url,
            {
                "source_department": "政策部",
                "source_section": "広報広聴課",
                "source_label": "政策部 広報広聴課",
                "source_type": "department",
            },
        )

        self.assertEqual(links_by_url[url]["source_label"], "政策部 広報広聴課")

    def test_format_department_source_line(self):
        source = {
            "url": "https://www.pref.saga.lg.jp/list00004.html",
            "source_label": "政策部 広報広聴課",
        }

        self.assertEqual(
            format_department_source_line(source),
            "部署URL: 政策部 広報広聴課 | https://www.pref.saga.lg.jp/list00004.html",
        )

    def test_build_discord_message_for_item_uses_requested_format(self):
        item = {
            "タイトル": "高校生向け企業訪問ツアーの参加事業者を募集",
            "URL": "https://example.invalid/news/123",
            "検索トピック": "教育,産業",
            "通知区分": "proposal",
            "事業の趣旨": "高校生の県内就職促進に向けた企業訪問ツアーの運営事業者を募集します。",
            "委託上限額": "385万円 (3,850,000円)",
            "プロポーザル参加申込締切": "令和8年4月10日",
            "企画提案書等提出締切": "令和8年4月20日",
            "担当部署": "産業労働部 産業政策課",
            "担当者名": "山田",
        }

        message = build_discord_message_for_item(item)

        self.assertTrue(message.startswith("産業労働部 産業政策課\n通知区分: プロポーザル\n【高校生向け企業訪問ツアーの参加事業者を募集】"))
        self.assertIn("詳細\n・金額: 385万円 (3,850,000円)", message)
        self.assertIn("・締め切り: 参加申込: 令和8年4月10日 / 提案書等: 令和8年4月20日", message)
        self.assertIn("・担当: 産業労働部 産業政策課 山田", message)
        self.assertIn("・検索トピック: 教育,産業", message)
        self.assertIn("・概要: 高校生の県内就職促進に向けた企業訪問ツアーの運営事業者を募集します。", message)

    def test_build_discord_message_includes_schedule_summary_when_present(self):
        item = {
            "タイトル": "案件A",
            "URL": "https://example.invalid/news/456",
            "通知区分": "proposal",
            "事業の趣旨": "概要",
            "委託上限額": "100万円",
            "担当部署": "政策部",
            "担当者名": "",
            "オリエンテーション参加申込期限": "令和8年4月10日",
            "オリエンテーション日時": "令和8年4月15日 14:00",
            "参加資格確認申請書等提出期限": "令和8年4月20日",
            "提案書等提出期限": "令和8年4月30日 17時まで",
            "審査会日時": "令和8年5月10日 13時30分",
        }

        message = build_discord_message_for_item(item)

        self.assertIn(
            "・日程: オリエン申込: 令和8年4月10日 / オリエン: 令和8年4月15日 14:00 / 資格確認: 令和8年4月20日 / 提案書等: 令和8年4月30日 17時まで / 審査会: 令和8年5月10日 13時30分",
            message,
        )

    def test_detect_existing_csv_encoding_returns_none_for_binary_file(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            path = Path(tmp_dir) / "saga_proposals.csv"
            path.write_bytes(b"PK\x03\x04binary-data")

            self.assertIsNone(detect_existing_csv_encoding(str(path)))

    def test_backup_invalid_csv_file_renames_original_file(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            path = Path(tmp_dir) / "saga_proposals.csv"
            path.write_bytes(b"PK\x03\x04binary-data")

            backup_path = Path(backup_invalid_csv_file(str(path)))

            self.assertFalse(path.exists())
            self.assertTrue(backup_path.exists())
            self.assertEqual(backup_path.read_bytes(), b"PK\x03\x04binary-data")

    def test_append_to_csv_replaces_binary_file_with_fresh_csv(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            path = Path(tmp_dir) / "saga_proposals.csv"
            path.write_bytes(b"PK\x03\x04binary-data")

            append_to_csv(
                str(path),
                [
                    {
                        "タイトル": "案件A",
                        "URL": "https://example.com/a",
                        "検索トピック": "AI",
                        "通知区分": "proposal",
                        "事業の趣旨": "概要",
                        "委託上限額": "100万円",
                        "プロポーザル参加申込締切": "令和8年4月20日",
                        "企画提案書等提出締切": "令和8年4月30日",
                        "担当部署": "産業政策課",
                        "担当者名": "山田",
                        "担当者ID": "abcd1234",
                        "取得日時": "2026-04-13 10:00:00",
                    }
                ],
            )

            backups = list(Path(tmp_dir).glob("saga_proposals.csv.bak.*"))
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_bytes(), b"PK\x03\x04binary-data")

            with path.open("r", encoding="utf-8-sig", newline="") as handle:
                reader = csv.DictReader(handle)
                rows = list(reader)

            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["タイトル"], "案件A")
            self.assertEqual(rows[0]["URL"], "https://example.com/a")
            self.assertIn("オリエンテーション参加申込期限", rows[0])
            self.assertIn("オリエンテーション参加申込期限_開始日時", rows[0])
            self.assertIn("審査会日時_終日", rows[0])
            self.assertIn("審査会日時", rows[0])


if __name__ == "__main__":
    unittest.main()
