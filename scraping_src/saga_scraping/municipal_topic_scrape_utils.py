from __future__ import annotations

import csv
import datetime as dt
import hashlib
import os
import sys
import time
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import requests
from bs4 import BeautifulSoup

from saga_scraping.content_taxonomy import (
    ACTION_TYPE_LABELS,
    classify_action_type,
    classify_search_topics,
    format_search_topics,
    webhook_env_name,
)
from saga_scraping.ecosystem_site_utils import is_placeholder_webhook_url, normalize_webhook_url
from saga_scraping.paths import data_dir
from saga_scraping.press_release_utils import (
    DETAIL_BODY_SELECTORS,
    DETAIL_REMOVE_SELECTORS,
    detect_press_topics,
    is_same_domain_url,
    normalize_match_text,
    parse_update_date_text,
    summarize_article_text,
)


HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )
}

TOPIC_FIELDNAMES = [
    "id",
    "自治体",
    "区分",
    "トピック",
    "検索トピック",
    "通知区分",
    "タイトル",
    "URL",
    "更新日",
    "要約",
    "本文",
    "取得元URL",
    "取得日時",
]

TITLE_SELECTORS = [
    "h1",
    ".pageTitle",
    ".page_title",
    ".page-title",
    ".entry-title",
    ".article-title",
    ".ttl",
    ".title",
    "#pageTitle",
    "#tmp_h1",
]

SKIP_LINK_SCHEMES = ("javascript:", "mailto:", "tel:", "#")
SKIP_FILE_EXTENSIONS = (
    ".pdf",
    ".zip",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".ppt",
    ".pptx",
    ".jpg",
    ".jpeg",
    ".png",
    ".gif",
    ".svg",
)

PROCUREMENT_KEYWORDS = (
    "プロポーザル",
    "公募型プロポーザル",
    "企画提案",
    "企画競争",
    "コンペ",
    "事業者募集",
    "委託事業者",
    "入札",
    "契約",
    "発注",
    "調達",
    "参加資格",
    "随意契約",
)

LIVING_KEYWORDS = (
    "移住",
    "定住",
    "移住定住",
    "移住支援",
    "定住支援",
    "空き家",
    "空家",
    "空き家バンク",
    "空家バンク",
    "空き地",
    "住まい",
    "住宅取得",
    "お試し住宅",
    "二拠点",
    "地域おこし協力隊",
)

PROCUREMENT_TITLE_KEYWORDS = (
    "プロポーザル",
    "公募",
    "募集",
    "入札公告",
    "公告",
    "参加締切",
    "締め切り",
    "企画提案",
    "企画競争",
)

PROCUREMENT_EXCLUDE_TITLE_KEYWORDS = (
    "審査結果",
    "入札結果",
    "結果公表",
    "共通公告",
    "発注見通し",
    "入札方法",
    "契約手続き",
    "現場代理人",
    "様式",
    "取扱い",
    "指名停止",
    "資格",
    "電子契約",
    "電子入札",
)

PROCUREMENT_EXACT_EXCLUDE_TITLES = {
    "入札",
    "入札情報",
    "入札・契約",
    "プロポーザル情報",
    "発注情報(入札・プロポーザル)",
    "各種制度等(入札・契約)",
    "契約",
    "契約手続きについて(契約書様式等)",
}

LIVING_EXCLUDE_TITLE_KEYWORDS = (
    "審査結果",
    "プロポーザル",
    "委託",
)

LIVING_EXACT_EXCLUDE_TITLES = {
    "住宅・公園",
    "住まい",
    "空き家対策室",
}


@dataclass(frozen=True)
class TopicGroupConfig:
    slug: str
    label: str
    csv_name: str
    webhook_env: str
    seed_urls: tuple[str, ...]
    keywords: tuple[str, ...]
    include_source_url: bool = True


@dataclass(frozen=True)
class MunicipalityTopicConfig:
    city_name: str
    city_slug: str
    procurement: TopicGroupConfig
    living: TopicGroupConfig


