#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


TOKYO = dt.timezone(dt.timedelta(hours=9))
DEFAULT_CSV_NAME = "saga_proposals.csv"
KNOWN_SCRAPING_CSV_PATTERNS = (
    "saga_proposals.csv",
    "scraping_data/saga_proposals.csv",
    "saga_press.csv",
    "scraping_data/saga_press.csv",
    "press_*.csv",
    "scraping_data/press_*.csv",
    "*_procurement.csv",
    "scraping_data/*_procurement.csv",
    "*_iju_akiya.csv",
    "scraping_data/*_iju_akiya.csv",
    "scraping_data/saga_events.csv",
    "scraping_data/site_*.csv",
    "content_catalog.csv",
    "scraping_data/content_catalog.csv",
    "scraping_data/subsidy.csv",
)

TITLE_KEYS = ("タイトル", "title", "Title", "イベント名")
URL_KEYS = ("URL", "url", "Url", "リンク")
HOST_KEYS = (
    "担当部署",
    "部署",
    "自治体",
    "市町",
    "region",
    "source_label",
    "source_type",
    "サイト名",
    "host",
    "主催者",
)
SUMMARY_KEYS = ("事業の趣旨", "summary", "要約", "llm_summary", "Info", "body", "本文")
DEADLINE_KEYS = (
    "企画提案書等提出締切",
    "提案書等提出期限",
    "プロポーザル参加申込締切",
    "参加資格確認申請書等提出期限",
    "期限",
    "締切",
    "deadline",
    "deadline_at",
)
EVENT_DATE_KEYS = ("期間", "開催日", "公開日", "published_date_text", "update_date", "更新日")
PROPOSAL_MARKERS = (
    "proposal",
    "procurement",
    "competition",
    "subsidy",
    "プロポーザル",
    "コンペ",
    "調達",
    "入札",
    "公募",
    "募集",
    "補助金",
    "助成金",
)
EVENT_MARKERS = ("event", "イベント", "開催", "講座", "セミナー", "説明会", "相談会", "ワークショップ")
PRESS_MARKERS = ("press", "press_release", "プレス", "新着", "お知らせ")


def load_dotenv(path: str = ".env") -> None:
    env_path = Path(path)
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def env_flag(name: str, default: bool = False) -> bool:
    raw_value = os.getenv(name)
    if raw_value is None:
        return default
    return raw_value.strip().lower() not in {"0", "false", "no", "off"}


def default_csv_path() -> Path:
    explicit = os.getenv("SCRAPING_CSV_PATH", "").strip()
    if explicit:
        return Path(explicit)
    data_dir = os.getenv("SCRAPING_DATA_DIR", "scraping_data").strip() or "scraping_data"
    return Path(data_dir) / DEFAULT_CSV_NAME


