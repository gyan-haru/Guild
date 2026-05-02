from __future__ import annotations

import re
import unicodedata
from typing import Iterable


SEARCH_TOPIC_KEYWORDS: dict[str, tuple[str, ...]] = {
    "AI": (
        "ai",
        "生成ai",
        "人工知能",
        "llm",
        "機械学習",
        "データ活用",
        "データ分析",
        "スマート",
    ),
    "観光": (
        "観光",
        "誘客",
        "旅行",
        "ツーリズム",
        "宿泊",
        "インバウンド",
        "温泉",
        "マルシェ",
        "フェス",
        "イベント",
    ),
    "教育": (
        "教育",
        "学校",
        "学習",
        "探究",
        "学生",
        "高校",
        "大学",
        "教員",
        "人材育成",
        "研修",
    ),
    "子育て": (
        "子育て",
        "こども",
        "子ども",
        "保育",
        "育児",
        "妊娠",
    ),
    "福祉": (
        "福祉",
        "介護",
        "高齢",
        "障害",
        "ケア",
        "介護予防",
    ),
    "医療": (
        "医療",
        "病院",
        "看護",
        "保健",
        "健康",
        "感染症",
    ),
    "産業": (
        "産業",
        "事業者",
        "企業",
        "雇用",
        "販路",
        "ものづくり",
    ),
    "スタートアップ": (
        "スタートアップ",
        "起業",
        "新規事業",
        "アクセラレーション",
        "創業",
    ),
    "DX": (
        "dx",
        "デジタル",
        "ict",
        "システム",
        "オンライン",
        "クラウド",
    ),
    "脱炭素": (
        "脱炭素",
        "gx",
        "カーボンニュートラル",
        "再生可能エネルギー",
        "省エネ",
    ),
    "防災": (
        "防災",
        "災害",
        "避難",
        "防犯",
        "減災",
    ),
    "農業": (
        "農業",
        "農林",
        "水産",
        "漁業",
        "畜産",
        "園芸",
        "農地",
    ),
    "移住": (
        "移住",
        "定住",
        "uijターン",
        "お試し住宅",
        "関係人口",
        "地域おこし協力隊",
    ),
    "空き家": (
        "空き家",
        "空家",
        "空き家バンク",
        "空家バンク",
        "空き地",
        "空き店舗",
    ),
    "文化・スポーツ": (
        "文化",
        "歴史",
        "芸術",
        "アート",
        "スポーツ",
        "大会",
        "ミュージアム",
    ),
}

ACTION_TYPE_LABELS = {
    "proposal": "プロポーザル",
    "question_answer": "質問回答",
    "revision": "差し替え・更新",
    "result": "結果公表",
    "support": "支援情報",
    "event": "イベント",
    "news": "一般情報",
    "general": "一般情報",
}

ACTION_ENV_SUFFIXES = {
    "proposal": "PROPOSAL",
    "question_answer": "QUESTION_ANSWER",
    "revision": "REVISION",
    "result": "RESULT",
    "support": "SUPPORT",
    "event": "EVENT",
    "news": "NEWS",
    "general": "GENERAL",
}

ACTION_TYPE_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "question_answer",
        (
            "質問回答",
            "質問への回答",
            "質問に対する回答",
            "q&a",
            "qa",
        ),
    ),
    (
        "revision",
        (
            "差し替え",
            "差替え",
            "修正",
            "訂正",
            "追記",
            "更新しました",
            "変更",
        ),
    ),
    (
        "result",
        (
            "審査結果",
            "結果公表",
            "結果を公表",
            "結果をお知らせ",
            "選定結果",
            "受託候補者",
            "最優秀提案事業者",
            "落札",
            "契約締結",
        ),
    ),
    (
        "proposal",
        (
            "プロポーザル",
            "公募型プロポーザル",
            "企画提案",
            "企画競争",
            "コンペ",
            "入札",
            "公募",
            "募集",
            "事業者募集",
        ),
    ),
    (
        "support",
        (
            "補助金",
            "助成金",
            "支援金",
            "移住支援",
            "定住支援",
            "空き家バンク",
        ),
    ),
    (
        "event",
        (
            "イベント",
            "セミナー",
            "交流会",
            "説明会",
            "体験会",
            "開催",
        ),
    ),
)

