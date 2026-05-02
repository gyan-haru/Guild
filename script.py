from __future__ import annotations

import os
import requests
import re
import datetime
import urllib.request
import html
import urllib.parse
import csv
import zipfile
import io
import unicodedata
import hashlib
from pathlib import Path
from bs4 import BeautifulSoup
import fitz  # PyMuPDF
import time

from content_taxonomy import ACTION_TYPE_LABELS, classify_action_type, classify_search_topics, format_search_topics, webhook_env_name
from ecosystem_site_utils import is_placeholder_webhook_url, normalize_webhook_url

URL_LOG_FILEPATH = "crawled_urls.txt"
CSV_FILEPATH = "saga_proposals.csv"
GOOGLE_CALENDAR_IMPORT_CSV_FILEPATH = "saga_proposal_calendar_import.csv"
BASE_URL = "https://www.pref.saga.lg.jp"
ORGANIZATION_LIST_URL = "https://www.pref.saga.lg.jp/classset002.html"
LIST_URLS = [
    "https://www.pref.saga.lg.jp/list00631.html",
    "https://www.pref.saga.lg.jp/list00632.html",
    "https://www.pref.saga.lg.jp/list02043.html",
    "https://www.pref.saga.lg.jp/list02050.html",
    "https://www.pref.saga.lg.jp/list02041.html",
    "https://www.pref.saga.lg.jp/list03164.html",
    "https://www.pref.saga.lg.jp/list03818.html",
    "https://www.pref.saga.lg.jp/list02063.html",
    "https://www.pref.saga.lg.jp/list02062.html",
    "https://www.pref.saga.lg.jp/list02061.html",
    "https://www.pref.saga.lg.jp/list02042.html",
    "https://www.pref.saga.lg.jp/list03583.html"
]

TARGET_KEYWORDS = ["プロポーザル", "企画競争", "コンペ", "企画提案", "公募型プロポーザル", "入札"]
DISCORD_WEBHOOK_URL = normalize_webhook_url(
    os.getenv("PROPOSAL_WEBHOOK_URL", os.getenv("DISCORD_WEBHOOK_URL", ""))
)
CSV_TEXT_ENCODINGS = ("utf-8-sig", "utf-8", "cp932", "shift_jis")
BINARY_CSV_SIGNATURES = (b"PK\x03\x04", b"\x89PNG", b"%PDF")

KANJI_DIGITS = {
    "零": 0, "〇": 0,
    "一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
    "六": 6, "七": 7, "八": 8, "九": 9,
}

SMALL_UNITS = {
    "十": 10,
    "百": 100,
    "千": 1000,
}

LARGE_UNITS = {
    "万": 10_000,
    "億": 100_000_000,
    "兆": 1_000_000_000_000,
}

BUDGET_EXCLUDE_KEYWORDS = (
    "契約保証金",
    "履行保証",
    "入札保証金",
    "違約金",
    "配点",
    "評価",
    "採点",
    "点数",
    "100分の",
    "最低基準点",
    "収入印紙",
)

PURPOSE_START_PATTERNS = (
    r"【?目的】?",
    r"【?事業の趣旨】?",
    r"【?趣旨】?",
    r"【?業務目的】?",
    r"【?事業目的】?",
    r"【?背景及び目的】?",
    r"【?背景・目的】?",
    r"\d+\s*[\.．]?\s*目的",
    r"\d+\s*[\.．]?\s*趣旨",
)

PURPOSE_STOP_PATTERNS = (
    r"\d+\s*[\.．]?\s*(業務内容|仕様|参加資格|応募資格|応募方法|応募手続|手続|問い合わせ先|問合せ先|提出|見積|審査|評価|スケジュール|契約|その他)",
    r"【?(参加資格|応募資格|応募方法|手続|問合せ先|問い合わせ先|提出方法|見積|審査|評価|スケジュール|契約|その他)】?",
)

STRONG_BUDGET_KEYWORDS = (
    "委託上限額",
    "上限額",
    "限度額",
    "上限金額",
    "予定価格",
    "委託料上限額",
    "見積限度額",
    "見積上限額",
    "提案上限額",
)

WEAK_BUDGET_KEYWORDS = (
    "予算額",
    "予算",
    "事業費",
    "委託料",
    "契約金額",
)

TIME_TEXT_FRAGMENT = r"(?:午前|午後)?\d{1,2}:\d{2}|(?:午前|午後)?\d{1,2}時(?:\d{1,2}分?)?|(?:午前|午後)\d{1,2}"
DATE_TRAILING_PATTERN = (
    r"(?:\s*[（(][^)）]+[)）])?"
    rf"(?:\s*(?:{TIME_TEXT_FRAGMENT})?)?"
    r"(?:\s*(?:必着|まで))?"
)
DATE_PATTERN = re.compile(
    r"("
    rf"令和(?:元|\d+)年\s*\d+月\s*\d+日{DATE_TRAILING_PATTERN}"
    rf"|平成(?:元|\d+)年\s*\d+月\s*\d+日{DATE_TRAILING_PATTERN}"
    rf"|\d{{4}}年\s*\d+月\s*\d+日{DATE_TRAILING_PATTERN}"
    rf"|\d{{4}}[./-]\d{{1,2}}[./-]\d{{1,2}}(?:\s+\d{{1,2}}:\d{{2}})?(?:\s*(?:必着|まで))?"
    rf"|\d+月\s*\d+日{DATE_TRAILING_PATTERN}"
    r")"
)
DEADLINE_HINT_KEYWORDS = (
    "締切",
    "締め切り",
    "期限",
    "必着",
    "まで",
    "提出",
    "受付",
    "申込",
)
APPLICATION_DEADLINE_KEYWORDS = (
    "参加申込締切",
    "参加申込",
    "参加申込書",
    "参加表明締切",
    "参加表明",
    "参加表明書",
    "参加申し込み",
    "参加申し込み期限",
    "参加資格確認申請",
    "参加資格確認申請書",
    "申込期限",
    "申込",
    "申請期限",
    "入札参加",
)
SUBMISSION_DEADLINE_KEYWORDS = (
    "企画提案書等提出締切",
    "企画提案書提出締切",
    "企画提案書等提出期限",
    "企画提案書提出期限",
    "提案書等提出締切",
    "提案書提出締切",
    "提案書等提出期限",
    "提案書提出期限",
    "応募書類提出",
    "提出書類提出",
    "企画書提出",
    "入札書提出",
    "見積書提出",
    "提出締切",
    "提出期限",
)
QUESTION_DEADLINE_KEYWORDS = (
    "質問締切",
    "質問書",
    "質問期限",
    "質問受付",
    "回答期限",
)
OPENING_DATE_KEYWORDS = (
    "開札",
    "プレゼンテーション",
    "ヒアリング",
    "審査",
    "説明会",
)
ATTACHMENT_ATTRS = (
    "href",
    "src",
    "data",
    "data-src",
    "data-href",
    "data-url",
    "value",
)
ATTACHMENT_QUERY_KEYS = {
    "file",
    "src",
    "url",
    "download",
    "attachment",
    "path",
    "target",
}
ATTACHMENT_URL_PATTERN = re.compile(
    r"((?:https?:)?//[^\s\"'<>]+?\.(?:pdf|zip)(?:[?#][^\s\"'<>]*)?"
    r"|/[^\s\"'<>]+?\.(?:pdf|zip)(?:[?#][^\s\"'<>]*)?"
    r"|[\w./%+-]+?\.(?:pdf|zip)(?:[?#][^\s\"'<>]*)?)",
    re.IGNORECASE,
)
PRIMARY_ATTACHMENT_KEYWORDS = (
    "募集要領",
    "公募要領",
    "実施要領",
    "説明書",
    "公告",
    "入札公告",
    "仕様書",
    "要求水準",
)
SECONDARY_ATTACHMENT_KEYWORDS = (
    "別紙",
    "参考",
    "様式",
    "記入例",
    "質問書",
)
AMOUNT_PATTERN = re.compile(r"(?<![\d/])(\d[\d,]*(?:\.\d+)?)\s*(兆円|億円|万円|千円|円)")
TRAILING_BUDGET_HINTS = ("以内", "上限", "税込", "税抜", "消費税")
TIME_PATTERN = re.compile(rf"(午前|午後|{TIME_TEXT_FRAGMENT})")
TIME_COLON_PATTERN = re.compile(r"(?:(午前|午後)\s*)?(\d{1,2}):(\d{2})")
TIME_JP_PATTERN = re.compile(r"(?:(午前|午後)\s*)?(\d{1,2})時(?:\s*(\d{1,2})分?)?")
TOKYO_TIMEZONE = datetime.timezone(datetime.timedelta(hours=9))
CALENDAR_DEFAULT_DURATION_MINUTES = 60
ORIENTATION_KEYWORDS = (
    "オリエンテーション",
    "事前説明会",
    "説明会",
    "現地説明会",
)
ORIENTATION_APPLICATION_KEYWORDS = (
    "参加申込",
    "参加申し込み",
    "参加登録",
    "申込",
    "申込み",
    "申し込み",
)
ORIENTATION_EVENT_HINT_KEYWORDS = (
    "日時",
    "日程",
    "開催",
    "実施",
    "開始",
    "集合",
)
QUALIFICATION_KEYWORDS = (
    "参加資格確認申請書等",
    "参加資格確認申請書",
    "参加資格確認申請",
    "資格確認申請書",
    "資格確認申請",
    "資格確認",
    "入札参加資格確認申請",
)
SUBMISSION_DOCUMENT_KEYWORDS = (
    "企画提案書等",
    "企画提案書",
    "提案書等",
    "提案書",
    "企画書",
    "技術提案書",
    "入札書",
    "見積書",
)
REVIEW_KEYWORDS = (
    "審査会",
    "選考会",
    "選定委員会",
    "プレゼンテーション",
    "プレゼン",
    "ヒアリング",
    "一次審査",
    "二次審査",
)
EVENT_HINT_KEYWORDS = (
    "日時",
    "日程",
    "開催",
    "実施",
    "開始",
    "会場",
)
GENERAL_APPLICATION_KEYWORDS = (
    "参加申込",
    "参加申し込み",
    "参加表明",
    "参加申請",
    "申込",
    "申請",
)
DEADLINE_ACTION_KEYWORDS = (
    "締切",
    "期限",
    "提出",
    "必着",
    "まで",
)
PROPOSAL_MILESTONE_FIELDS = (
    "オリエンテーション参加申込期限",
    "オリエンテーション日時",
    "参加資格確認申請書等提出期限",
    "提案書等提出期限",
    "審査会日時",
)
PROPOSAL_SCHEDULE_CALENDAR_FIELDNAMES = [
    field_name + suffix
    for field_name in PROPOSAL_MILESTONE_FIELDS
    for suffix in ("_開始日時", "_終了日時", "_終日")
]
PROPOSAL_MILESTONE_EVENT_LABELS = {
    "オリエンテーション参加申込期限": "オリエンテーション参加申込期限",
    "オリエンテーション日時": "オリエンテーション",
    "参加資格確認申請書等提出期限": "参加資格確認提出期限",
    "提案書等提出期限": "提案書等提出期限",
    "審査会日時": "審査会",
}
GOOGLE_CALENDAR_IMPORT_FIELDNAMES = [
    "Subject",
    "Start Date",
    "Start Time",
    "End Date",
    "End Time",
    "All Day Event",
    "Description",
    "Location",
    "Private",
]
PROPOSAL_SCHEDULE_SPECS = {
    "オリエンテーション参加申込期限": {
        "required_groups": [ORIENTATION_KEYWORDS, ORIENTATION_APPLICATION_KEYWORDS],
        "preferred_groups": [DEADLINE_ACTION_KEYWORDS],
        "blocked_groups": [QUESTION_DEADLINE_KEYWORDS, REVIEW_KEYWORDS, SUBMISSION_DOCUMENT_KEYWORDS],
        "prefer_time": False,
        "minimum_score": 38,
    },
    "オリエンテーション日時": {
        "required_groups": [ORIENTATION_KEYWORDS],
        "preferred_groups": [ORIENTATION_EVENT_HINT_KEYWORDS],
        "blocked_groups": [ORIENTATION_APPLICATION_KEYWORDS, QUESTION_DEADLINE_KEYWORDS, REVIEW_KEYWORDS],
        "prefer_time": True,
        "minimum_score": 24,
    },
    "参加資格確認申請書等提出期限": {
        "required_groups": [QUALIFICATION_KEYWORDS],
        "preferred_groups": [DEADLINE_ACTION_KEYWORDS],
        "blocked_groups": [QUESTION_DEADLINE_KEYWORDS, REVIEW_KEYWORDS, ORIENTATION_KEYWORDS],
        "prefer_time": False,
        "minimum_score": 22,
    },
    "提案書等提出期限": {
        "required_groups": [SUBMISSION_DOCUMENT_KEYWORDS, DEADLINE_ACTION_KEYWORDS],
        "preferred_groups": [],
        "blocked_groups": [QUESTION_DEADLINE_KEYWORDS, REVIEW_KEYWORDS, ORIENTATION_KEYWORDS],
        "prefer_time": False,
        "minimum_score": 36,
    },
    "審査会日時": {
        "required_groups": [REVIEW_KEYWORDS],
        "preferred_groups": [EVENT_HINT_KEYWORDS],
        "blocked_groups": [QUESTION_DEADLINE_KEYWORDS, ORIENTATION_APPLICATION_KEYWORDS, QUALIFICATION_KEYWORDS],
        "prefer_time": True,
        "minimum_score": 24,
    },
}
PROPOSAL_CSV_FIELDNAMES = [
    "タイトル",
    "URL",
    "検索トピック",
    "通知区分",
    "事業の趣旨",
    "委託上限額",
    "オリエンテーション参加申込期限",
    "オリエンテーション日時",
    "参加資格確認申請書等提出期限",
    "提案書等提出期限",
    "審査会日時",
    *PROPOSAL_SCHEDULE_CALENDAR_FIELDNAMES,
    "プロポーザル参加申込締切",
    "企画提案書等提出締切",
    "担当部署",
    "担当者名",
    "担当者ID",
    "取得日時",
]


