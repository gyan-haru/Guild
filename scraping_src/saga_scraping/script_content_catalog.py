from __future__ import annotations

import argparse
import csv
import json
import os
from pathlib import Path

from saga_scraping.paths import data_dir
from saga_scraping.saga_community_report import discover_data_files, filter_recent_items, normalize_items


DEFAULT_JSON = data_dir() / "content_catalog.json"
DEFAULT_CSV = data_dir() / "content_catalog.csv"
FIELDNAMES = [
    "source_type",
    "source_label",
    "region",
    "department",
    "title",
    "url",
    "published_date_text",
    "action_type",
    "action_label",
    "competition_genre",
    "primary_theme",
    "search_topics",
    "summary",
    "llm_content_type",
    "llm_tags",
    "llm_summary",
]


def env_flag(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() not in {"0", "false", "no", "off"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build a searchable content catalog for Saga data.")
    parser.add_argument("--topic", help="Filter by a search topic such as AI, 観光, 教育.")
    parser.add_argument("--action-type", help="Filter by action type such as proposal, question_answer, result.")
    parser.add_argument("--competition-genre", help="Filter by competition genre such as IT・DX, 広報・PR.")
    parser.add_argument("--keyword", help="Filter by keyword in title, summary, or URL.")
    parser.add_argument("--days", type=int, help="Only include items from the most recent N days.")
    parser.add_argument("--limit", type=int, default=200, help="Maximum number of records to keep after filtering.")
    parser.add_argument("--include-prtimes", action="store_true", help="Include PR TIMES records in the catalog.")
    parser.add_argument("--use-llm", action="store_true", help="Use saga_scraping.llm_enrichment to augment tags and summaries.")
    parser.add_argument("--output-json", default=str(DEFAULT_JSON), help="Path for JSON output.")
    parser.add_argument("--output-csv", default=str(DEFAULT_CSV), help="Path for CSV output.")
    return parser.parse_args()


def build_llm_payload(item: dict) -> dict | None:
    clean_text = "\n".join(part for part in [item.get("title", ""), item.get("summary", "")] if part).strip()
    if len(clean_text) < 40:
        return None
    return {
        "site_name": item.get("source_label", item.get("source_type", "content_catalog")),
        "source_url": item.get("url", ""),
        "title": item.get("title", ""),
        "published_date": item.get("published_date_text", "") or None,
        "clean_text": clean_text,
    }


def maybe_enrich_item_with_llm(item: dict, *, enabled: bool) -> dict:
    if not enabled:
        return item

    payload = build_llm_payload(item)
    if payload is None:
        return item

    try:
        from saga_scraping.llm_enrichment import process_payload

        result = process_payload(payload)["result"]
    except Exception as exc:
        enriched = dict(item)
        enriched["llm_error"] = str(exc)
        return enriched

    if not result.get("keep", True):
        return item

    enriched = dict(item)
    llm_tags = [tag for tag in result.get("tags", []) if tag]
    merged_topics: list[str] = []
    for topic in list(item.get("search_topics", [])) + llm_tags:
        if topic and topic not in merged_topics:
            merged_topics.append(topic)

    if merged_topics:
        enriched["search_topics"] = merged_topics
        enriched["primary_search_topic"] = merged_topics[0]
    if result.get("short_summary_ja"):
        enriched["llm_summary"] = result["short_summary_ja"]
    enriched["llm_content_type"] = result.get("content_type", "")
    enriched["llm_tags"] = llm_tags
    return enriched


def filter_items(
    items: list[dict],
    *,
    topic: str | None,
    action_type: str | None,
    competition_genre: str | None,
    keyword: str | None,
) -> list[dict]:
    filtered: list[dict] = []
    normalized_topic = (topic or "").strip().lower()
    normalized_action = (action_type or "").strip().lower()
    normalized_keyword = (keyword or "").strip().lower()
    normalized_genre = (competition_genre or "").strip().lower()

    for item in items:
        if normalized_topic:
            topics = [str(value).lower() for value in item.get("search_topics", [])]
            if normalized_topic not in topics:
                continue
        if normalized_action and str(item.get("action_type", "")).lower() != normalized_action:
            continue
        if normalized_genre and str(item.get("competition_genre", "")).lower() != normalized_genre:
            continue
        if normalized_keyword:
            haystack = " ".join(
                [
                    str(item.get("title", "")),
                    str(item.get("summary", "")),
                    str(item.get("url", "")),
                ]
            ).lower()
            if normalized_keyword not in haystack:
                continue
        filtered.append(item)
    return filtered


def write_csv(path: Path, items: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDNAMES)
        writer.writeheader()
        for item in items:
            writer.writerow(
                {
                    "source_type": item.get("source_type", ""),
                    "source_label": item.get("source_label", ""),
                    "region": item.get("region", ""),
                    "department": item.get("department", ""),
                    "title": item.get("title", ""),
                    "url": item.get("url", ""),
                    "published_date_text": item.get("published_date_text", ""),
                    "action_type": item.get("action_type", ""),
                    "action_label": item.get("action_label", ""),
                    "competition_genre": item.get("competition_genre", ""),
                    "primary_theme": item.get("primary_theme", ""),
                    "search_topics": ",".join(item.get("search_topics", [])),
                    "summary": item.get("summary", ""),
                    "llm_content_type": item.get("llm_content_type", ""),
                    "llm_tags": ",".join(item.get("llm_tags", [])),
                    "llm_summary": item.get("llm_summary", ""),
                }
            )


def serialize_item(item: dict) -> dict:
    serialized = dict(item)
    if serialized.get("published_date"):
        serialized["published_date"] = serialized["published_date"].isoformat()
    if serialized.get("deadline_date"):
        serialized["deadline_date"] = serialized["deadline_date"].isoformat()
    return serialized


def main() -> None:
    args = parse_args()
    use_llm = args.use_llm or env_flag("ENABLE_CONTENT_LLM_ENRICHMENT", default=False)

    files = discover_data_files()
    items = normalize_items(files, include_prtimes=args.include_prtimes)
    if args.days:
        from datetime import date

        items = filter_recent_items(items, window_days=args.days, today=date.today())

    enriched_items = [maybe_enrich_item_with_llm(item, enabled=use_llm) for item in items]
    filtered_items = filter_items(
        enriched_items,
        topic=args.topic,
        action_type=args.action_type,
        competition_genre=args.competition_genre,
        keyword=args.keyword,
    )
    filtered_items = sorted(
        filtered_items,
        key=lambda item: (
            item.get("published_date_text", ""),
            item.get("region", ""),
            item.get("title", ""),
        ),
        reverse=True,
    )[: args.limit]

    output_json = Path(args.output_json)
    output_csv = Path(args.output_csv)
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(
        json.dumps([serialize_item(item) for item in filtered_items], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    write_csv(output_csv, filtered_items)

    print(f"Catalog JSON written to: {output_json}")
    print(f"Catalog CSV written to: {output_csv}")
    print(f"Matched {len(filtered_items)} items.")
    for item in filtered_items[:10]:
        topics = ",".join(item.get("search_topics", []))
        print(
            f"- {item.get('published_date_text', '')} | {item.get('region', '')} | "
            f"{item.get('action_label', '')} | {item.get('competition_genre', '')} | {topics} | {item.get('title', '')}"
        )


if __name__ == "__main__":
    main()
