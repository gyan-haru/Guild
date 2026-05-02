from __future__ import annotations

import csv
import datetime as dt
import os
import re
import sys
import time
import urllib.parse
from dataclasses import dataclass
from pathlib import Path

import requests
from bs4 import BeautifulSoup

from saga_scraping.content_taxonomy import webhook_env_name
from saga_scraping.ecosystem_site_utils import is_placeholder_webhook_url, normalize_webhook_url
from saga_scraping.paths import data_dir
from saga_scraping.press_release_utils import (
    append_press_csv,
    build_press_discord_message,
    enrich_press_records,
    is_same_domain_url,
    scrape_prtimes_for_municipality,
)


HEADERS = {"User-Agent": "Mozilla/5.0"}
DATA_DIR = data_dir()
CSV_TEXT_ENCODINGS = ("utf-8-sig", "utf-8", "cp932", "shift_jis")
BINARY_CSV_SIGNATURES = (b"PK\x03\x04", b"\x89PNG", b"%PDF")


@dataclass(frozen=True)
class MunicipalPressConfig:
    slug: str
    municipality_name: str
    csv_name: str
    webhook_env: str
    prtimes_keyword: str
    listing_urls: tuple[str, ...]
    strategy: str = "generic_date_link"


PRESS_SITE_CONFIGS: dict[str, MunicipalPressConfig] = {
    "sagacity": MunicipalPressConfig(
        slug="sagacity",
        municipality_name="佐賀市",
        csv_name="sagacity_press.csv",
        webhook_env="SAGACITY_WEBHOOK_URL",
        prtimes_keyword="佐賀市",
        listing_urls=("https://www.city.saga.lg.jp/main/?list=1",),
        strategy="sagacity_news_topics",
    ),
    "karatsu": MunicipalPressConfig(
        slug="karatsu",
        municipality_name="唐津市",
        csv_name="press_karatsu.csv",
        webhook_env="KARATSU_WEBHOOK_URL",
        prtimes_keyword="唐津市",
        listing_urls=("https://www.city.karatsu.lg.jp/page/32113.html",),
    ),
    "tosu": MunicipalPressConfig(
        slug="tosu",
        municipality_name="鳥栖市",
        csv_name="press_tosu.csv",
        webhook_env="TOSU_WEBHOOK_URL",
        prtimes_keyword="鳥栖市",
        listing_urls=("https://www.city.tosu.lg.jp/soshiki/7/96882.html",),
    ),
    "taku": MunicipalPressConfig(
        slug="taku",
        municipality_name="多久市",
        csv_name="press_taku.csv",
        webhook_env="TAKU_WEBHOOK_URL",
        prtimes_keyword="多久市",
        listing_urls=("https://www.city.taku.lg.jp/soshiki/list1-1.html",),
    ),
    "imari": MunicipalPressConfig(
        slug="imari",
        municipality_name="伊万里市",
        csv_name="press_imari.csv",
        webhook_env="IMARI_WEBHOOK_URL",
        prtimes_keyword="伊万里市",
        listing_urls=("https://www.city.imari.lg.jp/25077.htm",),
    ),
    "takeo": MunicipalPressConfig(
        slug="takeo",
        municipality_name="武雄市",
        csv_name="press_takeo.csv",
        webhook_env="TAKEO_WEBHOOK_URL",
        prtimes_keyword="武雄市",
        listing_urls=("https://www.city.takeo.lg.jp/press_release/r07/",),
    ),
    "kashima": MunicipalPressConfig(
        slug="kashima",
        municipality_name="鹿島市",
        csv_name="press_kashima.csv",
        webhook_env="KASHIMA_WEBHOOK_URL",
        prtimes_keyword="鹿島市",
        listing_urls=("https://www.city.saga-kashima.lg.jp/main/30511.html",),
    ),
    "ogi": MunicipalPressConfig(
        slug="ogi",
        municipality_name="小城市",
        csv_name="press_ogi.csv",
        webhook_env="OGI_WEBHOOK_URL",
        prtimes_keyword="小城市",
        listing_urls=("https://www.city.ogi.lg.jp/",),
    ),
    "ureshino": MunicipalPressConfig(
        slug="ureshino",
        municipality_name="嬉野市",
        csv_name="press_ureshino.csv",
        webhook_env="URESHINO_WEBHOOK_URL",
        prtimes_keyword="嬉野市",
        listing_urls=("https://www.city.ureshino.lg.jp/shisei/koho_kocho/_24524.html",),
    ),
    "kanzaki": MunicipalPressConfig(
        slug="kanzaki",
        municipality_name="神埼市",
        csv_name="press_kanzaki.csv",
        webhook_env="KANZAKI_WEBHOOK_URL",
        prtimes_keyword="神埼市",
        listing_urls=("https://www.city.kanzaki.saga.jp/main/17788.html",),
    ),
    "yoshinogari": MunicipalPressConfig(
        slug="yoshinogari",
        municipality_name="吉野ヶ里町",
        csv_name="press_yoshinogari.csv",
        webhook_env="YOSHINOGARI_WEBHOOK_URL",
        prtimes_keyword="吉野ヶ里町",
        listing_urls=("https://www.town.yoshinogari.lg.jp/",),
    ),
    "kiyama": MunicipalPressConfig(
        slug="kiyama",
        municipality_name="基山町",
        csv_name="press_kiyama.csv",
        webhook_env="KIYAMA_WEBHOOK_URL",
        prtimes_keyword="基山町",
        listing_urls=("https://www.town.kiyama.lg.jp/list02214.html",),
    ),
    "kamimine": MunicipalPressConfig(
        slug="kamimine",
        municipality_name="上峰町",
        csv_name="press_kamimine.csv",
        webhook_env="KAMIMINE_WEBHOOK_URL",
        prtimes_keyword="上峰町",
        listing_urls=("https://www.town.kamimine.lg.jp/new_list.html",),
    ),
    "miyaki": MunicipalPressConfig(
        slug="miyaki",
        municipality_name="みやき町",
        csv_name="press_miyaki.csv",
        webhook_env="MIYAKI_WEBHOOK_URL",
        prtimes_keyword="みやき町",
        listing_urls=("https://www.town.miyaki.lg.jp/index/news.html?media=pc",),
    ),
    "genkai": MunicipalPressConfig(
        slug="genkai",
        municipality_name="玄海町",
        csv_name="press_genkai.csv",
        webhook_env="GENKAI_WEBHOOK_URL",
        prtimes_keyword="玄海町",
        listing_urls=("https://www.town.genkai.lg.jp/",),
    ),
    "arita": MunicipalPressConfig(
        slug="arita",
        municipality_name="有田町",
        csv_name="press_arita.csv",
        webhook_env="ARITA_WEBHOOK_URL",
        prtimes_keyword="有田町",
        listing_urls=("https://www.town.arita.lg.jp/new_list.html",),
    ),
    "omachi": MunicipalPressConfig(
        slug="omachi",
        municipality_name="大町町",
        csv_name="press_omachi.csv",
        webhook_env="OMACHI_WEBHOOK_URL",
        prtimes_keyword="大町町",
        listing_urls=("https://www.town.omachi.lg.jp/list00244.html",),
    ),
    "kouhoku": MunicipalPressConfig(
        slug="kouhoku",
        municipality_name="江北町",
        csv_name="press_kouhoku.csv",
        webhook_env="KOUHOKU_WEBHOOK_URL",
        prtimes_keyword="江北町",
        listing_urls=("https://www.town.kouhoku.saga.jp/new_list.html",),
    ),
    "shiroishi": MunicipalPressConfig(
        slug="shiroishi",
        municipality_name="白石町",
        csv_name="press_shiroishi.csv",
        webhook_env="SHIROISHI_WEBHOOK_URL",
        prtimes_keyword="白石町",
        listing_urls=("https://www.town.shiroishi.lg.jp/",),
    ),
    "tara": MunicipalPressConfig(
        slug="tara",
        municipality_name="太良町",
        csv_name="press_tara.csv",
        webhook_env="TARA_WEBHOOK_URL",
        prtimes_keyword="太良町",
        listing_urls=("https://www.town.tara.lg.jp/index/new.html",),
    ),
}