def env_flag(name: str, default: bool = False) -> bool:
    raw_value = os.getenv(name)
    if raw_value is None:
        return default
    return raw_value.strip().lower() not in {"0", "false", "no", "off"}


def notify_discord(webhook_url, message):
    webhook_url = normalize_webhook_url(webhook_url)
    if not webhook_url:
        print("Discord webhook URL が未設定です。通知をスキップします。")
        return
    if is_placeholder_webhook_url(webhook_url):
        print("Discord webhook URL がダミー値のため、通知をスキップします。")
        return

    try:
        res = requests.post(
            webhook_url,
            json={"content": message},
            timeout=10
        )
        res.raise_for_status()
        print("Discord通知を送信しました。")
    except Exception as e:
        print(f"Discord通知の送信に失敗しました: {e}")


def split_message_for_discord(message, limit=1900):
    chunks = []
    while len(message) > limit:
        split_at = message.rfind("\n", 0, limit)
        if split_at == -1:
            split_at = limit
        chunks.append(message[:split_at])
        message = message[split_at:].lstrip()
    if message:
        chunks.append(message)
    return chunks


def build_schedule_summary_parts(item: dict) -> list[str]:
    parts = []
    schedule_fields = (
        ("オリエンテーション参加申込期限", "オリエン申込"),
        ("オリエンテーション日時", "オリエン"),
        ("参加資格確認申請書等提出期限", "資格確認"),
        ("提案書等提出期限", "提案書等"),
        ("審査会日時", "審査会"),
    )
    for field_name, label in schedule_fields:
        value = item.get(field_name, "")
        if value:
            parts.append(f"{label}: {value}")
    return parts


def build_discord_message_for_item(item):
    title = item.get("タイトル", "タイトル不明")
    budget = item.get("委託上限額", "") or "金額不明"
    purpose = item.get("事業の趣旨", "") or "記載なし"
    url = item.get("URL", "")
    dept = item.get("担当部署", "") or "部署不明"
    person = item.get("担当者名", "")
    search_topics = item.get("検索トピック", "")
    action_type = item.get("通知区分", "")
    action_label = ACTION_TYPE_LABELS.get(action_type, ACTION_TYPE_LABELS["proposal"])

    deadline_parts = []
    application_deadline = item.get("プロポーザル参加申込締切", "") or item.get("参加資格確認申請書等提出期限", "")
    submission_deadline = item.get("企画提案書等提出締切", "") or item.get("提案書等提出期限", "")
    if application_deadline:
        deadline_parts.append(f"参加申込: {application_deadline}")
    if submission_deadline:
        deadline_parts.append(f"提案書等: {submission_deadline}")
    deadline = " / ".join(deadline_parts) or "締切不明"
    schedule_summary = " / ".join(build_schedule_summary_parts(item))

    contact = " ".join(part for part in [dept if dept != "部署不明" else "", person] if part).strip()
    if not contact:
        contact = "担当不明"

    # 長すぎるとDiscordで読みにくいので事業の趣旨は少し切る
    if len(purpose) > 200:
        purpose = purpose[:200] + "..."

    lines = [
        dept,
        f"通知区分: {action_label}",
        f"【{title}】",
        "詳細",
        f"・金額: {budget}",
        f"・締め切り: {deadline}",
        f"・担当: {contact}",
    ]
    if schedule_summary:
        lines.append(f"・日程: {schedule_summary}")
    if search_topics:
        lines.append(f"・検索トピック: {search_topics}")
    lines.extend(
        [
            f"・概要: {purpose}",
            f"URL: {url}",
        ]
    )
    return "\n".join(lines)


def resolve_discord_webhook_for_item(default_webhook_url: str, item: dict) -> tuple[str, str]:
    action_env_name = webhook_env_name("PROPOSAL", item.get("通知区分", "proposal"))
    action_webhook_url = normalize_webhook_url(os.getenv(action_env_name, ""))
    if action_webhook_url:
        return action_webhook_url, action_env_name
    return default_webhook_url, "PROPOSAL_WEBHOOK_URL"


def notify_discord_item(webhook_url, item):
    webhook_url, webhook_label = resolve_discord_webhook_for_item(webhook_url, item)
    message = build_discord_message_for_item(item)
    print(f"通知先: {webhook_label}")
    notify_discord(webhook_url, message)


def get_html(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req) as response:
            return response.read().decode("utf-8")
    except Exception as e:
        print(f"Error fetching {url}: {e}")
        return None


def extract_pdf_text(pdf_url):
    try:
        pdf_data = fetch_url_bytes(pdf_url)
        source_name = os.path.basename(urllib.parse.urlsplit(pdf_url).path) or "PDF"
        return extract_pdf_text_from_bytes(pdf_data, source_name=source_name)
    except Exception as e:
        print(f"Error extracting PDF {pdf_url}: {e}")
        return ""


