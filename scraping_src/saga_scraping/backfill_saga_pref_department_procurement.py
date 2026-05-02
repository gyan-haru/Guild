from __future__ import annotations

import argparse
import csv
import datetime as dt
import math
import re
import subprocess
import sys
import urllib.parse
from pathlib import Path

from bs4 import BeautifulSoup

from saga_scraping.content_taxonomy import classify_action_type, classify_search_topics, format_search_topics
from saga_scraping.script import (
    discover_attachment_links_from_html,
    extract_pdf_text_from_bytes,
    extract_zip_text_from_bytes,
    normalize_text,
)

BASE_URL = "https://www.pref.saga.lg.jp"
ORGANIZATION_LIST_URL = "https://www.pref.saga.lg.jp/classset002.html"
DEFAULT_START_DATE = dt.date(2025, 4, 1)
DEFAULT_END_DATE = dt.date(2026, 3, 31)
DEFAULT_OUTPUT = "saga_pref_department_backfill_procurement.csv"

CSV_FIELDNAMES = [
    "自治体",
    "タイトル",
    "URL",
    "更新日",
    "本文",
    "要約",
    "検索トピック",
    "通知区分",
    "is_proposal_related",
    "取得部署",
    "取得部署URL一覧",
    "取得部署数",
    "添付PDF数",
    "添付ZIP数",
    "取得日時",
]

PRELIMINARY_PROCESS_KEYWORDS = (
    "プロポーザル",
    "企画競争",
    "企画提案競技",
    "企画提案",
    "企画コンペ",
    "公募型",
    "一般競争入札",
    "条件付一般競争入札",
    "制限付一般競争入札",
    "指名競争入札",
    "入札",
    "審査結果",
    "選定結果",
    "受託候補者",
    "受託事業者",
    "受託者",
    "契約の相手方",
    "契約相手方",
    "契約候補者",
    "契約者",
    "委託先",
    "委託候補者",
    "委託事業者",
    "委託業者",
    "委託先決定",
    "委託先を決定",
    "委託先が決まり",
    "委託先の決定",
    "業者を決定",
    "落札",
    "契約締結",
    "契約を締結",
    "公告",
)

ARTICLE_PROCESS_KEYWORDS = PRELIMINARY_PROCESS_KEYWORDS + (
    "質問回答",
    "質問への回答",
    "質問に対する回答",
)

WORK_CONTEXT_KEYWORDS = (
    "業務",
    "委託",
    "制作",
    "運営",
    "調査",
    "保守",
    "設計",
    "工事",
    "広告",
    "広報",
    "支援",
    "管理",
    "開発",
    "導入",
    "構築",
    "企画",
    "事業者",
    "仕様書",
    "契約案件名",
)

NEGATIVE_TITLE_KEYWORDS = (
    "職員",
    "採用",
    "試験",
    "相談窓口",
    "パブリック・コメント",
    "意見募集",
    "アンケート",
    "県政ガイド",
    "県民だより",
    "知事の仕事",
    "について",
)

