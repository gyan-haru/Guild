from __future__ import annotations

import argparse
import csv
import datetime as dt
import glob
import re
import sys
from collections import defaultdict
from pathlib import Path

DETAIL_FIELDNAMES = [
    "自治体",
    "案件年度",
    "更新日",
    "通知区分",
    "案件名",
    "案件シリーズ",
    "URL",
    "企業名",
    "企業集計名",
    "役割",
    "役割順",
    "得点",
    "匿名",
    "検索トピック",
    "取得元ファイル",
    "根拠",
]

COMPANY_SUMMARY_FIELDNAMES = [
    "企業集計名",
    "登場件数",
    "受託候補件数",
    "自治体数",
    "自治体一覧",
    "案件シリーズ数",
    "案件シリーズ一覧",
    "案件名一覧",
    "初回更新日",
    "最新更新日",
]

SERIES_SUMMARY_FIELDNAMES = [
    "自治体",
    "案件シリーズ",
    "件数",
    "案件年度一覧",
    "更新日一覧",
    "受託企業一覧",
    "参加企業一覧",
    "案件名一覧",
    "URL一覧",
]
TIMELINE_FIELDNAMES = [
    "自治体",
    "案件シリーズ",
    "案件年度一覧",
    "募集ページ件数",
    "結果ページ件数",
    "質問回答ページ件数",
    "受託企業一覧",
    "参加企業一覧",
    "募集ページURL一覧",
    "結果ページURL一覧",
    "質問回答ページURL一覧",
    "募集ページタイトル一覧",
    "結果ページタイトル一覧",
    "更新日一覧",
    "出典ファイル一覧",
]
WINNER_DETAIL_FIELDNAMES = DETAIL_FIELDNAMES
WINNER_COMPANY_SUMMARY_FIELDNAMES = COMPANY_SUMMARY_FIELDNAMES

