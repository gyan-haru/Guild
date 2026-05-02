from __future__ import annotations

import datetime
import csv
import os
import re
import unicodedata
import urllib.parse

import requests
from bs4 import BeautifulSoup

from saga_scraping.content_taxonomy import (
    ACTION_TYPE_LABELS,
    classify_action_type,
    classify_search_topics,
    format_search_topics,
)

HEADERS = {"User-Agent": "Mozilla/5.0"}
BODY_PLACEHOLDER = "本文省略（詳細はURLからご確認ください）"
MUNICIPAL_PRESS_FIELDNAMES = [
    "id",
    "url",
    "title",
    "update_date",
    "body",
    "summary",
    "topics",
    "search_topics",
    "action_type",
    "is_proposal_related",
    "is_akiya_related",
    "is_iju_related",
    "source_type",
]

DETAIL_BODY_SELECTORS = [
    "#mainBlock",
    "#main",
    "#contents",
    "#content",
    "#tmp_contents",
    "#wrap",
    ".article",
    ".article-body",
    ".article-detail-body",
    ".entry-content",
    ".post-content",
    ".main_contents",
    ".section",
    "article",
    "main",
]

DETAIL_REMOVE_SELECTORS = [
    "script",
    "style",
    "nav",
    "header",
    "footer",
    "form",
    ".breadcrumb",
    ".pankuzu",
    ".btn",
    ".sns",
    ".social",
    ".pagination",
]

PROPOSAL_KEYWORDS = (
    "プロポーザル",
    "公募型プロポーザル",
    "企画提案",
    "企画競争",
    "コンペ",
    "事業者募集",
    "委託事業者",
    "入札",
    "公募",
)

AKIYA_KEYWORDS = (
    "空き家",
    "空家",
    "空き家バンク",
    "空家バンク",
    "空き店舗",
)

IJU_KEYWORDS = (
    "移住",
    "定住",
    "移住定住",
    "移住支援",
    "定住促進",
    "UIJターン",
    "Uターン",
    "Iターン",
    "Jターン",
    "お試し住宅",
    "二拠点",
    "関係人口",
    "地域おこし協力隊",
)


def env_flag(name: str, default: bool) -> bool:
    raw_value = os.getenv(name)
    if raw_value is None:
        return default
    return raw_value.strip().lower() not in {"0", "false", "no", "off"}


def prtimes_enabled() -> bool:
    return env_flag("ENABLE_MUNICIPAL_PRTIMES", default=True)


def is_same_domain_url(base_url: str, candidate_url: str) -> bool:
    base_host = urllib.parse.urlparse(base_url).netloc.lower()
    candidate_host = urllib.parse.urlparse(candidate_url).netloc.lower()
    if not candidate_host:
        return True
    return candidate_host == base_host or candidate_host.endswith("." + base_host)


def normalize_match_text(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text or "")
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized.strip()


def text_mentions_keyword(text: str, keyword: str) -> bool:
    return normalize_match_text(keyword) in normalize_match_text(text)


def summarize_prtimes_text(text: str, max_length: int = 120) -> str:
    normalized = normalize_match_text(text)
    if not normalized:
        return "PR TIMES 記事"

    for line in normalized.split("。"):
        stripped = line.strip(" 　")
        if len(stripped) >= 12:
            sentence = stripped + "。"
            return sentence[:max_length] + "..." if len(sentence) > max_length else sentence

    return normalized[:max_length] + "..." if len(normalized) > max_length else normalized


def summarize_article_text(text: str, max_length: int = 140) -> str:
    if not text:
        return ""

    lines = [normalize_match_text(line) for line in re.split(r"[\r\n]+", text or "")]
    skip_pattern = re.compile(
        r"^(更新日|公開日|掲載日|担当課|担当|問合せ|問い合わせ|住所|電話|FAX|メール|E-mail|ホームページ)"
    )

    for line in lines:
        stripped = line.strip(" 　●■・")
        if len(stripped) < 12:
            continue
        if skip_pattern.search(stripped):
            continue
        return stripped[:max_length] + "..." if len(stripped) > max_length else stripped

    normalized = normalize_match_text(text)
    if not normalized:
        return ""
    return normalized[:max_length] + "..." if len(normalized) > max_length else normalized