def extract_zip_pdfs_text(zip_url):
    try:
        zip_data = fetch_url_bytes(zip_url)
        archive_name = os.path.basename(urllib.parse.urlsplit(zip_url).path) or "ZIP"
        return extract_zip_text_from_bytes(zip_data, archive_label=archive_name)
    except Exception as e:
        print(f"Error extracting ZIP {zip_url}: {e}")
        return ""


def kanji_number_to_int(kanji: str):
    if not kanji:
        return None

    if re.fullmatch(r"\d+", kanji):
        return int(kanji)

    total = 0
    section = 0
    number = 0
    has_any = False

    for ch in kanji:
        if ch.isdigit():
            number = number * 10 + int(ch)
            has_any = True
        elif ch in KANJI_DIGITS:
            number = KANJI_DIGITS[ch]
            has_any = True
        elif ch in SMALL_UNITS:
            unit = SMALL_UNITS[ch]
            if number == 0:
                number = 1
            section += number * unit
            number = 0
            has_any = True
        elif ch in LARGE_UNITS:
            unit = LARGE_UNITS[ch]
            if number == 0 and section == 0:
                section = 1
            total += (section + number) * unit
            section = 0
            number = 0
            has_any = True
        else:
            return None

    if not has_any:
        return None

    return total + section + number


def replace_kanji_numbers_in_text(text: str) -> str:
    pattern = r"[〇零一二三四五六七八九十百千万億兆\d]+"
    numeric_prev_context = set("令和平成昭和大正明治第RrHh")
    numeric_next_context = set("年月日時分秒点件回名者社番号位次")

    def repl(match):
        s = match.group(0)
        prev_char = text[match.start() - 1] if match.start() > 0 else ""
        next_char = text[match.end():match.end() + 1]
        if s.isdigit() and (prev_char in ":/-." or next_char in ":/-."):
            return s
        if next_char == "円" and ("千" in s or "万" in s or "億" in s or prev_char in ",.0123456789"):
            return s
        has_kanji_digit = any(ch in KANJI_DIGITS or ch in SMALL_UNITS or ch in LARGE_UNITS for ch in s)
        if has_kanji_digit and prev_char not in numeric_prev_context and next_char not in numeric_next_context:
            return s
        value = kanji_number_to_int(s)
        return str(value) if value is not None else s

    return re.sub(pattern, repl, text)


def normalize_text(text: str) -> str:
    if not text:
        return ""

    text = unicodedata.normalize("NFKC", text)

    text = text.replace("〆切", "締切")
    text = text.replace("締め切り", "締切")
    text = text.replace("しめきり", "締切")
    text = text.replace("提出期限", "提出締切")
    text = text.replace("参加期限", "参加申込締切")
    text = text.replace("〆", "締")

    text = text.replace("令和元年", "令和1年")
    text = text.replace("平成元年", "平成1年")

    text = replace_kanji_numbers_in_text(text)

    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n+", "\n", text)

    return text.strip()


def compact_keyword_text(text: str) -> str:
    normalized = normalize_text(text)
    return re.sub(r"[\s　\-\./,、:：;；()\[\]{}<>【】「」『』'\"・]", "", normalized)


def compact_contains_any(text: str, keywords) -> bool:
    compact_text = compact_keyword_text(text)
    return any(compact_keyword_text(keyword) in compact_text for keyword in keywords if keyword)


def context_window(text: str, start: int, end: int, *, before: int, after: int) -> str:
    left = max(0, start - before)
    right = min(len(text), end + after)
    return normalize_text(text[left:right])


def line_context(text: str, start: int, end: int) -> str:
    left = text.rfind("\n", 0, start)
    right = text.find("\n", end)
    if left == -1:
        left = 0
    else:
        left += 1
    if right == -1:
        right = len(text)
    return normalize_text(text[left:right])


def date_text_has_time(date_text: str) -> bool:
    return bool(TIME_PATTERN.search(normalize_text(date_text)))


def score_keyword_group_match(candidate: dict, keywords) -> int:
    if compact_contains_any(candidate["line_context"], keywords):
        return 18
    if compact_contains_any(candidate["before_context"], keywords):
        return 15
    if compact_contains_any(candidate["local_context"], keywords):
        return 12
    if compact_contains_any(candidate["wide_context"], keywords):
        return 8
    return 0


def score_blocked_group_match(candidate: dict, keywords) -> int:
    if compact_contains_any(candidate["line_context"], keywords):
        return 18
    return 0


def text_matches_all_keyword_groups(text: str, keyword_groups) -> bool:
    return all(compact_contains_any(text, keyword_group) for keyword_group in keyword_groups)


def iter_label_contexts(lines: list[str], index: int):
    seen = set()
    windows = (
        (index, index + 1, 24),
        (index, index + 2, 20),
        (max(0, index - 1), index + 1, 18),
        (max(0, index - 1), index + 2, 16),
    )
    for start, end, base_score in windows:
        if start >= len(lines):
            continue
        context = normalize_text(" ".join(lines[start:min(len(lines), end)]))
        if not context or context in seen:
            continue
        seen.add(context)
        yield context, base_score


def extract_date_candidates_from_line_pair(line_text: str, next_line_text: str = "") -> list[tuple[str, int]]:
    base_matches = []
    seen = set()
    for match in DATE_PATTERN.finditer(line_text):
        date_text = normalize_text(match.group(1))
        if not date_text or date_text in seen:
            continue
        if not parse_japanese_date(date_text):
            continue
        seen.add(date_text)
        base_matches.append((date_text, 0))

    if not next_line_text:
        return base_matches

    combined_text = f"{line_text} {next_line_text}"
    if base_matches:
        extended_matches = []
        base_dates = {parse_japanese_date(date_text): date_text for date_text, _ in base_matches}
        seen_extended = set()
        for match in DATE_PATTERN.finditer(combined_text):
            date_text = normalize_text(match.group(1))
            parsed_date = parse_japanese_date(date_text)
            if not date_text or date_text in seen_extended or parsed_date not in base_dates:
                continue
            if len(date_text) <= len(base_dates[parsed_date]):
                continue
            seen_extended.add(date_text)
            extended_matches.append((date_text, 2))
        return base_matches + extended_matches

    combined_matches = []
    for match in DATE_PATTERN.finditer(combined_text):
        date_text = normalize_text(match.group(1))
        if not date_text or date_text in seen:
            continue
        if not parse_japanese_date(date_text):
            continue
        seen.add(date_text)
        combined_matches.append((date_text, 2))
    return combined_matches


def extend_date_text_with_following_time(lines: list[str], index: int, date_text: str) -> tuple[str, int]:
    if date_text_has_time(date_text):
        return date_text, 0

    parsed_date = parse_japanese_date(date_text)
    if parsed_date is None:
        return date_text, 0

    best_text = date_text
    for base_index in range(index, min(len(lines), index + 3)):
        line_text = lines[base_index]
        line_matches = [
            normalize_text(match.group(1))
            for match in DATE_PATTERN.finditer(line_text)
            if parse_japanese_date(normalize_text(match.group(1))) == parsed_date
        ]
        if not line_matches:
            continue
        if base_index + 1 >= len(lines):
            continue

        combined_text = f"{line_text} {lines[base_index + 1]}"
        for match in DATE_PATTERN.finditer(combined_text):
            combined_date_text = normalize_text(match.group(1))
            if parse_japanese_date(combined_date_text) != parsed_date:
                continue
            if len(combined_date_text) > len(best_text):
                best_text = combined_date_text
        if best_text != date_text:
            return best_text, 2

    return best_text, 0


def prioritized_date_chunks(lines: list[str], index: int) -> list[tuple[str, int, int]]:
    for distance in (0, 1, 2, -1, 3):
        line_index = index + distance
        if line_index < 0 or line_index >= len(lines):
            continue

        next_line = lines[line_index + 1] if line_index + 1 < len(lines) else ""
        matches = []
        for date_text, chunk_bonus in extract_date_candidates_from_line_pair(lines[line_index], next_line):
            extended_date_text, extended_bonus = extend_date_text_with_following_time(lines, line_index, date_text)
            matches.append((extended_date_text, distance, chunk_bonus + extended_bonus))
        if matches:
            return matches
    return []


def find_schedule_item_by_label(
    text: str,
    *,
    required_groups,
    preferred_groups=(),
    blocked_groups=(),
    prefer_time: bool = False,
    minimum_score: int = 35,
) -> str:
    lines = [line.strip() for line in normalize_text(text).split("\n") if line.strip()]
    candidates = []

    for index, _line in enumerate(lines):
        best_label_score = 0
        best_label_context = ""
        for label_context, label_score in iter_label_contexts(lines, index):
            if text_matches_all_keyword_groups(label_context, required_groups):
                if label_score > best_label_score:
                    best_label_score = label_score
                    best_label_context = label_context
        if not best_label_score:
            continue

        for date_text, distance, chunk_bonus in prioritized_date_chunks(lines, index):
            score = best_label_score + chunk_bonus
            if distance == 0:
                score += 16
            elif distance == 1:
                score += 13
            elif distance == 2:
                score += 9
            elif distance == 3:
                score += 6
            elif distance == -1:
                score += 3

            line_context_text = ""
            for line in lines[max(0, index - 1):min(len(lines), index + 5)]:
                if date_text in normalize_text(line):
                    line_context_text = normalize_text(line)
                    break
            if not line_context_text:
                line_context_text = best_label_context

            if prefer_time:
                score += 6 if date_text_has_time(date_text) else -2

            for keyword_group in preferred_groups:
                if compact_contains_any(best_label_context, keyword_group) or compact_contains_any(line_context_text, keyword_group):
                    score += 4

            for keyword_group in blocked_groups:
                if compact_contains_any(line_context_text, keyword_group):
                    score -= 18
                elif compact_contains_any(best_label_context, keyword_group):
                    score -= 12

            candidates.append(
                {
                    "date_text": date_text,
                    "score": score,
                    "has_time": date_text_has_time(date_text),
                    "has_explicit_year": bool(re.search(r"(令和|平成|\d{4})", date_text)),
                    "position": index,
                }
            )

    if not candidates:
        return ""

    best = max(
        candidates,
        key=lambda item: (
            item["score"],
            int(item["has_time"]),
            int(item["has_explicit_year"]),
            -item["position"],
        ),
    )
    if best["score"] < minimum_score:
        return ""
    return best["date_text"]


