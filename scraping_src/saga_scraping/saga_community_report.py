from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import re
from collections import Counter
from pathlib import Path
from typing import Iterable

import requests

from saga_scraping.content_taxonomy import ACTION_TYPE_LABELS, classify_action_type, classify_competition_genre, classify_search_topics
from saga_scraping.ecosystem_site_utils import is_placeholder_webhook_url, normalize_webhook_url
from saga_scraping.paths import PROJECT_ROOT, data_dir

ROOT_DIR = PROJECT_ROOT
DEFAULT_OUTPUT_MD = data_dir() / "community_report.md"
DEFAULT_OUTPUT_JSON = data_dir() / "community_report.json"
SCRAPING_DATA_DIR = Path(os.getenv("SCRAPING_DATA_DIR")) if os.getenv("SCRAPING_DATA_DIR") else None
DATA_DIR_CANDIDATES = [candidate for candidate in [SCRAPING_DATA_DIR, data_dir(), ROOT_DIR] if candidate is not None]
COMMUNITY_WEBHOOK_URL = normalize_webhook_url(os.getenv("COMMUNITY_WEBHOOK_URL", ""))

REGION_MAP = {
    "sagacity": "佐賀市",
    "karatsu": "唐津市",
    "tosu": "鳥栖市",
    "taku": "多久市",
    "imari": "伊万里市",
    "takeo": "武雄市",
    "kashima": "鹿島市",
    "ogi": "小城市",
    "ureshino": "嬉野市",
    "kanzaki": "神埼市",
    "yoshinogari": "吉野ヶ里町",
    "kiyama": "基山町",
    "kamimine": "上峰町",
    "miyaki": "みやき町",
    "genkai": "玄海町",
    "arita": "有田町",
    "omachi": "大町町",
    "kouhoku": "江北町",
    "shiroishi": "白石町",
    "tara": "太良町",
}

SOURCE_LABELS = {
    "proposal": "コンペ",
    "municipal_procurement": "市町調達",
    "municipal_living": "市町移住・空き家",
    "prefecture_press": "県プレス",
    "municipal_press": "市町プレス",
    "event": "イベント",
    "subsidy": "補助金",
    "ecosystem_site": "支援拠点・メディア",
}

GENERIC_THEME = "行政・地域運営"

THEME_KEYWORDS = {
    "産業・スタートアップ": [
        "スタートアップ",
        "dx",
        "デジタル",
        "産業",
        "企業",
        "人材",
        "起業",
        "雇用",
        "投資",
        "ものづくり",
        "生産性",
        "事業者",
        "技術",
    ],
    "観光・交流": [
        "観光",
        "ツーリズム",
        "交流",
        "移住",
        "誘客",
        "プロモーション",
        "イベント",
        "フェス",
        "宿泊",
        "来訪",
        "体験",
    ],
    "教育・子育て": [
        "教育",
        "学校",
        "学習",
        "探究",
        "子ども",
        "こども",
        "保育",
        "学生",
        "理系",
        "キャンプ",
        "教員",
    ],
    "医療・福祉": [
        "医療",
        "福祉",
        "介護",
        "健康",
        "ケア",
        "高齢",
        "看護",
        "保健",
        "障害",
    ],
    "農林水産・食": [
        "農業",
        "林業",
        "水産",
        "漁業",
        "畜産",
        "食",
        "グルメ",
        "海洋",
        "農村",
        "園芸",
    ],
    "防災・インフラ": [
        "防災",
        "災害",
        "道路",
        "港湾",
        "インフラ",
        "上下水道",
        "防犯",
        "脱炭素",
        "カーボンニュートラル",
        "工事",
    ],
    "文化・スポーツ": [
        "文化",
        "歴史",
        "芸術",
        "スポーツ",
        "公園",
        "アート",
        "大会",
        "競技",
        "ミュージアム",
    ],
}

ACTION_KEYWORDS = [
    "募集",
    "公募",
    "プロポーザル",
    "企画提案",
    "企画コンペ",
    "説明会",
    "相談会",
    "チャレンジ",
    "補助金",
    "助成金",
    "支援",
    "実施します",
    "委託",
]

NEGATIVE_OPPORTUNITY_KEYWORDS = [
    "結果",
    "審査結果",
    "契約締結",
    "決定しました",
    "最優秀提案事業者",
    "落札",
    "終了",
]

FOLLOWUP_OPPORTUNITY_KEYWORDS = [
    "質問回答",
    "質問への回答",
    "質問に対する回答",
    "回答を掲載",
    "修正",
    "差替え",
    "追記",
]

CLOSED_OPPORTUNITY_KEYWORDS = [
    "審査結果",
    "企画コンペ結果",
    "プロポーザル結果",
    "結果をお知らせ",
    "契約締結",
    "最優秀提案事業者",
    "落札",
    "終了しました",
    "募集を終了",
]

REFERENCE_OPPORTUNITY_KEYWORDS = [
    "実施要綱",
    "要領",
    "規程",
    "様式",
    "入札参加資格",
    "資格者名簿",
    "契約約款",
    "入札結果",
]

DEADLINE_HINT_KEYWORDS = [
    "締切",
    "締め切り",
    "期限",
    "参加表明",
    "申込",
    "提出",
]

DEADLINE_KIND_RULES = [
    (
        "proposal_submission",
        "提案書提出締切",
        100,
        0.95,
        ("企画提案書等提出", "企画提案書", "提案書等", "提案書", "企画書"),
    ),
    ("participation", "参加表明締切", 90, 0.9, ("参加表明",)),
    (
        "application",
        "参加申込締切",
        85,
        0.88,
        ("参加申込", "参加申し込み", "参加申請", "参加資格確認申請", "申込", "申込み", "申し込み"),
    ),
    ("bid_participation", "入札参加締切", 80, 0.86, ("入札参加",)),
    ("bid_submission", "入札書提出締切", 75, 0.84, ("入札書", "見積書")),
    ("question", "質問締切", 40, 0.75, ("質問書", "質問")),
    ("opening", "開札日", 30, 0.7, ("開札",)),
    ("generic_deadline", "締切", 60, 0.65, ("締切", "締め切り", "期限", "提出期限", "提出期間")),
]

