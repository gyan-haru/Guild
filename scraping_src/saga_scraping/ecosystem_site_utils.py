from __future__ import annotations

import csv
import datetime as dt
import email.utils
import hashlib
import html
import json
import os
import re
import sys
import time
import unicodedata
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Callable, Iterable

import requests
from bs4 import BeautifulSoup

from saga_scraping.paths import PROJECT_ROOT, data_dir


HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    )
}

ROOT_DIR = PROJECT_ROOT
DATA_DIR = data_dir()
FIELDNAMES = ["id", "サイト名", "種別", "公開日", "タイトル", "リンク", "要約", "取得日時"]


def normalize_text(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text or "")
    normalized = normalized.replace("\xa0", " ")
    normalized = html.unescape(normalized)
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized.strip()


def html_to_text(fragment: str) -> str:
    if not fragment:
        return ""
    soup = BeautifulSoup(html.unescape(fragment), "html.parser")
    return normalize_text(soup.get_text(" ", strip=True))


def summarize_text(text: str, max_length: int = 160) -> str:
    normalized = normalize_text(text)
    if not normalized:
        return ""

    candidates = re.split(r"(?<=[。.!?])\s+", normalized)
    for candidate in candidates:
        stripped = candidate.strip(" 　")
        if len(stripped) >= 12:
            return stripped[: max_length - 3].rstrip() + "..." if len(stripped) > max_length else stripped

    return normalized[: max_length - 3].rstrip() + "..." if len(normalized) > max_length else normalized


def extract_date_from_text(text: str) -> str:
    normalized = normalize_text(text)
    patterns = [
        r"(\d{4})[./-年](\d{1,2})[./-月](\d{1,2})日?",
        r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日",
    ]
    for pattern in patterns:
        match = re.search(pattern, normalized)
        if match:
            year, month, day = match.groups()
            return f"{int(year):04d}-{int(month):02d}-{int(day):02d}"
    return ""


def normalize_date(value: str) -> str:
    normalized = normalize_text(value)
    if not normalized:
        return ""

    direct = extract_date_from_text(normalized)
    if direct:
        return direct

    try:
        parsed = dt.datetime.fromisoformat(normalized.replace("Z", "+00:00"))
        return parsed.date().isoformat()
    except ValueError:
        pass

    try:
        parsed = email.utils.parsedate_to_datetime(normalized)
        if parsed is not None:
            return parsed.date().isoformat()
    except (TypeError, ValueError, IndexError, OverflowError):
        pass

    return normalized


def build_record(
    *,
    site_name: str,
    kind: str,
    title: str,
    url: str,
    published_date: str,
    summary: str,
) -> dict:
    normalized_title = normalize_text(title)
    normalized_url = url.strip()
    normalized_summary = summarize_text(summary or normalized_title)
    digest = hashlib.sha1(
        f"{site_name}|{normalized_url}|{normalized_title}".encode("utf-8")
    ).hexdigest()
    return {
        "id": f"site_{digest[:16]}",
        "サイト名": site_name,
        "種別": normalize_text(kind) or "お知らせ",
        "公開日": normalize_date(published_date),
        "タイトル": normalized_title,
        "リンク": normalized_url,
        "要約": normalized_summary,
        "取得日時": dt.datetime.now().isoformat(timespec="seconds"),
    }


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


def dedupe_records(records: Iterable[dict]) -> list[dict]:
    best_by_url: dict[str, dict] = {}
    for record in records:
        title = normalize_text(record.get("タイトル", ""))
        url = record.get("リンク", "").strip()
        if not title or not url:
            continue
        previous = best_by_url.get(url)
        if previous is None:
            best_by_url[url] = record
            continue
        prev_score = len(previous.get("タイトル", "")) + len(previous.get("要約", ""))
        next_score = len(record.get("タイトル", "")) + len(record.get("要約", ""))
        if next_score > prev_score:
            best_by_url[url] = record
    return list(best_by_url.values())