COMPETITION_GENRE_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "IT・DX",
        (
            "dx",
            "デジタル",
            "ict",
            "情報システム",
            "システム",
            "ai",
            "生成ai",
            "クラウド",
            "アプリ",
            "データ",
        ),
    ),
    (
        "広報・PR",
        (
            "広報",
            "pr",
            "プロモーション",
            "情報発信",
            "ブランディング",
            "動画制作",
            "sns",
        ),
    ),
    (
        "観光・イベント",
        (
            "観光",
            "誘客",
            "ツーリズム",
            "イベント",
            "マルシェ",
            "フェス",
            "キャンペーン",
        ),
    ),
    (
        "調査・計画策定",
        (
            "調査",
            "アンケート",
            "計画策定",
            "計画作成",
            "基本計画",
            "実態把握",
            "検討業務",
        ),
    ),
    (
        "施設・インフラ",
        (
            "施設",
            "改修",
            "工事",
            "インフラ",
            "道路",
            "河川",
            "上下水道",
            "維持管理",
        ),
    ),
    (
        "人材・研修",
        (
            "人材",
            "研修",
            "セミナー",
            "講座",
            "採用",
            "リスキリング",
            "育成",
        ),
    ),
)


def normalize_text(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text or "")
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized.strip()


def normalize_for_match(text: str) -> str:
    return normalize_text(text).lower()


def _contains_keyword(text: str, keyword: str) -> bool:
    normalized_text = normalize_for_match(text)
    normalized_keyword = normalize_for_match(keyword)
    if not normalized_keyword:
        return False
    if re.fullmatch(r"[a-z0-9.+-]+", normalized_keyword):
        return bool(re.search(rf"(?<![a-z0-9]){re.escape(normalized_keyword)}(?![a-z0-9])", normalized_text))
    return normalized_keyword in normalized_text


def classify_search_topics(*texts: str) -> list[str]:
    combined = "\n".join(text for text in texts if text)
    matched: list[str] = []
    for topic, keywords in SEARCH_TOPIC_KEYWORDS.items():
        if any(_contains_keyword(combined, keyword) for keyword in keywords):
            matched.append(topic)
    return matched


def classify_action_type(*texts: str, source_type: str = "") -> str:
    combined = "\n".join(text for text in texts if text)
    for action_type, keywords in ACTION_TYPE_RULES[:3]:
        if any(_contains_keyword(combined, keyword) for keyword in keywords):
            return action_type

    if source_type == "event":
        return "event"
    if source_type in {"subsidy", "municipal_living"}:
        return "support"
    if source_type in {"proposal", "municipal_procurement"}:
        return "proposal"

    for action_type, keywords in ACTION_TYPE_RULES[3:]:
        if any(_contains_keyword(combined, keyword) for keyword in keywords):
            return action_type

    if source_type in {"prefecture_press", "municipal_press", "ecosystem_site"}:
        return "news"
    return "general"


def classify_competition_genre(*texts: str, source_type: str = "") -> str:
    if source_type not in {"proposal", "municipal_procurement"}:
        return ""

    combined = "\n".join(text for text in texts if text)
    for genre, keywords in COMPETITION_GENRE_RULES:
        if any(_contains_keyword(combined, keyword) for keyword in keywords):
            return genre
    return "その他"


def format_search_topics(topics: Iterable[str]) -> str:
    return ",".join(dict.fromkeys(topic for topic in topics if topic))


def webhook_env_name(prefix: str, action_type: str) -> str:
    normalized_prefix = normalize_text(prefix).upper().replace("-", "_").replace(" ", "_")
    suffix = ACTION_ENV_SUFFIXES.get(action_type, ACTION_ENV_SUFFIXES["general"])
    return f"{normalized_prefix}_{suffix}_WEBHOOK_URL"