NON_ACTIONABLE_DEADLINE_KINDS = {"質問締切", "開札日"}
DATE_PATTERN = re.compile(
    r"(令和(?:元|\d+)年\s*\d+月\s*\d+日|\d{4}年\s*\d+月\s*\d+日|\d{4}[./-]\d{1,2}[./-]\d{1,2}|\d{1,2}月\s*\d{1,2}日)"
)
CONTEXT_BOUNDARIES = "。．.!！？\n\r；;｜|"

SIGNAL_KEYWORDS = [
    "連携",
    "協定",
    "実証",
    "開始",
    "新設",
    "策定",
    "公表",
    "誘客",
    "移住",
    "大学",
    "人材",
    "脱炭素",
    "観光",
    "交流",
]

CSV_TEXT_ENCODINGS = ("utf-8-sig", "utf-8", "cp932")
BINARY_CSV_SIGNATURES = (b"PK\x03\x04", b"\x89PNG", b"%PDF")


def discover_data_files() -> dict[str, Path]:
    latest_by_name: dict[str, Path] = {}
    for directory in DATA_DIR_CANDIDATES:
        if not directory.exists():
            continue
        for path in sorted(directory.glob("*.csv"), key=lambda candidate: candidate.stat().st_mtime, reverse=True):
            if not is_supported_csv(path.name):
                continue
            if not is_readable_csv_candidate(path):
                print(f"CSVとして読めないためスキップします: {path}")
                continue
            current = latest_by_name.get(path.name)
            if current is None or path.stat().st_mtime > current.stat().st_mtime:
                latest_by_name[path.name] = path
    return latest_by_name


def is_supported_csv(filename: str) -> bool:
    return (
        filename == "saga_proposals.csv"
        or filename == "saga_press.csv"
        or filename == "saga_events.csv"
        or filename == "sagacity_press.csv"
        or filename == "subsidy.csv"
        or filename.endswith("_procurement.csv")
        or filename.endswith("_iju_akiya.csv")
        or filename.startswith("press_")
        or filename.startswith("site_")
    )


def is_readable_csv_candidate(path: Path) -> bool:
    try:
        sample = path.read_bytes()[:4096]
    except OSError:
        return False

    if not sample:
        return True
    if any(sample.startswith(signature) for signature in BINARY_CSV_SIGNATURES):
        return False
    if b"\x00" in sample:
        return False

    for encoding in CSV_TEXT_ENCODINGS:
        try:
            sample.decode(encoding)
            return True
        except UnicodeDecodeError as exc:
            if exc.reason == "unexpected end of data":
                return True
            continue
    return False


def backup_invalid_csv_candidate(path: Path, reason: str) -> Path:
    timestamp = dt.datetime.now().strftime("%Y%m%d%H%M%S%f")
    backup_path = path.with_name(f"{path.name}.bak.{timestamp}")
    path.replace(backup_path)
    print(f"CSVとして読めないため退避しました: {path} -> {backup_path} ({reason})")
    return backup_path


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def compact_text(text: str, limit: int = 160) -> str:
    normalized = normalize_text(text)
    if len(normalized) <= limit:
        return normalized
    return normalized[: limit - 3].rstrip() + "..."


def read_rows(path: Path) -> list[dict[str, str]]:
    try:
        sample = path.read_bytes()[:65536]
    except OSError:
        return []

    if any(sample.startswith(signature) for signature in BINARY_CSV_SIGNATURES):
        backup_invalid_csv_candidate(path, "binary file detected")
        return []
    if b"\x00" in sample:
        backup_invalid_csv_candidate(path, "NUL bytes detected")
        return []

    last_error: UnicodeDecodeError | None = None
    for encoding in CSV_TEXT_ENCODINGS:
        rows: list[dict[str, str]] = []
        try:
            with path.open("r", encoding=encoding, newline="") as handle:
                reader = csv.DictReader(handle)
                for raw_row in reader:
                    if not raw_row:
                        continue
                    cleaned: dict[str, str] = {}
                    for key, value in raw_row.items():
                        if key is None:
                            continue
                        cleaned[str(key).strip()] = (value or "").strip()
                    if any(cleaned.values()):
                        rows.append(cleaned)
            return rows
        except UnicodeDecodeError as exc:
            last_error = exc
        except csv.Error as exc:
            backup_invalid_csv_candidate(path, str(exc))
            return []

    if last_error:
        raise last_error
    return []


def parse_budget_value(text: str) -> int | None:
    normalized = normalize_text(text).replace(",", "")
    if not normalized:
        return None
    unit = 1
    if "千円" in normalized:
        unit = 1_000
    elif "万円" in normalized:
        unit = 10_000
    match = re.search(r"(\d+(?:\.\d+)?)", normalized)
    if not match:
        return None
    return int(float(match.group(1)) * unit)


def format_budget(value: int | None, original: str) -> str:
    if original:
        normalized = normalize_text(original)
        if value is not None and value < 100_000:
            return ""
        return normalized
    if value is None:
        return ""
    if value < 100_000:
        return ""
    return f"{value:,}円"


def parse_date_from_identifier(*candidates: str) -> dt.date | None:
    for candidate in candidates:
        if not candidate:
            continue
        match = re.search(r"(20\d{2})(\d{2})(\d{2})", candidate)
        if match:
            year, month, day = map(int, match.groups())
            try:
                return dt.date(year, month, day)
            except ValueError:
                continue
    return None


def parse_any_date(*candidates: str, default_year: int | None = None) -> dt.date | None:
    for candidate in candidates:
        parsed = parse_single_date(candidate, default_year=default_year)
        if parsed is not None:
            return parsed
    return None