ROLE_LABELS = (
    ("受託候補者名", "受託候補者"),
    ("受託候補者", "受託候補者"),
    ("契約の相手方", "契約相手方"),
    ("契約の相手先", "契約相手方"),
    ("契約の相手方となったものの名称", "契約相手方"),
    ("契約者名", "契約相手方"),
    ("契約相手方", "契約相手方"),
    ("契約候補者", "契約相手方"),
    ("契約者", "契約相手方"),
    ("委託先", "契約相手方"),
    ("委託候補者", "契約相手方"),
    ("委託事業者", "契約相手方"),
    ("委託業者", "契約相手方"),
    ("受託事業者", "受託候補者"),
    ("受託者", "契約相手方"),
    ("落札候補者", "落札候補者"),
    ("落札者", "落札者"),
    ("最優秀提案事業者", "最優秀者"),
    ("最優秀提案者", "最優秀者"),
    ("最優秀者", "最優秀者"),
    ("優秀者", "優秀者"),
    ("次点者", "次点者"),
    ("提案者", "提案者"),
)
ROLE_PATTERN = re.compile("|".join(re.escape(label) for label, _ in sorted(ROLE_LABELS, key=lambda item: len(item[0]), reverse=True)))
ROLE_LABEL_MAP = dict(ROLE_LABELS)
WINNER_ROLES = {"受託候補者", "契約相手方", "落札候補者", "落札者", "最優秀者"}
STRONG_CORPORATE_HINTS = (
    "株式会社",
    "有限会社",
    "合同会社",
    "一般社団法人",
    "一般財団法人",
    "公益社団法人",
    "公益財団法人",
    "社会福祉法人",
    "学校法人",
    "医療法人",
    "特定非営利活動法人",
    "NPO法人",
    "有限責任監査法人",
    "共同事業体",
    "共同企業体",
    "企業体",
)
WEAK_CORPORATE_HINTS = (
    "JV",
    "組合",
    "協会",
    "センター",
    "研究所",
    "工房",
    "商会",
    "大学",
)
GOVERNMENT_ORGANIZATION_HINTS = (
    "佐賀県",
    "県庁",
    "課",
    "局",
    "室",
    "係",
    "班",
    "学校",
    "事務所",
    "センター",
    "委員会",
)
COMPANY_SUFFIX_PATTERN = re.compile(
    r"^(.+?(?:株式会社|有限会社|合同会社|一般社団法人|一般財団法人|公益社団法人|公益財団法人|社会福祉法人|学校法人|医療法人|特定非営利活動法人|NPO法人|有限責任監査法人|監査法人|共同事業体|共同企業体|企業体))\s+.+$"
)
COMPANY_NAME_PATTERN = re.compile(
    r"("
    r"(?:株式会社|有限会社|合同会社|一般社団法人|一般財団法人|公益社団法人|公益財団法人|社会福祉法人|学校法人|医療法人|特定非営利活動法人|NPO法人|有限責任監査法人|監査法人)\s*[^\s:：、,()（）]{1,80}(?:\s+[^\s:：、,()（）]{1,80}){0,4}"
    r"|[^\s:：、,()（）]{1,80}(?:\s+[^\s:：、,()（）]{1,80}){0,4}(?:共同事業体|共同企業体|企業体|株式会社|有限会社|合同会社|監査法人)(?:\s+[^\s:：、,()（）]{1,80}){0,2}"
    r")"
)
PLACEHOLDER_COMPANY_PATTERN = re.compile(
    r"^[A-ZＡ-Ｚ]社$|^[A-ZＡ-Ｚ]$|^匿名.+$|^提案者\d+$|^[※＊*]?\s*共同企業体$|^株式会社[○〇]+$|^[○〇]{2,}(?:株式会社)?$"
)
STOP_TOKENS = (
    "審査委員",
    "このページに関するお問い合わせ先",
    "このページに関する お問い合わせは",
    "このページの担当にメールを送る",
    "お問い合わせ先",
    "前の記事へ",
    "次の記事へ",
    "ページID",
    "最終更新日",
    "更新日",
    "印刷ページ表示",
    "印刷",
)
COMPANY_STOP_TOKENS = (
    "落札金額",
    "契約金額",
    "入札結果",
    "開札結果",
    "評価項目",
    "評価基準",
    "添付ファイル",
    "添付PDF",
    "提出場所",
    "提出締切",
    "提出期限",
    "開札日時",
    "開札場所",
    "発注機関",
    "契約の締結",
    "履行期間",
    "契約期間",
    "契約金額",
    "予定価格",
    "代表者",
    "構成員",
    "提案の",
    "個人情報",
    "別紙",
    "仕様書",
    "質問回答",
)
NOISE_TOKENS = (
    "評価得点",
    "評価点数",
    "点満点",
    "審査結果",
    "結果を公表",
    "お問い合わせ",
    "委員",
)
PROJECT_NAME_PATTERNS = (
    re.compile(
        r"(?:業務名|件名)\s*[:：]?\s*(.+?)(?=\s+(?:主な業務内容|業務の目的|目的|業務内容|業務の内容|委託期間|業務期間|プロポーザル審査結果|審査結果|受託候補者(?:名)?|最優秀者|優秀者|このページ|お問い合わせ|前の記事へ|次の記事へ))"
    ),
)
RESULT_RELATED_KEYWORDS = (
    "審査結果",
    "選定結果",
    "受託候補者",
    "受託候補者名",
    "受託事業者",
    "受託者",
    "最優秀提案事業者",
    "最優秀提案者",
    "最優秀者",
    "契約の相手方",
    "契約の相手先",
    "契約相手方",
    "契約候補者",
    "委託先",
    "委託候補者",
    "委託事業者",
    "委託業者",
    "委託先決定",
    "委託先を決定",
    "委託先が決まり",
    "委託先の決定",
    "業者を決定",
    "契約を締結",
    "落札者",
    "落札候補者",
)
RESULT_TITLE_KEYWORDS = (
    "審査結果",
    "選定結果",
    "結果をお知らせ",
    "結果について",
    "結果を公開",
    "入札結果",
    "開札結果",
    "契約結果",
    "委託先決定",
    "委託先を決定",
    "委託先が決まり",
    "委託先の決定",
    "契約を締結",
)
RESULT_BODY_KEYWORDS = (
    "審査結果",
    "選定結果",
    "審査の結果",
    "審査会の結果",
    "結果となりました",
    "結果は下記のとおり",
    "結果は、下記のとおり",
    "結果、下記のとおり",
    "結果をお知らせ",
    "結果について",
    "契約結果",
    "入札結果",
    "開札結果",
    "下記のとおり契約しました",
    "契約を行ったところ、下記の結果",
    "契約の相手方",
    "契約の相手先",
    "契約相手方",
    "契約候補者",
    "契約者",
    "委託先",
    "委託候補者",
    "委託事業者",
    "委託業者",
    "委託先を決定",
    "委託先が決まり",
    "委託先の決定",
    "業者を決定",
    "契約を締結",
    "受託候補者",
    "受託事業者",
    "受託者",
    "最優秀提案事業者",
    "最優秀提案者",
    "最優秀者",
)
QUESTION_KEYWORDS = ("質問回答", "質問に対する回答", "質問への回答", "FAQ", "Q&A")
PROPOSAL_KEYWORDS = (
    "プロポーザル",
    "企画提案",
    "企画コンペ",
    "事業者募集",
    "受託事業者を募集",
    "受託する事業者を募集",
    "委託事業者を募集",
    "参加表明",
)
COMPETITION_PROPOSAL_KEYWORDS = (
    "プロポーザル",
    "公募型プロポーザル",
    "企画コンペ",
    "企画提案",
    "企画競争",
    "企画提案競技",
    "企画提案協議",
    "企画提案方式",
)
PROPOSAL_TITLE_HINTS = (
    "を実施します",
    "を実施いたします",
    "を行います",
    "を募集します",
    "説明会を実施しました",
)
PRESS_SOURCE_FILE_PATTERN = re.compile(r"^(?:press_|sagacity_press|saga_press)")
EXCLUDED_PROCUREMENT_TITLE_KEYWORDS = (
    "入札審査会を開催しました",
    "指名停止",
    "資格者名簿",
    "措置要領",
    "事務処理の手引き",
    "規約の変更",
    "参加資格事前審査登録申請の受付け",
    "補助金",
    "県有地",
)


def normalize_text(text: str) -> str:
    return " ".join(str(text or "").replace("\u3000", " ").split())