def sort_records(records: Iterable[dict]) -> list[dict]:
    return sorted(
        records,
        key=lambda row: (
            row.get("公開日", ""),
            row.get("種別", ""),
            row.get("タイトル", ""),
            row.get("リンク", ""),
        ),
        reverse=True,
    )


def fetch_text(url: str, *, extra_headers: dict[str, str] | None = None) -> str:
    headers = dict(HEADERS)
    if extra_headers:
        headers.update(extra_headers)
    response = requests.get(url, headers=headers, timeout=20)
    response.raise_for_status()
    response.encoding = response.apparent_encoding or response.encoding
    return response.text


def normalize_webhook_url(webhook_url: str) -> str:
    normalized = (webhook_url or "").strip()
    if not normalized:
        return ""

    if normalized.startswith("<") and normalized.endswith(">"):
        normalized = normalized[1:-1].strip()

    if normalized.startswith(("\"", "'")) and normalized.endswith(("\"", "'")):
        normalized = normalized[1:-1].strip()

    return normalized


def resolve_webhook_url(webhook_env: str) -> tuple[str, str]:
    raw_value = normalize_webhook_url(webhook_env)
    if not raw_value:
        return "", "Discord webhook URL"
    if raw_value.startswith(("http://", "https://")):
        return raw_value, "Discord webhook URL"
    return normalize_webhook_url(os.getenv(raw_value, "")), raw_value


def is_placeholder_webhook_url(webhook_url: str) -> bool:
    webhook_url = normalize_webhook_url(webhook_url)
    if not webhook_url:
        return False

    host = (urllib.parse.urlparse(webhook_url).hostname or "").lower()
    return host == "example.invalid" or host.endswith(".example.invalid")


def send_discord_notifications(records: Iterable[dict], webhook_url: str) -> None:
    webhook_url = normalize_webhook_url(webhook_url)
    if not webhook_url:
        return

    if is_placeholder_webhook_url(webhook_url):
        print("Discord webhook URL がダミー値のため、Discord通知はスキップします。")
        return

    for record in records:
        message = "\n".join(
            part
            for part in [
                f"【{record['サイト名']} / {record['種別']}】",
                f"{record['公開日']} {record['タイトル']}".strip(),
                f"要約: {record['要約']}" if record.get("要約") else "",
                f"URL: {record['リンク']}",
            ]
            if part
        )
        try:
            requests.post(webhook_url, json={"content": message}, timeout=10)
            time.sleep(1)
        except Exception as exc:
            sys.stderr.write(f"Failed to send Discord notification: {exc}\n")


def strip_namespace(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1]
    return tag


def find_child_text(element: ET.Element, name: str) -> str:
    for child in element:
        if strip_namespace(child.tag) == name:
            return child.text or ""
    return ""


def parse_atom_feed(xml_text: str, *, site_name: str, default_kind: str) -> list[dict]:
    root = ET.fromstring(xml_text)
    records = []
    for entry in root:
        if strip_namespace(entry.tag) != "entry":
            continue

        title = find_child_text(entry, "title")
        published = find_child_text(entry, "published") or find_child_text(entry, "updated")
        summary = find_child_text(entry, "summary") or find_child_text(entry, "content")

        url = ""
        for child in entry:
            if strip_namespace(child.tag) != "link":
                continue
            href = child.attrib.get("href", "").strip()
            rel = child.attrib.get("rel", "alternate")
            if href and rel == "alternate":
                url = href
                break
            if href and not url:
                url = href

        if not title or not url:
            continue

        records.append(
            build_record(
                site_name=site_name,
                kind=default_kind,
                title=title,
                url=url,
                published_date=published,
                summary=html_to_text(summary),
            )
        )
    return dedupe_records(records)