def parse_single_date(text: str, default_year: int | None = None) -> dt.date | None:
    if not text:
        return None

    default_year = default_year or dt.date.today().year
    normalized = normalize_text(text)

    iso_datetime = re.search(r"(\d{4})-(\d{2})-(\d{2})(?:[ T]\d{2}:\d{2}:\d{2})?", normalized)
    if iso_datetime:
        year, month, day = map(int, iso_datetime.groups())
        try:
            return dt.date(year, month, day)
        except ValueError:
            return None

    gregorian = re.search(r"(\d{4})\s*[年/.\-]\s*(\d{1,2})\s*[月/.\-]\s*(\d{1,2})\s*日?", normalized)
    if gregorian:
        year, month, day = map(int, gregorian.groups())
        try:
            return dt.date(year, month, day)
        except ValueError:
            return None

    era = re.search(r"(令和|平成|昭和)\s*(元|\d+)年\s*(\d{1,2})月\s*(\d{1,2})日", normalized)
    if era:
        era_name, era_year_text, month_text, day_text = era.groups()
        era_year = 1 if era_year_text == "元" else int(era_year_text)
        offset = {"令和": 2018, "平成": 1988, "昭和": 1925}[era_name]
        try:
            return dt.date(offset + era_year, int(month_text), int(day_text))
        except ValueError:
            return None

    month_day = re.search(r"(\d{1,2})月\s*(\d{1,2})日", normalized)
    if month_day:
        month, day = map(int, month_day.groups())
        try:
            return dt.date(default_year, month, day)
        except ValueError:
            return None

    return None


def empty_deadline_metadata() -> dict[str, object]:
    return {
        "deadline_text": "",
        "deadline_date": None,
        "deadline_kind": "",
        "deadline_confidence": 0.0,
        "deadline_evidence": "",
    }


def build_deadline_metadata(
    deadline_text: str,
    *,
    deadline_kind: str,
    deadline_confidence: float,
    deadline_evidence: str,
    default_year: int | None = None,
) -> dict[str, object]:
    normalized_text = normalize_text(deadline_text)
    parsed_date = parse_any_date(normalized_text, default_year=default_year)
    confidence = deadline_confidence if parsed_date else 0.0
    return {
        "deadline_text": normalized_text,
        "deadline_date": parsed_date,
        "deadline_kind": normalize_text(deadline_kind) if normalized_text else "",
        "deadline_confidence": confidence,
        "deadline_evidence": normalize_text(deadline_evidence),
    }


def deadline_context_around(text: str, start: int, end: int, radius: int = 36) -> str:
    left_boundary = max(text.rfind(boundary, 0, start) for boundary in CONTEXT_BOUNDARIES)
    left = left_boundary + 1 if left_boundary >= 0 else max(0, start - radius)

    right_positions = [text.find(boundary, end) for boundary in CONTEXT_BOUNDARIES]
    right_candidates = [position for position in right_positions if position >= 0]
    right = min(right_candidates) if right_candidates else min(len(text), end + radius)

    return normalize_text(text[left:right])


def bounded_deadline_window(text: str, start: int, end: int, before: int, after: int) -> str:
    left = max(0, start - before)
    right = min(len(text), end + after)

    left_boundary = max(text.rfind(boundary, 0, start) for boundary in CONTEXT_BOUNDARIES)
    if left_boundary >= left:
        left = left_boundary + 1

    right_positions = [text.find(boundary, end) for boundary in CONTEXT_BOUNDARIES]
    right_candidates = [position for position in right_positions if 0 <= position <= right]
    if right_candidates:
        right = min(right_candidates)

    return normalize_text(text[left:right])


def deadline_classification_contexts(text: str, start: int, end: int) -> list[str]:
    before_context = bounded_deadline_window(text, start, end, before=32, after=8)
    after_context = bounded_deadline_window(text, start, end, before=8, after=32)
    return [context for context in [before_context, after_context] if context]


def classify_deadline_context(context: str) -> tuple[str, str, int, float]:
    normalized = normalize_text(context)
    if "質問" in normalized and contains_any(normalized, ("締切", "締め切り", "期限", "受付", "提出")):
        return "question", "質問締切", 40, 0.75
    if "回答期限" in normalized:
        return "question", "質問締切", 40, 0.7

    for code, label, priority, confidence, keywords in DEADLINE_KIND_RULES:
        if contains_any(normalized, keywords):
            return code, label, priority, confidence
    return "", "", 0, 0.0


def extract_deadline_metadata(*texts: str, default_year: int | None = None) -> dict[str, object]:
    combined = normalize_text(" ".join(text for text in texts if text))
    if not combined:
        return empty_deadline_metadata()

    candidates: list[dict[str, object]] = []
    for match in DATE_PATTERN.finditer(combined):
        contexts = deadline_classification_contexts(combined, match.start(), match.end())
        code = ""
        label = ""
        priority = 0
        confidence = 0.0
        for context in contexts:
            code, label, priority, confidence = classify_deadline_context(context)
            if code:
                break

        evidence = " / ".join(dict.fromkeys(contexts))
        if not code and not contains_any(evidence, DEADLINE_HINT_KEYWORDS):
            continue

        deadline_text = match.group(1)
        parsed_date = parse_single_date(deadline_text, default_year=default_year)
        if parsed_date is None:
            continue

        candidates.append(
            {
                "deadline_text": deadline_text,
                "deadline_date": parsed_date,
                "deadline_kind": label or "締切",
                "deadline_confidence": confidence or 0.5,
                "deadline_evidence": evidence or deadline_context_around(combined, match.start(), match.end()),
                "_priority": priority,
            }
        )

    if not candidates:
        return empty_deadline_metadata()

    best = max(
        candidates,
        key=lambda candidate: (
            int(candidate["_priority"]),
            float(candidate["deadline_confidence"]),
            -candidate["deadline_date"].toordinal(),
        ),
    )
    best.pop("_priority", None)
    return best


def extract_deadline_text(*texts: str, default_year: int | None = None) -> str:
    return str(extract_deadline_metadata(*texts, default_year=default_year).get("deadline_text", ""))