TOPIC_CONFIGS: dict[str, MunicipalityTopicConfig] = {
    "sagacity": MunicipalityTopicConfig(
        city_name="佐賀市",
        city_slug="sagacity",
        procurement=TopicGroupConfig(
            slug="procurement",
            label="調達/プロポーザル",
            csv_name="sagacity_procurement.csv",
            webhook_env="SAGACITY_PROCUREMENT_WEBHOOK_URL",
            seed_urls=("https://www.city.saga.lg.jp/main/597.html",),
            keywords=PROCUREMENT_KEYWORDS,
            include_source_url=False,
        ),
        living=TopicGroupConfig(
            slug="living",
            label="移住/空き家",
            csv_name="sagacity_iju_akiya.csv",
            webhook_env="SAGACITY_IJU_AKIYA_WEBHOOK_URL",
            seed_urls=(
                "https://www.city.saga.lg.jp/main/25.html",
                "https://www.city.saga.lg.jp/main/54612.html",
                "https://www.city.saga.lg.jp/main/51817.html",
            ),
            keywords=LIVING_KEYWORDS,
        ),
    ),
    "karatsu": MunicipalityTopicConfig(
        city_name="唐津市",
        city_slug="karatsu",
        procurement=TopicGroupConfig(
            slug="procurement",
            label="調達/プロポーザル",
            csv_name="karatsu_procurement.csv",
            webhook_env="KARATSU_PROCUREMENT_WEBHOOK_URL",
            seed_urls=(
                "https://www.city.karatsu.lg.jp/life/7/45/",
                "https://www.city.karatsu.lg.jp/life/7/45/221/",
            ),
            keywords=PROCUREMENT_KEYWORDS,
            include_source_url=False,
        ),
        living=TopicGroupConfig(
            slug="living",
            label="移住/空き家",
            csv_name="karatsu_iju_akiya.csv",
            webhook_env="KARATSU_IJU_AKIYA_WEBHOOK_URL",
            seed_urls=(
                "https://www.city.karatsu.lg.jp/life/1/10/",
                "https://www.city.karatsu.lg.jp/page/3954.html",
            ),
            keywords=LIVING_KEYWORDS,
        ),
    ),
    "tosu": MunicipalityTopicConfig(
        city_name="鳥栖市",
        city_slug="tosu",
        procurement=TopicGroupConfig(
            slug="procurement",
            label="調達/プロポーザル",
            csv_name="tosu_procurement.csv",
            webhook_env="TOSU_PROCUREMENT_WEBHOOK_URL",
            seed_urls=("https://www.city.tosu.lg.jp/life/5/23/",),
            keywords=PROCUREMENT_KEYWORDS,
            include_source_url=False,
        ),
        living=TopicGroupConfig(
            slug="living",
            label="移住/空き家",
            csv_name="tosu_iju_akiya.csv",
            webhook_env="TOSU_IJU_AKIYA_WEBHOOK_URL",
            seed_urls=(
                "https://www.city.tosu.lg.jp/life/1/10/index.html",
                "https://www.city.tosu.lg.jp/soshiki/20/73836.html",
            ),
            keywords=LIVING_KEYWORDS,
        ),
    ),
    "ogi": MunicipalityTopicConfig(
        city_name="小城市",
        city_slug="ogi",
        procurement=TopicGroupConfig(
            slug="procurement",
            label="調達/プロポーザル",
            csv_name="ogi_procurement.csv",
            webhook_env="OGI_PROCUREMENT_WEBHOOK_URL",
            seed_urls=("https://www.city.ogi.lg.jp/main/3886.html",),
            keywords=PROCUREMENT_KEYWORDS,
            include_source_url=False,
        ),
        living=TopicGroupConfig(
            slug="living",
            label="移住/空き家",
            csv_name="ogi_iju_akiya.csv",
            webhook_env="OGI_IJU_AKIYA_WEBHOOK_URL",
            seed_urls=(
                "https://www.city.ogi.lg.jp/main.php/20850.html",
                "https://www.city.ogi.lg.jp/main/20852.html",
            ),
            keywords=LIVING_KEYWORDS,
        ),
    ),
    "taku": MunicipalityTopicConfig(
        city_name="多久市",
        city_slug="taku",
        procurement=TopicGroupConfig(
            slug="procurement",
            label="調達/プロポーザル",
            csv_name="taku_procurement.csv",
            webhook_env="TAKU_PROCUREMENT_WEBHOOK_URL",
            seed_urls=("https://www.city.taku.lg.jp/life/3/18/65/",),
            keywords=PROCUREMENT_KEYWORDS,
            include_source_url=False,
        ),
        living=TopicGroupConfig(
            slug="living",
            label="移住/空き家",
            csv_name="taku_iju_akiya.csv",
            webhook_env="TAKU_IJU_AKIYA_WEBHOOK_URL",
            seed_urls=(
                "https://www.city.taku.lg.jp/life/1/63/",
                "https://www.city.taku.lg.jp/life/1/10/183/",
            ),
            keywords=LIVING_KEYWORDS,
        ),
    ),
    "imari": MunicipalityTopicConfig(
        city_name="伊万里市",
        city_slug="imari",
        procurement=TopicGroupConfig(
            slug="procurement",
            label="調達/プロポーザル",
            csv_name="imari_procurement.csv",
            webhook_env="IMARI_PROCUREMENT_WEBHOOK_URL",
            seed_urls=(
                "https://www.city.imari.lg.jp/25212.htm",
                "https://www.city.imari.lg.jp/24933.htm",
            ),
            keywords=PROCUREMENT_KEYWORDS,
            include_source_url=True,
        ),
        living=TopicGroupConfig(
            slug="living",
            label="移住/空き家",
            csv_name="imari_iju_akiya.csv",
            webhook_env="IMARI_IJU_AKIYA_WEBHOOK_URL",
            seed_urls=(
                "https://www.city.imari.lg.jp/11563.htm",
                "https://www.city.imari.lg.jp/12415.htm",
            ),
            keywords=LIVING_KEYWORDS,
        ),
    ),
    "takeo": MunicipalityTopicConfig(
        city_name="武雄市",
        city_slug="takeo",
        procurement=TopicGroupConfig(
            slug="procurement",
            label="調達/プロポーザル",
            csv_name="takeo_procurement.csv",
            webhook_env="TAKEO_PROCUREMENT_WEBHOOK_URL",
            seed_urls=(
                "https://www.city.takeo.lg.jp/information/2026/04/015585.html",
                "https://www.city.takeo.lg.jp/information/2026/04/013479.html",
                "https://www.city.takeo.lg.jp/information/2026/02/015400.html",
                "https://www.city.takeo.lg.jp/information/2026/02/015404.html",
            ),
            keywords=PROCUREMENT_KEYWORDS,
            include_source_url=True,
        ),
        living=TopicGroupConfig(
            slug="living",
            label="移住/空き家",
            csv_name="takeo_iju_akiya.csv",
            webhook_env="TAKEO_IJU_AKIYA_WEBHOOK_URL",
            seed_urls=(
                "https://www.city.takeo.lg.jp/benri/seikatsu/akiya/",
                "https://www.city.takeo.lg.jp/benri/seikatsu/jutaku/003969.html",
            ),
            keywords=LIVING_KEYWORDS,
        ),
    ),
    "kashima": MunicipalityTopicConfig(
        city_name="鹿島市",
        city_slug="kashima",
        procurement=TopicGroupConfig(
            slug="procurement",
            label="調達/プロポーザル",
            csv_name="kashima_procurement.csv",
            webhook_env="KASHIMA_PROCUREMENT_WEBHOOK_URL",
            seed_urls=("https://www.city.saga-kashima.lg.jp/main/40.html",),
            keywords=PROCUREMENT_KEYWORDS,
            include_source_url=False,
        ),
        living=TopicGroupConfig(
            slug="living",
            label="移住/空き家",
            csv_name="kashima_iju_akiya.csv",
            webhook_env="KASHIMA_IJU_AKIYA_WEBHOOK_URL",
            seed_urls=(
                "https://www.city.saga-kashima.lg.jp/main/35342.html",
                "https://www.city.saga-kashima.lg.jp/main/33005.html",
            ),
            keywords=LIVING_KEYWORDS,
        ),
    ),
    "ureshino": MunicipalityTopicConfig(
        city_name="嬉野市",
        city_slug="ureshino",
        procurement=TopicGroupConfig(
            slug="procurement",
            label="調達/プロポーザル",
            csv_name="ureshino_procurement.csv",
            webhook_env="URESHINO_PROCUREMENT_WEBHOOK_URL",
            seed_urls=("https://www.city.ureshino.lg.jp/sangyo/nyusatsu.html",),
            keywords=PROCUREMENT_KEYWORDS,
            include_source_url=False,
        ),
        living=TopicGroupConfig(
            slug="living",
            label="移住/空き家",
            csv_name="ureshino_iju_akiya.csv",
            webhook_env="URESHINO_IJU_AKIYA_WEBHOOK_URL",
            seed_urls=(
                "https://www.city.ureshino.lg.jp/kurashi/teiju/ijuouenkin.html",
                "https://www.city.ureshino.lg.jp/kurashi/teiju/akiya.html",
            ),
            keywords=LIVING_KEYWORDS,
        ),
    ),
    "kanzaki": MunicipalityTopicConfig(
        city_name="神埼市",
        city_slug="kanzaki",
        procurement=TopicGroupConfig(
            slug="procurement",
            label="調達/プロポーザル",
            csv_name="kanzaki_procurement.csv",
            webhook_env="KANZAKI_PROCUREMENT_WEBHOOK_URL",
            seed_urls=("https://www.city.kanzaki.saga.jp/main/23.html",),
            keywords=PROCUREMENT_KEYWORDS,
            include_source_url=False,
        ),
        living=TopicGroupConfig(
            slug="living",
            label="移住/空き家",
            csv_name="kanzaki_iju_akiya.csv",
            webhook_env="KANZAKI_IJU_AKIYA_WEBHOOK_URL",
            seed_urls=(
                "https://www.city.kanzaki.saga.jp/main/5085.html",
                "https://www.city.kanzaki.saga.jp/main/3831.html",
            ),
            keywords=LIVING_KEYWORDS,
        ),
    ),
    "yoshinogari": MunicipalityTopicConfig(
        city_name="吉野ヶ里町",
        city_slug="yoshinogari",
        procurement=TopicGroupConfig(
            slug="procurement",
            label="調達/プロポーザル",
            csv_name="yoshinogari_procurement.csv",
            webhook_env="YOSHINOGARI_PROCUREMENT_WEBHOOK_URL",
            seed_urls=("https://www.town.yoshinogari.lg.jp/lifeinfo/sangyo_kanko/nyusatsu_keiyaku/index.html",),
            keywords=PROCUREMENT_KEYWORDS,
            include_source_url=False,
        ),
        living=TopicGroupConfig(
            slug="living",
            label="移住/空き家",
            csv_name="yoshinogari_iju_akiya.csv",
            webhook_env="YOSHINOGARI_IJU_AKIYA_WEBHOOK_URL",
            seed_urls=(
                "https://www.town.yoshinogari.lg.jp/lifeinfo/soshiki/kikaku_chosei/machidukuri/ijyu_teijyu/index.html",
                "https://www.town.yoshinogari.lg.jp/lifeinfo/soshiki/kikaku_chosei/machidukuri/1/1/index.html",
            ),
            keywords=LIVING_KEYWORDS,
        ),
    ),
    "kiyama": MunicipalityTopicConfig(
        city_name="基山町",
        city_slug="kiyama",
        procurement=TopicGroupConfig(
            slug="procurement",
            label="調達/プロポーザル",
            csv_name="kiyama_procurement.csv",
            webhook_env="KIYAMA_PROCUREMENT_WEBHOOK_URL",
            seed_urls=("https://www.town.kiyama.lg.jp/list02032.html",),
            keywords=PROCUREMENT_KEYWORDS,
            include_source_url=False,
        ),
        living=TopicGroupConfig(
            slug="living",
            label="移住/空き家",
            csv_name="kiyama_iju_akiya.csv",
            webhook_env="KIYAMA_IJU_AKIYA_WEBHOOK_URL",
            seed_urls=(
                "https://www.town.kiyama.lg.jp/list02171.html",
                "https://www.town.kiyama.lg.jp/ijyu/kiji003445/index.html",
            ),
            keywords=LIVING_KEYWORDS,
        ),
    ),
    "kamimine": MunicipalityTopicConfig(
        city_name="上峰町",
        city_slug="kamimine",
        procurement=TopicGroupConfig(
            slug="procurement",
            label="調達/プロポーザル",
            csv_name="kamimine_procurement.csv",
            webhook_env="KAMIMINE_PROCUREMENT_WEBHOOK_URL",
            seed_urls=("https://www.town.kamimine.lg.jp/list00121.html",),
            keywords=PROCUREMENT_KEYWORDS,
            include_source_url=False,
        ),
        living=TopicGroupConfig(
            slug="living",
            label="移住/空き家",
            csv_name="kamimine_iju_akiya.csv",
            webhook_env="KAMIMINE_IJU_AKIYA_WEBHOOK_URL",
            seed_urls=(
                "https://www.town.kamimine.lg.jp/classset010.html",
                "https://www.town.kamimine.lg.jp/kiji003637/index.html",
            ),
            keywords=LIVING_KEYWORDS,
        ),
    ),
    "miyaki": MunicipalityTopicConfig(
        city_name="みやき町",
        city_slug="miyaki",
        procurement=TopicGroupConfig(
            slug="procurement",
            label="調達/プロポーザル",
            csv_name="miyaki_procurement.csv",
            webhook_env="MIYAKI_PROCUREMENT_WEBHOOK_URL",
            seed_urls=("https://www.town.miyaki.lg.jp/chosei/nyusatsu.html",),
            keywords=PROCUREMENT_KEYWORDS,
            include_source_url=False,
        ),
        living=TopicGroupConfig(
            slug="living",
            label="移住/空き家",
            csv_name="miyaki_iju_akiya.csv",
            webhook_env="MIYAKI_IJU_AKIYA_WEBHOOK_URL",
            seed_urls=(
                "https://www.town.miyaki.lg.jp/teiju.html",
                "https://www.town.miyaki.lg.jp/teiju/akiya.html",
            ),
            keywords=LIVING_KEYWORDS,
        ),
    ),
    "genkai": MunicipalityTopicConfig(
        city_name="玄海町",
        city_slug="genkai",
        procurement=TopicGroupConfig(
            slug="procurement",
            label="調達/プロポーザル",
            csv_name="genkai_procurement.csv",
            webhook_env="GENKAI_PROCUREMENT_WEBHOOK_URL",
            seed_urls=("https://www.town.genkai.lg.jp/life/2/12/",),
            keywords=PROCUREMENT_KEYWORDS,
            include_source_url=False,
        ),
        living=TopicGroupConfig(
            slug="living",
            label="移住/空き家",
            csv_name="genkai_iju_akiya.csv",
            webhook_env="GENKAI_IJU_AKIYA_WEBHOOK_URL",
            seed_urls=(
                "https://www.town.genkai.lg.jp/life/1/6/36/",
                "https://www.town.genkai.lg.jp/soshiki/8/73227.html",
            ),
            keywords=LIVING_KEYWORDS,
        ),
    ),
    "arita": MunicipalityTopicConfig(
        city_name="有田町",
        city_slug="arita",
        procurement=TopicGroupConfig(
            slug="procurement",
            label="調達/プロポーザル",
            csv_name="arita_procurement.csv",
            webhook_env="ARITA_PROCUREMENT_WEBHOOK_URL",
            seed_urls=("https://www.town.arita.lg.jp/list00204.html",),
            keywords=PROCUREMENT_KEYWORDS,
            include_source_url=False,
        ),
        living=TopicGroupConfig(
            slug="living",
            label="移住/空き家",
            csv_name="arita_iju_akiya.csv",
            webhook_env="ARITA_IJU_AKIYA_WEBHOOK_URL",
            seed_urls=(
                "https://www.town.arita.lg.jp/ijyu/",
                "https://www.town.arita.lg.jp/ijyu/list00460.html",
            ),
            keywords=LIVING_KEYWORDS,
        ),
    ),
    "omachi": MunicipalityTopicConfig(
        city_name="大町町",
        city_slug="omachi",
        procurement=TopicGroupConfig(
            slug="procurement",
            label="調達/プロポーザル",
            csv_name="omachi_procurement.csv",
            webhook_env="OMACHI_PROCUREMENT_WEBHOOK_URL",
            seed_urls=("https://www.town.omachi.lg.jp/list00140.html",),
            keywords=PROCUREMENT_KEYWORDS,
            include_source_url=False,
        ),
        living=TopicGroupConfig(
            slug="living",
            label="移住/空き家",
            csv_name="omachi_iju_akiya.csv",
            webhook_env="OMACHI_IJU_AKIYA_WEBHOOK_URL",
            seed_urls=(
                "https://www.town.omachi.lg.jp/kosodateijyu/list00603.html",
                "https://www.town.omachi.lg.jp/akiya/",
            ),
            keywords=LIVING_KEYWORDS,
        ),
    ),
    "kouhoku": MunicipalityTopicConfig(
        city_name="江北町",
        city_slug="kouhoku",
        procurement=TopicGroupConfig(
            slug="procurement",
            label="調達/プロポーザル",
            csv_name="kouhoku_procurement.csv",
            webhook_env="KOUHOKU_PROCUREMENT_WEBHOOK_URL",
            seed_urls=("https://www.town.kouhoku.saga.jp/list00029.html",),
            keywords=PROCUREMENT_KEYWORDS,
            include_source_url=False,
        ),
        living=TopicGroupConfig(
            slug="living",
            label="移住/空き家",
            csv_name="kouhoku_iju_akiya.csv",
            webhook_env="KOUHOKU_IJU_AKIYA_WEBHOOK_URL",
            seed_urls=("https://www.town.kouhoku.saga.jp/kiji0031374/index.html",),
            keywords=LIVING_KEYWORDS,
        ),
    ),
    "shiroishi": MunicipalityTopicConfig(
        city_name="白石町",
        city_slug="shiroishi",
        procurement=TopicGroupConfig(
            slug="procurement",
            label="調達/プロポーザル",
            csv_name="shiroishi_procurement.csv",
            webhook_env="SHIROISHI_PROCUREMENT_WEBHOOK_URL",
            seed_urls=("https://www.town.shiroishi.lg.jp/chousei_machi/nyuusatsu.html",),
            keywords=PROCUREMENT_KEYWORDS,
            include_source_url=False,
        ),
        living=TopicGroupConfig(
            slug="living",
            label="移住/空き家",
            csv_name="shiroishi_iju_akiya.csv",
            webhook_env="SHIROISHI_IJU_AKIYA_WEBHOOK_URL",
            seed_urls=("https://www.town.shiroishi.lg.jp/chousei_machi/iju_teiju.html",),
            keywords=LIVING_KEYWORDS,
        ),
    ),
    "tara": MunicipalityTopicConfig(
        city_name="太良町",
        city_slug="tara",
        procurement=TopicGroupConfig(
            slug="procurement",
            label="調達/プロポーザル",
            csv_name="tara_procurement.csv",
            webhook_env="TARA_PROCUREMENT_WEBHOOK_URL",
            seed_urls=("https://www.town.tara.lg.jp/machidukuri/_1668.html",),
            keywords=PROCUREMENT_KEYWORDS,
            include_source_url=False,
        ),
        living=TopicGroupConfig(
            slug="living",
            label="移住/空き家",
            csv_name="tara_iju_akiya.csv",
            webhook_env="TARA_IJU_AKIYA_WEBHOOK_URL",
            seed_urls=(
                "https://www.town.tara.lg.jp/kurashi/_3629.html",
                "https://www.town.tara.lg.jp/kurashi/_3629/_1661/_2456.html",
            ),
            keywords=LIVING_KEYWORDS,
        ),
    ),
}


