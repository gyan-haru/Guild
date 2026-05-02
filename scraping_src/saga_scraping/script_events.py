from __future__ import annotations

import csv
import datetime as dt
import os
import sys
import time
import urllib.parse
from pathlib import Path
from typing import Iterable

import requests
from bs4 import BeautifulSoup

from saga_scraping.ecosystem_site_utils import is_placeholder_webhook_url, normalize_webhook_url
from saga_scraping.event_scrape_utils import (
    HEADERS,
    build_event_id,
    clean_location,
    env_flag,
    extract_actual_url,
    extract_first_date_hint,
    infer_municipality,
    is_social_url,
    normalize_text,
    should_keep_search_result,
)
from saga_scraping.paths import PROJECT_ROOT, data_dir


ROOT_DIR = PROJECT_ROOT
DATA_DIR = data_dir()
CSV_PATH = DATA_DIR / "saga_events.csv"
EVENT_WEBHOOK_URL = normalize_webhook_url(os.getenv("EVENT_WEBHOOK_URL", ""))
ENABLE_EVENT_WEB_SEARCH = env_flag("ENABLE_EVENT_WEB_SEARCH", default=True)
ENABLE_EVENT_SNS_SEARCH = env_flag("ENABLE_EVENT_SNS_SEARCH", default=False)
SEARCH_RESULTS_PER_REGION = max(int(os.getenv("EVENT_SEARCH_RESULTS_PER_REGION", "2")), 1)
SEARCH_REGIONS = [
    "佐賀市",
    "唐津市",
    "鳥栖市",
    "多久市",
    "伊万里市",
    "武雄市",
    "鹿島市",
    "小城市",
    "嬉野市",
    "神埼市",
    "吉野ヶ里町",
    "基山町",
    "上峰町",
    "みやき町",
    "玄海町",
    "有田町",
    "大町町",
    "江北町",
    "白石町",
    "太良町",
]
FIELDNAMES = ["id", "市町", "イベント名", "期間", "場所", "リンク", "情報元", "要約", "取得日時"]


def append_csv(records: Iterable[dict], path: Path) -> None:
    file_exists = path.exists()
    with path.open("a", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDNAMES)
        if not file_exists or path.stat().st_size == 0:
            writer.writeheader()
        for record in records:
            writer.writerow({field: record.get(field, "") for field in FIELDNAMES})


def load_existing_ids(path: Path) -> set[str]:
    if not path.exists():
        return set()
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        return {row.get("id", "").strip() for row in reader if row.get("id")}


def build_record(
    *,
    title: str,
    period: str,
    location: str,
    url: str,
    source: str,
    summary: str,
) -> dict:
    normalized_title = normalize_text(title)
    actual_url = extract_actual_url(url)
    cleaned_location = clean_location(location) or "佐賀県内"
    municipality = infer_municipality(normalized_title, cleaned_location, summary)
    normalized_summary = normalize_text(summary)
    if len(normalized_summary) > 160:
        normalized_summary = normalized_summary[:157].rstrip() + "..."
    return {
        "id": build_event_id(source, actual_url, normalized_title),
        "市町": municipality,
        "イベント名": normalized_title,
        "期間": normalize_text(period) or "詳細はリンク先をご確認ください",
        "場所": cleaned_location,
        "リンク": actual_url,
        "情報元": source,
        "要約": normalized_summary,
        "取得日時": dt.datetime.now().isoformat(timespec="seconds"),
    }


def dedupe_records(records: Iterable[dict]) -> list[dict]:
    deduped = []
    seen_urls = set()
    for record in records:
        url = record.get("リンク", "")
        if not url or url in seen_urls:
            continue
        seen_urls.add(url)
        deduped.append(record)
    return deduped