def parse_rss_feed(
    xml_text: str,
    *,
    site_name: str,
    default_kind: str,
    prefer_category: bool = False,
) -> list[dict]:
    root = ET.fromstring(xml_text)
    channel = next((child for child in root if strip_namespace(child.tag) == "channel"), None)
    if channel is None:
        return []

    records = []
    content_tag = "{http://purl.org/rss/1.0/modules/content/}encoded"
    for item in channel:
        if strip_namespace(item.tag) != "item":
            continue

        title = find_child_text(item, "title")
        url = find_child_text(item, "link")
        published = find_child_text(item, "pubDate")
        description = find_child_text(item, "description")
        content = item.findtext(content_tag, default="")

        category = ""
        for child in item:
            if strip_namespace(child.tag) == "category" and normalize_text(child.text or ""):
                category = child.text or ""
                break

        if not title or not url:
            continue

        records.append(
            build_record(
                site_name=site_name,
                kind=category if prefer_category and category else default_kind,
                title=title,
                url=url,
                published_date=published,
                summary=html_to_text(content or description),
            )
        )
    return dedupe_records(records)


def parse_saga_smart_event_json(json_text: str) -> list[dict]:
    records = []
    items = json.loads(json_text)
    for item in items:
        url = item.get("url", "").strip()
        title = item.get("title", "")
        if not title or not url:
            continue
        records.append(
            build_record(
                site_name="佐賀県スマート化センター",
                kind=item.get("label", "イベント"),
                title=title,
                url=url,
                published_date=item.get("start", ""),
                summary=item.get("desc", ""),
            )
        )
    return dedupe_records(records)


def parse_terakoya_homepage(html_text: str) -> list[dict]:
    soup = BeautifulSoup(html_text, "html.parser")
    pre = soup.select_one("pre.wp-block-preformatted")
    if not pre:
        return []

    records = []
    pattern = re.compile(
        r"(\d{4}\.\d{1,2}\.\d{1,2})\s*[　 ]*<a[^>]+href=\"([^\"]+)\"[^>]*>(.*?)</a>",
        re.S,
    )
    for date_text, url, raw_title in pattern.findall(pre.decode_contents()):
        title = html_to_text(raw_title).replace(" を公開いたしました!", "").strip()
        if not title:
            continue
        kind = "受講生の声" if "受講生の声" in title else "新着情報"
        records.append(
            build_record(
                site_name="スマートTerakoya",
                kind=kind,
                title=title,
                url=url,
                published_date=date_text,
                summary=title,
            )
        )
    return dedupe_records(records)


def parse_ryofubase_homepage(html_text: str) -> list[dict]:
    soup = BeautifulSoup(html_text, "html.parser")
    records = []
    for item in soup.select("section#news li"):
        title_tag = item.select_one("a[href*='/news/']")
        date_tag = item.find("small")
        if not title_tag:
            continue

        records.append(
            build_record(
                site_name="Ryo-fuBase",
                kind="ニュース",
                title=title_tag.get_text(" ", strip=True),
                url=urllib.parse.urljoin("https://ryofubase.jp", title_tag.get("href", "")),
                published_date=date_tag.get_text(" ", strip=True) if date_tag else "",
                summary=item.get_text(" ", strip=True),
            )
        )
    return dedupe_records(records)


def extract_startup_ecosystem_api_settings(html_text: str) -> tuple[str, str]:
    domain_match = re.search(r'microcmsServiceDomain:"([^"]+)"', html_text)
    key_match = re.search(r'microcmsApiKey:"([^"]+)"', html_text)
    if not domain_match or not key_match:
        return "", ""
    return domain_match.group(1), key_match.group(1)