def normalize_url(url: str) -> str:
    parsed = urllib.parse.urlsplit((url or "").strip())
    if parsed.scheme not in {"http", "https"}:
        return ""

    path = parsed.path.replace("/main.php/", "/main/")
    scheme = "https"
    return urllib.parse.urlunsplit((scheme, parsed.netloc, path, parsed.query, ""))


def find_content_root(soup: BeautifulSoup):
    for selector in DETAIL_BODY_SELECTORS:
        node = soup.select_one(selector)
        if node is not None:
            return node
    return soup.body or soup


def cleanup_root(root) -> None:
    for selector in DETAIL_REMOVE_SELECTORS:
        for node in root.select(selector):
            node.decompose()


def fetch_response(url: str) -> requests.Response:
    response = requests.get(url, headers=HEADERS, timeout=20)
    response.raise_for_status()
    response.encoding = response.apparent_encoding or response.encoding
    return response


def fetch_html(url: str) -> str:
    return fetch_response(url).text


def extract_page_title(soup: BeautifulSoup, root) -> str:
    for selector in TITLE_SELECTORS:
        node = root.select_one(selector)
        if node is not None:
            title = normalize_match_text(node.get_text(" ", strip=True))
            if title:
                return title

    if soup.title is not None:
        title = normalize_match_text(soup.title.get_text(" ", strip=True))
        if title:
            return title

    return ""