def find_schedule_item(
    text: str,
    *,
    required_groups,
    preferred_groups=(),
    blocked_groups=(),
    prefer_time: bool = False,
    minimum_score: int = 35,
) -> str:
    label_first = find_schedule_item_by_label(
        text,
        required_groups=required_groups,
        preferred_groups=preferred_groups,
        blocked_groups=blocked_groups,
        prefer_time=prefer_time,
        minimum_score=minimum_score,
    )
    if label_first:
        return label_first

    candidates = []

    for candidate in iter_deadline_candidates(text):
        score = 0
        matched_all_required = True
        for keyword_group in required_groups:
            match_score = score_keyword_group_match(candidate, keyword_group)
            if not match_score:
                matched_all_required = False
                break
            score += match_score
        if not matched_all_required:
            continue

        for keyword_group in preferred_groups:
            preferred_score = score_keyword_group_match(candidate, keyword_group)
            if preferred_score:
                score += max(3, preferred_score // 3)

        for keyword_group in blocked_groups:
            blocked_score = score_blocked_group_match(candidate, keyword_group)
            if blocked_score:
                score -= blocked_score

        if prefer_time:
            score += 6 if candidate["has_time"] else -3

        candidates.append({**candidate, "score": score})

    if not candidates:
        return ""

    best = max(
        candidates,
        key=lambda item: (
            item["score"],
            int(item["has_time"]),
            int(item["has_explicit_year"]),
            -item["position"],
        ),
    )
    if best["score"] < minimum_score:
        return ""
    return best["date_text"]


def extract_proposal_schedule_fields(text: str) -> dict[str, str]:
    normalized_text = normalize_text(text)
    general_application_deadline = find_schedule_item(
        normalized_text,
        required_groups=[GENERAL_APPLICATION_KEYWORDS, DEADLINE_ACTION_KEYWORDS],
        preferred_groups=[QUALIFICATION_KEYWORDS],
        blocked_groups=[QUESTION_DEADLINE_KEYWORDS, ORIENTATION_KEYWORDS, REVIEW_KEYWORDS],
        prefer_time=False,
        minimum_score=34,
    )
    qualification_deadline = find_schedule_item(
        normalized_text,
        **PROPOSAL_SCHEDULE_SPECS["参加資格確認申請書等提出期限"],
    )
    submission_deadline = find_schedule_item(
        normalized_text,
        **PROPOSAL_SCHEDULE_SPECS["提案書等提出期限"],
    )

    if not general_application_deadline:
        general_application_deadline = qualification_deadline

    return {
        "オリエンテーション参加申込期限": find_schedule_item(
            normalized_text,
            **PROPOSAL_SCHEDULE_SPECS["オリエンテーション参加申込期限"],
        ),
        "オリエンテーション日時": find_schedule_item(
            normalized_text,
            **PROPOSAL_SCHEDULE_SPECS["オリエンテーション日時"],
        ),
        "参加資格確認申請書等提出期限": qualification_deadline,
        "提案書等提出期限": submission_deadline,
        "審査会日時": find_schedule_item(
            normalized_text,
            **PROPOSAL_SCHEDULE_SPECS["審査会日時"],
        ),
        "プロポーザル参加申込締切": general_application_deadline,
        "企画提案書等提出締切": submission_deadline,
    }


def parse_japanese_time(text: str) -> tuple[int, int] | None:
    normalized = normalize_text(text)
    match = TIME_COLON_PATTERN.search(normalized)
    if not match:
        match = TIME_JP_PATTERN.search(normalized)
    if not match:
        return None

    meridiem, hour_text, minute_text = match.groups()
    hour = int(hour_text)
    minute = int(minute_text or "0")
    if meridiem == "午後" and hour < 12:
        hour += 12
    if meridiem == "午前" and hour == 12:
        hour = 0
    if hour > 23 or minute > 59:
        return None
    return hour, minute


def format_calendar_datetime(value: datetime.datetime) -> str:
    return value.replace(tzinfo=TOKYO_TIMEZONE).isoformat(timespec="minutes")


def normalize_schedule_value_for_calendar(
    value: str,
    *,
    default_year: int | None = None,
) -> dict[str, str]:
    raw_value = normalize_text(value).strip()
    if not raw_value:
        return {"開始日時": "", "終了日時": "", "終日": ""}

    parsed_date = parse_japanese_date(raw_value, default_year=default_year)
    if parsed_date is None:
        return {"開始日時": "", "終了日時": "", "終日": ""}

    time_parts = parse_japanese_time(raw_value)
    if time_parts is None:
        start_dt = parsed_date.replace(hour=0, minute=0, second=0, microsecond=0)
        end_dt = start_dt + datetime.timedelta(days=1)
        return {
            "開始日時": format_calendar_datetime(start_dt),
            "終了日時": format_calendar_datetime(end_dt),
            "終日": "TRUE",
        }

    hour, minute = time_parts
    start_dt = parsed_date.replace(hour=hour, minute=minute, second=0, microsecond=0)
    end_dt = start_dt + datetime.timedelta(minutes=CALENDAR_DEFAULT_DURATION_MINUTES)
    return {
        "開始日時": format_calendar_datetime(start_dt),
        "終了日時": format_calendar_datetime(end_dt),
        "終日": "FALSE",
    }


def build_schedule_calendar_fields(
    schedule_fields: dict[str, str],
    *,
    default_year: int | None = None,
) -> dict[str, str]:
    calendar_fields = {}
    for field_name in PROPOSAL_MILESTONE_FIELDS:
        normalized = normalize_schedule_value_for_calendar(
            schedule_fields.get(field_name, ""),
            default_year=default_year,
        )
        calendar_fields[f"{field_name}_開始日時"] = normalized["開始日時"]
        calendar_fields[f"{field_name}_終了日時"] = normalized["終了日時"]
        calendar_fields[f"{field_name}_終日"] = normalized["終日"]
    return calendar_fields


def parse_calendar_datetime(value: str) -> datetime.datetime | None:
    normalized = normalize_text(value).strip()
    if not normalized:
        return None
    try:
        parsed = datetime.datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=TOKYO_TIMEZONE)
    return parsed.astimezone(TOKYO_TIMEZONE)


def infer_record_default_year(record: dict) -> int:
    for field_name in ("取得日時", "オリエンテーション参加申込期限", "オリエンテーション日時", "参加資格確認申請書等提出期限", "提案書等提出期限", "審査会日時"):
        raw_value = normalize_text(record.get(field_name) or "")
        match = re.search(r"(20\d{2})", raw_value)
        if match:
            return int(match.group(1))
        if "令和" in raw_value or "平成" in raw_value:
            parsed = parse_japanese_date(raw_value)
            if parsed is not None:
                return parsed.year
    return datetime.datetime.now(TOKYO_TIMEZONE).year


def resolve_calendar_range_for_field(
    record: dict,
    field_name: str,
    *,
    default_year: int,
) -> tuple[datetime.datetime, datetime.datetime, bool] | None:
    start_dt = parse_calendar_datetime(record.get(f"{field_name}_開始日時", ""))
    end_dt = parse_calendar_datetime(record.get(f"{field_name}_終了日時", ""))
    all_day_raw = normalize_text(record.get(f"{field_name}_終日", "")).lower()

    if start_dt and end_dt and all_day_raw in {"true", "false"}:
        return start_dt, end_dt, all_day_raw == "true"

    normalized = normalize_schedule_value_for_calendar(
        record.get(field_name, ""),
        default_year=default_year,
    )
    start_dt = parse_calendar_datetime(normalized["開始日時"])
    end_dt = parse_calendar_datetime(normalized["終了日時"])
    if start_dt is None or end_dt is None:
        return None
    return start_dt, end_dt, normalized["終日"] == "TRUE"


def format_google_calendar_import_date(value: datetime.datetime) -> str:
    return value.astimezone(TOKYO_TIMEZONE).strftime("%m/%d/%Y")


def format_google_calendar_import_time(value: datetime.datetime) -> str:
    return value.astimezone(TOKYO_TIMEZONE).strftime("%I:%M %p").lstrip("0")