def classify_themes(title: str, summary: str) -> list[str]:
    text = f"{normalize_text(title)} {normalize_text(summary)}".lower()
    scores: Counter[str] = Counter()
    for theme, keywords in THEME_KEYWORDS.items():
        for keyword in keywords:
            if keyword.lower() in text:
                scores[theme] += 1
    if not scores:
        return [GENERIC_THEME]
    top_score = max(scores.values())
    top_themes = [theme for theme, score in scores.items() if score == top_score]
    ordered = sorted(top_themes, key=lambda theme: (-scores[theme], theme))
    return ordered[:2]


def is_prtimes_item(title: str, url: str) -> bool:
    return "prtimes.jp" in (url or "") or title.startswith("【PR TIMES】")


def extract_region_from_subsidy_title(title: str) -> str:
    match = re.search(r"【([^】]+)】", title or "")
    return match.group(1) if match else "佐賀県"


def infer_region_from_text(*texts: str) -> str:
    combined = normalize_text(" ".join(text for text in texts if text))
    for region in REGION_MAP.values():
        if region in combined:
            return region
    if "佐賀県" in combined or "県内" in combined:
        return "佐賀県"
    return "佐賀県"


def normalize_items(files: dict[str, Path], include_prtimes: bool) -> list[dict]:
    items: list[dict] = []

    for filename, path in files.items():
        if filename == "saga_proposals.csv":
            items.extend(load_proposals(path))
        elif filename == "saga_press.csv":
            items.extend(load_prefecture_press(path, include_prtimes=include_prtimes))
        elif filename == "saga_events.csv":
            items.extend(load_events(path))
        elif filename == "subsidy.csv":
            items.extend(load_subsidies(path))
        elif filename == "sagacity_press.csv":
            items.extend(load_municipal_press(path, "佐賀市", include_prtimes=include_prtimes))
        elif filename.endswith("_procurement.csv"):
            slug = filename.removesuffix("_procurement.csv")
            region = REGION_MAP.get(slug, slug)
            items.extend(load_municipal_procurement(path, region))
        elif filename.endswith("_iju_akiya.csv"):
            slug = filename.removesuffix("_iju_akiya.csv")
            region = REGION_MAP.get(slug, slug)
            items.extend(load_municipal_living(path, region))
        elif filename.startswith("press_"):
            slug = filename.removeprefix("press_").removesuffix(".csv")
            region = REGION_MAP.get(slug, slug)
            items.extend(load_municipal_press(path, region, include_prtimes=include_prtimes))
        elif filename.startswith("site_"):
            items.extend(load_ecosystem_site(path))

    deduped: list[dict] = []
    seen_keys: set[str] = set()
    for item in sorted(
        items,
        key=lambda row: (
            row.get("deadline_date") or dt.date.max,
            row.get("published_date") or dt.date.min,
            row.get("title") or "",
        ),
    ):
        dedupe_key = item.get("url") or f"{item['source_type']}::{item['title']}"
        if dedupe_key in seen_keys:
            continue
        seen_keys.add(dedupe_key)
        deduped.append(item)
    return deduped


def load_proposals(path: Path) -> list[dict]:
    items: list[dict] = []
    for row in read_rows(path):
        title = row.get("タイトル", "")
        url = row.get("URL", "")
        summary = row.get("事業の趣旨", "")
        department = row.get("担当部署", "") or row.get("部署", "")
        apply_deadline_text = row.get("プロポーザル参加申込締切", "")
        proposal_deadline_text = row.get("企画提案書等提出締切", "")
        published_date = parse_any_date(row.get("取得日時", ""))
        default_year = published_date.year if published_date else dt.date.today().year
        if proposal_deadline_text:
            deadline = build_deadline_metadata(
                proposal_deadline_text,
                deadline_kind="提案書提出締切",
                deadline_confidence=0.98,
                deadline_evidence=f"企画提案書等提出締切: {proposal_deadline_text}",
                default_year=default_year,
            )
        elif apply_deadline_text:
            deadline = build_deadline_metadata(
                apply_deadline_text,
                deadline_kind="参加申込締切",
                deadline_confidence=0.95,
                deadline_evidence=f"プロポーザル参加申込締切: {apply_deadline_text}",
                default_year=default_year,
            )
        else:
            deadline = extract_deadline_metadata(title, summary, default_year=default_year)
        budget_value = parse_budget_value(row.get("委託上限額", ""))
        themes = classify_themes(title, summary)

        items.append(
            build_item(
                source_type="proposal",
                region="佐賀県",
                title=title,
                url=url,
                summary=summary,
                published_date=published_date,
                deadline_date=deadline["deadline_date"],
                deadline_text=str(deadline["deadline_text"]),
                budget_text=format_budget(budget_value, row.get("委託上限額", "")),
                budget_value=budget_value,
                source_path=path,
                themes=themes,
                department=department,
                deadline_kind=str(deadline["deadline_kind"]),
                deadline_confidence=float(deadline["deadline_confidence"]),
                deadline_evidence=str(deadline["deadline_evidence"]),
            )
        )
    return items


def load_municipal_procurement(path: Path, fallback_region: str) -> list[dict]:
    items: list[dict] = []
    for row in read_rows(path):
        title = row.get("タイトル", "")
        summary = row.get("要約", "") or row.get("本文", "")
        published_date = parse_any_date(row.get("更新日", ""), row.get("取得日時", ""))
        default_year = published_date.year if published_date else dt.date.today().year
        deadline = extract_deadline_metadata(title, summary, row.get("本文", ""), default_year=default_year)
        themes = classify_themes(title, summary)

        items.append(
            build_item(
                source_type="municipal_procurement",
                region=row.get("自治体", "") or fallback_region,
                title=title,
                url=row.get("URL", ""),
                summary=summary,
                published_date=published_date,
                deadline_date=deadline["deadline_date"],
                deadline_text=str(deadline["deadline_text"]),
                budget_text="",
                budget_value=None,
                source_path=path,
                themes=themes,
                source_label_override=row.get("区分", "") or "市町調達",
                deadline_kind=str(deadline["deadline_kind"]),
                deadline_confidence=float(deadline["deadline_confidence"]),
                deadline_evidence=str(deadline["deadline_evidence"]),
            )
        )
    return items