def should_skip_candidate(url: str) -> bool:
    lower = url.lower()
    return any(lower.endswith(ext) for ext in SKIP_FILE_EXTENSIONS)


def contains_any(text: str, keywords: Iterable[str]) -> bool:
    normalized = normalize_match_text(text)
    return any(keyword in normalized for keyword in keywords)


def simplify_title(title: str) -> str:
    normalized = normalize_match_text(title)
    if "|" in normalized:
        normalized = normalized.split("|", 1)[0].strip()
    return normalized


def keyword_match(text: str, url: str, keywords: tuple[str, ...]) -> bool:
    haystack = normalize_match_text(f"{text}\n{url}")
    return any(keyword in haystack for keyword in keywords)


def unique_preserving_order(values: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        ordered.append(value)
    return ordered


def extract_candidate_links_from_html(
    html: str,
    *,
    source_url: str,
    keywords: tuple[str, ...],
    include_source_url: bool = True,
) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    root = find_content_root(soup)
    cleanup_root(root)

    candidates: list[str] = []
    if include_source_url:
        candidates.append(normalize_url(source_url))

    for anchor in root.find_all("a", href=True):
        href = (anchor.get("href") or "").strip()
        if not href or href.startswith(SKIP_LINK_SCHEMES):
            continue

        absolute_url = normalize_url(urllib.parse.urljoin(source_url, href))
        if not absolute_url:
            continue
        if not is_same_domain_url(source_url, absolute_url):
            continue
        if should_skip_candidate(absolute_url):
            continue

        anchor_text = normalize_match_text(anchor.get_text(" ", strip=True))
        if not anchor_text:
            continue
        if keyword_match(anchor_text, absolute_url, keywords):
            candidates.append(absolute_url)

    return unique_preserving_order(candidates)


def fetch_detail_record(url: str) -> tuple[str, str, str, str]:
    response = fetch_response(url)
    html = response.text
    soup = BeautifulSoup(html, "html.parser")
    root = find_content_root(soup)
    cleanup_root(root)

    title = extract_page_title(soup, root)
    update_date = parse_update_date_text(normalize_match_text(soup.get_text("\n", strip=True)))
    body = normalize_match_text(root.get_text("\n", strip=True))

    return title, update_date, body, normalize_url(response.url)


def is_relevant_for_group(
    *,
    group_slug: str,
    title: str,
    body: str,
    keywords: tuple[str, ...],
) -> bool:
    simple_title = simplify_title(title)
    haystack = normalize_match_text(f"{title}\n{body}")
    topics = detect_press_topics(title, body)

    if group_slug == "procurement":
        if simple_title in PROCUREMENT_EXACT_EXCLUDE_TITLES:
            return False
        if contains_any(simple_title, PROCUREMENT_EXCLUDE_TITLE_KEYWORDS):
            return False
        if not contains_any(simple_title, PROCUREMENT_TITLE_KEYWORDS):
            return False
        return any(keyword in haystack for keyword in keywords) or "コンペ・プロポーザル" in topics

    if simple_title in LIVING_EXACT_EXCLUDE_TITLES:
        return False
    if contains_any(simple_title, LIVING_EXCLUDE_TITLE_KEYWORDS):
        return False
    return any(keyword in haystack for keyword in keywords) or "空き家" in topics or "移住" in topics


def build_topic_record(
    *,
    municipality: str,
    group_label: str,
    source_url: str,
    page_url: str,
    title: str,
    update_date: str,
    body: str,
) -> dict:
    topics = detect_press_topics(title, body)
    search_topics = classify_search_topics(title, body, group_label)
    source_type = "municipal_procurement" if "調達" in group_label else "municipal_living"
    action_type = classify_action_type(title, body, group_label, source_type=source_type)
    normalized_title = normalize_match_text(title) or normalize_match_text(page_url)
    digest = hashlib.sha1(f"{municipality}|{group_label}|{page_url}".encode("utf-8")).hexdigest()
    return {
        "id": f"topic_{digest[:16]}",
        "自治体": municipality,
        "区分": group_label,
        "トピック": ",".join(topics),
        "検索トピック": format_search_topics(search_topics),
        "通知区分": action_type,
        "タイトル": normalized_title,
        "URL": page_url,
        "更新日": update_date,
        "要約": summarize_article_text(body or normalized_title, max_length=160),
        "本文": body,
        "取得元URL": source_url,
        "取得日時": dt.datetime.now().isoformat(timespec="seconds"),
    }


def dedupe_records(records: Iterable[dict]) -> list[dict]:
    best_by_url: dict[str, dict] = {}
    for record in records:
        url = record.get("URL", "").strip()
        if not url:
            continue
        previous = best_by_url.get(url)
        if previous is None:
            best_by_url[url] = record
            continue

        previous_score = len(previous.get("本文", "")) + len(previous.get("要約", ""))
        current_score = len(record.get("本文", "")) + len(record.get("要約", ""))
        if current_score > previous_score:
            best_by_url[url] = record

    return list(best_by_url.values())


def sort_records(records: Iterable[dict]) -> list[dict]:
    return sorted(
        records,
        key=lambda row: (
            row.get("更新日", ""),
            row.get("タイトル", ""),
            row.get("URL", ""),
        ),
        reverse=True,
    )


def append_topic_csv(records: Iterable[dict], path: str) -> None:
    file_exists = os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=TOPIC_FIELDNAMES)
        if not file_exists or os.path.getsize(path) == 0:
            writer.writeheader()
        for record in records:
            writer.writerow({field: record.get(field, "") for field in TOPIC_FIELDNAMES})