def parse_update_date_text(text: str) -> str:
    patterns = [
        r"(20\d{2}[年/.-]\d{1,2}[月/.-]\d{1,2}日?)",
        r"(令和\d+[年/.-]\d{1,2}[月/.-]\d{1,2}日?)",
    ]
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return match.group(1)
    return ""


def extract_detail_page(url: str, headers: dict | None = None) -> tuple[str, str]:
    normalized_url = (url or "").strip().lower()
    if normalized_url.endswith(".pdf"):
        return "", ""

    request_headers = dict(HEADERS)
    if headers:
        request_headers.update(headers)

    try:
        response = requests.get(url, headers=request_headers, timeout=15)
        response.raise_for_status()
    except Exception:
        return "", ""

    content_type = (response.headers.get("Content-Type") or "").lower()
    if "pdf" in content_type or response.content.startswith(b"%PDF"):
        return "", ""

    response.encoding = response.apparent_encoding

    soup = BeautifulSoup(response.text, "html.parser")
    root = None
    for selector in DETAIL_BODY_SELECTORS:
        root = soup.select_one(selector)
        if root:
            break
    if root is None:
        root = soup.body or soup

    for selector in DETAIL_REMOVE_SELECTORS:
        for node in root.select(selector):
            node.decompose()

    body_text = normalize_match_text(root.get_text("\n", strip=True))
    update_date = parse_update_date_text(normalize_match_text(soup.get_text("\n", strip=True)))
    return body_text, update_date


def detect_press_topics(title: str, body: str) -> list[str]:
    combined = normalize_match_text(f"{title}\n{body}")
    topics = []
    if any(keyword in combined for keyword in PROPOSAL_KEYWORDS):
        topics.append("コンペ・プロポーザル")
    if any(keyword in combined for keyword in AKIYA_KEYWORDS):
        topics.append("空き家")
    if any(keyword in combined for keyword in IJU_KEYWORDS):
        topics.append("移住")
    return topics


def enrich_press_record(record: dict, headers: dict | None = None) -> dict:
    enriched = dict(record)
    source_type = "prtimes" if str(enriched.get("id", "")).startswith("prtimes_") else "official"
    body_text = enriched.get("body", "") or ""

    if source_type == "official" and (not body_text or body_text == BODY_PLACEHOLDER):
        detail_body, detail_update_date = extract_detail_page(enriched.get("url", ""), headers=headers)
        if detail_body:
            body_text = detail_body
            enriched["body"] = detail_body
        if detail_update_date and not enriched.get("update_date"):
            enriched["update_date"] = detail_update_date

    topics = detect_press_topics(enriched.get("title", ""), body_text)
    search_topics = classify_search_topics(enriched.get("title", ""), body_text)
    action_type = classify_action_type(enriched.get("title", ""), body_text, source_type="municipal_press")
    enriched["summary"] = summarize_article_text(body_text or enriched.get("title", ""))
    enriched["topics"] = ",".join(topics)
    enriched["search_topics"] = format_search_topics(search_topics)
    enriched["action_type"] = action_type
    enriched["is_proposal_related"] = "1" if "コンペ・プロポーザル" in topics else "0"
    enriched["is_akiya_related"] = "1" if "空き家" in topics else "0"
    enriched["is_iju_related"] = "1" if "移住" in topics else "0"
    enriched["source_type"] = source_type

    if not enriched.get("body"):
        enriched["body"] = body_text or BODY_PLACEHOLDER

    return enriched


def enrich_press_records(records: list[dict], headers: dict | None = None) -> list[dict]:
    return [enrich_press_record(record, headers=headers) for record in records]


def build_press_discord_message(record: dict, municipality_name: str) -> str:
    action_label = ACTION_TYPE_LABELS.get(record.get("action_type", ""), ACTION_TYPE_LABELS["general"])
    search_topics = record.get("search_topics", "")
    summary = record.get("summary", "") or record.get("body", "") or "要約なし"
    if len(summary) > 140:
        summary = summary[:137].rstrip() + "..."

    lines = [
        f"【{municipality_name} 新着情報 / {action_label}】",
        record.get("title", "タイトル不明"),
    ]
    if record.get("update_date"):
        lines.append(f"更新日: {record['update_date']}")
    if search_topics:
        lines.append(f"検索トピック: {search_topics}")
    lines.append(f"要約: {summary}")
    if record.get("url"):
        lines.append(f"URL: {record['url']}")
    return "\n".join(lines)