DATE_PATTERN = re.compile(r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日")


def contains_any(text: str, keywords: tuple[str, ...]) -> bool:
    return any(keyword in text for keyword in keywords)


def parse_iso_date(value: str) -> dt.date:
    return dt.date.fromisoformat(value)


def parse_japanese_date(text: str) -> dt.date | None:
    normalized = normalize_text(text)
    match = DATE_PATTERN.search(normalized)
    if not match:
        return None
    try:
        return dt.date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    except ValueError:
        return None


def fetch_bytes_with_curl(url: str) -> bytes:
    result = subprocess.run(
        ["curl", "-L", "-sS", "--max-time", "40", url],
        check=False,
        capture_output=True,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.decode("utf-8", errors="replace").strip() or f"curl failed: {url}")
    return result.stdout


def fetch_text_with_curl(url: str) -> str:
    return fetch_bytes_with_curl(url).decode("utf-8", errors="replace")


def append_department_source(sources: list[dict], seen: set[str], url: str, label: str) -> None:
    full_url = urllib.parse.urljoin(f"{BASE_URL}/", url)
    normalized_label = normalize_text(label)
    if not full_url or not normalized_label or full_url in seen:
        return
    seen.add(full_url)
    sources.append(
        {
            "url": full_url,
            "source_label": normalized_label,
        }
    )


def discover_department_sources_from_html(html: str) -> list[dict]:
    soup = BeautifulSoup(html or "", "html.parser")
    sources: list[dict] = []
    seen_urls: set[str] = set()

    for block in soup.select("div.classArea div.class"):
        heading = block.select_one("h2.midashi a[href]")
        if not heading:
            continue
        department_label = normalize_text(heading.get_text(" ", strip=True))
        append_department_source(sources, seen_urls, heading["href"], department_label)
        for child_link in block.select("ul.child li > a[href]"):
            section_label = normalize_text(child_link.get_text(" ", strip=True))
            append_department_source(sources, seen_urls, child_link["href"], f"{department_label} {section_label}")

    return sources


def discover_site_list_sources_from_html(html: str) -> list[dict]:
    soup = BeautifulSoup(html or "", "html.parser")
    sources: list[dict] = []
    seen_urls: set[str] = set()

    for link in soup.select("a[href]"):
        href = link.get("href", "")
        if not re.search(r"(?:^|/)list\d{5}\.html(?:$|[?#])", href):
            continue
        label = normalize_text(link.get_text(" ", strip=True))
        if not label:
            continue
        append_department_source(sources, seen_urls, href, f"サイト分類 {label}")

    return sources


def merge_sources(*source_groups: list[dict]) -> list[dict]:
    merged: dict[str, dict] = {}
    for sources in source_groups:
        for source in sources:
            url = source.get("url", "")
            label = source.get("source_label", "")
            if not url or not label:
                continue
            existing = merged.setdefault(url, {"url": url, "source_labels": []})
            if label not in existing["source_labels"]:
                existing["source_labels"].append(label)

    return [
        {"url": item["url"], "source_label": " / ".join(item["source_labels"])}
        for item in merged.values()
    ]


def parse_kiji_items_from_html(html: str, base_url: str) -> tuple[list[dict], str]:
    soup = BeautifulSoup(html or "", "html.parser")
    items: list[dict] = []

    for node in soup.select("li.loadbox"):
        link = node.select_one("a[href]")
        if not link:
            continue
        title = normalize_text(link.get_text(" ", strip=True))
        if not title:
            continue
        update_node = node.select_one(".upddate")
        update_date = parse_japanese_date(update_node.get_text(" ", strip=True) if update_node else "")
        items.append(
            {
                "title": title,
                "url": urllib.parse.urljoin(base_url, link["href"]),
                "update_date": update_date,
            }
        )

    next_link = soup.select_one("a[rel=next1][href]")
    next_url = urllib.parse.urljoin(base_url, next_link["href"]) if next_link else ""
    return items, next_url


def title_looks_like_procurement(title: str) -> bool:
    normalized = normalize_text(title)
    if not normalized:
        return False
    if contains_any(normalized, NEGATIVE_TITLE_KEYWORDS) and not contains_any(normalized, PRELIMINARY_PROCESS_KEYWORDS):
        return False
    if contains_any(normalized, PRELIMINARY_PROCESS_KEYWORDS):
        return True
    if ("公募" in normalized or "募集" in normalized) and contains_any(normalized, WORK_CONTEXT_KEYWORDS):
        return True
    return False


def article_looks_like_procurement(title: str, body: str) -> bool:
    haystack = normalize_text(f"{title} {body}")
    if not haystack:
        return False
    process_match = contains_any(haystack, ARTICLE_PROCESS_KEYWORDS)
    work_match = contains_any(haystack, WORK_CONTEXT_KEYWORDS) or "に係る" in haystack
    if process_match and work_match:
        return True
    if ("公募" in haystack or "募集" in haystack) and work_match and ("事業者" in haystack or "委託" in haystack):
        return True
    if any(keyword in haystack for keyword in ("契約の相手方", "契約相手方", "契約候補者", "契約者", "委託先", "委託業者", "受託候補者", "受託事業者", "受託者")):
        return True
    return False


def trim_article_text(full_text: str, title: str) -> str:
    normalized_text = normalize_text(full_text)
    normalized_title = normalize_text(title)
    if not normalized_text or not normalized_title:
        return normalized_text
    positions = [match.start() for match in re.finditer(re.escape(normalized_title), normalized_text)]
    if positions:
        normalized_text = normalized_text[positions[-1] :]
    return normalized_text


def summarize_text(text: str, limit: int = 180) -> str:
    normalized = normalize_text(text)
    if len(normalized) <= limit:
        return normalized
    return normalized[: limit - 1].rstrip() + "…"


def replace_query_page(url: str, page_no: int) -> str:
    parsed = urllib.parse.urlsplit(url)
    query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
    query["pg"] = [str(page_no)]
    next_query = urllib.parse.urlencode(query, doseq=True)
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path, next_query, parsed.fragment))