def scrape_walkerplus_saga() -> list[dict]:
    url = "https://www.walkerplus.com/event_list/ar1041/"
    try:
        response = requests.get(url, headers=HEADERS, timeout=15)
        response.raise_for_status()
        response.encoding = response.apparent_encoding
    except Exception as exc:
        sys.stderr.write(f"Walkerplus fetch error: {exc}\n")
        return []

    soup = BeautifulSoup(response.text, "html.parser")
    records = []
    for item in soup.select("div.m-mainlist-item"):
        title_tag = item.select_one("span.m-mainlist-item__ttl")
        link_tag = item.find("a", href=True)
        if not title_tag or not link_tag:
            continue

        period = item.select_one("p.m-mainlist-item-event__period")
        location = item.select_one("p.m-mainlist-item-event__place")
        link = urllib.parse.urljoin(url, link_tag["href"])
        summary = " / ".join(
            part
            for part in [
                period.get_text(" ", strip=True) if period else "",
                location.get_text(" ", strip=True) if location else "",
            ]
            if part
        )
        records.append(
            build_record(
                title=title_tag.get_text(" ", strip=True),
                period=period.get_text(" ", strip=True) if period else "",
                location=location.get_text(" ", strip=True) if location else "",
                url=link,
                source="Walkerplus",
                summary=summary,
            )
        )
    return dedupe_records(records)


def scrape_asobo_saga() -> list[dict]:
    url = "https://www.asobo-saga.jp/events/"
    try:
        response = requests.get(url, headers=HEADERS, timeout=15)
        response.raise_for_status()
        response.encoding = response.apparent_encoding
    except Exception as exc:
        sys.stderr.write(f"Asobo Saga fetch error: {exc}\n")
        return []

    soup = BeautifulSoup(response.text, "html.parser")
    records = []
    for item in soup.select("li.list-post"):
        title_tag = item.select_one("h2.list-post__heading")
        link_tag = item.select_one("a.list-post__link[href]")
        if not title_tag or not link_tag:
            continue

        period = item.select_one("p.list-post__event-date")
        location = item.select_one("dd.icon-area-text")
        summary = " / ".join(
            part
            for part in [
                period.get_text(" ", strip=True) if period else "",
                location.get_text(" ", strip=True) if location else "",
            ]
            if part
        )
        records.append(
            build_record(
                title=title_tag.get_text(" ", strip=True),
                period=period.get_text(" ", strip=True) if period else "",
                location=location.get_text(" ", strip=True) if location else "",
                url=urllib.parse.urljoin(url, link_tag["href"]),
                source="あそぼーさが",
                summary=summary,
            )
        )
    return dedupe_records(records)


def scrape_saga_shimbun_events() -> list[dict]:
    url = "https://www.saga-s.co.jp/feature/odekake/event/today"
    try:
        response = requests.get(url, headers=HEADERS, timeout=15)
        response.raise_for_status()
        response.encoding = response.apparent_encoding
    except Exception as exc:
        sys.stderr.write(f"Saga Shimbun fetch error: {exc}\n")
        return []

    soup = BeautifulSoup(response.text, "html.parser")
    records = []
    for item in soup.select("div.event-card"):
        title_tag = item.select_one(".event-name")
        link_tag = item.select_one("a.event-link[href]")
        if not title_tag or not link_tag:
            continue

        period = item.select_one(".event-date")
        location = item.select_one(".event-venue")
        summary = " / ".join(
            part
            for part in [
                period.get_text(" ", strip=True) if period else "",
                location.get_text(" ", strip=True) if location else "",
            ]
            if part
        )
        records.append(
            build_record(
                title=title_tag.get_text(" ", strip=True),
                period=period.get_text(" ", strip=True) if period else "",
                location=location.get_text(" ", strip=True) if location else "",
                url=urllib.parse.urljoin(url, link_tag["href"]),
                source="佐賀新聞",
                summary=summary,
            )
        )
    return dedupe_records(records)


def fetch_duckduckgo_results(query: str, max_results: int) -> list[dict]:
    search_url = "https://html.duckduckgo.com/html/"
    try:
        response = requests.get(
            search_url,
            params={"q": query, "kl": "jp-jp"},
            headers=HEADERS,
            timeout=15,
        )
        response.raise_for_status()
        response.encoding = response.apparent_encoding
    except Exception as exc:
        sys.stderr.write(f"DuckDuckGo search error ({query}): {exc}\n")
        return []

    soup = BeautifulSoup(response.text, "html.parser")
    results = []
    for anchor in soup.select("a.result__a"):
        container = anchor.find_parent("div", class_=lambda value: value and "result" in value)
        snippet_tag = container.select_one(".result__snippet") if container else None
        results.append(
            {
                "title": anchor.get_text(" ", strip=True),
                "url": anchor.get("href", ""),
                "snippet": snippet_tag.get_text(" ", strip=True) if snippet_tag else "",
            }
        )
        if len(results) >= max_results:
            break
    return results


