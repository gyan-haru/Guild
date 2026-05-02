import unittest

from saga_scraping.backfill_saga_pref_department_procurement import (
    article_looks_like_procurement,
    discover_department_sources_from_html,
    discover_site_list_sources_from_html,
    extract_title_from_article_html,
    merge_candidate_articles,
    merge_sources,
    parse_kiji_items_from_html,
    parse_japanese_date,
    title_looks_like_procurement,
    trim_article_text,
)


class BackfillSagaPrefDepartmentProcurementTests(unittest.TestCase):
    def test_discover_department_sources_from_html_parses_department_and_sections(self):
        html = """
        <div class="classArea">
          <div class="class" id="class_181">
            <h2 class="midashi"><a href="list00181.html">政策部</a></h2>
            <ul class="child">
              <li><a href="list00004.html">広報広聴課</a></li>
              <li><a href="list00006.html">秘書課</a></li>
            </ul>
          </div>
        </div>
        """

        sources = discover_department_sources_from_html(html)

        self.assertEqual(
            sources,
            [
                {"url": "https://www.pref.saga.lg.jp/list00181.html", "source_label": "政策部"},
                {"url": "https://www.pref.saga.lg.jp/list00004.html", "source_label": "政策部 広報広聴課"},
                {"url": "https://www.pref.saga.lg.jp/list00006.html", "source_label": "政策部 秘書課"},
            ],
        )

    def test_discover_site_list_sources_from_html_adds_category_lists(self):
        html = """
        <ul id="navi_list">
          <li><a href="list00585.html">しごと・産業</a></li>
          <li><a href="/list00636.html">観光・文化・スポーツ</a></li>
          <li><a href="kiji00347048/index.html">さがデザイン</a></li>
        </ul>
        """

        sources = discover_site_list_sources_from_html(html)

        self.assertEqual(
            sources,
            [
                {"url": "https://www.pref.saga.lg.jp/list00585.html", "source_label": "サイト分類 しごと・産業"},
                {"url": "https://www.pref.saga.lg.jp/list00636.html", "source_label": "サイト分類 観光・文化・スポーツ"},
            ],
        )

    def test_merge_sources_combines_labels_without_refetching_same_url(self):
        merged = merge_sources(
            [{"url": "https://www.pref.saga.lg.jp/list00181.html", "source_label": "政策部"}],
            [{"url": "https://www.pref.saga.lg.jp/list00181.html", "source_label": "サイト分類 政策部"}],
        )

        self.assertEqual(
            merged,
            [
                {
                    "url": "https://www.pref.saga.lg.jp/list00181.html",
                    "source_label": "政策部 / サイト分類 政策部",
                }
            ],
        )

    def test_extract_title_from_article_html_prefers_h1(self):
        html = """
        <html>
          <head><title>タイトル要素 / 佐賀県</title></head>
          <body><h1>令和7年度「ジョブカフェSAGA設置・運営業務」の委託先の決定について</h1></body>
        </html>
        """

        self.assertEqual(
            extract_title_from_article_html(html, "https://example.com"),
            "令和7年度「ジョブカフェSAGA設置・運営業務」の委託先の決定について",
        )

    def test_parse_japanese_date_accepts_spaces_between_units(self):
        parsed = parse_japanese_date("最終更新日：2025 年 4 月 1 日")

        self.assertEqual(parsed.isoformat(), "2025-04-01")

    def test_merge_candidate_articles_combines_seed_and_source_candidates(self):
        import datetime as dt

        merged = merge_candidate_articles(
            [
                {
                    "title": "部署側タイトル",
                    "url": "https://www.pref.saga.lg.jp/kiji0031/index.html",
                    "update_date": dt.date(2025, 4, 1),
                    "source_labels": {"産業政策課"},
                    "source_urls": {"https://www.pref.saga.lg.jp/list00001.html"},
                }
            ],
            [
                {
                    "title": "検索補助タイトル",
                    "url": "https://www.pref.saga.lg.jp/kiji0031/index.html",
                    "update_date": dt.date(2025, 4, 2),
                    "source_labels": {"公式サイト検索補助"},
                    "source_urls": {"https://www.pref.saga.lg.jp/kiji0031/index.html"},
                }
            ],
        )

        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["title"], "検索補助タイトル")
        self.assertEqual(
            merged[0]["source_labels"],
            {"産業政策課", "公式サイト検索補助"},
        )

    def test_parse_kiji_items_from_html_extracts_items_and_next_link(self):
        html = """
        <div class="kijilist">
          <ul class="KijiListType0">
            <li class="loadbox">
              <span class="upddate">2025年12月24日更新</span>
              <div class="title"><a href="kiji003117489/index.html">企画競争の結果をお知らせします</a></div>
            </li>
            <li class="loadbox">
              <span class="upddate">2025年11月10日更新</span>
              <div class="title"><a href="/kiji003100000/index.html">条件付一般競争入札を行います</a></div>
            </li>
          </ul>
        </div>
        <div class="more" id="nextload1">
          <a href="dynamic/hpkiji/pub/hpkijilistpagerhandler.ashx?c_id=3&class_id=4&class_set_id=2&pg=4&kbn=kijilist&top_id=0" rel="next1">もっと見る</a>
        </div>
        """

        items, next_url = parse_kiji_items_from_html(html, "https://www.pref.saga.lg.jp/list00004.html")

        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["url"], "https://www.pref.saga.lg.jp/kiji003117489/index.html")
        self.assertEqual(items[0]["update_date"].isoformat(), "2025-12-24")
        self.assertEqual(items[1]["url"], "https://www.pref.saga.lg.jp/kiji003100000/index.html")
        self.assertEqual(
            next_url,
            "https://www.pref.saga.lg.jp/dynamic/hpkiji/pub/hpkijilistpagerhandler.ashx?c_id=3&class_id=4&class_set_id=2&pg=4&kbn=kijilist&top_id=0",
        )

    def test_parse_kiji_items_from_html_extracts_ajax_pager_items(self):
        html = """
        <ul class="KijiListType0">
          <li class="loadbox">
            <span class="upddate">2025年7月9日更新</span>
            <div class="title"><a href="https://www.pref.saga.lg.jp/kiji003114565/index.html">空き家利活用推進事業業務委託に係る企画コンペの審査結果について</a></div>
          </li>
        </ul>
        <div class="more">
          <a href="https://www.pref.saga.lg.jp/dynamic/hpkiji/pub/HpKijiListPagerHandler.ashx?c_id=3&class_set_id=2&class_id=10&kbn=kijilist&top_id=0&pg=5" rel="next1"></a>
        </div>
        """

        items, next_url = parse_kiji_items_from_html(html, "https://www.pref.saga.lg.jp/list00010.html")

        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["url"], "https://www.pref.saga.lg.jp/kiji003114565/index.html")
        self.assertEqual(items[0]["update_date"].isoformat(), "2025-07-09")
        self.assertEqual(
            next_url,
            "https://www.pref.saga.lg.jp/dynamic/hpkiji/pub/HpKijiListPagerHandler.ashx?c_id=3&class_set_id=2&class_id=10&kbn=kijilist&top_id=0&pg=5",
        )

    def test_title_looks_like_procurement_filters_obvious_noise(self):
        self.assertTrue(title_looks_like_procurement("令和8年度県広報誌制作業務委託に係る企画競争結果をお知らせします"))
        self.assertTrue(title_looks_like_procurement("令和8年度佐賀県ホームページへの有料バナー広告掲載に係る条件付一般競争入札を行います"))
        self.assertTrue(title_looks_like_procurement("令和7年度文化芸術による賑わい創出事業実施業務に係る委託先を決定しました。"))
        self.assertTrue(title_looks_like_procurement("令和7年度「インターンシップ等プログラム構築・推進事業」企画・運営業務の委託事業者を決定しました"))
        self.assertTrue(title_looks_like_procurement("R7年度フェムケアSAGA推進事業業務の委託先が決まりました"))
        self.assertFalse(title_looks_like_procurement("県立大学事務職員の募集について"))
        self.assertFalse(title_looks_like_procurement("相談窓口：教育"))

    def test_article_looks_like_procurement_requires_process_and_work_context(self):
        self.assertTrue(
            article_looks_like_procurement(
                "福岡都市圏における佐賀県ブランドイメージ等調査・集計業務委託に係る企画競争の結果をお知らせします",
                "契約の相手方 株式会社マクロミル 契約案件名 福岡都市圏における佐賀県ブランドイメージ等調査・集計業務委託",
            )
        )
        self.assertFalse(
            article_looks_like_procurement(
                "県立大学事務職員の募集について",
                "県立大学の事務職員を募集します。",
            )
        )

    def test_trim_article_text_uses_last_title_occurrence(self):
        full_text = "ナビゲーション 企画競争の結果をお知らせします 別の情報 企画競争の結果をお知らせします 本文 契約の相手方 株式会社テスト"

        trimmed = trim_article_text(full_text, "企画競争の結果をお知らせします")

        self.assertEqual(trimmed, "企画競争の結果をお知らせします 本文 契約の相手方 株式会社テスト")


if __name__ == "__main__":
    unittest.main()