def next_page_sequence(initial_next_url: str, initial_item_count: int) -> list[str]:
    if not initial_next_url:
        return []
    parsed = urllib.parse.urlsplit(initial_next_url)
    query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
    try:
        first_page = int((query.get("pg") or ["4"])[0])
    except ValueError:
        first_page = 4
    if first_page <= 0:
        first_page = 4

    page_size = 12
    if first_page > 1 and initial_item_count:
        inferred = initial_item_count // (first_page - 1)
        if inferred > 0:
            page_size = inferred

    upper_bound = max(first_page + 1, first_page + math.ceil(max(initial_item_count, page_size) / page_size) + 40)
    return [replace_query_page(initial_next_url, page_no) for page_no in range(first_page, upper_bound + 1)]


def collect_candidate_articles(
    sources: list[dict],
    start_date: dt.date,
    end_date: dt.date,
) -> list[dict]:
    by_url: dict[str, dict] = {}

    for index, source in enumerate(sources, start=1):
        source_url = source["url"]
        source_label = source["source_label"]
        print(f"[{index}/{len(sources)}] 部署ページを確認: {source_label}", flush=True)

        try:
            html = fetch_text_with_curl(source_url)
        except Exception as exc:
            print(f"  -> 部署ページ取得失敗: {source_url} ({exc})", flush=True)
            continue

        initial_items, next_url = parse_kiji_items_from_html(html, source_url)
        page_batches = [initial_items]
        if next_url:
            for page_url in next_page_sequence(next_url, len(initial_items)):
                try:
                    page_html = fetch_text_with_curl(page_url)
                except Exception as exc:
                    print(f"  -> 追加ページ取得失敗: {page_url} ({exc})", flush=True)
                    break
                extra_items, _ = parse_kiji_items_from_html(page_html, source_url)
                if not extra_items:
                    break
                page_batches.append(extra_items)
                oldest_date = min((item["update_date"] for item in extra_items if item.get("update_date")), default=None)
                if oldest_date and oldest_date < start_date:
                    break

        for batch in page_batches:
            if not batch:
                continue
            for item in batch:
                update_date = item.get("update_date")
                if update_date is None:
                    continue
                if update_date < start_date or update_date > end_date:
                    continue
                title = item["title"]
                if not title_looks_like_procurement(title):
                    continue
                existing = by_url.get(item["url"])
                if not existing:
                    by_url[item["url"]] = {
                        "title": title,
                        "url": item["url"],
                        "update_date": update_date,
                        "source_labels": {source_label},
                        "source_urls": {source_url},
                    }
                    continue
                existing["source_labels"].add(source_label)
                existing["source_urls"].add(source_url)
                if update_date > existing["update_date"]:
                    existing["update_date"] = update_date
                    existing["title"] = title

    return sorted(
        by_url.values(),
        key=lambda item: (item["update_date"], item["title"], item["url"]),
        reverse=True,
    )


def extract_title_from_article_html(html: str, fallback_url: str) -> str:
    soup = BeautifulSoup(html or "", "html.parser")
    heading = soup.select_one("h1")
    if heading:
        title = normalize_text(heading.get_text(" ", strip=True))
        if title:
            return title
    if soup.title:
        title = normalize_text(soup.title.get_text(" ", strip=True)).split(" / ", 1)[0].strip()
        if title:
            return title
    return fallback_url