def load_municipal_living(path: Path, fallback_region: str) -> list[dict]:
    items: list[dict] = []
    for row in read_rows(path):
        title = row.get("タイトル", "")
        summary = row.get("要約", "") or row.get("本文", "")
        published_date = parse_any_date(row.get("更新日", ""), row.get("取得日時", ""))
        default_year = published_date.year if published_date else dt.date.today().year
        deadline = extract_deadline_metadata(title, summary, row.get("本文", ""), default_year=default_year)
        themes = classify_themes(title, summary)

        items.append(
            build_item(
                source_type="municipal_living",
                region=row.get("自治体", "") or fallback_region,
                title=title,
                url=row.get("URL", ""),
                summary=summary,
                published_date=published_date,
                deadline_date=deadline["deadline_date"],
                deadline_text=str(deadline["deadline_text"]),
                budget_text="",
                budget_value=None,
                source_path=path,
                themes=themes,
                source_label_override=row.get("区分", "") or "移住/空き家",
                deadline_kind=str(deadline["deadline_kind"]),
                deadline_confidence=float(deadline["deadline_confidence"]),
                deadline_evidence=str(deadline["deadline_evidence"]),
            )
        )
    return items


def load_prefecture_press(path: Path, include_prtimes: bool) -> list[dict]:
    items: list[dict] = []
    for row in read_rows(path):
        title = row.get("title", "")
        url = row.get("url", "")
        if is_prtimes_item(title, url) and not include_prtimes:
            continue
        summary = row.get("body", "") or row.get("contact", "")
        published_date = parse_any_date(row.get("update_date", ""), row.get("publish_date", ""))
        themes = classify_themes(title, summary)

        items.append(
            build_item(
                source_type="prefecture_press",
                region="佐賀県",
                title=title,
                url=url,
                summary=summary,
                published_date=published_date,
                deadline_date=None,
                deadline_text="",
                budget_text="",
                budget_value=None,
                source_path=path,
                themes=themes,
            )
        )
    return items


def load_municipal_press(path: Path, region: str, include_prtimes: bool) -> list[dict]:
    items: list[dict] = []
    today_year = dt.date.today().year
    for row in read_rows(path):
        title = row.get("title", "")
        url = row.get("url", "")
        if is_prtimes_item(title, url) and not include_prtimes:
            continue
        identifier = row.get("id", "")
        summary = row.get("body", "")
        published_date = parse_any_date(
            row.get("update_date", ""),
            default_year=today_year,
        ) or parse_date_from_identifier(identifier, url)
        themes = classify_themes(title, summary)

        items.append(
            build_item(
                source_type="municipal_press",
                region=region,
                title=title,
                url=url,
                summary=summary,
                published_date=published_date,
                deadline_date=None,
                deadline_text="",
                budget_text="",
                budget_value=None,
                source_path=path,
                themes=themes,
            )
        )
    return items


def load_subsidies(path: Path) -> list[dict]:
    items: list[dict] = []
    for row in read_rows(path):
        title = row.get("Title", "")
        summary = row.get("Info", "")
        themes = classify_themes(title, summary)
        items.append(
            build_item(
                source_type="subsidy",
                region=extract_region_from_subsidy_title(title),
                title=title,
                url=row.get("URL", ""),
                summary=summary,
                published_date=parse_any_date(row.get("ScrapeDate", "")),
                deadline_date=None,
                deadline_text="",
                budget_text="",
                budget_value=None,
                source_path=path,
                themes=themes,
            )
        )
    return items


def load_events(path: Path) -> list[dict]:
    items: list[dict] = []
    for row in read_rows(path):
        title = row.get("イベント名", "")
        summary = " / ".join(
            part
            for part in [
                row.get("要約", ""),
                row.get("期間", ""),
                row.get("場所", ""),
            ]
            if part
        )
        themes = classify_themes(title, summary)
        items.append(
            build_item(
                source_type="event",
                region=row.get("市町", "") or "佐賀県内",
                title=title,
                url=row.get("リンク", ""),
                summary=summary,
                published_date=parse_any_date(row.get("取得日時", "")),
                deadline_date=None,
                deadline_text="",
                budget_text="",
                budget_value=None,
                source_path=path,
                themes=themes,
            )
        )
    return items


def load_ecosystem_site(path: Path) -> list[dict]:
    items: list[dict] = []
    for row in read_rows(path):
        site_name = row.get("サイト名", "") or path.stem
        kind = row.get("種別", "") or "お知らせ"
        title = row.get("タイトル", "")
        summary = " / ".join(
            part
            for part in [
                row.get("要約", ""),
                kind,
            ]
            if part
        )
        themes = classify_themes(f"{kind} {title}", summary)
        items.append(
            build_item(
                source_type="ecosystem_site",
                region=infer_region_from_text(title, summary, site_name),
                title=title,
                url=row.get("リンク", ""),
                summary=summary,
                published_date=parse_any_date(row.get("公開日", ""), row.get("取得日時", "")),
                deadline_date=None,
                deadline_text="",
                budget_text="",
                budget_value=None,
                source_path=path,
                themes=themes,
                source_label_override=site_name,
            )
        )
    return items


def build_item(
    source_type: str,
    region: str,
    title: str,
    url: str,
    summary: str,
    published_date: dt.date | None,
    deadline_date: dt.date | None,
    deadline_text: str,
    budget_text: str,
    budget_value: int | None,
    source_path: Path,
    themes: list[str],
    source_label_override: str = "",
    department: str = "",
    deadline_kind: str = "",
    deadline_confidence: float = 0.0,
    deadline_evidence: str = "",
) -> dict:
    search_topics = classify_search_topics(title, summary, source_label_override, department)
    action_type = classify_action_type(title, summary, source_label_override, source_type=source_type)
    competition_genre = classify_competition_genre(
        title, summary, source_label_override, department, source_type=source_type
    )
    return {
        "source_type": source_type,
        "source_label": normalize_text(source_label_override) or SOURCE_LABELS[source_type],
        "region": region,
        "department": normalize_text(department),
        "title": normalize_text(title),
        "url": url.strip(),
        "summary": compact_text(summary),
        "published_date": published_date,
        "published_date_text": published_date.isoformat() if published_date else "",
        "deadline_date": deadline_date,
        "deadline_text": deadline_date.isoformat() if deadline_date else normalize_text(deadline_text),
        "deadline_kind": normalize_text(deadline_kind),
        "deadline_confidence": float(deadline_confidence or 0.0),
        "deadline_evidence": compact_text(deadline_evidence, limit=220),
        "budget_text": normalize_text(budget_text),
        "budget_value": budget_value,
        "themes": themes,
        "primary_theme": themes[0],
        "search_topics": search_topics,
        "primary_search_topic": search_topics[0] if search_topics else "",
        "action_type": action_type,
        "action_label": ACTION_TYPE_LABELS.get(action_type, ACTION_TYPE_LABELS["general"]),
        "competition_genre": competition_genre,
        "source_file": str(source_path),
    }