def _fetch_soup(url: str) -> BeautifulSoup:
    response = requests.get(url, headers=HEADERS, timeout=15)
    response.raise_for_status()
    response.encoding = response.apparent_encoding
    return BeautifulSoup(response.text, "html.parser")


def _build_article_id(url: str, fallback: str) -> str:
    match = re.search(r"/([^/?#]+?)(?:\.html?|\.htm)?(?:\?.*)?$", url)
    return match.group(1) if match else fallback


def _scrape_generic_date_link_page(base_url: str, *, max_records: int = 11) -> list[dict]:
    try:
        soup = _fetch_soup(base_url)
    except Exception as exc:
        print(f"Failed to fetch base URL: {exc}")
        return []

    records: list[dict] = []
    seen_urls: set[str] = set()
    containers = soup.find_all(["li", "tr", "dd", "div", "p", "dt"])
    for container in containers:
        text = container.get_text(separator=" ", strip=True)
        date_match = re.search(r"(?:20\d{2}|令和\d+)[年/.-]\d{1,2}[月/.-]\d{1,2}日?", text)
        if not date_match:
            continue

        anchor = container.find("a", href=True)
        if not anchor:
            continue

        href = anchor.get("href", "")
        if not href or href.startswith(("javascript:", "#")):
            continue

        article_url = urllib.parse.urljoin(base_url, href)
        if not is_same_domain_url(base_url, article_url):
            continue
        if article_url in seen_urls:
            continue

        title = anchor.get_text(separator=" ", strip=True)
        if len(title) < 4:
            continue

        records.append(
            {
                "id": _build_article_id(article_url, href),
                "url": article_url,
                "title": title,
                "update_date": date_match.group(0),
                "body": "",
            }
        )
        seen_urls.add(article_url)
        if len(records) >= max_records:
            break

    return records


