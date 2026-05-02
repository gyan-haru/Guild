from __future__ import annotations

import hashlib
import os
import re
import unicodedata
import urllib.parse


HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    )
}

EVENT_KEYWORDS = [
    "イベント",
    "まつり",
    "祭り",
    "フェス",
    "フェスタ",
    "マルシェ",
    "ライブ",
    "コンサート",
    "ワークショップ",
    "展示",
    "体験",
    "陶器市",
    "花火",
    "桜",
    "見ごろ",
    "いちご狩り",
]

EVENT_HINT_KEYWORDS = [
    "開催",
    "開催中",
    "参加",
    "チケット",
    "入場",
    "会場",
    "日程",
    "期間",
    "今週末",
    "週末",
]

SEARCH_EXCLUDE_KEYWORDS = [
    "マーケティング",
    "運用方法",
    "やり方",
    "フォロワー",
    "SEO",
    "ハッシュタグ",
    "集客方法",
    "初心者",
    "テンプレート",
    "ランキング",
    "まとめ",
    "完全ガイド",
    "攻略",
    "ノウハウ",
]

DATE_HINT_PATTERN = re.compile(
    r"(20\d{2}|\d{1,2}月\d{1,2}日|\d{1,2}月(?:下旬|中旬|上旬)?|今週末|週末|開催中)"
)

SOCIAL_DOMAINS = (
    "instagram.com",
    "www.instagram.com",
    "x.com",
    "www.x.com",
    "twitter.com",
    "www.twitter.com",
    "facebook.com",
    "www.facebook.com",
    "tiktok.com",
    "www.tiktok.com",
)

MUNICIPALITY_ALIASES = {
    "佐賀市": ("佐賀市",),
    "唐津市": ("唐津市",),
    "鳥栖市": ("鳥栖市",),
    "多久市": ("多久市",),
    "伊万里市": ("伊万里市",),
    "武雄市": ("武雄市",),
    "鹿島市": ("鹿島市",),
    "小城市": ("小城市",),
    "嬉野市": ("嬉野市",),
    "神埼市": ("神埼市", "神埼市郡"),
    "吉野ヶ里町": ("吉野ヶ里町", "吉野ケ里町"),
    "基山町": ("基山町",),
    "上峰町": ("上峰町",),
    "みやき町": ("みやき町",),
    "玄海町": ("玄海町",),
    "有田町": ("有田町",),
    "大町町": ("大町町",),
    "江北町": ("江北町",),
    "白石町": ("白石町",),
    "太良町": ("太良町",),
}

MUNICIPALITY_PRIORITY = sorted(
    (
        (municipality, alias)
        for municipality, aliases in MUNICIPALITY_ALIASES.items()
        for alias in aliases
    ),
    key=lambda pair: len(pair[1]),
    reverse=True,
)


def env_flag(name: str, default: bool) -> bool:
    raw_value = os.getenv(name)
    if raw_value is None:
        return default
    return raw_value.strip().lower() not in {"0", "false", "no", "off"}


def normalize_text(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text or "")
    normalized = normalized.replace("\xa0", " ")
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized.strip()


def clean_location(text: str) -> str:
    cleaned = normalize_text(text)
    cleaned = re.sub(r"【\s*([^】]+)\s*】", r"\1", cleaned)
    return cleaned.strip(" ,/")


def text_mentions_region(text: str, region: str) -> bool:
    normalized_text = normalize_text(text)
    for alias in MUNICIPALITY_ALIASES.get(region, (region,)):
        if normalize_text(alias) in normalized_text:
            return True
    return False


def infer_municipality(*texts: str) -> str:
    combined = normalize_text(" ".join(text for text in texts if text))
    for municipality, alias in MUNICIPALITY_PRIORITY:
        if normalize_text(alias) in combined:
            return municipality
    if "佐賀県" in combined or "県内" in combined:
        return "佐賀県内"
    return "佐賀県内"


def looks_like_event_text(text: str, require_date_hint: bool = False) -> bool:
    normalized = normalize_text(text)
    if not normalized:
        return False
    if any(keyword in normalized for keyword in SEARCH_EXCLUDE_KEYWORDS):
        return False
    if not any(keyword in normalized for keyword in EVENT_KEYWORDS):
        return False
    if require_date_hint and not (
        DATE_HINT_PATTERN.search(normalized)
        or any(keyword in normalized for keyword in EVENT_HINT_KEYWORDS)
    ):
        return False
    return True


def extract_first_date_hint(text: str) -> str:
    normalized = normalize_text(text)
    patterns = [
        r"\d{4}年\d{1,2}月\d{1,2}日(?:\([^)]+\))?",
        r"\d{4}-\d{2}-\d{2}",
        r"\d{1,2}月\d{1,2}日(?:\([^)]+\))?",
        r"\d{1,2}月(?:下旬|中旬|上旬)?",
    ]
    for pattern in patterns:
        match = re.search(pattern, normalized)
        if match:
            return match.group(0)
    if "開催中" in normalized:
        return "開催中"
    if "今週末" in normalized:
        return "今週末"
    return ""


def is_social_url(url: str) -> bool:
    host = urllib.parse.urlparse(url).netloc.lower()
    return any(host == domain or host.endswith("." + domain) for domain in SOCIAL_DOMAINS)


def extract_actual_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    if "duckduckgo.com" not in parsed.netloc:
        return url
    query = urllib.parse.parse_qs(parsed.query)
    target = query.get("uddg", [""])[0]
    return urllib.parse.unquote(target) if target else url


def should_keep_search_result(
    *,
    title: str,
    snippet: str,
    url: str,
    region: str,
    social_only: bool,
) -> bool:
    actual_url = extract_actual_url(url)
    combined = normalize_text(f"{title} {snippet}")
    if not looks_like_event_text(combined, require_date_hint=True):
        return False
    if region and not text_mentions_region(combined, region):
        return False

    social_url = is_social_url(actual_url)
    if social_only and not social_url:
        return False
    if not social_only and social_url:
        return False
    return True


def build_event_id(source: str, url: str, title: str) -> str:
    digest = hashlib.sha1(
        f"{normalize_text(source)}|{url.strip()}|{normalize_text(title)}".encode("utf-8")
    ).hexdigest()
    return f"event_{digest[:16]}"