def collect_seed_articles(
    seed_urls: list[str],
    start_date: dt.date,
    end_date: dt.date,
) -> list[dict]:
    candidates: list[dict] = []
    seen: set[str] = set()
    for raw_url in seed_urls:
        url = urllib.parse.urljoin(f"{BASE_URL}/", raw_url.strip())
        if not url or url in seen:
            continue
        seen.add(url)
        try:
            html = fetch_text_with_curl(url)
        except Exception as exc:
            print(f"  -> 補助URL取得失敗: {url} ({exc})", flush=True)
            continue
        title = extract_title_from_article_html(html, url)
        update_date = parse_japanese_date(BeautifulSoup(html or "", "html.parser").get_text(" ", strip=True))
        if update_date is None:
            print(f"  -> 補助URLの日付を取得できません: {url}", flush=True)
            continue
        if update_date < start_date or update_date > end_date:
            continue
        candidates.append(
            {
                "title": title,
                "url": url,
                "update_date": update_date,
                "source_labels": {"公式サイト検索補助"},
                "source_urls": {url},
            }
        )
    return candidates


def merge_candidate_articles(*candidate_groups: list[dict]) -> list[dict]:
    by_url: dict[str, dict] = {}
    for candidates in candidate_groups:
        for candidate in candidates:
            url = candidate["url"]
            existing = by_url.get(url)
            if not existing:
                by_url[url] = {
                    "title": candidate["title"],
                    "url": url,
                    "update_date": candidate["update_date"],
                    "source_labels": set(candidate.get("source_labels", set())),
                    "source_urls": set(candidate.get("source_urls", set())),
                }
                continue
            existing["source_labels"].update(candidate.get("source_labels", set()))
            existing["source_urls"].update(candidate.get("source_urls", set()))
            if candidate["update_date"] > existing["update_date"]:
                existing["update_date"] = candidate["update_date"]
                existing["title"] = candidate["title"]

    return sorted(
        by_url.values(),
        key=lambda item: (item["update_date"], item["title"], item["url"]),
        reverse=True,
    )


def extract_article_record(candidate: dict, fetched_at: str) -> dict | None:
    title = candidate["title"]
    url = candidate["url"]
    try:
        html = fetch_text_with_curl(url)
    except Exception as exc:
        print(f"  -> 記事取得失敗: {url} ({exc})", flush=True)
        return None

    soup = BeautifulSoup(html or "", "html.parser")
    html_text = trim_article_text(soup.get_text("\n", strip=True), title)
    pdf_links, zip_links = discover_attachment_links_from_html(html, url)

    attachment_texts: list[str] = []
    for pdf_url in pdf_links:
        try:
            pdf_text = extract_pdf_text_from_bytes(fetch_bytes_with_curl(pdf_url), source_name=pdf_url.rsplit("/", 1)[-1])
        except Exception as exc:
            print(f"    -> PDF取得失敗: {pdf_url} ({exc})", flush=True)
            continue
        if pdf_text:
            attachment_texts.append(pdf_text)

    for zip_url in zip_links:
        try:
            zip_text = extract_zip_text_from_bytes(fetch_bytes_with_curl(zip_url), archive_label=zip_url.rsplit("/", 1)[-1])
        except Exception as exc:
            print(f"    -> ZIP取得失敗: {zip_url} ({exc})", flush=True)
            continue
        if zip_text:
            attachment_texts.append(zip_text)

    combined_text = normalize_text("\n---\n".join([html_text, *attachment_texts]))
    if not article_looks_like_procurement(title, combined_text):
        return None

    action_type = classify_action_type(title, combined_text, source_type="proposal")
    if action_type not in {"proposal", "result", "question_answer"}:
        action_type = "proposal"

    source_labels = sorted(candidate["source_labels"])
    source_urls = sorted(candidate["source_urls"])
    summary = summarize_text(combined_text)

    return {
        "自治体": "佐賀県",
        "タイトル": title,
        "URL": url,
        "更新日": candidate["update_date"].isoformat(),
        "本文": combined_text,
        "要約": summary,
        "検索トピック": format_search_topics(classify_search_topics(title, combined_text, "佐賀県")),
        "通知区分": action_type,
        "is_proposal_related": "1",
        "取得部署": " / ".join(source_labels),
        "取得部署URL一覧": " / ".join(source_urls),
        "取得部署数": str(len(source_labels)),
        "添付PDF数": str(len(pdf_links)),
        "添付ZIP数": str(len(zip_links)),
        "取得日時": fetched_at,
    }


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDNAMES)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in CSV_FIELDNAMES})