def _clean(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _first(row: dict[str, str], *keys: str) -> str:
    for key in keys:
        value = _clean(row.get(key))
        if value:
            return value
    return ""


def _limit_text(value: str, max_length: int) -> str:
    if len(value) <= max_length:
        return value
    return value[: max_length - 3].rstrip() + "..."


def _to_ascii_number(text: str) -> str:
    return text.translate(str.maketrans("０１２３４５６７８９，．", "0123456789,."))


def parse_budget_amount(value: str | None) -> int | None:
    if not value:
        return None
    normalized = _to_ascii_number(value).replace(",", "")
    match = re.search(r"(\d+(?:\.\d+)?)\s*(兆|億|万|千)?", normalized)
    if not match:
        return None
    number = float(match.group(1))
    unit = match.group(2) or ""
    multiplier = {"兆": 1_000_000_000_000, "億": 100_000_000, "万": 10_000, "千": 1_000}.get(unit, 1)
    amount = int(number * multiplier)
    return amount if amount >= 0 else None


def parse_deadline_at(value: str | None, *, default_year: int | None = None) -> str | None:
    if not value:
        return None
    text = _to_ascii_number(value)
    year = default_year or dt.datetime.now(TOKYO).year

    patterns = [
        (r"令和(元|\d+)年\s*(\d{1,2})月\s*(\d{1,2})日", "reiwa"),
        (r"平成(元|\d+)年\s*(\d{1,2})月\s*(\d{1,2})日", "heisei"),
        (r"(\d{4})年\s*(\d{1,2})月\s*(\d{1,2})日", "western"),
        (r"(\d{4})[./-](\d{1,2})[./-](\d{1,2})", "western"),
        (r"(\d{1,2})月\s*(\d{1,2})日", "month_day"),
    ]
    for pattern, kind in patterns:
        match = re.search(pattern, text)
        if not match:
            continue
        if kind == "reiwa":
            era_year = 1 if match.group(1) == "元" else int(match.group(1))
            parsed_year = 2018 + era_year
            month = int(match.group(2))
            day = int(match.group(3))
        elif kind == "heisei":
            era_year = 1 if match.group(1) == "元" else int(match.group(1))
            parsed_year = 1988 + era_year
            month = int(match.group(2))
            day = int(match.group(3))
        elif kind == "western":
            parsed_year = int(match.group(1))
            month = int(match.group(2))
            day = int(match.group(3))
        else:
            parsed_year = year
            month = int(match.group(1))
            day = int(match.group(2))

        time_match = re.search(r"(\d{1,2})[:時](\d{2})?", text[match.end() : match.end() + 24])
        hour = int(time_match.group(1)) if time_match else 23
        minute = int(time_match.group(2) or 0) if time_match else 59
        try:
            return dt.datetime(parsed_year, month, day, hour, minute, tzinfo=TOKYO).isoformat()
        except ValueError:
            return None
    return None


def _external_id(source_url: str) -> str:
    digest = hashlib.sha1(source_url.encode("utf-8")).hexdigest()[:20]
    return f"scraping:{digest}"


def infer_opportunity_type(row: dict[str, str], *, source_hint: str = "") -> str:
    action_text = " ".join(
        _first(row, key)
        for key in (
            "action_type",
            "llm_content_type",
            "通知区分",
            "区分",
            "トピック",
            "検索トピック",
            "source_type",
            "source_label",
            "種別",
        )
    ).lower()
    title_text = _first(row, *TITLE_KEYS).lower()
    summary_text = _first(row, *SUMMARY_KEYS).lower()
    source_text = source_hint.lower()
    combined = " ".join([action_text, title_text, summary_text, source_text])

    if _first(row, "イベント名") or any(marker in combined for marker in EVENT_MARKERS):
        return "event"
    if any(marker in combined for marker in PROPOSAL_MARKERS):
        return "competition"
    if any(marker in combined for marker in PRESS_MARKERS):
        return "press_release"
    return "other"


def _category_for_type(row: dict[str, str], opportunity_type: str) -> str:
    if opportunity_type in {"event", "press_release", "other"}:
        return opportunity_type
    return _limit_text(
        _first(row, "通知区分", "action_type", "区分", "competition_genre", "トピック", "source_type") or "proposal",
        100,
    )


def _requirements_text(row: dict[str, str], *, source_hint: str, opportunity_type: str) -> str | None:
    labeled_fields = (
        ("本文", ("事業の趣旨", "body", "本文", "Info")),
        ("要約", ("summary", "要約", "llm_summary")),
        ("通知区分", ("通知区分", "action_type", "action_label")),
        ("区分", ("区分", "種別", "competition_genre", "llm_content_type")),
        ("トピック", ("トピック", "topics", "primary_theme", "llm_tags")),
        ("検索トピック", ("検索トピック", "search_topics")),
        ("委託上限額", ("委託上限額",)),
        ("締切", DEADLINE_KEYS),
        ("イベント/公開日", EVENT_DATE_KEYS),
        ("場所", ("場所",)),
        ("担当部署", ("担当部署", "部署", "department")),
        ("担当者名", ("担当者名",)),
        ("情報元", ("情報元", "source_label", "source_type", "サイト名")),
        ("取得元URL", ("取得元URL",)),
        ("取得日時", ("取得日時", "ScrapeDate")),
        ("元CSV", ()),
    )
    lines: list[str] = [f"機会種別: {opportunity_type}"]
    for label, keys in labeled_fields:
        value = source_hint if label == "元CSV" else _first(row, *keys)
        if value:
            lines.append(f"{label}: {value}")
    return "\n".join(dict.fromkeys(lines)) or None


def row_to_opportunity_item(row: dict[str, str], *, source_hint: str = "") -> dict[str, Any] | None:
    title = _first(row, *TITLE_KEYS)
    source_url = _first(row, *URL_KEYS)
    if not title or not source_url:
        return None

    opportunity_type = infer_opportunity_type(row, source_hint=source_hint)
    deadline_text = _first(row, *DEADLINE_KEYS)
    if opportunity_type == "event" and not deadline_text:
        deadline_text = _first(row, *EVENT_DATE_KEYS)
    requirements_text = _requirements_text(row, source_hint=source_hint, opportunity_type=opportunity_type)

    return {
        "external_id": _external_id(source_url),
        "type": opportunity_type,
        "title": _limit_text(title, 255),
        "host": _limit_text(_first(row, *HOST_KEYS) or "佐賀県", 255),
        "category": _category_for_type(row, opportunity_type),
        "status": "discovered",
        "deadline_at": parse_deadline_at(deadline_text),
        "budget_amount": parse_budget_amount(row.get("委託上限額")),
        "summary": _first(row, *SUMMARY_KEYS) or None,
        "requirements_text": requirements_text or None,
        "source_url": _limit_text(source_url, 2048),
        "attachments": [],
    }


def load_items_from_csv(csv_path: Path, *, limit: int | None = None) -> list[dict[str, Any]]:
    if not csv_path.exists():
        raise FileNotFoundError(f"scraping csv not found: {csv_path}")
    with csv_path.open(newline="", encoding="utf-8-sig") as handle:
        rows = csv.DictReader(handle)
        items = [item for row in rows if (item := row_to_opportunity_item(row, source_hint=csv_path.name))]
    if limit is not None:
        items = items[:limit]
    return items


def discover_known_scraping_csv_paths(base_dir: Path, *, extra_patterns: list[str] | None = None) -> list[Path]:
    patterns = list(KNOWN_SCRAPING_CSV_PATTERNS)
    patterns.extend(extra_patterns or [])
    discovered: list[Path] = []
    seen: set[Path] = set()
    for pattern in patterns:
        for path in sorted(base_dir.glob(pattern)):
            if not path.is_file() or path.suffix.lower() != ".csv":
                continue
            resolved = path.resolve()
            if resolved in seen:
                continue
            seen.add(resolved)
            discovered.append(path)
    return discovered


def load_items_from_paths(csv_paths: list[Path], *, limit: int | None = None) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for csv_path in csv_paths:
        for item in load_items_from_csv(csv_path):
            items.append(item)
            if limit is not None and len(items) >= limit:
                return dedupe_items(items)
    return dedupe_items(items)


def dedupe_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    deduped_by_key: dict[str, dict[str, Any]] = {}
    ordered_keys: list[str] = []
    for item in items:
        key = _clean(item.get("source_url")) or _clean(item.get("external_id"))
        if not key:
            continue
        if key not in deduped_by_key:
            ordered_keys.append(key)
        deduped_by_key[key] = item
    return [deduped_by_key[key] for key in ordered_keys]


def chunk_items(items: list[dict[str, Any]], batch_size: int) -> list[list[dict[str, Any]]]:
    return [items[index : index + batch_size] for index in range(0, len(items), batch_size)]


def merge_import_responses(responses: list[dict[str, Any]], *, source_name: str) -> dict[str, Any]:
    merged: dict[str, Any] = {
        "created": 0,
        "updated": 0,
        "unchanged": 0,
        "source_name": source_name,
        "results": [],
        "warnings": [],
    }
    for response in responses:
        for key in ("created", "updated", "unchanged"):
            merged[key] += int(response.get(key) or 0)
        merged["results"].extend(response.get("results") or [])
        for warning in response.get("warnings") or []:
            if warning not in merged["warnings"]:
                merged["warnings"].append(warning)
    return merged


def compact_import_response(response: dict[str, Any]) -> dict[str, Any]:
    return {
        "created": response.get("created", 0),
        "updated": response.get("updated", 0),
        "unchanged": response.get("unchanged", 0),
        "source_name": response.get("source_name"),
        "result_count": len(response.get("results") or []),
        "warnings": response.get("warnings") or [],
    }


def post_opportunities(base_url: str, api_key: str, items: list[dict[str, Any]], *, source_name: str) -> dict[str, Any]:
    payload = {
        "source_name": source_name,
        "notify_discord": False,
        "actor_id": "scraping-csv-import",
        "items": items,
    }
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["X-API-Key"] = api_key
    request = urllib.request.Request(
        f"{base_url.rstrip('/')}/opportunities",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Import scraper CSV rows into Guild OS opportunities API.")
    parser.add_argument("--csv", dest="csv_paths", action="append", default=None)
    parser.add_argument("--dir", dest="source_dir", default=os.getenv("EXTERNAL_SCRAPING_DIR", ""))
    parser.add_argument("--known-scraping-csvs", action="store_true", default=env_flag("SCRAPING_IMPORT_KNOWN_CSVS", False))
    parser.add_argument("--pattern", dest="patterns", action="append", default=[])
    parser.add_argument("--api-base-url", default=os.getenv("GUILD_OS_API_BASE_URL", "http://127.0.0.1:8000/api/v1"))
    parser.add_argument("--api-key", default=os.getenv("GUILD_OS_API_KEY", ""))
    parser.add_argument("--source-name", default=os.getenv("SCRAPING_IMPORT_SOURCE_NAME", "saga_scraper_csv"))
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--batch-size", type=int, default=int(os.getenv("SCRAPING_IMPORT_BATCH_SIZE", "100")))
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--full-response", action="store_true")
    args = parser.parse_args()

    try:
        if args.csv_paths:
            csv_paths = [Path(path) for path in args.csv_paths]
        elif args.known_scraping_csvs:
            base_dir = Path(args.source_dir or os.getenv("SCRAPING_DATA_DIR", "scraping_data"))
            csv_paths = discover_known_scraping_csv_paths(base_dir, extra_patterns=args.patterns)
        else:
            csv_paths = [default_csv_path()]

        if not csv_paths:
            print("No scraping CSV files found.")
            return 0

        items = load_items_from_paths(csv_paths, limit=args.limit)
        if not items:
            print("No importable rows found.")
            return 0
        if args.dry_run:
            type_counts: dict[str, int] = {}
            for item in items:
                item_type = item.get("type") or "unknown"
                type_counts[item_type] = type_counts.get(item_type, 0) + 1
            print(
                json.dumps(
                    {
                        "csv_files": [str(path) for path in csv_paths],
                        "count": len(items),
                        "type_counts": type_counts,
                        "first_item": items[0],
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0
        batch_size = max(args.batch_size, 1)
        responses = [
            post_opportunities(args.api_base_url, args.api_key, batch, source_name=args.source_name)
            for batch in chunk_items(items, batch_size)
        ]
        response = merge_import_responses(responses, source_name=args.source_name)
        output = response if args.full_response else compact_import_response(response)
        print(json.dumps(output, ensure_ascii=False))
        return 0
    except (OSError, urllib.error.URLError, urllib.error.HTTPError, ValueError) as exc:
        print(f"scraping csv import failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
