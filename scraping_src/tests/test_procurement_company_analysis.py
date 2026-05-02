import unittest

from saga_scraping.build_procurement_company_analysis import (
    apply_output_suffix,
    build_company_summary_rows,
    build_procurement_result_rows,
    build_series_summary_rows,
    build_timeline_rows,
    build_winner_rows,
    classify_procurement_stage,
    extract_project_name,
    extract_result_company_mentions,
    fiscal_year_from_date,
    is_competition_proposal_record,
    normalize_source_rows,
    normalize_company_group_name,
    normalize_series_name,
)


class ProcurementCompanyAnalysisTestCase(unittest.TestCase):
    def test_extract_result_company_mentions_parses_winner_and_runner_up(self):
        text = """
        審査結果 提案者 評価得点(600点満点)
        最優秀者 パシフィックコンサルタンツ株式会社 佐賀事務所 448.0点
        優秀者 A社 388.2点 B社 381.2点
        審査委員数(委員長を含む) 6人
        """

        mentions = extract_result_company_mentions(text)

        self.assertEqual(mentions[0]["role"], "最優秀者")
        self.assertEqual(mentions[0]["company_name"], "パシフィックコンサルタンツ株式会社 佐賀事務所")
        self.assertEqual(mentions[0]["company_group_name"], "パシフィックコンサルタンツ株式会社")
        self.assertEqual(mentions[0]["score"], "448.0")
        self.assertEqual(mentions[1]["company_name"], "A社")
        self.assertTrue(mentions[1]["is_placeholder"])
        self.assertEqual(mentions[2]["company_name"], "B社")

    def test_extract_result_company_mentions_supports_nominee_only_pattern(self):
        text = """
        件名 大町町放課後児童クラブ運営業務委託に係るプロポーザル
        受託候補者名 シダックス大新東ヒューマンサービス株式会社
        前の記事へ
        """

        mentions = extract_result_company_mentions(text)

        self.assertEqual(len(mentions), 1)
        self.assertEqual(mentions[0]["role"], "受託候補者")
        self.assertEqual(mentions[0]["company_name"], "シダックス大新東ヒューマンサービス株式会社")

    def test_extract_result_company_mentions_trims_bid_result_noise(self):
        text = """
        落札者 無し 佐賀県 発注機関 有明水産振興センター 商号・名称 代表者 入札額(円) 備考
        大和塗装株式会社 平野 道徳 辞退 開札なし
        """

        mentions = extract_result_company_mentions(text)

        self.assertEqual(len(mentions), 1)
        self.assertEqual(mentions[0]["company_name"], "大和塗装株式会社")

    def test_extract_result_company_mentions_cuts_trailing_result_labels(self):
        text = """
        落札者 株式会社フジタ工業 落札金額 14,828,000円 入札結果 別添 添付ファイル
        """

        mentions = extract_result_company_mentions(text)

        self.assertEqual(len(mentions), 1)
        self.assertEqual(mentions[0]["company_name"], "株式会社フジタ工業")

    def test_extract_result_company_mentions_marks_masked_corporate_names_as_placeholder(self):
        text = """
        優秀者 株式会社○○
        次点者 ※共同企業体
        優秀者 株式会社…
        """

        mentions = extract_result_company_mentions(text)

        self.assertEqual(len(mentions), 3)
        self.assertTrue(mentions[0]["is_placeholder"])
        self.assertTrue(mentions[1]["is_placeholder"])
        self.assertTrue(mentions[2]["is_placeholder"])

    def test_extract_result_company_mentions_supports_contract_counterparty_labels(self):
        text = """
        審査結果
        2 契約の相手先 株式会社エンターアイ
        3 契約者 株式会社オープン・エー
        """

        mentions = extract_result_company_mentions(text)

        self.assertEqual([item["company_name"] for item in mentions], ["株式会社エンターアイ", "株式会社オープン・エー"])

    def test_extract_result_company_mentions_supports_consigned_vendor_labels(self):
        text = """
        令和7年度文化芸術による賑わい創出事業実施業務に係る委託先を決定しました。
        1 委託業務名 令和7年度文化芸術による賑わい創出事業実施業務
        2 委託先 株式会社224
        3 提案の評価項目 企画提案内容
        """

        mentions = extract_result_company_mentions(text)

        self.assertEqual(len(mentions), 1)
        self.assertEqual(mentions[0]["role"], "契約相手方")
        self.assertEqual(mentions[0]["company_name"], "株式会社224")

    def test_extract_result_company_mentions_supports_contract_name_label(self):
        text = """
        1．委託事業名 令和7年度グランブルー・ツーリズム広報戦略策定及び情報発信事業
        2．契約者名 ラブエフエム国際放送株式会社
        3．提案の評価項目 事業目的理解度
        """

        mentions = extract_result_company_mentions(text)

        self.assertEqual(len(mentions), 1)
        self.assertEqual(mentions[0]["role"], "契約相手方")
        self.assertEqual(mentions[0]["company_name"], "ラブエフエム国際放送株式会社")

    def test_extract_result_company_mentions_supports_audit_corporation(self):
        text = """
        令和7年度スポーツビジネスモデル企業創出等業務
        2 委託先 有限責任監査法人トーマツ
        3 評価項目 企画内容、実施体制
        """

        mentions = extract_result_company_mentions(text)

        self.assertEqual(len(mentions), 1)
        self.assertEqual(mentions[0]["role"], "契約相手方")
        self.assertEqual(mentions[0]["company_name"], "有限責任監査法人トーマツ")

    def test_extract_result_company_mentions_supports_trustee_label(self):
        text = """
        1 契約案件名 令和7年度プレコンセプションケアに関する普及啓発事業業務
        2 受託者 コネヒト株式会社
        3 提案の評価項目 業務の目的と理解度
        """

        mentions = extract_result_company_mentions(text)

        self.assertEqual(len(mentions), 1)
        self.assertEqual(mentions[0]["role"], "契約相手方")
        self.assertEqual(mentions[0]["company_name"], "コネヒト株式会社")

    def test_extract_result_company_mentions_trims_numbered_result_sections(self):
        text = """
        2.最優秀提案者:株式会社船場
        3.評価項目:業務の目的理解度、企画力、実施体制 等
        """

        mentions = extract_result_company_mentions(text)

        self.assertEqual(len(mentions), 1)
        self.assertEqual(mentions[0]["company_name"], "株式会社船場")

    def test_extract_result_company_mentions_normalizes_space_after_corporate_prefix(self):
        text = """
        契約の相手方 株式会社 日本旅行
        """

        mentions = extract_result_company_mentions(text)

        self.assertEqual(len(mentions), 1)
        self.assertEqual(mentions[0]["company_name"], "株式会社日本旅行")

    def test_extract_result_company_mentions_supports_jv_names(self):
        text = """
        2 契約の相手方 佐賀広告センター・とっぺんJV
        3 提案の評価項目 理解度
        """

        mentions = extract_result_company_mentions(text)

        self.assertEqual(len(mentions), 1)
        self.assertEqual(mentions[0]["company_name"], "佐賀広告センター・とっぺんJV")

    def test_extract_result_company_mentions_supports_spaced_suffix_company_names(self):
        text = """
        2.契約の相手方:パナソニック ホールディングス株式会社
        3.提案の評価項目 企画内容
        """

        mentions = extract_result_company_mentions(text)

        self.assertEqual(len(mentions), 1)
        self.assertEqual(mentions[0]["company_name"], "パナソニック ホールディングス株式会社")

    def test_extract_result_company_mentions_supports_bid_result_decision_marker(self):
        text = """
        入札結果表
        有限会社 防災研究社 ¥1,750,000 (◎決定)
        """

        mentions = extract_result_company_mentions(text)

        self.assertEqual(len(mentions), 1)
        self.assertEqual(mentions[0]["role"], "落札者")
        self.assertEqual(mentions[0]["company_name"], "有限会社防災研究社")

    def test_extract_result_company_mentions_supports_single_bidder_result_table(self):
        text = """
        入札結果表
        入札者の商号又は名称 入札価格(税抜) 技術点 価格点 総合評価点
        株式会社日米クック ¥ 126,800,000 85 0 85
        """

        mentions = extract_result_company_mentions(text)

        self.assertEqual(len(mentions), 1)
        self.assertEqual(mentions[0]["role"], "落札者")
        self.assertEqual(mentions[0]["company_name"], "株式会社日米クック")

    def test_normalize_series_name_strips_result_boilerplate(self):
        self.assertEqual(
            normalize_series_name("【令和7年8月19日審査】からつスタートアップ創出業務(公募型プロポーザル)"),
            "からつスタートアップ創出業務",
        )
        self.assertEqual(
            normalize_series_name("大町町放課後児童クラブ運営業務委託に係るプロポーザルの選定結果について"),
            "大町町放課後児童クラブ運営業務",
        )
        self.assertEqual(
            normalize_series_name("吉野ヶ里歴史公園地域連携推進事業業務委託に係る公募型プロポーザルの審査結果について"),
            "吉野ヶ里歴史公園地域連携推進事業業務",
        )

    def test_extract_project_name_prefers_compact_title_when_body_name_runs_long(self):
        title = "【令和6年10月8日審査】AIチャットボット導入業務(公募型プロポーザル)"
        body = """
        業務名 AIチャットボット導入業務 主な業務内容 AIチャットボットシステム構築業務
        AIチャットボットシステム導入後の運用・保守業務
        """

        self.assertEqual(extract_project_name(title, body), "AIチャットボット導入業務")

    def test_extract_project_name_trims_numbered_result_label_after_body_name(self):
        title = "令和7年度「歩こう。佐賀県。」情報発信等業務委託に係る公募型プロポーザルの審査結果について"
        body = """
        1 業務名 令和7年度「歩こう。佐賀県。」情報発信等業務 2 最優秀者 株式会社佐賀広告センター
        """

        self.assertEqual(extract_project_name(title, body), "令和7年度「歩こう。佐賀県。」情報発信等業務")

    def test_fiscal_year_from_date_uses_april_boundary(self):
        import datetime as dt

        self.assertEqual(fiscal_year_from_date(dt.date(2026, 4, 1)), "2026")
        self.assertEqual(fiscal_year_from_date(dt.date(2026, 3, 31)), "2025")

    def test_build_procurement_result_rows_extracts_detail_rows(self):
        records = normalize_source_rows_for_test(
            [
                {
                    "自治体": "唐津市",
                    "通知区分": "result",
                    "タイトル": "【令和7年8月19日審査】からつスタートアップ創出業務(公募型プロポーザル)",
                    "URL": "https://example.com/result",
                    "更新日": "2025年8月21日",
                    "検索トピック": "産業,DX",
                    "本文": (
                        "業務名 からつスタートアップ創出業務 "
                        "審査結果 提案者 評価得点(600点満点) "
                        "最優秀者 SBプレイヤーズ株式会社 429点 "
                        "優秀者 A社 394点"
                    ),
                }
            ]
        )
        rows = build_procurement_result_rows(records)

        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["案件シリーズ"], "からつスタートアップ創出業務")
        self.assertEqual(rows[0]["企業集計名"], "SBプレイヤーズ株式会社")
        self.assertEqual(rows[0]["案件年度"], "2025")
        self.assertEqual(rows[1]["匿名"], "1")

    def test_build_procurement_result_rows_uses_fiscal_year_for_january_result(self):
        records = normalize_source_rows_for_test(
            [
                {
                    "自治体": "唐津市",
                    "通知区分": "result",
                    "タイトル": "【令和8年1月27日審査】北部地域障がい者相談支援センター運営業務(公募型プロポーザル)",
                    "URL": "https://example.com/result",
                    "更新日": "2026年1月29日",
                    "検索トピック": "福祉",
                    "本文": (
                        "業務名 北部地域障がい者相談支援センター運営業務 "
                        "審査結果 提案者 評価得点(2000点満点) "
                        "最優秀者 一般社団法人バトン 1470点"
                    ),
                }
            ]
        )
        rows = build_procurement_result_rows(records)

        self.assertEqual(rows[0]["案件年度"], "2025")

    def test_build_company_summary_rows_aggregates_by_company_group_name(self):
        detail_rows = [
            {
                "自治体": "唐津市",
                "案件年度": "2025",
                "更新日": "2025-08-21",
                "通知区分": "result",
                "案件名": "からつスタートアップ創出業務",
                "案件シリーズ": "からつスタートアップ創出業務",
                "URL": "https://example.com/a",
                "企業名": "SBプレイヤーズ株式会社",
                "企業集計名": "SBプレイヤーズ株式会社",
                "役割": "最優秀者",
                "役割順": "1",
                "得点": "429",
                "匿名": "0",
                "検索トピック": "産業,DX",
                "取得元ファイル": "karatsu_procurement.csv",
                "根拠": "最優秀者 SBプレイヤーズ株式会社 429点",
            },
            {
                "自治体": "佐賀市",
                "案件年度": "2026",
                "更新日": "2026-04-15",
                "通知区分": "result",
                "案件名": "広報物等デザイン強化支援業務",
                "案件シリーズ": "広報物等デザイン強化支援業務",
                "URL": "https://example.com/b",
                "企業名": "SBプレイヤーズ株式会社 九州支社",
                "企業集計名": normalize_company_group_name("SBプレイヤーズ株式会社 九州支社"),
                "役割": "優秀者",
                "役割順": "1",
                "得点": "388",
                "匿名": "0",
                "検索トピック": "観光,産業",
                "取得元ファイル": "sagacity_procurement.csv",
                "根拠": "優秀者 SBプレイヤーズ株式会社 九州支社 388点",
            },
        ]

        summary_rows = build_company_summary_rows(detail_rows)

        self.assertEqual(len(summary_rows), 1)
        self.assertEqual(summary_rows[0]["企業集計名"], "SBプレイヤーズ株式会社")
        self.assertEqual(summary_rows[0]["登場件数"], "2")
        self.assertEqual(summary_rows[0]["受託候補件数"], "1")
        self.assertEqual(summary_rows[0]["自治体数"], "2")

    def test_build_winner_rows_keeps_named_award_roles_only(self):
        detail_rows = [
            {"企業名": "A社", "企業集計名": "A社", "役割": "優秀者", "匿名": "1"},
            {"企業名": "株式会社A", "企業集計名": "株式会社A", "役割": "優秀者", "匿名": "0"},
            {"企業名": "株式会社B", "企業集計名": "株式会社B", "役割": "契約相手方", "匿名": "0"},
            {"企業名": "株式会社C", "企業集計名": "株式会社C", "役割": "最優秀者", "匿名": "0"},
        ]

        rows = build_winner_rows(detail_rows)

        self.assertEqual([row["企業集計名"] for row in rows], ["株式会社B", "株式会社C"])

    def test_is_competition_proposal_record_detects_proposal_patterns(self):
        self.assertTrue(
            is_competition_proposal_record(
                {
                    "タイトル": "業務委託に係る公募型プロポーザルの審査結果について",
                    "案件名": "",
                    "案件シリーズ": "",
                    "本文": "",
                }
            )
        )
        self.assertFalse(
            is_competition_proposal_record(
                {
                    "タイトル": "庁舎清掃業務委託に係る条件付一般競争入札の結果について",
                    "案件名": "",
                    "案件シリーズ": "",
                    "本文": "",
                }
            )
        )

    def test_normalize_company_group_name_dedupes_repeated_corporate_suffix(self):
        self.assertEqual(
            normalize_company_group_name("株式会社佐賀広告センター株式会社"),
            "株式会社佐賀広告センター",
        )

    def test_build_series_summary_rows_groups_same_series(self):
        detail_rows = [
            {
                "自治体": "唐津市",
                "案件年度": "2025",
                "更新日": "2025-08-21",
                "通知区分": "result",
                "案件名": "からつスタートアップ創出業務",
                "案件シリーズ": "からつスタートアップ創出業務",
                "URL": "https://example.com/a",
                "企業名": "SBプレイヤーズ株式会社",
                "企業集計名": "SBプレイヤーズ株式会社",
                "役割": "最優秀者",
                "役割順": "1",
                "得点": "429",
                "匿名": "0",
                "検索トピック": "産業,DX",
                "取得元ファイル": "karatsu_procurement.csv",
                "根拠": "",
            },
            {
                "自治体": "唐津市",
                "案件年度": "2026",
                "更新日": "2026-08-21",
                "通知区分": "result",
                "案件名": "からつスタートアップ創出業務",
                "案件シリーズ": "からつスタートアップ創出業務",
                "URL": "https://example.com/b",
                "企業名": "別会社株式会社",
                "企業集計名": "別会社株式会社",
                "役割": "最優秀者",
                "役割順": "1",
                "得点": "440",
                "匿名": "0",
                "検索トピック": "産業,DX",
                "取得元ファイル": "karatsu_procurement.csv",
                "根拠": "",
            },
        ]

        summary_rows = build_series_summary_rows(detail_rows)

        self.assertEqual(len(summary_rows), 1)
        self.assertEqual(summary_rows[0]["件数"], "2")
        self.assertEqual(summary_rows[0]["案件年度一覧"], "2025 / 2026")
        self.assertIn("SBプレイヤーズ株式会社", summary_rows[0]["受託企業一覧"])
        self.assertIn("別会社株式会社", summary_rows[0]["受託企業一覧"])

    def test_classify_procurement_stage_prefers_title_text_over_notification(self):
        stage = classify_procurement_stage(
            "result",
            "【5月18日参加表明締め切り】からつスタートアップ創出業務委託プロポーザルを行います",
            "参加表明書の提出期限は令和8年5月18日です。",
        )

        self.assertEqual(stage, "proposal")

    def test_classify_procurement_stage_uses_body_result_over_proposal_title(self):
        stage = classify_procurement_stage(
            "result",
            "からつスタートアップ創出業務(公募型プロポーザル)",
            "審査結果 最優秀者 SBプレイヤーズ株式会社",
        )

        self.assertEqual(stage, "result")

    def test_classify_procurement_stage_ignores_tender_spec_contract_words(self):
        stage = classify_procurement_stage(
            "result",
            "伊万里地区県立学校外壁等調査業務委託に係る条件付き一般競争入札を行います",
            "落札者の決定方法 契約者(収支等命令者)は学校長とします。",
        )

        self.assertEqual(stage, "proposal")

    def test_classify_procurement_stage_treats_briefing_and_notice_titles_as_proposal(self):
        self.assertEqual(
            classify_procurement_stage(
                "result",
                "佐賀県特定保健指導力向上人材育成事業業務委託に係るプロポーザルの説明会を実施しました。",
                "審査結果の公表方法を説明します。",
            ),
            "proposal",
        )
        self.assertEqual(
            classify_procurement_stage(
                "result",
                "SAGA BARプロモーション事業業務委託に係る企画提案競技(プロポーザル)を実施いたします",
                "審査結果は後日公表します。",
            ),
            "proposal",
        )

    def test_build_timeline_rows_links_proposal_and_result(self):
        records = normalize_source_rows_for_test(
            [
                {
                    "自治体": "唐津市",
                    "通知区分": "proposal",
                    "タイトル": "【5月18日参加表明締め切り】からつスタートアップ創出業務委託プロポーザルを行います",
                    "URL": "https://example.com/proposal",
                    "更新日": "2026年4月9日",
                    "検索トピック": "産業,DX",
                    "本文": "からつスタートアップ創出業務委託について、公募型プロポーザル方式で委託業者を募集します。",
                },
                {
                    "自治体": "唐津市",
                    "通知区分": "result",
                    "タイトル": "【令和7年8月19日審査】からつスタートアップ創出業務(公募型プロポーザル)",
                    "URL": "https://example.com/result",
                    "更新日": "2025年8月21日",
                    "検索トピック": "産業,DX",
                    "本文": (
                        "業務名 からつスタートアップ創出業務 "
                        "審査結果 提案者 評価得点(600点満点) "
                        "最優秀者 SBプレイヤーズ株式会社 429点"
                    ),
                },
            ]
        )
        detail_rows = build_procurement_result_rows(records)
        timeline_rows = build_timeline_rows(records, detail_rows)

        self.assertEqual(len(timeline_rows), 1)
        self.assertEqual(timeline_rows[0]["募集ページ件数"], "1")
        self.assertEqual(timeline_rows[0]["結果ページ件数"], "1")
        self.assertEqual(timeline_rows[0]["受託企業一覧"], "SBプレイヤーズ株式会社")
        self.assertIn("https://example.com/proposal", timeline_rows[0]["募集ページURL一覧"])
        self.assertIn("https://example.com/result", timeline_rows[0]["結果ページURL一覧"])

    def test_normalize_source_rows_excludes_procurement_governance_titles(self):
        rows = normalize_source_rows_for_test(
            [
                {
                    "自治体": "佐賀県",
                    "通知区分": "result",
                    "タイトル": "令和7年度第3回 佐賀県建設工事入札審査会を開催しました",
                    "URL": "https://example.com/noise",
                    "更新日": "2025年12月1日",
                    "検索トピック": "産業",
                    "本文": "入札審査会の審議結果を掲載します。",
                }
            ]
        )

        self.assertEqual(rows, [])

    def test_normalize_source_rows_excludes_subsidy_and_property_sales(self):
        rows = normalize_source_rows_for_test(
            [
                {
                    "自治体": "佐賀県",
                    "通知区分": "result",
                    "タイトル": "佐賀型カーボンニュートラルチャレンジ設備投資促進事業費補助金(令和7年度)の審査結果を公開します。",
                    "URL": "https://example.com/subsidy",
                    "更新日": "2025年5月13日",
                    "検索トピック": "産業",
                    "本文": "審査結果を公開します。",
                },
                {
                    "自治体": "佐賀県",
                    "通知区分": "result",
                    "タイトル": "令和8年1月県有地一般競争入札の結果について",
                    "URL": "https://example.com/property",
                    "更新日": "2026年1月30日",
                    "検索トピック": "産業",
                    "本文": "一般競争入札の結果です。",
                },
            ]
        )

        self.assertEqual(rows, [])

    def test_apply_output_suffix_inserts_suffix_before_extension(self):
        self.assertEqual(
            apply_output_suffix("procurement_company_summary.csv", "_fy2025"),
            "procurement_company_summary_fy2025.csv",
        )
        self.assertEqual(
            apply_output_suffix("procurement_company_report.md", "_fy2025"),
            "procurement_company_report_fy2025.md",
        )


def normalize_source_rows_for_test(rows):
    import csv
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as tmpdir:
        path = Path(tmpdir) / "karatsu_procurement.csv"
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=["自治体", "通知区分", "タイトル", "URL", "更新日", "検索トピック", "本文"],
            )
            writer.writeheader()
            writer.writerows(rows)
        return normalize_source_rows(path)


if __name__ == "__main__":
    unittest.main()