def fetch_startup_ecosystem_api_records(html_text: str) -> list[dict]:
    service_domain, api_key = extract_startup_ecosystem_api_settings(html_text)
    if not service_domain or not api_key:
        return []

    records = []
    for endpoint, kind in [("articles", "記事"), ("news", "ニュース")]:
        url = f"https://{service_domain}.microcms.io/api/v1/{endpoint}"
        response = requests.get(
            url,
            headers={**HEADERS, "X-MICROCMS-API-KEY": api_key},
            params={
                "limit": 8,
                "orders": "-publishedAt",
                "fields": "id,title,publishedAt,content",
            },
            timeout=20,
        )
        response.raise_for_status()
        payload = response.json()
        for item in payload.get("contents", []):
            item_id = item.get("id", "").strip()
            title = item.get("title", "")
            if not item_id or not title:
                continue
            records.append(
                build_record(
                    site_name="Startup Ecosystem SAGA",
                    kind=kind,
                    title=title,
                    url=urllib.parse.urljoin(
                        "https://saga-startup-ecosystem.com",
                        f"/{endpoint}/{item_id}",
                    ),
                    published_date=item.get("publishedAt", ""),
                    summary=html_to_text(item.get("content", "")),
                )
            )
    return dedupe_records(records)


def parse_startup_ecosystem_homepage(html_text: str) -> list[dict]:
    soup = BeautifulSoup(html_text, "html.parser")
    records = []
    for anchor in soup.select('a[href^="/articles/"], a[href^="/news/"]'):
        href = (anchor.get("href") or "").strip()
        if href in {"/articles", "/news"}:
            continue

        path = urllib.parse.urlparse(href).path
        parts = [part for part in path.split("/") if part]
        if len(parts) != 2 or parts[0] not in {"articles", "news"}:
            continue

        title = normalize_text(anchor.get_text(" ", strip=True))
        container = anchor.find_parent(["article", "li", "div", "section"])
        container_text = normalize_text(container.get_text(" ", strip=True) if container else "")

        if not title and container:
            for text in container.stripped_strings:
                candidate = normalize_text(text)
                if len(candidate) >= 10 and candidate not in {"一覧を見る", "記事", "ニュース"}:
                    title = candidate
                    break

        if not title:
            continue

        records.append(
            build_record(
                site_name="Startup Ecosystem SAGA",
                kind="記事" if parts[0] == "articles" else "ニュース",
                title=title,
                url=urllib.parse.urljoin("https://saga-startup-ecosystem.com", href),
                published_date=extract_date_from_text(container_text),
                summary=container_text.replace(title, "", 1).strip() or title,
            )
        )
    return dedupe_records(records)


def parse_yorozu_homepage_events(html_text: str) -> list[dict]:
    soup = BeautifulSoup(html_text, "html.parser")
    records = []
    for anchor in soup.select("a.p-postList__link[href*='/archives/event/']"):
        title_tag = anchor.select_one(".p-postList__title")
        if not title_tag:
            continue
        time_tag = anchor.select_one("time")
        excerpt_tag = anchor.select_one(".p-postList__excerpt")
        records.append(
            build_record(
                site_name="佐賀県よろず支援",
                kind="セミナー",
                title=title_tag.get_text(" ", strip=True),
                url=anchor.get("href", ""),
                published_date=time_tag.get("datetime", "") if time_tag else "",
                summary=excerpt_tag.get_text(" ", strip=True) if excerpt_tag else anchor.get_text(" ", strip=True),
            )
        )
    return dedupe_records(records)


def parse_sagajikan_homepage(html_text: str) -> list[dict]:
    soup = BeautifulSoup(html_text, "html.parser")
    records = []

    for item in soup.select("article.home-event li.home-event__item"):
        title_tag = item.select_one("a.post-title[href*='/event/']")
        if not title_tag:
            continue
        records.append(
            build_record(
                site_name="サガジカン",
                kind="イベント",
                title=title_tag.get_text(" ", strip=True),
                url=title_tag.get("href", ""),
                published_date=extract_date_from_text(item.get_text(" ", strip=True)),
                summary=item.get_text(" ", strip=True),
            )
        )

    for anchor in soup.select("article[class*='home-yomimono'] a.post-title[href*='/yomimono/']"):
        parent = anchor.find_parent("li")
        records.append(
            build_record(
                site_name="サガジカン",
                kind="よみもの",
                title=anchor.get_text(" ", strip=True),
                url=anchor.get("href", ""),
                published_date=extract_date_from_text(parent.get_text(" ", strip=True) if parent else ""),
                summary=parent.get_text(" ", strip=True) if parent else anchor.get_text(" ", strip=True),
            )
        )

    for item in soup.select("article.home-news li.post-list-1__item"):
        title_tag = item.select_one("a.post-list-1__title")
        category_tag = item.select_one("a.post-list-1__cat")
        date_tag = item.select_one(".post-list-1__date")
        if not title_tag:
            continue
        records.append(
            build_record(
                site_name="サガジカン",
                kind=category_tag.get_text(" ", strip=True) if category_tag else "新着情報",
                title=title_tag.get_text(" ", strip=True),
                url=title_tag.get("href", ""),
                published_date=date_tag.get_text(" ", strip=True) if date_tag else "",
                summary=item.get_text(" ", strip=True),
            )
        )

    return dedupe_records(records)