def append_press_csv(records: list[dict], path: str) -> None:
    if not records:
        return

    file_exists = os.path.exists(path)
    needs_rewrite = False
    existing_rows: list[dict] = []

    def sanitize_row(row: dict) -> dict:
        return {
            field: str(row.get(field, "") or "").replace("\x00", "")
            for field in MUNICIPAL_PRESS_FIELDNAMES
        }

    if file_exists and os.path.getsize(path) > 0:
        with open(path, "r", newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames != MUNICIPAL_PRESS_FIELDNAMES:
                needs_rewrite = True
                existing_rows = list(reader)

    write_mode = "w" if needs_rewrite or not file_exists or os.path.getsize(path) == 0 else "a"
    with open(path, write_mode, newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=MUNICIPAL_PRESS_FIELDNAMES)
        if write_mode == "w":
            writer.writeheader()
            for row in existing_rows:
                normalized_row = sanitize_row(row)
                writer.writerow(normalized_row)

        for record in records:
            writer.writerow(sanitize_row(record))


def extract_prtimes_detail(url: str) -> tuple[str, str]:
    try:
        response = requests.get(url, headers=HEADERS, timeout=15)
        response.raise_for_status()
        response.encoding = response.apparent_encoding
    except Exception:
        return "", ""

    soup = BeautifulSoup(response.text, "html.parser")

    date_text = datetime.datetime.now().strftime("%Y年%m月%d日")
    time_tag = soup.find("time")
    if time_tag:
        candidate = time_tag.get("datetime") or time_tag.get_text(" ", strip=True)
        match = re.search(r"(\d{4})[/-](\d{1,2})[/-](\d{1,2})", candidate or "")
        if match:
            y, m, d = match.groups()
            date_text = f"{int(y):04d}年{int(m):02d}月{int(d):02d}日"

    body_parts = []
    meta_description = soup.find("meta", attrs={"name": "description"})
    if meta_description and meta_description.get("content"):
        body_parts.append(meta_description["content"])

    og_description = soup.find("meta", attrs={"property": "og:description"})
    if og_description and og_description.get("content"):
        body_parts.append(og_description["content"])

    for selector in [
        ".release_content",
        ".release_content_wrapper",
        ".article-body",
        ".article-detail-body",
        "article",
    ]:
        body_root = soup.select_one(selector)
        if body_root:
            body_parts.append(body_root.get_text("\n", strip=True))
            break

    combined = "\n".join(part for part in body_parts if part)
    return summarize_prtimes_text(combined), date_text


def scrape_prtimes_for_municipality(keyword: str, max_items: int = 10) -> list[dict]:
    if not prtimes_enabled():
        return []

    search_url = (
        "https://prtimes.jp/main/action.php?run=html&page=searchkey"
        f"&search_word={urllib.parse.quote(keyword)}"
    )

    try:
        response = requests.get(search_url, headers=HEADERS, timeout=15)
        response.raise_for_status()
        response.encoding = response.apparent_encoding
        soup = BeautifulSoup(response.text, "html.parser")
    except Exception as exc:
        print(f"PR TIMES fetch error: {exc}")
        return []

    anchors = (
        soup.select(".list-article__title a")
        or soup.select("article a")
        or soup.select(".item-title a")
        or soup.select("a.link-title")
    )

    records = []
    seen_urls = set()

    for anchor in anchors:
        href = anchor.get("href")
        if not href:
            continue

        rel_url = urllib.parse.urljoin("https://prtimes.jp", href)
        if rel_url in seen_urls:
            continue
        seen_urls.add(rel_url)

        if "/main/html/rd/p/" not in rel_url:
            continue

        title = normalize_match_text(anchor.get_text(" ", strip=True))
        body_text, date_text = extract_prtimes_detail(rel_url)
        combined_text = f"{title}\n{body_text}"

        if not text_mentions_keyword(combined_text, keyword):
            continue

        article_id_match = re.search(r"/([^/]+)$", rel_url)
        article_id = "prtimes_" + (article_id_match.group(1) if article_id_match else href)

        records.append(
            {
                "id": article_id,
                "url": rel_url,
                "title": f"【PR TIMES】{title}",
                "update_date": date_text,
                "body": body_text or "PR TIMES 記事",
            }
        )

        if len(records) >= max_items:
            break

    return records
