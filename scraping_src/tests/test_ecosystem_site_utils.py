import unittest

from saga_scraping.ecosystem_site_utils import (
    extract_startup_ecosystem_api_settings,
    parse_atom_feed,
    parse_rss_feed,
    parse_ryofubase_homepage,
    parse_saga_smart_event_json,
    parse_sagajikan_homepage,
    parse_startup_ecosystem_homepage,
    parse_terakoya_homepage,
    parse_yorozu_homepage_events,
)


class EcosystemSiteUtilsTestCase(unittest.TestCase):
    def test_parse_atom_feed_extracts_entry(self):
        xml_text = """<?xml version="1.0" encoding="UTF-8"?>
        <feed xmlns="http://www.w3.org/2005/Atom">
          <entry>
            <title>令和8年度の運営体制および活動方針について</title>
            <link rel="alternate" href="https://www.saga-smart.jp/2026/20260401.html" />
            <published>2026-04-01T08:56:00Z</published>
            <summary>日頃より当センターの活動にご理解とご協力を賜り、誠にありがとうございます。</summary>
          </entry>
        </feed>
        """
        records = parse_atom_feed(xml_text, site_name="佐賀県スマート化センター", default_kind="お知らせ")
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["公開日"], "2026-04-01")
        self.assertEqual(records[0]["リンク"], "https://www.saga-smart.jp/2026/20260401.html")

    def test_parse_saga_smart_event_json_extracts_event(self):
        json_text = """
        [
          {
            "title": "佐賀AWSノック祭り〜ハンズオンを添えて〜",
            "label": "共同主催",
            "desc": "【開催日】2026/05/23【開始時刻】11:00",
            "start": "2026-05-23",
            "url": "https://www.saga-smart.jp/event/2026/20260311.html"
          }
        ]
        """
        records = parse_saga_smart_event_json(json_text)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["種別"], "共同主催")
        self.assertEqual(records[0]["公開日"], "2026-05-23")

    def test_parse_terakoya_homepage_extracts_preformatted_updates(self):
        html_text = """
        <h2>新着情報</h2>
        <pre class="wp-block-preformatted">
        2026.3.23 <a href="https://saga-terakoya.com/sample-harada/">【副業人材活用事例】原田株式会社様を公開いたしました！</a><br>
        2026.3.12 <a href="https://saga-terakoya.com/voice-yahata/">【受講生の声】学んで終わりにしない一歩</a><br>
        </pre>
        """
        records = parse_terakoya_homepage(html_text)
        self.assertEqual(len(records), 2)
        self.assertEqual(records[0]["公開日"], "2026-03-23")
        self.assertIn("受講生の声", {record["種別"] for record in records})

    def test_parse_ryofubase_homepage_extracts_news_section(self):
        html_text = """
        <section id="news">
          <ul>
            <li><small>2026年3月24日</small><a href="https://ryofubase.jp/news/1105/">“全国1位”を次の広がりへ</a></li>
            <li><small>2026年2月25日</small><a href="https://ryofubase.jp/news/940/">企画提案競技参加者を募集します</a></li>
          </ul>
        </section>
        """
        records = parse_ryofubase_homepage(html_text)
        self.assertEqual(len(records), 2)
        self.assertEqual(records[0]["サイト名"], "Ryo-fuBase")

    def test_extract_startup_ecosystem_api_settings(self):
        html_text = """
        <script>window.__NUXT__.config={public:{microcmsServiceDomain:"saga-promote",microcmsApiKey:"abc123"}};</script>
        """
        self.assertEqual(
            extract_startup_ecosystem_api_settings(html_text),
            ("saga-promote", "abc123"),
        )

    def test_parse_startup_ecosystem_homepage_dedupes_links(self):
        html_text = """
        <div>
          <a href="/articles/bei5qsyderpw">地域発スタートアップの挑戦</a>
          <a href="/articles/bei5qsyderpw">地域発スタートアップの挑戦</a>
          <a href="/news/t22q-dsblqf7">SAGA MIRAI FESを開催します</a>
        </div>
        """
        records = parse_startup_ecosystem_homepage(html_text)
        self.assertEqual(len(records), 2)
        self.assertEqual({record["種別"] for record in records}, {"記事", "ニュース"})

    def test_parse_yorozu_homepage_events_extracts_cards(self):
        html_text = """
        <a href="https://yorozu-saga.go.jp/archives/event/example" class="p-postList__link">
          <h2 class="p-postList__title">《オンライン》検索順位よりAIに選ばれるサイトへ</h2>
          <div class="p-postList__excerpt">これからのWeb戦略を解説します。</div>
          <time datetime="2026-03-31">2026年3月31日</time>
        </a>
        """
        records = parse_yorozu_homepage_events(html_text)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["種別"], "セミナー")
        self.assertEqual(records[0]["公開日"], "2026-03-31")

    def test_parse_sagajikan_homepage_extracts_multiple_sections(self):
        html_text = """
        <article class="home-event">
          <li class="home-event__item">
            <a href="https://www.sagajikan.com/event/5967/" class="post-title">【4月19日】伊万里さよひめマルシェ</a>
          </li>
        </article>
        <article class="home-yomimono">
          <li><a href="https://www.sagajikan.com/yomimono/5882/" class="post-title">有田みらい相伝舎で窯場の夜食づくり</a></li>
        </article>
        <article class="home-news">
          <li class="post-list-1__item">
            <span class="post-list-1__date">2026.03.12</span>
            <a href="https://www.sagajikan.com/category/update/" class="post-list-1__cat">ウェブサイト更新</a>
            <a href="https://www.sagajikan.com/news/5484/" class="post-list-1__title">イベント情報をアップしました</a>
          </li>
        </article>
        """
        records = parse_sagajikan_homepage(html_text)
        self.assertEqual(len(records), 3)
        self.assertIn("イベント", {record["種別"] for record in records})
        self.assertIn("よみもの", {record["種別"] for record in records})
        self.assertIn("ウェブサイト更新", {record["種別"] for record in records})

    def test_parse_rss_feed_uses_category_when_requested(self):
        xml_text = """<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0">
          <channel>
            <item>
              <title>ロマ佐賀、クラファン目標達成</title>
              <link>https://www.saga-s.co.jp/articles/-/1683229</link>
              <pubDate>Sat, 04 Apr 2026 11:45:00 +0900</pubDate>
              <category>暮らし・文化</category>
              <description><![CDATA[<p>ロマ佐賀の新しい取り組み。</p>]]></description>
            </item>
          </channel>
        </rss>
        """
        records = parse_rss_feed(
            xml_text,
            site_name="佐賀新聞",
            default_kind="ニュース",
            prefer_category=True,
        )
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["種別"], "暮らし・文化")
        self.assertEqual(records[0]["公開日"], "2026-04-04")


if __name__ == "__main__":
    unittest.main()