def scrape_saga_smart_site() -> list[dict]:
    atom_records = parse_atom_feed(
        fetch_text("https://www.saga-smart.jp/atom.xml"),
        site_name="佐賀県スマート化センター",
        default_kind="お知らせ",
    )
    event_records = parse_saga_smart_event_json(
        fetch_text("https://www.saga-smart.jp/event/top-event.json")
    )
    return sort_records(dedupe_records([*atom_records, *event_records]))


def scrape_terakoya_site() -> list[dict]:
    return sort_records(parse_terakoya_homepage(fetch_text("https://saga-terakoya.com")))


def scrape_ryofubase_site() -> list[dict]:
    return sort_records(parse_ryofubase_homepage(fetch_text("https://ryofubase.jp")))


def scrape_startup_ecosystem_site() -> list[dict]:
    html_text = fetch_text("https://saga-startup-ecosystem.com")
    try:
        records = fetch_startup_ecosystem_api_records(html_text)
        if records:
            return sort_records(records)
    except Exception as exc:
        sys.stderr.write(f"Startup Ecosystem API fetch error: {exc}\n")
    return sort_records(parse_startup_ecosystem_homepage(html_text))


def scrape_yorozu_site() -> list[dict]:
    feed_records = parse_rss_feed(
        fetch_text("https://yorozu-saga.go.jp/feed"),
        site_name="佐賀県よろず支援",
        default_kind="お知らせ",
    )
    event_records = parse_yorozu_homepage_events(fetch_text("https://yorozu-saga.go.jp"))
    return sort_records(dedupe_records([*feed_records, *event_records]))


def scrape_sagajikan_site() -> list[dict]:
    return sort_records(parse_sagajikan_homepage(fetch_text("https://www.sagajikan.com")))


def scrape_saga_shimbun_site() -> list[dict]:
    return sort_records(
        parse_rss_feed(
            fetch_text("https://www.saga-s.co.jp/list/feed/rss"),
            site_name="佐賀新聞",
            default_kind="ニュース",
            prefer_category=True,
        )
    )


def run_site_scraper(
    *,
    site_name: str,
    csv_name: str,
    webhook_env: str,
    fetcher: Callable[[], list[dict]],
) -> None:
    print(f"[{dt.datetime.now()}] Starting scraper for {site_name}...")
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    csv_path = DATA_DIR / csv_name
    existing_ids = load_existing_ids(csv_path)

    try:
        records = fetcher()
    except Exception as exc:
        sys.stderr.write(f"{site_name} fetch error: {exc}\n")
        records = []

    new_records = [record for record in records if record["id"] not in existing_ids]
    new_records = sort_records(new_records)

    if new_records:
        append_csv(new_records, csv_path)
        print(f"Scraped {len(new_records)} NEW items. Data written to {csv_path}.")
        webhook_url, webhook_label = resolve_webhook_url(webhook_env)
        if not webhook_url:
            print(f"{webhook_label} が未設定のため、Discord通知はスキップします。")
        elif is_placeholder_webhook_url(webhook_url):
            print(f"{webhook_label} がダミー値のため、Discord通知はスキップします。")
        else:
            send_discord_notifications(new_records, webhook_url)
    else:
        print(f"No new items found for {site_name}.")