def filter_recent_items(items: Iterable[dict], window_days: int, today: dt.date) -> list[dict]:
    window_start = today - dt.timedelta(days=window_days - 1)
    recent_items = []
    for item in items:
        published_date = item.get("published_date")
        if published_date is None:
            continue
        if published_date >= window_start:
            recent_items.append(item)
    return recent_items


def contains_any(text: str, keywords: Iterable[str]) -> bool:
    return any(keyword in text for keyword in keywords)


def days_since_published(item: dict, today: dt.date) -> int | None:
    published_date = item.get("published_date")
    if published_date is None:
        return None
    return (today - published_date).days


def opportunity_status(item: dict) -> str:
    text = f"{item['title']} {item['summary']}"
    if contains_any(text, REFERENCE_OPPORTUNITY_KEYWORDS):
        return "reference"
    if contains_any(text, CLOSED_OPPORTUNITY_KEYWORDS):
        return "closed"
    if contains_any(text, FOLLOWUP_OPPORTUNITY_KEYWORDS):
        return "followup"
    if contains_any(text, ACTION_KEYWORDS):
        return "active"
    return "weak"


def has_live_deadline(item: dict, today: dt.date) -> bool:
    deadline_date = item.get("deadline_date")
    deadline_kind = item.get("deadline_kind", "")
    return bool(deadline_date and deadline_date >= today and deadline_kind not in NON_ACTIONABLE_DEADLINE_KINDS)


def is_fresh_without_deadline(item: dict, today: dt.date, max_age_days: int = 45) -> bool:
    age = days_since_published(item, today)
    return age is None or 0 <= age <= max_age_days


def is_opportunity(item: dict, today: dt.date) -> bool:
    if item["source_type"] == "event":
        return False

    status = opportunity_status(item)
    if status in {"closed", "reference"}:
        return False

    deadline_date = item.get("deadline_date")
    if deadline_date and deadline_date < today:
        return False

    if item["source_type"] == "subsidy":
        return is_fresh_without_deadline(item, today, max_age_days=90)

    if item["source_type"] in {"proposal", "municipal_procurement"}:
        if status == "followup":
            return has_live_deadline(item, today)
        if has_live_deadline(item, today):
            return True
        return status == "active" and is_fresh_without_deadline(item, today)

    if item["source_type"] == "municipal_living":
        return status == "active" and is_fresh_without_deadline(item, today, max_age_days=120)

    if not is_fresh_without_deadline(item, today):
        return False

    return status == "active"


def score_opportunity(item: dict, today: dt.date) -> tuple[int, int, dt.date, str]:
    score = 0
    deadline_date = item.get("deadline_date")
    days_to_deadline = 999
    if deadline_date:
        days_to_deadline = (deadline_date - today).days
        if days_to_deadline < 0:
            score -= 3
        elif days_to_deadline <= 7:
            score += 5
        elif days_to_deadline <= 14:
            score += 4
        elif days_to_deadline <= 30:
            score += 3
        else:
            score += 1

        confidence = float(item.get("deadline_confidence") or 0.0)
        if confidence >= 0.9:
            score += 2
        elif confidence >= 0.7:
            score += 1
        elif item.get("deadline_kind"):
            score -= 1

        deadline_kind = item.get("deadline_kind", "")
        if deadline_kind in {"提案書提出締切", "参加表明締切", "参加申込締切"}:
            score += 2
        elif deadline_kind in NON_ACTIONABLE_DEADLINE_KINDS:
            score -= 3

    status = opportunity_status(item)
    if status == "active":
        score += 3
    elif status == "followup":
        score -= 4
    elif status == "closed":
        score -= 100
    elif status == "reference":
        score -= 100

    if item["source_type"] == "proposal":
        score += 3
    elif item["source_type"] == "municipal_procurement":
        score += 3
    elif item["source_type"] == "municipal_living":
        score += 1
    elif item["source_type"] == "subsidy":
        score += 2

    if item.get("budget_value"):
        score += 2

    text = f"{item['title']} {item['summary']}"
    score += sum(1 for keyword in ACTION_KEYWORDS if keyword in text)
    score -= sum(1 for keyword in NEGATIVE_OPPORTUNITY_KEYWORDS if keyword in text)

    age = days_since_published(item, today)
    if age is not None:
        if 0 <= age <= 7:
            score += 3
        elif 0 <= age <= 30:
            score += 1
        elif age > 60 and not deadline_date:
            score -= 3

    deadline_rank = -days_to_deadline if deadline_date else -999
    return score, deadline_rank, item.get("published_date") or dt.date.min, item["title"]


def select_opportunities(items: Iterable[dict], today: dt.date, limit: int) -> list[dict]:
    candidates = [item for item in items if is_opportunity(item, today)]
    return sorted(candidates, key=lambda item: score_opportunity(item, today), reverse=True)[:limit]


def score_signal(item: dict) -> tuple[int, str]:
    score = 0
    if item["source_type"] == "prefecture_press":
        score += 3
    if item["source_type"] == "municipal_press":
        score += 2
    if item["source_type"] == "municipal_living":
        score += 2
    if item["source_type"] == "event":
        score += 2
    if item["source_type"] == "ecosystem_site":
        score += 2
    text = f"{item['title']} {item['summary']}"
    score += sum(1 for keyword in SIGNAL_KEYWORDS if keyword in text)
    if item["primary_theme"] in {"産業・スタートアップ", "観光・交流", "防災・インフラ"}:
        score += 2
    if item["primary_theme"] in {"観光・交流", "文化・スポーツ"}:
        score += 1
    return score, item["title"]


