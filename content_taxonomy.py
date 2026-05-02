from __future__ import annotations

import re


ACTION_TYPE_LABELS = {
    "proposal": "公募・プロポーザル",
    "competition": "コンペ",
    "event": "イベント",
    "press_release": "プレスリリース",
    "support": "支援情報",
    "other": "その他",
}

TOPIC_KEYWORDS = {
    "地域": ["地域", "まちづくり", "商店街", "住民", "交流"],
    "観光": ["観光", "回遊", "旅行", "インバウンド"],
    "広報": ["広報", "PR", "SNS", "発信", "プロモーション"],
    "調査": ["調査", "リサーチ", "分析", "アンケート"],
    "イベント": ["イベント", "ワークショップ", "開催", "フェス"],
    "教育": ["教育", "学校", "学生", "学び"],
}


def classify_action_type(title: str, text: str = "", *, source_type: str = "") -> str:
    haystack = f"{title}\n{text}\n{source_type}".lower()
    if any(keyword.lower() in haystack for keyword in ["プロポーザル", "企画提案", "公募", "入札"]):
        return "proposal"
    if "コンペ" in haystack:
        return "competition"
    if any(keyword.lower() in haystack for keyword in ["イベント", "開催", "セミナー"]):
        return "event"
    if any(keyword.lower() in haystack for keyword in ["補助金", "助成", "支援"]):
        return "support"
    return "other"


def classify_search_topics(title: str, text: str = "", source_label: str = "") -> list[str]:
    haystack = f"{title}\n{text}\n{source_label}"
    topics = [
        topic
        for topic, keywords in TOPIC_KEYWORDS.items()
        if any(re.search(re.escape(keyword), haystack, flags=re.IGNORECASE) for keyword in keywords)
    ]
    return topics[:5]


def format_search_topics(topics: list[str] | tuple[str, ...] | str) -> str:
    if isinstance(topics, str):
        return topics
    return " / ".join(dict.fromkeys(topic for topic in topics if topic))


def webhook_env_name(prefix: str, action_type: str) -> str:
    normalized_prefix = re.sub(r"[^A-Z0-9]+", "_", prefix.upper()).strip("_")
    normalized_action = re.sub(r"[^A-Z0-9]+", "_", action_type.upper()).strip("_")
    return f"{normalized_prefix}_{normalized_action}_WEBHOOK_URL"