def write_topic_csv(records: Iterable[dict], path: str) -> None:
    with open(path, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=TOPIC_FIELDNAMES)
        writer.writeheader()
        for record in records:
            writer.writerow({field: record.get(field, "") for field in TOPIC_FIELDNAMES})


def ensure_topic_csv(path: str) -> None:
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return
    append_topic_csv([], path)
    with open(path, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=TOPIC_FIELDNAMES)
        writer.writeheader()


def load_existing_ids(path: str) -> set[str]:
    if not os.path.exists(path):
        return set()
    with open(path, "r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        return {row.get("id", "").strip() for row in reader if row.get("id")}


def build_discord_message(record: dict) -> str:
    title = record.get("タイトル", "")
    date = record.get("更新日", "")
    summary = record.get("要約", "")
    url = record.get("URL", "")
    municipality = record.get("自治体", "")
    group_label = record.get("区分", "")
    search_topics = record.get("検索トピック", "")
    action_type = record.get("通知区分", "")
    action_label = ACTION_TYPE_LABELS.get(action_type, ACTION_TYPE_LABELS["general"])

    lines = [
        f"【{municipality} / {group_label} / {action_label}】",
        f"{date} {title}".strip(),
        f"検索トピック: {search_topics}" if search_topics else "",
        f"要約: {summary}" if summary else "",
        f"URL: {url}" if url else "",
    ]
    return "\n".join(line for line in lines if line)

def send_discord_notifications(records: Iterable[dict], webhook_url: str) -> None:
    webhook_url = normalize_webhook_url(webhook_url)
    if not webhook_url:
        return

    if is_placeholder_webhook_url(webhook_url):
        print("Discord webhook URL がダミー値のため、Discord通知はスキップします。", flush=True)
        return

    for record in records:
        try:
            requests.post(webhook_url, json={"content": build_discord_message(record)}, timeout=10)
            time.sleep(1)
        except Exception as exc:
            sys.stderr.write(f"Failed to send Discord notification: {exc}\n")


def resolve_group_webhook_url(group: TopicGroupConfig, record: dict) -> tuple[str, str]:
    action_type = record.get("通知区分", "")
    if group.slug == "procurement":
        action_env_name = webhook_env_name("PROPOSAL", action_type)
        action_webhook = normalize_webhook_url(os.getenv(action_env_name, ""))
        if action_webhook:
            return action_webhook, action_env_name
    return normalize_webhook_url(os.getenv(group.webhook_env, "")), group.webhook_env


def scrape_group_records(
    *,
    municipality: str,
    group: TopicGroupConfig,
) -> list[dict]:
    discovered_sources: dict[str, str] = {}

    for seed_url in group.seed_urls:
        print(f"[{municipality} / {group.label}] seed取得: {seed_url}", flush=True)
        try:
            html = fetch_html(seed_url)
        except Exception as exc:
            sys.stderr.write(f"Failed to fetch seed page {seed_url}: {exc}\n")
            continue

        candidate_urls = extract_candidate_links_from_html(
            html,
            source_url=seed_url,
            keywords=group.keywords,
            include_source_url=group.include_source_url,
        )
        print(
            f"[{municipality} / {group.label}] "
            f"{len(candidate_urls)}件の候補URLを検出",
            flush=True,
        )
        for candidate_url in candidate_urls:
            discovered_sources.setdefault(candidate_url, seed_url)

    records: list[dict] = []
    print(
        f"[{municipality} / {group.label}] "
        f"詳細取得対象: {len(discovered_sources)}件",
        flush=True,
    )
    for page_url, source_url in discovered_sources.items():
        try:
            title, update_date, body, canonical_url = fetch_detail_record(page_url)
        except Exception as exc:
            sys.stderr.write(f"Failed to fetch detail page {page_url}: {exc}\n")
            continue

        if not body and not title:
            continue
        if not is_relevant_for_group(
            group_slug=group.slug,
            title=title,
            body=body,
            keywords=group.keywords,
        ):
            continue

        records.append(
            build_topic_record(
                municipality=municipality,
                group_label=group.label,
                source_url=source_url,
                page_url=canonical_url or page_url,
                title=title,
                update_date=update_date,
                body=body,
            )
        )
        time.sleep(0.3)

    return sort_records(dedupe_records(records))


def run_topic_city_scraper(config: MunicipalityTopicConfig) -> None:
    root_dir = data_dir()
    root_dir.mkdir(parents=True, exist_ok=True)

    for group in (config.procurement, config.living):
        csv_path = root_dir / group.csv_name
        ensure_topic_csv(str(csv_path))

        records = scrape_group_records(municipality=config.city_name, group=group)
        existing_ids = load_existing_ids(str(csv_path))
        new_records = [record for record in records if record["id"] not in existing_ids]

        if records:
            write_topic_csv(records, str(csv_path))

        if new_records:
            print(
                f"[{config.city_name} / {group.label}] "
                f"{len(new_records)}件の新規データを {group.csv_name} に保存しました。",
                flush=True,
            )
            records_by_webhook: dict[str, list[dict]] = {}
            labels_by_webhook: dict[str, str] = {}
            for record in new_records:
                webhook_url, webhook_label = resolve_group_webhook_url(group, record)
                if not webhook_url:
                    print(
                        f"[{config.city_name} / {group.label}] "
                        f"{webhook_label} が未設定のため Discord 通知はスキップします。",
                        flush=True,
                    )
                    continue
                records_by_webhook.setdefault(webhook_url, []).append(record)
                labels_by_webhook[webhook_url] = webhook_label

            for webhook_url, records_for_webhook in records_by_webhook.items():
                print(
                    f"[{config.city_name} / {group.label}] "
                    f"{labels_by_webhook[webhook_url]} へ {len(records_for_webhook)}件通知します。",
                    flush=True,
                )
                send_discord_notifications(records_for_webhook, webhook_url)
        else:
            print(
                f"[{config.city_name} / {group.label}] "
                f"新規データはありませんでした。現在 {len(records)}件です。",
                flush=True,
            )