def select_signals(recent_items: Iterable[dict], limit: int) -> list[dict]:
    candidates = [
        item
        for item in recent_items
        if item["source_type"] in {"prefecture_press", "municipal_press", "municipal_living", "event", "ecosystem_site"}
    ]
    return sorted(candidates, key=score_signal, reverse=True)[:limit]


def summarize_counts(items: Iterable[dict], key: str, limit: int) -> list[dict]:
    counter: Counter[str] = Counter()
    for item in items:
        counter[item.get(key) or "不明"] += 1
    return [{"name": name, "count": count} for name, count in counter.most_common(limit)]


def summarize_themes(items: Iterable[dict], limit: int) -> list[dict]:
    counter: Counter[str] = Counter()
    for item in items:
        counter[item.get("primary_theme") or GENERIC_THEME] += 1

    specific = [(name, count) for name, count in counter.items() if name != GENERIC_THEME]
    if specific:
        specific.sort(key=lambda pair: (-pair[1], pair[0]))
        return [{"name": name, "count": count} for name, count in specific[:limit]]

    return [{"name": name, "count": count} for name, count in counter.most_common(limit)]


def summarize_search_topics(items: Iterable[dict], limit: int) -> list[dict]:
    counter: Counter[str] = Counter()
    for item in items:
        for topic in item.get("search_topics", []):
            counter[topic] += 1
    return [{"name": name, "count": count} for name, count in counter.most_common(limit)]


def build_prompts(opportunities: list[dict], top_themes: list[dict], top_regions: list[dict]) -> list[str]:
    prompts: list[str] = []

    if opportunities:
        top = opportunities[0]
        prompts.append(f"{top['region']}の「{top['title']}」に、私たちならどんな提案を出せるか。")

    if top_themes:
        prompts.append(f"{top_themes[0]['name']}の動きが増えています。誰と組めば事業化しやすいか整理する。")

    if len(top_themes) > 1:
        prompts.append(f"{top_themes[1]['name']}と既存事業をどう掛け合わせるか、仮説を3つ出してみる。")

    if top_regions:
        prompts.append(f"{top_regions[0]['name']}周辺で動きが多いです。会いに行くべき担当や事業者候補を洗い出す。")

    unique_prompts: list[str] = []
    seen = set()
    for prompt in prompts:
        if prompt not in seen:
            unique_prompts.append(prompt)
            seen.add(prompt)
    return unique_prompts[:3]


def build_report(
    *,
    all_items: list[dict],
    recent_items: list[dict],
    opportunities: list[dict],
    signals: list[dict],
    window_days: int,
    today: dt.date,
) -> dict:
    counts_by_source = Counter(item["source_type"] for item in recent_items)
    top_regions = summarize_counts(recent_items, "region", limit=5)
    top_themes = summarize_themes(recent_items, limit=5)
    top_search_topics = summarize_search_topics(recent_items, limit=8)
    prompts = build_prompts(opportunities, top_themes, top_regions)

    return {
        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "window_days": window_days,
        "window_start": (today - dt.timedelta(days=window_days - 1)).isoformat(),
        "window_end": today.isoformat(),
        "total_items": len(all_items),
        "recent_total": len(recent_items),
        "counts_by_source": {
            SOURCE_LABELS[source]: counts_by_source.get(source, 0)
            for source in SOURCE_LABELS
        },
        "top_regions": top_regions,
        "top_themes": top_themes,
        "top_search_topics": top_search_topics,
        "opportunities": [serialize_item(item) for item in opportunities],
        "signals": [serialize_item(item) for item in signals],
        "community_prompts": prompts,
    }


def serialize_item(item: dict) -> dict:
    serialized = dict(item)
    if serialized.get("published_date"):
        serialized["published_date"] = serialized["published_date"].isoformat()
    if serialized.get("deadline_date"):
        serialized["deadline_date"] = serialized["deadline_date"].isoformat()
    return serialized


def build_markdown(report: dict) -> str:
    lines = [
        "# 佐賀コミュニティレポート",
        "",
        f"- 生成日時: {report['generated_at']}",
        f"- 対象期間: 直近{report['window_days']}日 ({report['window_start']} - {report['window_end']})",
        f"- 集計対象: {report['recent_total']}件 / 累計データ {report['total_items']}件",
        "",
        "## 今の動き",
        "",
        (
            "- 内訳: "
            f"コンペ {report['counts_by_source']['コンペ']}件 / "
            f"市町調達 {report['counts_by_source']['市町調達']}件 / "
            f"市町移住・空き家 {report['counts_by_source']['市町移住・空き家']}件 / "
            f"県プレス {report['counts_by_source']['県プレス']}件 / "
            f"市町プレス {report['counts_by_source']['市町プレス']}件 / "
            f"イベント {report['counts_by_source']['イベント']}件 / "
            f"補助金 {report['counts_by_source']['補助金']}件 / "
            f"支援拠点・メディア {report['counts_by_source']['支援拠点・メディア']}件"
        ),
    ]

    if report["top_regions"]:
        regions = ", ".join(f"{entry['name']} {entry['count']}件" for entry in report["top_regions"][:3])
        lines.append(f"- 動きの多いエリア: {regions}")

    if report["top_themes"]:
        themes = ", ".join(f"{entry['name']} {entry['count']}件" for entry in report["top_themes"][:3])
        lines.append(f"- 注目テーマ: {themes}")

    if report.get("top_search_topics"):
        search_topics = ", ".join(f"{entry['name']} {entry['count']}件" for entry in report["top_search_topics"][:5])
        lines.append(f"- 検索しやすい話題: {search_topics}")

    lines.extend(["", "## 提案チャンス", ""])
    if report["opportunities"]:
        for item in report["opportunities"]:
            meta_parts = [item["region"], item.get("department") or item["source_label"]]
            if item.get("deadline_text"):
                deadline_label = item.get("deadline_kind") or "締切"
                meta_parts.append(f"{deadline_label} {item['deadline_text']}")
            if item.get("budget_text"):
                meta_parts.append(f"予算 {item['budget_text']}")
            lines.append(f"- {item['title']}")
            lines.append(f"  {' / '.join(meta_parts)}")
            if item.get("url"):
                lines.append(f"  {item['url']}")
    else:
        lines.append("- 直近で優先度の高い案件は見つかりませんでした。")

    lines.extend(["", "## 注目シグナル", ""])
    if report["signals"]:
        for item in report["signals"]:
            lines.append(f"- {item['title']}")
            lines.append(f"  {item['region']} / {item['source_label']} / {item.get('published_date_text', '')}")
            if item.get("url"):
                lines.append(f"  {item['url']}")
    else:
        lines.append("- 目立ったシグナルはありませんでした。")

    lines.extend(["", "## コミュニティで話す問い", ""])
    for prompt in report["community_prompts"]:
        lines.append(f"- {prompt}")

    return "\n".join(lines) + "\n"