def read_existing_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    csv.field_size_limit(sys.maxsize)
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="佐賀県の全部署ページからFY2025の調達記事を補完します。")
    parser.add_argument("--start-date", default=DEFAULT_START_DATE.isoformat(), help="抽出開始日 (YYYY-MM-DD)")
    parser.add_argument("--end-date", default=DEFAULT_END_DATE.isoformat(), help="抽出終了日 (YYYY-MM-DD)")
    parser.add_argument("--output", default=DEFAULT_OUTPUT, help="出力CSVパス")
    parser.add_argument("--seed-url", action="append", default=[], help="部署/分類一覧に出ない公式記事URLを補助的に取り込む")
    parser.add_argument("--seed-url-file", action="append", default=[], help="補助URLを1行1URLで記載したファイル")
    parser.add_argument("--merge-existing", help="既存CSVを読み込み、補助URLの抽出結果だけを追加・上書きして出力する")
    parser.add_argument("--skip-source-crawl", action="store_true", help="部署/分類一覧の再巡回を省略し、補助URLのみ処理する")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    start_date = parse_iso_date(args.start_date)
    end_date = parse_iso_date(args.end_date)
    fetched_at = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    print(f"佐賀県部署横断バックフィルを開始します: {start_date.isoformat()} - {end_date.isoformat()}", flush=True)
    seed_urls = list(args.seed_url)
    for seed_file in args.seed_url_file:
        seed_path = Path(seed_file)
        if not seed_path.exists():
            print(f"補助URLファイルが見つかりません: {seed_path}", flush=True)
            continue
        seed_urls.extend(
            line.strip()
            for line in seed_path.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        )

    if args.skip_source_crawl:
        source_candidates = []
        print("部署/分類ソースの再巡回を省略します", flush=True)
    else:
        organization_html = fetch_text_with_curl(ORGANIZATION_LIST_URL)
        department_sources = discover_department_sources_from_html(organization_html)
        site_list_sources = discover_site_list_sources_from_html(organization_html)
        sources = merge_sources(department_sources, site_list_sources)
        print(
            f"部署/分類ソース数: {len(sources)} "
            f"(部署 {len(department_sources)} / サイト分類 {len(site_list_sources)})",
            flush=True,
        )
        source_candidates = collect_candidate_articles(sources, start_date, end_date)
    seed_candidates = collect_seed_articles(seed_urls, start_date, end_date) if seed_urls else []
    candidates = merge_candidate_articles(source_candidates, seed_candidates)
    print(f"候補記事数: {len(candidates)}", flush=True)

    rows_by_url = {
        row.get("URL", ""): row
        for row in read_existing_csv(Path(args.merge_existing))
        if args.merge_existing and row.get("URL")
    }
    if rows_by_url:
        print(f"既存CSVから読み込み: {len(rows_by_url)}件", flush=True)

    for index, candidate in enumerate(candidates, start=1):
        print(f"[記事 {index}/{len(candidates)}] {candidate['title']}", flush=True)
        row = extract_article_record(candidate, fetched_at=fetched_at)
        if row:
            rows_by_url[row["URL"]] = row

    rows = list(rows_by_url.values())
    rows.sort(key=lambda row: (row["更新日"], row["タイトル"], row["URL"]), reverse=True)
    output_path = Path(args.output)
    write_csv(output_path, rows)
    print(f"出力件数: {len(rows)} -> {output_path}", flush=True)


if __name__ == "__main__":
    main()