def infer_municipality_from_path(path: Path) -> str:
    stem = path.stem
    if stem == "saga_press" or stem == "saga_proposals":
        return "佐賀県"
    if stem == "sagacity_press" or stem == "sagacity_procurement":
        return "佐賀市"
    if stem.startswith("press_"):
        mapping = {
            "karatsu": "唐津市",
            "imari": "伊万里市",
            "takeo": "武雄市",
            "taku": "多久市",
            "tosu": "鳥栖市",
            "ogi": "小城市",
            "kashima": "鹿島市",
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
        return mapping.get(stem.replace("press_", ""), stem.replace("press_", ""))
    if stem.endswith("_procurement"):
        return infer_municipality_from_path(Path(stem.replace("_procurement", "_press.csv")))
    return ""


def parse_any_date(text: str) -> dt.date | None:
    normalized = normalize_text(text)
    if not normalized:
        return None

    match = re.search(r"令和(?:元|(\d+))年\s*(\d{1,2})月\s*(\d{1,2})日", normalized)
    if match:
        era_year_text, month_text, day_text = match.groups()
        year = 1 if "元年" in normalized else int(era_year_text or "1")
        return dt.date(2018 + year, int(month_text), int(day_text))

    match = re.search(r"平成(?:元|(\d+))年\s*(\d{1,2})月\s*(\d{1,2})日", normalized)
    if match:
        era_year_text, month_text, day_text = match.groups()
        year = 1 if "元年" in normalized else int(era_year_text or "1")
        return dt.date(1988 + year, int(month_text), int(day_text))

    match = re.search(r"(\d{4})(?:年|[./-])\s*(\d{1,2})(?:月|[./-])\s*(\d{1,2})日?", normalized)
    if match:
        year_text, month_text, day_text = match.groups()
        return dt.date(int(year_text), int(month_text), int(day_text))
    return None


def fiscal_year_from_date(value: dt.date | None) -> str:
    if value is None:
        return ""
    return str(value.year if value.month >= 4 else value.year - 1)


def extract_procurement_year(text: str, fallback_date: dt.date | None) -> str:
    normalized = normalize_text(text)
    match = re.search(r"令和(?:元|(\d+))年度", normalized)
    if match:
        year = 1 if "令和元年度" in normalized else int(match.group(1) or "1")
        return str(2018 + year)

    match = re.search(r"平成(?:元|(\d+))年度", normalized)
    if match:
        year = 1 if "平成元年度" in normalized else int(match.group(1) or "1")
        return str(1988 + year)

    match = re.search(r"(20\d{2})年度", normalized)
    if match:
        return match.group(1)

    return fiscal_year_from_date(fallback_date)


def is_placeholder_body(text: str) -> bool:
    normalized = normalize_text(text)
    if not normalized:
        return True
    return normalized in {"PR TIMES 記事", "本文省略（詳細はURLからご確認ください）"}


def is_proposal_related_record(title: str, text: str, row: dict, source_name: str) -> bool:
    haystack = normalize_text(f"{title} {text}")
    if any(keyword in normalize_text(title) for keyword in EXCLUDED_PROCUREMENT_TITLE_KEYWORDS):
        return False
    if row.get("topics") and "コンペ・プロポーザル" in str(row.get("topics")):
        return True
    if row.get("トピック") and "コンペ・プロポーザル" in str(row.get("トピック")):
        return True
    if row.get("is_proposal_related") == "1":
        return True
    if source_name.endswith("_procurement.csv") or source_name == "saga_proposals.csv":
        return True
    return any(keyword in haystack for keyword in PROPOSAL_KEYWORDS + RESULT_RELATED_KEYWORDS + QUESTION_KEYWORDS)


def classify_procurement_stage(notification: str, title: str, text: str) -> str:
    normalized_title = normalize_text(title)
    normalized_body = normalize_text(text)
    haystack = normalize_text(f"{normalized_title} {normalized_body}")
    normalized_notification = normalize_text(notification).lower()
    looks_like_notice_title = any(hint in normalized_title for hint in PROPOSAL_TITLE_HINTS)
    looks_like_bid_notice = "入札" in normalized_title and not any(
        keyword in normalized_title for keyword in RESULT_TITLE_KEYWORDS
    )

    if any(keyword in normalized_title for keyword in RESULT_TITLE_KEYWORDS):
        return "result"
    if any(keyword in normalized_title for keyword in QUESTION_KEYWORDS) or normalized_notification == "question_answer":
        return "question_answer"
    if looks_like_notice_title or looks_like_bid_notice:
        return "proposal"
    if any(keyword in normalized_body for keyword in RESULT_BODY_KEYWORDS):
        return "result"
    if (
        normalized_notification == "proposal"
        or any(keyword in normalized_title for keyword in PROPOSAL_KEYWORDS)
    ):
        return "proposal"
    if any(keyword in normalized_body for keyword in QUESTION_KEYWORDS):
        return "question_answer"
    if any(keyword in haystack for keyword in RESULT_BODY_KEYWORDS):
        return "result"
    if any(keyword in normalized_body for keyword in PROPOSAL_KEYWORDS):
        return "proposal"
    if normalized_notification == "result":
        return "result"
    return ""


def extract_project_name(title: str, body: str) -> str:
    fallback_name = normalize_series_name(title)
    normalized_body = normalize_text(body)
    for pattern in PROJECT_NAME_PATTERNS:
        match = pattern.search(normalized_body)
        if match:
            candidate = normalize_text(match.group(1))
            candidate = re.sub(r"\s+[1-9１-９][.．]?$", "", candidate).strip()
            if fallback_name and len(candidate) > 80 and len(fallback_name) < len(candidate):
                return fallback_name
            return candidate
    return fallback_name or normalize_text(title)


def normalize_series_name(name: str) -> str:
    normalized = normalize_text(name)
    while normalized.startswith("【") and "】" in normalized:
        normalized = normalized.split("】", 1)[1].strip()

    replacements = (
        "（公募型プロポーザル）",
        "(公募型プロポーザル)",
        "（プロポーザル）",
        "(プロポーザル)",
        "（企画コンペ）",
        "(企画コンペ)",
        "公募型プロポーザル方式",
        "公募型プロポーザル",
        "プロポーザル方式",
    )
    for pattern in replacements:
        normalized = normalized.replace(pattern, " ")

    suffixes = (
        "に係るプロポーザルの選定結果について",
        "に係るプロポーザルの選定結果",
        "に係る公募型プロポーザルの審査結果について",
        "に関する公募型プロポーザルの審査結果について",
        "に係るプロポーザルの審査結果について",
        "に関するプロポーザルの審査結果について",
        "に係るプロポーザル審査結果をお知らせします",
        "に係る企画コンペの審査結果をお知らせします",
        "に係る企画コンペ審査結果をお知らせします",
        "に係る企画競争の結果をお知らせします",
        "に係る企画提案競技の審査結果をお知らせします",
        "に係る の最優秀提案事業者を決定しました",
        "に係る最優秀提案事業者を決定しました",
        "に係るプロポーザルについて",
        "に係るプロポーザル",
        "の選定結果について",
        "の選定結果",
        "選定結果について",
        "選定結果",
        "の審査結果について",
        "審査結果について",
        "審査結果",
        "の結果をお知らせします",
        "結果をお知らせします",
        "委託プロポーザルを行います",
        "プロポーザルを行います",
        "に関する企画提案を募集します",
        "企画提案を募集します",
        "を募集します",
        "について",
    )
    changed = True
    while changed:
        changed = False
        for suffix in suffixes:
            if normalized.endswith(suffix):
                normalized = normalized[: -len(suffix)].strip()
                changed = True
    if normalized.endswith("に係る"):
        normalized = normalized[: -len("に係る")].strip()
    if normalized.endswith("業務委託"):
        normalized = normalized[: -len("委託")].strip()
    return normalize_text(normalized).strip(" ・()（）")


def truncate_at_stop_token(text: str) -> str:
    end = len(text)
    for token in STOP_TOKENS:
        position = text.find(token)
        if position != -1:
            end = min(end, position)
    return normalize_text(text[:end]).strip("：:、, ")


def clean_company_name(name: str) -> str:
    cleaned = truncate_at_stop_token(name)
    for token in COMPANY_STOP_TOKENS:
        position = cleaned.find(token)
        if position != -1:
            cleaned = cleaned[:position]
    cleaned = cleaned.strip()
    cleaned = re.sub(r"\s+[0-9０-９]+[.．]?\s*(?:提案の|提案|評価|問い合わせ|問い合せ|問い合わ?せ|添付|入札|業務|契約).*$", "", cleaned)
    cleaned = re.sub(r"^(?:備考|商号・名称|商号又は名称|名称)\s+", "", cleaned)
    cleaned = re.sub(r"^(株式会社|有限会社|合同会社|一般社団法人|一般財団法人|公益社団法人|公益財団法人|社会福祉法人|学校法人|医療法人|特定非営利活動法人|NPO法人|有限責任監査法人|監査法人)\s+", r"\1", cleaned)
    cleaned = re.sub(r"\s+[0-9０-９]+[.．]?\s*$", "", cleaned)
    cleaned = re.sub(r"\s+契約の$", "", cleaned)
    cleaned = re.sub(r"\s+共同(?:事業体.*)?$", "", cleaned)
    cleaned = re.sub(
        r"^(.+(?:株式会社|有限会社|合同会社|一般社団法人|一般財団法人|公益社団法人|公益財団法人|社会福祉法人|学校法人|医療法人|特定非営利活動法人|NPO法人|有限責任監査法人|監査法人))\s+[一-龥ぁ-んァ-ヶ]{1,4}\s+[一-龥ぁ-んァ-ヶ]{1,4}$",
        r"\1",
        cleaned,
    )
    cleaned = re.sub(r"\s+[0-9０-９]+$", "", cleaned)
    cleaned = re.sub(r"\s+\d[\d,\.]*点$", "", cleaned)
    return normalize_text(cleaned).strip("：:、, ")


def is_placeholder_company(name: str) -> bool:
    normalized = normalize_text(name)
    if "…" in normalized or "..." in normalized:
        return True
    return bool(PLACEHOLDER_COMPANY_PATTERN.fullmatch(normalized))


def looks_like_company_name(name: str) -> bool:
    normalized = normalize_text(name)
    if not normalized:
        return False
    if any(token in normalized for token in NOISE_TOKENS):
        return False
    if is_placeholder_company(normalized):
        return True
    if len(normalized) > 120:
        return False
    if any(hint in normalized for hint in STRONG_CORPORATE_HINTS):
        return True
    if len(normalized) <= 40 and "JV" in normalized:
        return True
    if any(token in normalized for token in GOVERNMENT_ORGANIZATION_HINTS):
        return False
    if len(normalized) <= 30 and any(hint in normalized for hint in WEAK_CORPORATE_HINTS):
        return True
    return len(normalized) <= 24 and normalized.endswith(("社", "店", "所"))


def extract_company_name_candidates(segment: str) -> list[str]:
    candidates = []
    seen = set()
    for match in COMPANY_NAME_PATTERN.finditer(normalize_text(segment)):
        candidate = clean_company_name(match.group(1))
        if not candidate or candidate in seen:
            continue
        if not looks_like_company_name(candidate):
            continue
        seen.add(candidate)
        candidates.append(candidate)
    return candidates


def normalize_company_group_name(name: str) -> str:
    cleaned = clean_company_name(name)
    duplicate_corporate_match = re.match(
        r"^(株式会社|有限会社|合同会社|一般社団法人|一般財団法人|公益社団法人|公益財団法人|社会福祉法人|学校法人|医療法人|特定非営利活動法人|NPO法人|有限責任監査法人|監査法人)(.+)(株式会社|有限会社|合同会社|一般社団法人|一般財団法人|公益社団法人|公益財団法人|社会福祉法人|学校法人|医療法人|特定非営利活動法人|NPO法人|有限責任監査法人|監査法人)$",
        cleaned,
    )
    if duplicate_corporate_match and duplicate_corporate_match.group(1) == duplicate_corporate_match.group(3):
        cleaned = f"{duplicate_corporate_match.group(1)}{duplicate_corporate_match.group(2)}"
    if "共同事業体" in cleaned or "共同企業体" in cleaned or "企業体" in cleaned:
        return cleaned
    match = COMPANY_SUFFIX_PATTERN.match(cleaned)
    if match:
        return normalize_text(match.group(1))
    return cleaned


def is_competition_proposal_record(row: dict) -> bool:
    haystack = normalize_text(
        f"{row.get('タイトル', '')} {row.get('案件名', '')} {row.get('案件シリーズ', '')} {row.get('本文', '')}"
    )
    return any(keyword in haystack for keyword in COMPETITION_PROPOSAL_KEYWORDS)


def build_winner_rows(detail_rows: list[dict]) -> list[dict]:
    return [
        row
        for row in detail_rows
        if row.get("匿名") != "1" and row.get("役割") in WINNER_ROLES
    ]


def parse_company_score_pairs(segment: str) -> list[tuple[str, str]]:
    remaining = normalize_text(segment)
    pairs: list[tuple[str, str]] = []
    pattern = re.compile(r"(.+?)\s+(\d[\d,\.]*)点(?:\s+|$)")
    while remaining:
        match = pattern.match(remaining)
        if not match:
            break
        company_name = clean_company_name(match.group(1))
        if company_name:
            pairs.append((company_name, match.group(2)))
        remaining = remaining[match.end() :].lstrip()
    return pairs


def parse_bid_result_pairs(segment: str) -> list[str]:
    normalized = normalize_text(segment)
    if not normalized or "決定" not in normalized:
        return []

    winners: list[str] = []
    seen = set()
    patterns = (
        re.compile(r"([^\s:：、,()（）]{1,80}(?:株式会社|有限会社|合同会社|共同企業体|企業体|組合|協会|研究所|センター|工房|監査法人))\s+[^\n]{0,80}?[◎○]決定"),
        re.compile(r"((?:株式会社|有限会社|合同会社|一般社団法人|一般財団法人|公益社団法人|公益財団法人|社会福祉法人|学校法人|医療法人|特定非営利活動法人|NPO法人|有限責任監査法人|監査法人)\s*[^\s:：、,()（）]{1,80})\s+[^\n]{0,80}?[◎○]決定"),
    )
    for pattern in patterns:
        for match in pattern.finditer(normalized):
            company_name = clean_company_name(match.group(1))
            if not looks_like_company_name(company_name) or company_name in seen:
                continue
            seen.add(company_name)
            winners.append(company_name)
    return winners


def parse_single_bidder_table(text: str) -> list[str]:
    if "入札者の商号又は名称" not in text and "商号又は名称" not in text:
        return []

    bidders: list[str] = []
    seen = set()
    for raw_line in str(text or "").splitlines():
        line = normalize_text(raw_line)
        if not line or "¥" not in line:
            continue
        candidate_segment = normalize_text(line.split("¥", 1)[0])
        if not candidate_segment:
            continue
        company_candidates = extract_company_name_candidates(candidate_segment)
        if company_candidates:
            for company_name in company_candidates:
                if company_name in seen:
                    continue
                seen.add(company_name)
                bidders.append(company_name)
            continue
        company_name = clean_company_name(candidate_segment)
        if looks_like_company_name(company_name) and company_name not in seen:
            seen.add(company_name)
            bidders.append(company_name)

    return bidders if len(bidders) == 1 else []


def extract_result_company_mentions(text: str) -> list[dict]:
    normalized = normalize_text(text)
    matches = list(ROLE_PATTERN.finditer(normalized))
    mentions: list[dict] = []
    seen = set()

    for index, match in enumerate(matches):
        label = match.group(0)
        role = ROLE_LABEL_MAP[label]
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(normalized)
        segment = truncate_at_stop_token(normalized[start:end])
        if not segment:
            continue

        score_pairs = parse_company_score_pairs(segment)
        if score_pairs:
            for role_index, (company_name, score_text) in enumerate(score_pairs, start=1):
                if not looks_like_company_name(company_name):
                    continue
                dedupe_key = (role, company_name, score_text)
                if dedupe_key in seen:
                    continue
                seen.add(dedupe_key)
                mentions.append(
                    {
                        "role": role,
                        "role_index": role_index,
                        "company_name": company_name,
                        "company_group_name": normalize_company_group_name(company_name),
                        "score": score_text,
                        "is_placeholder": is_placeholder_company(company_name),
                        "evidence": f"{label} {company_name} {score_text}点",
                    }
                )
            continue

        company_candidates = extract_company_name_candidates(segment)
        if company_candidates:
            for role_index, company_name in enumerate(company_candidates, start=1):
                dedupe_key = (role, company_name, "")
                if dedupe_key in seen:
                    continue
                seen.add(dedupe_key)
                mentions.append(
                    {
                        "role": role,
                        "role_index": role_index,
                        "company_name": company_name,
                        "company_group_name": normalize_company_group_name(company_name),
                        "score": "",
                        "is_placeholder": is_placeholder_company(company_name),
                        "evidence": f"{label} {company_name}",
                    }
                )
            continue

        company_name = clean_company_name(segment)
        if not looks_like_company_name(company_name):
            continue
        dedupe_key = (role, company_name, "")
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        mentions.append(
            {
                "role": role,
                "role_index": 1,
                "company_name": company_name,
                "company_group_name": normalize_company_group_name(company_name),
                "score": "",
                "is_placeholder": is_placeholder_company(company_name),
                "evidence": f"{label} {company_name}",
            }
        )

    if not mentions:
        for role_index, company_name in enumerate(parse_bid_result_pairs(text), start=1):
            dedupe_key = ("落札者", company_name, "")
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            mentions.append(
                {
                    "role": "落札者",
                    "role_index": role_index,
                    "company_name": company_name,
                    "company_group_name": normalize_company_group_name(company_name),
                    "score": "",
                    "is_placeholder": is_placeholder_company(company_name),
                    "evidence": f"決定 {company_name}",
                }
            )

    if not mentions:
        for role_index, company_name in enumerate(parse_single_bidder_table(text), start=1):
            dedupe_key = ("落札者", company_name, "")
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            mentions.append(
                {
                    "role": "落札者",
                    "role_index": role_index,
                    "company_name": company_name,
                    "company_group_name": normalize_company_group_name(company_name),
                    "score": "",
                    "is_placeholder": is_placeholder_company(company_name),
                    "evidence": f"入札結果表 {company_name}",
                }
            )

    return mentions


def normalize_source_rows(path: Path) -> list[dict]:
    source_name = path.name
    municipality = infer_municipality_from_path(path)
    rows = read_procurement_csv(path)
    normalized_rows: list[dict] = []

    for row in rows:
        title = row.get("タイトル") or row.get("title") or ""
        url = row.get("URL") or row.get("url") or ""
        body = row.get("本文") or row.get("body") or ""
        summary = row.get("要約") or row.get("summary") or row.get("contact") or ""
        search_topics = row.get("検索トピック") or row.get("search_topics") or row.get("topics") or ""
        notification = row.get("通知区分") or row.get("action_type") or ""
        update_text = row.get("更新日") or row.get("update_date") or row.get("publish_date") or row.get("取得日時") or ""
        update_date = parse_any_date(update_text)
        combined_text = normalize_text(f"{body} {summary}")

        if not is_proposal_related_record(title, combined_text, row, source_name):
            continue

        stage = classify_procurement_stage(notification, title, combined_text)
        if not stage:
            continue

        project_name = extract_project_name(title, combined_text)
        series_name = normalize_series_name(project_name)
        normalized_rows.append(
            {
                "自治体": row.get("自治体") or municipality,
                "案件年度": extract_procurement_year(f"{title} {combined_text}", update_date),
                "更新日": update_date.isoformat() if update_date else "",
                "通知区分": notification,
                "判定ステージ": stage,
                "案件名": project_name,
                "案件シリーズ": series_name,
                "URL": url,
                "本文": combined_text,
                "検索トピック": search_topics,
                "取得元ファイル": source_name,
                "本文省略": "1" if is_placeholder_body(body) else "0",
                "タイトル": normalize_text(title),
            }
        )
    return normalized_rows


def build_procurement_result_rows(records: list[dict]) -> list[dict]:
    detail_rows: list[dict] = []
    for row in records:
        if row.get("判定ステージ") != "result":
            continue
        body = row.get("本文", "")
        if not body:
            continue

        for mention in extract_result_company_mentions(body):
            detail_rows.append(
                {
                    "自治体": row.get("自治体", ""),
                    "案件年度": row.get("案件年度", ""),
                    "更新日": row.get("更新日", ""),
                    "通知区分": row.get("通知区分", ""),
                    "案件名": row.get("案件名", ""),
                    "案件シリーズ": row.get("案件シリーズ", ""),
                    "URL": row.get("URL", ""),
                    "企業名": mention["company_name"],
                    "企業集計名": mention["company_group_name"],
                    "役割": mention["role"],
                    "役割順": str(mention["role_index"]),
                    "得点": mention["score"],
                    "匿名": "1" if mention["is_placeholder"] else "0",
                    "検索トピック": row.get("検索トピック", ""),
                    "取得元ファイル": row.get("取得元ファイル", ""),
                    "根拠": mention["evidence"],
                }
            )
    return detail_rows


def build_company_summary_rows(detail_rows: list[dict]) -> list[dict]:
    grouped: dict[str, list[dict]] = defaultdict(list)
    for row in detail_rows:
        if row.get("匿名") == "1":
            continue
        grouped[row["企業集計名"]].append(row)

    summary_rows = []
    for company_name, items in grouped.items():
        municipalities = sorted({item["自治体"] for item in items if item.get("自治体")})
        series_names = sorted({item["案件シリーズ"] for item in items if item.get("案件シリーズ")})
        project_names = sorted({item["案件名"] for item in items if item.get("案件名")})
        update_dates = sorted(item["更新日"] for item in items if item.get("更新日"))
        award_count = sum(1 for item in items if item["役割"] in WINNER_ROLES)
        summary_rows.append(
            {
                "企業集計名": company_name,
                "登場件数": str(len(items)),
                "受託候補件数": str(award_count),
                "自治体数": str(len(municipalities)),
                "自治体一覧": " / ".join(municipalities),
                "案件シリーズ数": str(len(series_names)),
                "案件シリーズ一覧": " / ".join(series_names[:20]),
                "案件名一覧": " / ".join(project_names[:20]),
                "初回更新日": update_dates[0] if update_dates else "",
                "最新更新日": update_dates[-1] if update_dates else "",
            }
        )

    return sorted(
        summary_rows,
        key=lambda item: (
            -int(item["受託候補件数"]),
            -int(item["登場件数"]),
            item["企業集計名"],
        ),
    )


def build_series_summary_rows(detail_rows: list[dict]) -> list[dict]:
    grouped: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for row in detail_rows:
        grouped[(row.get("自治体", ""), row.get("案件シリーズ", ""))].append(row)

    summary_rows = []
    for (municipality, series_name), items in grouped.items():
        years = sorted({item["案件年度"] for item in items if item.get("案件年度")})
        update_dates = sorted({item["更新日"] for item in items if item.get("更新日")})
        winner_companies = sorted(
            {
                item["企業集計名"]
                for item in items
                if item["役割"] in WINNER_ROLES and item.get("匿名") != "1"
            }
        )
        participant_companies = sorted(
            {item["企業集計名"] for item in items if item.get("匿名") != "1"}
        )
        project_names = sorted({item["案件名"] for item in items if item.get("案件名")})
        urls = sorted({item["URL"] for item in items if item.get("URL")})
        summary_rows.append(
            {
                "自治体": municipality,
                "案件シリーズ": series_name,
                "件数": str(len({item["URL"] or item["案件名"] for item in items})),
                "案件年度一覧": " / ".join(years),
                "更新日一覧": " / ".join(update_dates[:20]),
                "受託企業一覧": " / ".join(winner_companies[:20]),
                "参加企業一覧": " / ".join(participant_companies[:20]),
                "案件名一覧": " / ".join(project_names[:20]),
                "URL一覧": " / ".join(urls[:20]),
            }
        )

    return sorted(
        summary_rows,
        key=lambda item: (
            item["自治体"],
            -int(item["件数"]),
            item["案件シリーズ"],
        ),
    )


def build_timeline_rows(records: list[dict], detail_rows: list[dict]) -> list[dict]:
    winners_by_series: dict[tuple[str, str], set[str]] = defaultdict(set)
    participants_by_series: dict[tuple[str, str], set[str]] = defaultdict(set)
    for row in detail_rows:
        key = (row.get("自治体", ""), row.get("案件シリーズ", ""))
        if row.get("匿名") != "1":
            participants_by_series[key].add(row["企業集計名"])
            if row.get("役割") in WINNER_ROLES:
                winners_by_series[key].add(row["企業集計名"])

    grouped: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for row in records:
        grouped[(row.get("自治体", ""), row.get("案件シリーズ", ""))].append(row)

    timeline_rows = []
    for (municipality, series_name), items in grouped.items():
        years = sorted({item["案件年度"] for item in items if item.get("案件年度")})
        update_dates = sorted({item["更新日"] for item in items if item.get("更新日")})
        source_files = sorted({item["取得元ファイル"] for item in items if item.get("取得元ファイル")})
        proposal_items = [item for item in items if item.get("判定ステージ") == "proposal"]
        result_items = [item for item in items if item.get("判定ステージ") == "result"]
        qa_items = [item for item in items if item.get("判定ステージ") == "question_answer"]
        key = (municipality, series_name)
        timeline_rows.append(
            {
                "自治体": municipality,
                "案件シリーズ": series_name,
                "案件年度一覧": " / ".join(years),
                "募集ページ件数": str(len({item["URL"] or item["タイトル"] for item in proposal_items})),
                "結果ページ件数": str(len({item["URL"] or item["タイトル"] for item in result_items})),
                "質問回答ページ件数": str(len({item["URL"] or item["タイトル"] for item in qa_items})),
                "受託企業一覧": " / ".join(sorted(winners_by_series.get(key, set()))[:20]),
                "参加企業一覧": " / ".join(sorted(participants_by_series.get(key, set()))[:20]),
                "募集ページURL一覧": " / ".join(sorted({item["URL"] for item in proposal_items if item.get("URL")})[:20]),
                "結果ページURL一覧": " / ".join(sorted({item["URL"] for item in result_items if item.get("URL")})[:20]),
                "質問回答ページURL一覧": " / ".join(sorted({item["URL"] for item in qa_items if item.get("URL")})[:20]),
                "募集ページタイトル一覧": " / ".join(sorted({item["タイトル"] for item in proposal_items if item.get("タイトル")})[:20]),
                "結果ページタイトル一覧": " / ".join(sorted({item["タイトル"] for item in result_items if item.get("タイトル")})[:20]),
                "更新日一覧": " / ".join(update_dates[:20]),
                "出典ファイル一覧": " / ".join(source_files[:20]),
            }
        )

    return sorted(
        timeline_rows,
        key=lambda item: (
            item["自治体"],
            -int(item["結果ページ件数"]),
            -int(item["募集ページ件数"]),
            item["案件シリーズ"],
        ),
    )


def build_report_markdown(
    detail_rows: list[dict],
    company_summary_rows: list[dict],
    series_summary_rows: list[dict],
    timeline_rows: list[dict],
) -> str:
    extracted_pages = len({row["URL"] or row["案件名"] for row in detail_rows})
    named_rows = [row for row in detail_rows if row.get("匿名") != "1"]
    winner_rows = build_winner_rows(detail_rows)
    multi_municipality_companies = [
        row for row in company_summary_rows if int(row["自治体数"]) >= 2
    ][:10]
    recurring_series = [row for row in series_summary_rows if int(row["件数"]) >= 2][:10]
    linked_timelines = [
        row
        for row in timeline_rows
        if int(row["募集ページ件数"]) >= 1 and int(row["結果ページ件数"]) >= 1
    ][:10]

    lines = [
        "# 調達結果 企業分析レポート",
        "",
        f"- 抽出した結果ページ数: {extracted_pages}",
        f"- 抽出した企業登場行数: {len(detail_rows)}",
        f"- 実名受託先行数: {len(winner_rows)}",
        f"- 実名企業の登場行数: {len(named_rows)}",
        f"- 実名企業数: {len(company_summary_rows)}",
        f"- 募集と結果を接続できた案件シリーズ数: {sum(1 for row in timeline_rows if int(row['募集ページ件数']) >= 1 and int(row['結果ページ件数']) >= 1)}",
        "",
        "## 受託候補が多い企業",
        "",
    ]

    for row in company_summary_rows[:10]:
        lines.append(
            f"- {row['企業集計名']}: 受託候補 {row['受託候補件数']}件 / 登場 {row['登場件数']}件 / 自治体 {row['自治体一覧']}"
        )

    lines.extend(["", "## 複数自治体で登場する企業", ""])
    if multi_municipality_companies:
        for row in multi_municipality_companies:
            lines.append(
                f"- {row['企業集計名']}: {row['自治体一覧']} / 案件シリーズ {row['案件シリーズ数']}件"
            )
    else:
        lines.append("- 複数自治体での実名登場はまだ見つかっていません。")

    lines.extend(["", "## 例年追える案件シリーズ", ""])
    if recurring_series:
        for row in recurring_series:
            lines.append(
                f"- {row['自治体']} / {row['案件シリーズ']}: {row['案件年度一覧']} / 受託企業 {row['受託企業一覧']}"
            )
    else:
        lines.append("- 複数年比較できる案件シリーズはまだ十分に抽出できていません。")

    lines.extend(["", "## 募集ページと結果ページを接続できた案件", ""])
    if linked_timelines:
        for row in linked_timelines:
            lines.append(
                f"- {row['自治体']} / {row['案件シリーズ']}: 募集 {row['募集ページ件数']}件 / 結果 {row['結果ページ件数']}件 / 受託企業 {row['受託企業一覧']}"
            )
    else:
        lines.append("- 募集ページと結果ページを同時に持つ案件シリーズはまだ少ないです。")

    lines.append("")
    return "\n".join(lines)


def read_procurement_csv(path: Path) -> list[dict]:
    field_limit = sys.maxsize
    while True:
        try:
            csv.field_size_limit(field_limit)
            break
        except OverflowError:
            field_limit //= 10
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows({field: row.get(field, "") for field in fieldnames} for row in rows)


def apply_output_suffix(filename: str, suffix: str) -> str:
    if not suffix:
        return filename
    path = Path(filename)
    return f"{path.stem}{suffix}{path.suffix}"


def main() -> None:
    parser = argparse.ArgumentParser(description="調達結果から企業一覧と案件シリーズ分析を生成します。")
    parser.add_argument(
        "--input-glob",
        action="append",
        default=None,
        help="入力CSVのglobパターン。省略時は *_procurement.csv, saga_proposals.csv, press_*.csv, sagacity_press.csv, saga_press.csv を対象にします。",
    )
    parser.add_argument("--output-dir", default=".", help="出力先ディレクトリ")
    parser.add_argument("--fiscal-year", help="会計年度で絞り込みます。例: 2025")
    parser.add_argument(
        "--competition-only",
        action="store_true",
        help="プロポーザル、企画コンペ、企画提案競技などの競争提案案件だけに絞ります。",
    )
    args = parser.parse_args()

    default_globs = ["*_procurement.csv", "saga_proposals.csv", "press_*.csv", "sagacity_press.csv", "saga_press.csv"]
    input_globs = args.input_glob or default_globs
    seen_paths = set()
    input_paths: list[Path] = []
    for pattern in input_globs:
        for matched in sorted(glob.glob(pattern)):
            path = Path(matched)
            if path in seen_paths:
                continue
            seen_paths.add(path)
            input_paths.append(path)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    normalized_records: list[dict] = []
    for path in input_paths:
        normalized_records.extend(normalize_source_rows(path))

    if args.fiscal_year:
        fiscal_year = str(args.fiscal_year)
        normalized_records = [
            row for row in normalized_records if str(row.get("案件年度", "")) == fiscal_year
        ]
        output_suffix = f"_fy{fiscal_year}"
    else:
        fiscal_year = ""
        output_suffix = ""

    if args.competition_only:
        normalized_records = [row for row in normalized_records if is_competition_proposal_record(row)]
        output_suffix = f"{output_suffix}_competition" if output_suffix else "_competition"

    detail_rows = build_procurement_result_rows(normalized_records)
    winner_rows = build_winner_rows(detail_rows)
    company_summary_rows = build_company_summary_rows(detail_rows)
    winner_company_summary_rows = build_company_summary_rows(winner_rows)
    series_summary_rows = build_series_summary_rows(detail_rows)
    timeline_rows = build_timeline_rows(normalized_records, detail_rows)
    report_markdown = build_report_markdown(detail_rows, company_summary_rows, series_summary_rows, timeline_rows)

    detail_path = output_dir / apply_output_suffix("procurement_result_companies.csv", output_suffix)
    winner_path = output_dir / apply_output_suffix("procurement_winner_companies.csv", output_suffix)
    company_path = output_dir / apply_output_suffix("procurement_company_summary.csv", output_suffix)
    winner_company_path = output_dir / apply_output_suffix("procurement_winner_company_summary.csv", output_suffix)
    series_path = output_dir / apply_output_suffix("procurement_series_summary.csv", output_suffix)
    timeline_path = output_dir / apply_output_suffix("procurement_series_timeline.csv", output_suffix)
    report_path = output_dir / apply_output_suffix("procurement_company_report.md", output_suffix)

    write_csv(detail_path, DETAIL_FIELDNAMES, detail_rows)
    write_csv(winner_path, WINNER_DETAIL_FIELDNAMES, winner_rows)
    write_csv(company_path, COMPANY_SUMMARY_FIELDNAMES, company_summary_rows)
    write_csv(winner_company_path, WINNER_COMPANY_SUMMARY_FIELDNAMES, winner_company_summary_rows)
    write_csv(series_path, SERIES_SUMMARY_FIELDNAMES, series_summary_rows)
    write_csv(timeline_path, TIMELINE_FIELDNAMES, timeline_rows)
    report_path.write_text(report_markdown, encoding="utf-8")

    if fiscal_year:
        print(f"fiscal year filter: {fiscal_year}")
    if args.competition_only:
        print("competition/proposal filter: enabled")
    print(f"normalized procurement records: {len(normalized_records)}")
    print(f"result rows: {len(detail_rows)} -> {detail_path}")
    print(f"winner rows: {len(winner_rows)} -> {winner_path}")
    print(f"company summary rows: {len(company_summary_rows)} -> {company_path}")
    print(f"winner company summary rows: {len(winner_company_summary_rows)} -> {winner_company_path}")
    print(f"series summary rows: {len(series_summary_rows)} -> {series_path}")
    print(f"timeline rows: {len(timeline_rows)} -> {timeline_path}")
    print(f"report: {report_path}")


if __name__ == "__main__":
    main()