def _scrape_sagacity_news_topics(base_url: str) -> list[dict]:
    try:
        soup = _fetch_soup(base_url)
    except Exception as exc:
        print(f"Failed to fetch base URL: {exc}")
        return []

    records: list[dict] = []
    for topic in soup.select(".news_topics dt"):
        anchor = topic.find("a", href=True)
        if not anchor:
            continue

        article_url = urllib.parse.urljoin(base_url, anchor["href"])
        if not is_same_domain_url(base_url, article_url):
            continue

        title = anchor.get_text(strip=True)
        try:
            print(f"Fetching: {title}")
            detail_soup = _fetch_soup(article_url)
        except Exception as exc:
            print(f"Failed to fetch detail page {article_url}: {exc}")
            continue

        update_date = ""
        for text in detail_soup.find_all(string=re.compile("更新：")):
            match = re.search(r"更新：\s*(\d{4}年\d{1,2}月\d{1,2}日)", text.strip())
            if match:
                update_date = match.group(1)
                break

        body_elem = detail_soup.find(id="mainBlock")
        body_text = body_elem.get_text(separator="\n", strip=True) if body_elem else ""
        records.append(
            {
                "id": _build_article_id(article_url, anchor["href"]),
                "url": article_url,
                "title": title,
                "update_date": update_date,
                "body": body_text,
            }
        )
        time.sleep(1)

    return records


def _scrape_official_records(config: MunicipalPressConfig) -> list[dict]:
    records: list[dict] = []
    seen_urls: set[str] = set()

    for listing_url in config.listing_urls:
        if config.strategy == "sagacity_news_topics":
            page_records = _scrape_sagacity_news_topics(listing_url)
        else:
            page_records = _scrape_generic_date_link_page(listing_url)

        for record in page_records:
            article_url = record.get("url", "")
            if not article_url or article_url in seen_urls:
                continue
            seen_urls.add(article_url)
            records.append(record)

    return records


def _backup_invalid_csv(csv_path: Path, reason: str) -> None:
    timestamp = dt.datetime.now().strftime("%Y%m%d%H%M%S%f")
    backup_path = csv_path.with_name(f"{csv_path.name}.bak.{timestamp}")
    csv_path.replace(backup_path)
    print(
        f"Existing CSV at {csv_path} is unreadable ({reason}). "
        f"Backed it up to {backup_path}."
    )


def _load_existing_ids(csv_path: Path) -> set[str]:
    if not csv_path.exists():
        return set()

    sample = csv_path.read_bytes()[:4096]
    if b"\x00" in sample:
        _backup_invalid_csv(csv_path, "NUL bytes detected")
        return set()
    if any(sample.startswith(signature) for signature in BINARY_CSV_SIGNATURES):
        _backup_invalid_csv(csv_path, "binary file detected")
        return set()

    for encoding in CSV_TEXT_ENCODINGS:
        try:
            with csv_path.open("r", encoding=encoding, newline="") as handle:
                reader = csv.DictReader(handle)
                return {row.get("id", "").strip() for row in reader if row.get("id")}
        except UnicodeDecodeError:
            continue
        except csv.Error as exc:
            _backup_invalid_csv(csv_path, str(exc))
            return set()

    _backup_invalid_csv(csv_path, "unsupported encoding")
    return set()


def _resolve_notification_webhook(record: dict, default_env_name: str) -> tuple[str, str]:
    action_env_name = webhook_env_name("PRESS", record.get("action_type", "general"))
    action_webhook_url = normalize_webhook_url(os.getenv(action_env_name, ""))
    if action_webhook_url:
        return action_webhook_url, action_env_name
    return normalize_webhook_url(os.getenv(default_env_name, "")), default_env_name


def _send_notifications(records: list[dict], config: MunicipalPressConfig) -> None:
    for record in records:
        webhook_url, webhook_label = _resolve_notification_webhook(record, config.webhook_env)
        if not webhook_url:
            print(f"{webhook_label} が未設定のため、Discord通知をスキップします。")
            continue
        if is_placeholder_webhook_url(webhook_url):
            print(f"{webhook_label} がダミー値のため、Discord通知をスキップします。")
            continue

        try:
            requests.post(
                webhook_url,
                json={"content": build_press_discord_message(record, config.municipality_name)},
                timeout=10,
            )
            time.sleep(1)
        except Exception as exc:
            sys.stderr.write(f"Failed to send Discord notification: {exc}\n")


def run_municipal_press_scraper(config: MunicipalPressConfig) -> None:
    print(f"[{dt.datetime.now()}] Starting Scraper for {config.municipality_name} Press Releases...")

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = DATA_DIR / config.csv_name
    records = _scrape_official_records(config)
    try:
        records.extend(scrape_prtimes_for_municipality(config.prtimes_keyword))
    except Exception as exc:
        print(f"Failed PRTIMES: {exc}")

    records = enrich_press_records(records)
    existing_ids = _load_existing_ids(csv_path)
    new_records = [record for record in records if record.get("id") not in existing_ids]

    if new_records:
        append_press_csv(new_records, str(csv_path))
        print(f"Scraped {len(new_records)} NEW articles. Data written to {csv_path}.")
        _send_notifications(new_records, config)
    else:
        print("No new articles found.")