def build_google_calendar_description(record: dict, field_name: str) -> str:
    lines = [
        f"案件名: {record.get('タイトル', '')}",
        f"日程種別: {field_name}",
        f"抽出値: {record.get(field_name, '')}",
        f"案件URL: {record.get('URL', '')}",
        f"担当部署: {record.get('担当部署', '')}",
        f"担当者: {record.get('担当者名', '')}",
        f"委託上限額: {record.get('委託上限額', '')}",
        f"概要: {record.get('事業の趣旨', '')}",
    ]
    return "\n".join(line for line in lines if line and not line.endswith(": "))


def build_google_calendar_import_rows(
    proposal_records: list[dict],
    *,
    now: datetime.datetime | None = None,
) -> list[dict]:
    current = now or datetime.datetime.now(TOKYO_TIMEZONE)
    if current.tzinfo is None:
        current = current.replace(tzinfo=TOKYO_TIMEZONE)
    else:
        current = current.astimezone(TOKYO_TIMEZONE)

    rows = []
    seen = set()

    for record in proposal_records:
        default_year = infer_record_default_year(record)
        for field_name in PROPOSAL_MILESTONE_FIELDS:
            raw_value = normalize_text(record.get(field_name, "")).strip()
            if not raw_value:
                continue

            calendar_range = resolve_calendar_range_for_field(
                record,
                field_name,
                default_year=default_year,
            )
            if calendar_range is None:
                continue

            start_dt, end_dt, is_all_day = calendar_range
            if is_all_day:
                if end_dt.date() <= current.date():
                    continue
            elif end_dt <= current:
                continue

            label = PROPOSAL_MILESTONE_EVENT_LABELS.get(field_name, field_name)
            dedupe_key = (
                record.get("URL", ""),
                field_name,
                start_dt.isoformat(),
                end_dt.isoformat(),
                is_all_day,
            )
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)

            if is_all_day:
                export_end = end_dt - datetime.timedelta(days=1)
                row = {
                    "Subject": f"{label}: {record.get('タイトル', '')}".strip(),
                    "Start Date": format_google_calendar_import_date(start_dt),
                    "Start Time": "",
                    "End Date": format_google_calendar_import_date(export_end),
                    "End Time": "",
                    "All Day Event": "True",
                    "Description": build_google_calendar_description(record, field_name),
                    "Location": "",
                    "Private": "False",
                    "_sort_start": start_dt,
                }
            else:
                row = {
                    "Subject": f"{label}: {record.get('タイトル', '')}".strip(),
                    "Start Date": format_google_calendar_import_date(start_dt),
                    "Start Time": format_google_calendar_import_time(start_dt),
                    "End Date": format_google_calendar_import_date(end_dt),
                    "End Time": format_google_calendar_import_time(end_dt),
                    "All Day Event": "False",
                    "Description": build_google_calendar_description(record, field_name),
                    "Location": "",
                    "Private": "False",
                    "_sort_start": start_dt,
                }
            rows.append(row)

    rows.sort(key=lambda item: (item["_sort_start"], item["Subject"]))
    for row in rows:
        row.pop("_sort_start", None)
    return rows


def load_csv_rows(filepath: str) -> list[dict]:
    if not os.path.exists(filepath) or os.path.getsize(filepath) == 0:
        return []

    detected_encoding = detect_existing_csv_encoding(filepath)
    if detected_encoding is None:
        return []

    with open(filepath, "r", newline="", encoding=detected_encoding) as handle:
        return list(csv.DictReader(handle))