def build_discord_message(report: dict) -> str:
    lines = [
        "【佐賀コミュニティ速報】",
        f"直近{report['window_days']}日で {report['recent_total']}件 の動きがありました。",
        (
            "内訳: "
            f"コンペ {report['counts_by_source']['コンペ']} / "
            f"市町調達 {report['counts_by_source']['市町調達']} / "
            f"市町移住・空き家 {report['counts_by_source']['市町移住・空き家']} / "
            f"県プレス {report['counts_by_source']['県プレス']} / "
            f"市町プレス {report['counts_by_source']['市町プレス']} / "
            f"イベント {report['counts_by_source']['イベント']} / "
            f"補助金 {report['counts_by_source']['補助金']} / "
            f"支援拠点・メディア {report['counts_by_source']['支援拠点・メディア']}"
        ),
    ]

    if report["top_themes"]:
        lines.append(
            "注目テーマ: "
            + ", ".join(f"{entry['name']}({entry['count']})" for entry in report["top_themes"][:3])
        )

    if report.get("top_search_topics"):
        lines.append(
            "検索トピック: "
            + ", ".join(f"{entry['name']}({entry['count']})" for entry in report["top_search_topics"][:4])
        )

    if report["top_regions"]:
        lines.append(
            "動きの多いエリア: "
            + ", ".join(f"{entry['name']}({entry['count']})" for entry in report["top_regions"][:3])
        )

    lines.append("")
    lines.append("【提案チャンス】")
    if report["opportunities"]:
        for item in report["opportunities"][:3]:
            deadline_label = item.get("deadline_kind") or "締切"
            deadline = f" / {deadline_label} {item['deadline_text']}" if item.get("deadline_text") else ""
            owner = item.get("department") or item.get("source_label") or item["region"]
            lines.append(f"- {item['region']} {item['title']}{deadline}")
            lines.append(f"  {owner}")
    else:
        lines.append("- 今回は高優先度の案件なし")

    lines.append("")
    lines.append("【話すとよい論点】")
    for prompt in report["community_prompts"][:2]:
        lines.append(f"- {prompt}")

    return "\n".join(lines)


def split_message_for_discord(message: str, limit: int = 1800) -> list[str]:
    chunks: list[str] = []
    remaining = message
    while len(remaining) > limit:
        split_at = remaining.rfind("\n", 0, limit)
        if split_at == -1:
            split_at = limit
        chunks.append(remaining[:split_at])
        remaining = remaining[split_at:].lstrip()
    if remaining:
        chunks.append(remaining)
    return chunks


def send_discord_message(webhook_url: str, message: str) -> None:
    webhook_url = normalize_webhook_url(webhook_url)
    if not webhook_url:
        print("COMMUNITY_WEBHOOK_URL が未設定のため、Discord通知はスキップします。")
        return
    if is_placeholder_webhook_url(webhook_url):
        print("Discord webhook URL がダミー値のため、Discord通知はスキップします。")
        return

    for chunk in split_message_for_discord(message):
        response = requests.post(webhook_url, json={"content": chunk}, timeout=10)
        response.raise_for_status()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build a community digest for Saga project opportunities.")
    parser.add_argument("--window-days", type=int, default=7, help="How many recent days to analyze.")
    parser.add_argument("--top", type=int, default=5, help="How many opportunities and signals to keep.")
    parser.add_argument("--include-prtimes", action="store_true", help="Include PR TIMES records in the report.")
    parser.add_argument("--output-md", default=str(DEFAULT_OUTPUT_MD), help="Path for the Markdown report.")
    parser.add_argument("--output-json", default=str(DEFAULT_OUTPUT_JSON), help="Path for the JSON report.")
    parser.add_argument("--discord-webhook-url", default=COMMUNITY_WEBHOOK_URL, help="Discord webhook URL.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    today = dt.date.today()
    files = discover_data_files()
    items = normalize_items(files, include_prtimes=args.include_prtimes)
    recent_items = filter_recent_items(items, window_days=args.window_days, today=today)
    opportunities = select_opportunities(items, today=today, limit=args.top)
    signals = select_signals(recent_items, limit=args.top)
    report = build_report(
        all_items=items,
        recent_items=recent_items,
        opportunities=opportunities,
        signals=signals,
        window_days=args.window_days,
        today=today,
    )

    output_md = Path(args.output_md)
    output_json = Path(args.output_json)
    output_md.parent.mkdir(parents=True, exist_ok=True)
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_md.write_text(build_markdown(report), encoding="utf-8")
    output_json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Markdown report written to: {output_md}")
    print(f"JSON report written to: {output_json}")

    try:
        send_discord_message(args.discord_webhook_url, build_discord_message(report))
        if args.discord_webhook_url:
            print("Community digest sent to Discord.")
    except Exception as exc:
        print(f"Community digest could not be sent to Discord: {exc}")


if __name__ == "__main__":
    main()