def detect_search_source(url: str, social_only: bool) -> str:
    if not social_only:
        return "インターネット検索"

    host = urllib.parse.urlparse(url).netloc.lower()
    if "instagram.com" in host:
        return "Instagram検索"
    if "x.com" in host or "twitter.com" in host:
        return "X検索"
    if "facebook.com" in host:
        return "Facebook検索"
    if is_social_url(url):
        return "SNS検索"
    return "インターネット検索"


def search_events_by_region(region: str, *, social_only: bool) -> list[dict]:
    if social_only:
        query = f"site:instagram.com OR site:x.com OR site:facebook.com {region} イベント 佐賀"
    else:
        query = f"{region} イベント 佐賀"

    records = []
    for result in fetch_duckduckgo_results(query, max_results=SEARCH_RESULTS_PER_REGION * 3):
        title = result.get("title", "")
        snippet = result.get("snippet", "")
        url = result.get("url", "")
        if not should_keep_search_result(
            title=title,
            snippet=snippet,
            url=url,
            region=region,
            social_only=social_only,
        ):
            continue

        actual_url = extract_actual_url(url)
        records.append(
            build_record(
                title=title,
                period=extract_first_date_hint(snippet),
                location=region,
                url=actual_url,
                source=detect_search_source(actual_url, social_only=social_only),
                summary=snippet or title,
            )
        )
        if len(records) >= SEARCH_RESULTS_PER_REGION:
            break
    return records


def gather_event_records() -> list[dict]:
    records = []
    records.extend(scrape_walkerplus_saga())
    records.extend(scrape_asobo_saga())
    records.extend(scrape_saga_shimbun_events())

    if ENABLE_EVENT_WEB_SEARCH:
        for region in SEARCH_REGIONS:
            records.extend(search_events_by_region(region, social_only=False))

    if ENABLE_EVENT_SNS_SEARCH:
        for region in SEARCH_REGIONS:
            records.extend(search_events_by_region(region, social_only=True))

    return dedupe_records(records)


def send_discord_notifications(records: Iterable[dict], webhook_url: str) -> None:
    webhook_url = normalize_webhook_url(webhook_url)
    if not webhook_url:
        print("EVENT_WEBHOOK_URL が未設定のため、イベント通知はスキップします。")
        return
    if is_placeholder_webhook_url(webhook_url):
        print("Discord webhook URL がダミー値のため、イベント通知はスキップします。")
        return

    for record in records:
        message = (
            "【佐賀イベント情報】\n"
            f"{record['市町']} / {record['イベント名']}\n"
            f"期間: {record['期間']}\n"
            f"場所: {record['場所']}\n"
            f"情報元: {record['情報元']}\n"
            f"URL: {record['リンク']}"
        )
        try:
            requests.post(webhook_url, json={"content": message}, timeout=10)
            time.sleep(1)
        except Exception as exc:
            sys.stderr.write(f"Failed to send event notification: {exc}\n")


def main() -> None:
    print(f"[{dt.datetime.now()}] Starting Saga event scraper...")
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    existing_ids = load_existing_ids(CSV_PATH)
    records = gather_event_records()
    new_records = [
        record
        for record in sorted(records, key=lambda row: (row["市町"], row["イベント名"], row["リンク"]))
        if record["id"] not in existing_ids
    ]

    if new_records:
        append_csv(new_records, CSV_PATH)
        print(f"Scraped {len(new_records)} NEW events. Data written to {CSV_PATH}.")
        send_discord_notifications(new_records, EVENT_WEBHOOK_URL)
    else:
        print("No new events found.")


if __name__ == "__main__":
    main()