def write_google_calendar_import_csv(
    filepath: str,
    proposal_records: list[dict],
    *,
    now: datetime.datetime | None = None,
) -> int:
    rows = build_google_calendar_import_rows(proposal_records, now=now)
    with open(filepath, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=GOOGLE_CALENDAR_IMPORT_FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def attachment_kind_from_url(url: str) -> str:
    if not url:
        return ""

    path = urllib.parse.unquote(urllib.parse.urlsplit(url).path).lower()
    if path.endswith(".pdf"):
        return "pdf"
    if path.endswith(".zip"):
        return "zip"
    return ""


def normalize_attachment_url(candidate: str, base_url: str) -> str:
    raw = html.unescape((candidate or "").strip().strip("\"'"))
    if not raw or raw.startswith(("javascript:", "mailto:", "tel:", "#")):
        return ""

    full_url = urllib.parse.urljoin(base_url, raw)
    full_url = urllib.parse.urldefrag(full_url)[0]
    if not attachment_kind_from_url(full_url):
        return ""
    return full_url


def extract_attachment_urls_from_candidate(candidate: str, base_url: str) -> list[str]:
    raw = html.unescape((candidate or "").strip())
    if not raw:
        return []

    urls = []
    seen = set()

    def add_url(value: str):
        normalized = normalize_attachment_url(value, base_url)
        if normalized and normalized not in seen:
            seen.add(normalized)
            urls.append(normalized)

    add_url(raw)

    parsed = urllib.parse.urlsplit(urllib.parse.urljoin(base_url, raw))
    for key, value in urllib.parse.parse_qsl(parsed.query, keep_blank_values=True):
        lowered_key = key.lower()
        if lowered_key in ATTACHMENT_QUERY_KEYS or ".pdf" in value.lower() or ".zip" in value.lower():
            add_url(value)

    for match in ATTACHMENT_URL_PATTERN.finditer(raw):
        add_url(match.group(1))

    return urls


def attachment_priority(label: str) -> tuple[int, str]:
    parsed_label = urllib.parse.unquote(urllib.parse.urlsplit(label or "").path) or (label or "")
    normalized = normalize_text(os.path.basename(parsed_label)).lower()
    if any(keyword.lower() in normalized for keyword in PRIMARY_ATTACHMENT_KEYWORDS):
        return (0, normalized)
    if any(keyword.lower() in normalized for keyword in SECONDARY_ATTACHMENT_KEYWORDS):
        return (2, normalized)
    return (1, normalized)


def discover_attachment_links_from_html(page_html: str, base_url: str) -> tuple[list[str], list[str]]:
    soup = BeautifulSoup(page_html or "", "html.parser")
    discovered_urls = []
    seen = set()

    def add_candidate(candidate: str):
        for attachment_url in extract_attachment_urls_from_candidate(candidate, base_url):
            if attachment_url not in seen:
                seen.add(attachment_url)
                discovered_urls.append(attachment_url)

    for tag in soup.find_all(True):
        for attr_name in ATTACHMENT_ATTRS:
            value = tag.get(attr_name)
            if not value:
                continue
            if isinstance(value, list):
                for item in value:
                    add_candidate(str(item))
            else:
                add_candidate(str(value))

    for match in ATTACHMENT_URL_PATTERN.finditer(page_html or ""):
        add_candidate(match.group(1))

    pdf_links = sorted(
        [url for url in discovered_urls if attachment_kind_from_url(url) == "pdf"],
        key=attachment_priority,
    )
    zip_links = sorted(
        [url for url in discovered_urls if attachment_kind_from_url(url) == "zip"],
        key=attachment_priority,
    )
    return pdf_links, zip_links


def fetch_url_bytes(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req) as response:
        return response.read()


def extract_pdf_text_from_bytes(pdf_data: bytes, source_name: str = "") -> str:
    text_parts = []
    label = normalize_text(source_name or "PDF")
    try:
        doc = fitz.open(stream=pdf_data, filetype="pdf")
        for page_index, page in enumerate(doc, start=1):
            page_text = page.get_text("text", sort=True).strip()
            if not page_text:
                blocks = page.get_text("blocks", sort=True)
                page_text = "\n".join(
                    block[4].strip()
                    for block in blocks
                    if len(block) > 4 and block[4].strip()
                )
            if not page_text:
                continue
            if label:
                text_parts.append(f"添付PDF {label} {page_index}ページ")
            text_parts.append(page_text)
        doc.close()
    except Exception as exc:
        print(f"Error extracting PDF bytes {label or 'PDF'}: {exc}")
        return ""

    return "\n".join(text_parts).strip()


def extract_zip_text_from_bytes(zip_data: bytes, archive_label: str = "", depth: int = 0) -> str:
    if depth > 1:
        return ""

    text_parts = []
    archive_name = normalize_text(archive_label or "ZIP")

    try:
        with zipfile.ZipFile(io.BytesIO(zip_data)) as archive:
            file_infos = [
                info
                for info in archive.infolist()
                if not info.is_dir()
            ]
            file_infos.sort(key=lambda info: (attachment_priority(info.filename), info.filename.lower()))

            for file_info in file_infos:
                filename = file_info.filename
                lower_name = filename.lower()
                file_bytes = archive.read(filename)

                if lower_name.endswith(".pdf"):
                    extracted = extract_pdf_text_from_bytes(file_bytes, source_name=filename)
                    if extracted:
                        if archive_name:
                            text_parts.append(f"添付ZIP {archive_name} 内 {normalize_text(filename)}")
                        text_parts.append(extracted)
                elif lower_name.endswith(".zip"):
                    nested = extract_zip_text_from_bytes(file_bytes, archive_label=filename, depth=depth + 1)
                    if nested:
                        if archive_name:
                            text_parts.append(f"添付ZIP {archive_name} 内 {normalize_text(filename)}")
                        text_parts.append(nested)
    except Exception as exc:
        print(f"Error extracting ZIP bytes {archive_name or 'ZIP'}: {exc}")
        return ""

    return "\n".join(text_parts).strip()


def format_amount_display(number_str: str) -> str:
    cleaned = number_str.replace(",", "").strip()
    try:
        number = float(cleaned)
    except ValueError:
        return number_str.strip()

    if number.is_integer():
        return f"{int(number):,}"

    formatted = f"{number:,.4f}".rstrip("0").rstrip(".")
    return formatted


def unit_to_yen_multiplier(unit: str) -> int:
    return {
        "円": 1,
        "千円": 1_000,
        "万円": 10_000,
        "億円": 100_000_000,
    }.get(unit, 1)


def amount_to_yen(number_str: str, unit: str) -> int | None:
    cleaned = number_str.replace(",", "").strip()
    try:
        return int(float(cleaned) * unit_to_yen_multiplier(unit))
    except ValueError:
        return None


def format_budget_value(number_str: str, unit: str) -> str:
    original = f"{format_amount_display(number_str)}{unit}"
    yen_value = amount_to_yen(number_str, unit)
    if yen_value is None:
        return original
    if unit == "円":
        return f"{yen_value:,}円"
    return f"{original} ({yen_value:,}円)"


def iter_budget_candidates(text: str, require_keyword: bool = True):
    normalized_text = normalize_text(text)
    for match in AMOUNT_PATTERN.finditer(normalized_text):
        number_str = match.group(1)
        unit = match.group(2)
        yen_value = amount_to_yen(number_str, unit)
        if yen_value is None:
            continue

        near_context = context_window(normalized_text, match.start(), match.end(), before=48, after=32)
        wide_context = context_window(normalized_text, match.start(), match.end(), before=96, after=56)

        near_has_strong = compact_contains_any(near_context, STRONG_BUDGET_KEYWORDS)
        wide_has_strong = compact_contains_any(wide_context, STRONG_BUDGET_KEYWORDS)
        near_has_weak = compact_contains_any(near_context, WEAK_BUDGET_KEYWORDS)
        wide_has_weak = compact_contains_any(wide_context, WEAK_BUDGET_KEYWORDS)
        has_budget_keyword = near_has_strong or wide_has_strong or near_has_weak or wide_has_weak

        if require_keyword and not has_budget_keyword:
            continue

        score = 0
        if near_has_strong:
            score += 9
        elif wide_has_strong:
            score += 6

        if near_has_weak:
            score += 4
        elif wide_has_weak:
            score += 2

        if compact_contains_any(near_context, TRAILING_BUDGET_HINTS):
            score += 1

        if compact_contains_any(wide_context, BUDGET_EXCLUDE_KEYWORDS):
            score -= 3 if (near_has_strong or wide_has_strong) else 8

        if yen_value < 50_000:
            score -= 3

        yield {
            "display": format_budget_value(number_str, unit),
            "yen_value": yen_value,
            "score": score,
            "position": match.start(),
        }


def parse_japanese_date(date_str, default_year: int | None = None):
    if not date_str:
        return None

    date_str = normalize_text(date_str)
    default_year = default_year or datetime.datetime.now().year

    match = re.search(r"令和(?:元|(\d+))年(\d+)月(\d+)日", date_str)
    if match:
        era_year_text, month_text, day_text = match.groups()
        y = 1 if "元年" in date_str else int(era_year_text or "1")
        m, d = int(month_text), int(day_text)
        try:
            return datetime.datetime(2018 + y, m, d)
        except ValueError:
            return None

    match = re.search(r"平成(?:元|(\d+))年(\d+)月(\d+)日", date_str)
    if match:
        era_year_text, month_text, day_text = match.groups()
        y = 1 if "元年" in date_str else int(era_year_text or "1")
        m, d = int(month_text), int(day_text)
        try:
            return datetime.datetime(1988 + y, m, d)
        except ValueError:
            return None

    match = re.search(r"(\d{4})年(\d+)月(\d+)日", date_str)
    if match:
        y, m, d = int(match.group(1)), int(match.group(2)), int(match.group(3))
        try:
            return datetime.datetime(y, m, d)
        except ValueError:
            return None

    match = re.search(r"(\d{4})[./-](\d{1,2})[./-](\d{1,2})", date_str)
    if match:
        y, m, d = int(match.group(1)), int(match.group(2)), int(match.group(3))
        try:
            return datetime.datetime(y, m, d)
        except ValueError:
            return None

    match = re.search(r"(\d{1,2})月(\d{1,2})日", date_str)
    if match:
        m, d = int(match.group(1)), int(match.group(2))
        try:
            return datetime.datetime(default_year, m, d)
        except ValueError:
            return None

    return None


def infer_deadline_target_kind(keywords) -> str:
    joined = " ".join(keywords or [])
    if compact_contains_any(joined, SUBMISSION_DEADLINE_KEYWORDS):
        return "submission"
    if compact_contains_any(joined, APPLICATION_DEADLINE_KEYWORDS):
        return "application"
    return ""


def classify_deadline_context(context: str) -> tuple[str, int]:
    if compact_contains_any(context, QUESTION_DEADLINE_KEYWORDS):
        return "question", 40
    if compact_contains_any(context, OPENING_DATE_KEYWORDS):
        return "opening", 30
    if compact_contains_any(context, SUBMISSION_DEADLINE_KEYWORDS):
        return "submission", 100
    if compact_contains_any(context, APPLICATION_DEADLINE_KEYWORDS):
        return "application", 90
    if compact_contains_any(context, DEADLINE_HINT_KEYWORDS):
        return "generic", 60
    return "", 0


def iter_deadline_candidates(text: str):
    normalized_text = normalize_text(text)
    for match in DATE_PATTERN.finditer(normalized_text):
        date_text = normalize_text(match.group(1))
        if not parse_japanese_date(date_text):
            continue

        before_context = context_window(normalized_text, match.start(), match.end(), before=64, after=8)
        after_context = context_window(normalized_text, match.start(), match.end(), before=8, after=64)
        local_context = context_window(normalized_text, match.start(), match.end(), before=32, after=32)
        wide_context = context_window(normalized_text, match.start(), match.end(), before=96, after=96)
        inline_context = line_context(normalized_text, match.start(), match.end())

        best_kind = ""
        best_priority = 0
        for context in (inline_context, before_context, after_context, wide_context):
            kind, priority = classify_deadline_context(context)
            if priority > best_priority:
                best_kind = kind
                best_priority = priority

        if not best_priority:
            continue

        yield {
            "date_text": date_text,
            "kind": best_kind,
            "priority": best_priority,
            "line_context": inline_context,
            "before_context": before_context,
            "after_context": after_context,
            "local_context": local_context,
            "wide_context": wide_context,
            "position": match.start(),
            "has_time": date_text_has_time(date_text),
            "has_explicit_year": bool(re.search(r"(令和|平成|\d{4})", date_text)),
            "parsed_date": parse_japanese_date(date_text),
        }


def find_deadline(text, keywords):
    preferred_kind = infer_deadline_target_kind(keywords)
    preferred_keywords = tuple(keywords or [])
    candidates = []

    for candidate in iter_deadline_candidates(text):
        score = candidate["priority"]
        if preferred_kind and candidate["kind"] == preferred_kind:
            score += 25
        elif preferred_kind and candidate["kind"] in {"question", "opening"}:
            score -= 35
        elif preferred_kind == "submission" and candidate["kind"] == "application":
            score -= 20
        elif preferred_kind == "application" and candidate["kind"] == "submission":
            score -= 20

        if preferred_keywords:
            if compact_contains_any(candidate["line_context"], preferred_keywords):
                score += 28
            elif compact_contains_any(candidate["before_context"], preferred_keywords):
                score += 25
            elif compact_contains_any(candidate["local_context"], preferred_keywords):
                score += 22
            elif compact_contains_any(candidate["wide_context"], preferred_keywords):
                score += 18

        if compact_contains_any(candidate["wide_context"], ("必着", "まで")):
            score += 1

        candidates.append({**candidate, "score": score})

    if not candidates:
        return ""

    best = max(
        candidates,
        key=lambda item: (
            item["score"],
            int(item["has_explicit_year"]),
            -item["position"],
        ),
    )

    if best["score"] < 40:
        return ""
    return best["date_text"]
    return ""


def find_budget(text):
    text = normalize_text(text)
    candidates = list(iter_budget_candidates(text, require_keyword=True))
    if not candidates:
        candidates = list(iter_budget_candidates(text, require_keyword=False))

    if not candidates:
        return ""

    best = max(candidates, key=lambda item: (item["score"], item["yen_value"], -item["position"]))
    if best["score"] < 0:
        return ""
    return best["display"]


def find_purpose(text):
    lines = text.split("\n")
    purpose_lines = []
    capture = False

    for line in lines:
        stripped = line.strip()
        if any(re.fullmatch(pattern, stripped) for pattern in PURPOSE_START_PATTERNS):
            capture = True
            continue

        if capture:
            if any(re.fullmatch(pattern, stripped) for pattern in PURPOSE_STOP_PATTERNS):
                break

            if re.search(r"^([2-9２-９]\s|[2-9２-９][\.．]|\(|【)", stripped) and purpose_lines:
                break

            if stripped:
                purpose_lines.append(stripped)

            if len(purpose_lines) > 8:
                break

    if purpose_lines:
        return " ".join(purpose_lines)
    return ""


def summarize_text(text, max_length=220, title=""):
    text = normalize_text(text)
    if not text:
        return ""

    normalized_title = normalize_text(title)
    skip_pattern = re.compile(
        r"^(最終更新日|更新日|公開日|掲載日|公表日|発表日|担当者|担当部署|内線|直通|電話|TEL|メール|E-mail|Email|所在地|住所|〒|添付資料|添付ファイル|問合せ先|問い合わせ先)"
    )

    for line in text.split("\n"):
        stripped = line.strip(" 　●■・")
        if not stripped:
            continue
        if normalized_title and stripped == normalized_title:
            continue
        if skip_pattern.search(stripped):
            continue
        if re.fullmatch(r"(令和\d+年\d+月\d+日|\d{4}年\d+月\d+日|\d{4}[/-]\d{1,2}[/-]\d{1,2})", stripped):
            continue
        if len(stripped) < 12:
            continue
        return stripped[:max_length] + "..." if len(stripped) > max_length else stripped

    fallback = text.split("\n")[0].strip()
    return fallback[:max_length] + "..." if len(fallback) > max_length else fallback


def find_department_and_person(text):
    lines = text.split('\n')
    for i, line in enumerate(lines):
        line = line.strip()
        if re.search(r"^(【?(提出先|問合せ先|問い合わせ先|申込先|担当窓口|担当|担当部署|連絡先|に関するお問い合わせは).{0,5}】?(\(.*\)|（.*）)?)$", line) or re.search(r"^[0-9０-９\.．\s]*(提出先|問合せ先|問い合わせ先|申込先|担当窓口|担当部署|連絡先)", line):
            for j in range(1, 4):
                if i + j < len(lines):
                    target_line = lines[i + j].strip()
                    if not target_line or target_line.startswith(("〒", "郵便", "住所", "TEL", "Tel", "電話", "E-mail", "Email", "E Mail", "FAX", "※", "(郵便")):
                        continue
                    
                    target_line = target_line.replace("　", " ")
                    parts = target_line.split()
                    
                    if len(parts) > 1:
                        last_part = parts[-1]
                        if not re.search(r"(県|市|部|課|班|係|室|チーム|センター|所|局|担当\)?|宛|協会)$", last_part):
                            person = last_part
                            dept = " ".join(parts[:-1])
                        else:
                            dept = target_line
                            person = ""
                    else:
                        dept = target_line
                        person = ""
                    
                    dept = re.sub(r"^(宛先|担当[：:]?)", "", dept).strip()
                    person = re.sub(r"^(担当[：:]?)", "", person).strip()
                    
                    return dept, person
    return "", ""


def generate_person_id(person_name):
    if not person_name:
        return ""
    return hashlib.sha256(person_name.encode("utf-8")).hexdigest()[:8]


def clean_label(text: str) -> str:
    return normalize_text(text).replace("\n", " ").strip()


def format_department_label(department: str, section: str = "") -> str:
    department = clean_label(department)
    section = clean_label(section)
    if department and section and department != section:
        return f"{department} {section}"
    return department or section


def build_static_list_sources() -> list[dict]:
    return [
        {
            "url": url,
            "source_department": "",
            "source_section": "",
            "source_label": "",
            "source_type": "category",
        }
        for url in LIST_URLS
    ]


def discover_department_list_sources_from_html(html: str) -> list[dict]:
    soup = BeautifulSoup(html or "", "html.parser")
    sources = []
    seen_urls = set()

    def append_source(url: str, department: str, section: str = ""):
        full_url = urllib.parse.urljoin(BASE_URL + "/", url)
        if full_url in seen_urls:
            return
        label = format_department_label(department, section)
        if not label:
            return
        seen_urls.add(full_url)
        sources.append(
            {
                "url": full_url,
                "source_department": clean_label(department),
                "source_section": clean_label(section),
                "source_label": label,
                "source_type": "department",
            }
        )

    for class_block in soup.select("div.class"):
        heading_link = class_block.select_one("h2.midashi a[href]")
        if not heading_link:
            continue

        department = clean_label(heading_link.get_text(" ", strip=True))
        append_source(heading_link["href"], department)

        for child_link in class_block.select("ul.child li > a[href]"):
            section = clean_label(child_link.get_text(" ", strip=True))
            append_source(child_link["href"], department, section)

    return sources


def format_department_source_line(source: dict) -> str:
    label = source.get("source_label") or "部署名不明"
    url = source.get("url") or "URL不明"
    return f"部署URL: {label} | {url}"


def print_department_list_sources(sources: list[dict]):
    if not sources:
        return

    print("取得する部署URL:")
    for source in sources:
        print(format_department_source_line(source))


def discover_department_list_sources():
    html = get_html(ORGANIZATION_LIST_URL)
    if not html:
        print("組織(部署)一覧ページを取得できなかったため、固定URLのみで続行します。")
        return []

    sources = discover_department_list_sources_from_html(html)
    print(f"組織(部署)一覧から {len(sources)} 件の部署ページを追加しました。")
    print_department_list_sources(sources)
    return sources


def source_score(source: dict) -> int:
    if source.get("source_label"):
        return 2
    if source.get("source_type") == "category":
        return 1
    return 0


def add_proposal_link(links_by_url: dict, title: str, url: str, source: dict):
    candidate = {
        "title": title.strip(),
        "url": url,
        "source_department": source.get("source_department", ""),
        "source_section": source.get("source_section", ""),
        "source_label": source.get("source_label", ""),
        "source_type": source.get("source_type", ""),
    }
    existing = links_by_url.get(url)
    if not existing or source_score(candidate) > source_score(existing):
        links_by_url[url] = candidate


def should_use_proposal_llm_enrichment(
    purpose_str: str,
    budget_str: str,
    app_deadline_str: str,
    sub_deadline_str: str,
    dept_str: str,
) -> bool:
    if not purpose_str or len(purpose_str.strip()) < 28:
        return True
    if not budget_str:
        return True
    if not sub_deadline_str and not app_deadline_str:
        return True
    if not dept_str:
        return True
    return False


def build_proposal_llm_missing_fields(
    purpose_str: str,
    budget_str: str,
    app_deadline_str: str,
    sub_deadline_str: str,
    dept_str: str,
    person_str: str,
) -> list[str]:
    missing_fields = []
    if not purpose_str or len(purpose_str.strip()) < 28:
        missing_fields.append("purpose_summary")
    if not budget_str:
        missing_fields.append("budget")
    if not app_deadline_str:
        missing_fields.append("application_deadline")
    if not sub_deadline_str:
        missing_fields.append("submission_deadline")
    if not dept_str:
        missing_fields.append("department")
    if not person_str:
        missing_fields.append("contact_person")
    return missing_fields


def merge_proposal_llm_fields(
    proposal_record: dict,
    enrichment: dict,
) -> dict:
    merged = dict(proposal_record)

    purpose_summary = normalize_text(enrichment.get("purpose_summary") or "").replace("\n", " ").strip()
    if purpose_summary and (
        not merged["事業の趣旨"] or len(merged["事業の趣旨"].strip()) < 28
    ):
        merged["事業の趣旨"] = purpose_summary

    llm_budget = normalize_text(enrichment.get("budget") or "").replace("\n", " ").strip()
    if llm_budget and not merged["委託上限額"]:
        merged["委託上限額"] = llm_budget

    llm_app_deadline = normalize_text(enrichment.get("application_deadline") or "").strip()
    if llm_app_deadline and not merged["プロポーザル参加申込締切"]:
        merged["プロポーザル参加申込締切"] = llm_app_deadline

    llm_sub_deadline = normalize_text(enrichment.get("submission_deadline") or "").strip()
    if llm_sub_deadline and not merged["企画提案書等提出締切"]:
        merged["企画提案書等提出締切"] = llm_sub_deadline

    llm_department = normalize_text(enrichment.get("department") or "").replace("\n", " ").strip()
    if llm_department and not merged["担当部署"]:
        merged["担当部署"] = llm_department

    llm_person = normalize_text(enrichment.get("contact_person") or "").replace("\n", " ").strip()
    if llm_person and not merged["担当者名"]:
        merged["担当者名"] = llm_person

    merged["担当者ID"] = generate_person_id(merged["担当者名"])
    return merged


def enrich_proposal_record_with_llm(
    title: str,
    url: str,
    html_text: str,
    combined_text: str,
    proposal_record: dict,
) -> dict:
    from llm_enrichment import enrich_saga_proposal

    heuristics = {
        "purpose_summary": proposal_record["事業の趣旨"],
        "budget": proposal_record["委託上限額"],
        "application_deadline": proposal_record["プロポーザル参加申込締切"],
        "submission_deadline": proposal_record["企画提案書等提出締切"],
        "department": proposal_record["担当部署"],
        "contact_person": proposal_record["担当者名"],
    }
    missing_fields = build_proposal_llm_missing_fields(
        proposal_record["事業の趣旨"],
        proposal_record["委託上限額"],
        proposal_record["プロポーザル参加申込締切"],
        proposal_record["企画提案書等提出締切"],
        proposal_record["担当部署"],
        proposal_record["担当者名"],
    )
    return enrich_saga_proposal(
        {
            "title": title,
            "url": url,
            "html_text": html_text,
            "combined_text": combined_text,
            "heuristics": heuristics,
            "missing_fields": missing_fields,
        }
    )


def load_processed_urls(filepath):
    processed = set()
    if not os.path.exists(filepath):
        return processed

    with open(filepath, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line.startswith("http"):
                processed.add(line)
    return processed


def append_processed_urls(filepath, urls):
    if not urls:
        return
    with open(filepath, "a", encoding="utf-8") as f:
        for url in urls:
            f.write(url + "\n")


def append_to_csv(filepath, data_list):
    if not data_list:
        return

    fieldnames = PROPOSAL_CSV_FIELDNAMES

    file_exists = os.path.exists(filepath)
    needs_rewrite = False
    existing_rows = []

    if file_exists and os.path.getsize(filepath) > 0:
        detected_encoding = detect_existing_csv_encoding(filepath)
        if detected_encoding is None:
            backup_path = backup_invalid_csv_file(filepath)
            print(f"既存の出力ファイルがCSVではないため退避しました: {backup_path}")
            file_exists = False
        else:
            try:
                with open(filepath, "r", newline="", encoding=detected_encoding) as handle:
                    reader = csv.DictReader(handle)
                    if reader.fieldnames != fieldnames:
                        needs_rewrite = True
                        existing_rows = list(reader)
            except UnicodeDecodeError:
                backup_path = backup_invalid_csv_file(filepath)
                print(f"既存の出力ファイルを読み込めなかったため退避しました: {backup_path}")
                file_exists = False

    write_mode = "w" if needs_rewrite or not file_exists or os.path.getsize(filepath) == 0 else "a"
    with open(filepath, write_mode, newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        if write_mode == "w":
            writer.writeheader()
            for row in existing_rows:
                normalized_row = {field: row.get(field, "") for field in fieldnames}
                writer.writerow(normalized_row)
        writer.writerows({field: item.get(field, "") for field in fieldnames} for item in data_list)


def detect_existing_csv_encoding(filepath: str) -> str | None:
    path = Path(filepath)
    try:
        sample = path.read_bytes()[:4096]
    except OSError:
        return None

    if not sample:
        return "utf-8-sig"
    if any(sample.startswith(signature) for signature in BINARY_CSV_SIGNATURES):
        return None
    if b"\x00" in sample[:1024]:
        return None

    for encoding in CSV_TEXT_ENCODINGS:
        try:
            sample.decode(encoding)
            return encoding
        except UnicodeDecodeError as exc:
            if exc.reason == "unexpected end of data":
                return encoding
            continue
    return None


def backup_invalid_csv_file(filepath: str) -> str:
    path = Path(filepath)
    timestamp = datetime.datetime.now().strftime("%Y%m%d%H%M%S")
    backup_path = path.with_name(f"{path.name}.bak.{timestamp}")
    os.replace(path, backup_path)
    return str(backup_path)


def main():
    print(f"[{datetime.datetime.now()}] Starting Scraper for Saga Prefecture Proposals...")
    proposal_llm_enabled = env_flag("ENABLE_PROPOSAL_LLM_ENRICHMENT", default=False)

    if proposal_llm_enabled and not os.getenv("OPENAI_API_KEY", "").strip():
        raise RuntimeError(
            "ENABLE_PROPOSAL_LLM_ENRICHMENT=1 requires OPENAI_API_KEY in .env, .env.local, or the shell."
        )

    base_dir = os.path.dirname(os.path.abspath(__file__))
    url_log_path = os.getenv("SCRAPING_URL_LOG_PATH", os.path.join(base_dir, URL_LOG_FILEPATH))
    data_dir = os.getenv("SCRAPING_DATA_DIR", os.path.join(os.path.dirname(base_dir), "scraping_data"))
    data_dir = os.path.abspath(data_dir)
    os.makedirs(data_dir, exist_ok=True)
    csv_path = os.path.join(data_dir, CSV_FILEPATH)
    calendar_import_csv_path = os.path.join(data_dir, GOOGLE_CALENDAR_IMPORT_CSV_FILEPATH)

    processed_urls = load_processed_urls(url_log_path)
    print(f"Loaded {len(processed_urls)} previously processed URLs from log.")

    list_sources = build_static_list_sources()
    if env_flag("ENABLE_SAGA_DEPARTMENT_LIST_SCRAPE", default=True):
        list_sources.extend(discover_department_list_sources())

    source_by_url = {}
    for source in list_sources:
        existing = source_by_url.get(source["url"])
        if not existing or source_score(source) > source_score(existing):
            source_by_url[source["url"]] = source
    list_sources = list(source_by_url.values())
    print(f"{len(list_sources)} 件の一覧ページから候補記事を探します。")

    links_by_url = {}
    for source in list_sources:
        cur_url = source["url"]
        html = get_html(cur_url)
        if not html:
            print(f"Failed to get main list page: {cur_url}")
            continue

        soup = BeautifulSoup(html, "html.parser")

        for a_tag in soup.find_all("a", href=True):
            href = a_tag["href"]
            text = normalize_text(a_tag.get_text())

            if any(kw in text for kw in TARGET_KEYWORDS) and "kiji" in href:
                full_url = urllib.parse.urljoin(cur_url, href)
                add_proposal_link(links_by_url, text, full_url, source)

    unique_links = list(links_by_url.values())

    now = datetime.datetime.now()
    new_data = []
    newly_processed_urls = []

    for item in unique_links:
        url = item["url"]
        title = item["title"]
        source_label = item.get("source_label", "")

        if url in processed_urls:
            continue

        print(f"\nProcessing: {title}\nURL: {url}")

        page_html = get_html(url)
        if not page_html:
            continue

        page_soup = BeautifulSoup(page_html, "html.parser")

        pdf_links, zip_links = discover_attachment_links_from_html(page_html, url)

        html_text = normalize_text(page_soup.get_text(separator="\n", strip=True))

        combined_text = html_text + "\n---\n"
        for i, pdf_url in enumerate(pdf_links):
            print(f"  Downloading and parsing PDF {i + 1}...")
            combined_text += extract_pdf_text(pdf_url) + "\n---\n"
            time.sleep(0.5)

        for i, zip_url in enumerate(zip_links):
            print(f"  Downloading and parsing ZIP {i + 1}...")
            combined_text += extract_zip_pdfs_text(zip_url) + "\n---\n"
            time.sleep(0.5)

        combined_text = normalize_text(combined_text)

        schedule_fields = extract_proposal_schedule_fields(combined_text)
        calendar_fields = build_schedule_calendar_fields(schedule_fields, default_year=now.year)
        app_deadline_str = schedule_fields["プロポーザル参加申込締切"]
        sub_deadline_str = schedule_fields["企画提案書等提出締切"]

        budget_str = find_budget(combined_text)
        purpose_block = find_purpose(combined_text)
        purpose_str = summarize_text(purpose_block or html_text, title=title)
        dept_str, person_str = find_department_and_person(combined_text)
        dept_str = dept_str or source_label
        proposal_record = {
            "タイトル": title,
            "URL": url,
            "検索トピック": format_search_topics(classify_search_topics(title, combined_text, source_label)),
            "通知区分": classify_action_type(title, combined_text, source_type="proposal"),
            "事業の趣旨": purpose_str.replace("\n", " ").strip(),
            "委託上限額": budget_str,
            "オリエンテーション参加申込期限": schedule_fields["オリエンテーション参加申込期限"],
            "オリエンテーション日時": schedule_fields["オリエンテーション日時"],
            "参加資格確認申請書等提出期限": schedule_fields["参加資格確認申請書等提出期限"],
            "提案書等提出期限": schedule_fields["提案書等提出期限"],
            "審査会日時": schedule_fields["審査会日時"],
            **calendar_fields,
            "プロポーザル参加申込締切": app_deadline_str,
            "企画提案書等提出締切": sub_deadline_str,
            "担当部署": dept_str,
            "担当者名": person_str,
            "担当者ID": generate_person_id(person_str),
            "取得日時": now.strftime("%Y-%m-%d %H:%M:%S"),
        }

        if proposal_llm_enabled and should_use_proposal_llm_enrichment(
            proposal_record["事業の趣旨"],
            proposal_record["委託上限額"],
            proposal_record["プロポーザル参加申込締切"],
            proposal_record["企画提案書等提出締切"],
            proposal_record["担当部署"],
        ):
            print("  -> Running LLM enrichment for Saga proposal only...")
            try:
                llm_enrichment = enrich_proposal_record_with_llm(
                    title,
                    url,
                    html_text,
                    combined_text,
                    proposal_record,
                )
                proposal_record = merge_proposal_llm_fields(proposal_record, llm_enrichment)
            except Exception as exc:
                print(f"  -> LLM enrichment failed. Continuing with heuristic extraction only: {exc}")

        is_valid = True

        if proposal_record["企画提案書等提出締切"]:
            dt = parse_japanese_date(proposal_record["企画提案書等提出締切"])
            if dt:
                if dt.date() < now.date() or (dt.date() == now.date() and dt.replace(hour=23, minute=59) < now):
                    print(f"  -> Skipping. Submission deadline passed: {proposal_record['企画提案書等提出締切']}")
                    is_valid = False

        if is_valid:
            print("  -> Valid item found!")
            new_data.append(proposal_record)

        newly_processed_urls.append(url)
        time.sleep(1)

    print(f"\nFinished processing. Found {len(new_data)} items.")

    append_to_csv(csv_path, new_data)
    proposal_rows = load_csv_rows(csv_path)
    calendar_row_count = write_google_calendar_import_csv(
        calendar_import_csv_path,
        proposal_rows,
        now=now.replace(tzinfo=TOKYO_TIMEZONE),
    )
    print(
        f"Google CalendarインポートCSVを更新しました: {calendar_import_csv_path} "
        f"({calendar_row_count}件)"
    )
    append_processed_urls(url_log_path, newly_processed_urls)

    if new_data:
        for item in new_data:
            notify_discord_item(DISCORD_WEBHOOK_URL, item)
            time.sleep(1)  # Discord連投しすぎ防止
    else:
        print("新着なし。Discord通知は送信しません。")


if __name__ == "__main__":
    main()
