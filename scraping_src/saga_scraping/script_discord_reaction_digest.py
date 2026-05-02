from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import sys
import time
import urllib.parse
from pathlib import Path
from typing import Iterable, Optional

import requests
from bs4 import BeautifulSoup

from saga_scraping.discord_reaction_bot_utils import (
    DEFAULT_TRACKED_EMOJIS,
    load_local_project_env,
    parse_emoji_csv,
    parse_optional_int,
    shorten_text,
)
from saga_scraping.saga_community_report import (
    discover_data_files,
    extract_deadline_metadata,
    is_opportunity,
    normalize_items,
    score_opportunity,
)
from saga_scraping.paths import PROJECT_ROOT


ROOT_DIR = PROJECT_ROOT
load_local_project_env(ROOT_DIR)

TRUE_ENV_VALUES = {"1", "true", "yes", "on"}
FALSE_ENV_VALUES = {"0", "false", "no", "off"}
AUTOMATION_CONTEXT_VALUES = {
    "automation",
    "automated",
    "schedule",
    "scheduled",
    "cron",
    "codex",
    "codex_automation",
    "codex-automation",
}


def normalize_env_value(raw_value: str | None) -> str:
    return (raw_value or "").strip().lower()


def env_flag_value(raw_value: str | None, *, default: bool = False) -> bool:
    normalized = normalize_env_value(raw_value)
    if not normalized:
        return default
    if normalized in TRUE_ENV_VALUES:
        return True
    if normalized in FALSE_ENV_VALUES:
        return False
    return default


def is_automation_run() -> bool:
    explicit_flag = os.getenv("SCRAPING_AUTOMATION_RUN")
    if explicit_flag is not None:
        return env_flag_value(explicit_flag, default=False)
    return normalize_env_value(os.getenv("SCRAPING_RUN_CONTEXT")) in AUTOMATION_CONTEXT_VALUES


def should_send_digest_notifications() -> bool:
    mode = normalize_env_value(os.getenv("DISCORD_REACTION_DIGEST_NOTIFY_MODE") or "automation")
    if mode in FALSE_ENV_VALUES or mode in {"disabled", "none", "never"}:
        return False
    if mode in TRUE_ENV_VALUES or mode in {"always", "all"}:
        return True
    if mode in {"automation", "automations", "schedule", "scheduled", "cron"}:
        return is_automation_run()
    if mode in {"manual", "interactive"}:
        return not is_automation_run()
    print(
        f"DISCORD_REACTION_DIGEST_NOTIFY_MODE が不正です: {mode}。automation として扱います。",
        file=sys.stderr,
    )
    return is_automation_run()


API_BASE_URL = "https://discord.com/api/v10"
GOOGLE_CALENDAR_API_BASE_URL = "https://www.googleapis.com/calendar/v3"
GOOGLE_CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar"
SUMMARY_CHANNEL_ID = parse_optional_int(os.getenv("DISCORD_DAILY_SUMMARY_CHANNEL_ID"))
BOT_TOKEN = (os.getenv("DISCORD_BOT_TOKEN") or "").strip()
SOURCE_CHANNEL_IDS = [
    channel_id
    for channel_id in (
        parse_optional_int(raw_id)
        for raw_id in (os.getenv("DISCORD_REACTION_SOURCE_CHANNEL_IDS") or "").split(",")
    )
    if channel_id
]
TRACKED_EMOJIS = parse_emoji_csv(os.getenv("DISCORD_REACTION_EMOJIS"), DEFAULT_TRACKED_EMOJIS)
LOOKBACK_DAYS = max(parse_optional_int(os.getenv("DISCORD_REACTION_LOOKBACK_DAYS"), 180) or 180, 1)
MAX_MESSAGES_PER_CHANNEL = max(
    parse_optional_int(os.getenv("DISCORD_REACTION_MAX_MESSAGES_PER_CHANNEL"), 400) or 400,
    1,
)
TOP_LIMIT = max(parse_optional_int(os.getenv("DISCORD_TOP_IDEA_LIMIT"), 10) or 10, 1)
DISCORD_SCHEDULE_ENABLED = (os.getenv("DISCORD_SCHEDULE_ENABLED") or "1").strip().lower() not in {
    "0",
    "false",
    "off",
    "no",
}
DISCORD_SCHEDULE_REPLACE_GOOGLE = (
    os.getenv("DISCORD_SCHEDULE_REPLACE_GOOGLE") or "0"
).strip().lower() not in {
    "0",
    "false",
    "off",
    "no",
}
SCHEDULE_CHANNEL_ID = parse_optional_int(os.getenv("DISCORD_SCHEDULE_CHANNEL_ID")) or SUMMARY_CHANNEL_ID
SCHEDULE_LIMIT = max(parse_optional_int(os.getenv("DISCORD_SCHEDULE_LIMIT"), TOP_LIMIT) or TOP_LIMIT, 1)
REMINDER_ROLE_IDS = {
    str(role_id)
    for role_id in (
        parse_optional_int(raw_id)
        for raw_id in (os.getenv("DISCORD_REACTION_REMINDER_ROLE_IDS") or "").split(",")
    )
    if role_id
}
SCHEDULE_ROLE_IDS = {
    str(role_id)
    for role_id in (
        parse_optional_int(raw_id)
        for raw_id in (os.getenv("DISCORD_SCHEDULE_ROLE_IDS") or "").split(",")
    )
    if role_id
}
if not SCHEDULE_ROLE_IDS:
    SCHEDULE_ROLE_IDS = set(REMINDER_ROLE_IDS)
CALENDAR_ROLE_IDS = {
    str(role_id)
    for role_id in (
        parse_optional_int(raw_id)
        for raw_id in (os.getenv("DISCORD_GOOGLE_CALENDAR_ROLE_IDS") or "").split(",")
    )
    if role_id
}
MENTION_USERS = (os.getenv("DISCORD_REACTION_REMINDER_MENTION_USERS") or "1").strip().lower() not in {
    "0",
    "false",
    "off",
    "no",
}
MAX_MENTION_USERS = max(parse_optional_int(os.getenv("DISCORD_REACTION_REMINDER_MAX_USERS"), 20) or 20, 1)
QUOTE_LENGTH = max(parse_optional_int(os.getenv("DISCORD_REACTION_QUOTE_LENGTH"), 280) or 280, 80)
CODEX_REVIEW_ENABLED = (os.getenv("DISCORD_CODEX_REVIEW_ENABLED") or "1").strip().lower() not in {
    "0",
    "false",
    "off",
    "no",
}
CODEX_REVIEW_CHANNEL_ID = parse_optional_int(os.getenv("DISCORD_CODEX_REVIEW_CHANNEL_ID")) or SCHEDULE_CHANNEL_ID
CODEX_REVIEW_ROLE_IDS = {
    str(role_id)
    for role_id in (
        parse_optional_int(raw_id)
        for raw_id in (os.getenv("DISCORD_CODEX_REVIEW_ROLE_IDS") or "").split(",")
    )
    if role_id
}
if not CODEX_REVIEW_ROLE_IDS:
    CODEX_REVIEW_ROLE_IDS = set(SCHEDULE_ROLE_IDS)
CODEX_REVIEW_MAX_ITEMS = max(parse_optional_int(os.getenv("DISCORD_CODEX_REVIEW_MAX_ITEMS"), 8) or 8, 1)
GOOGLE_CALENDAR_ENABLED = (os.getenv("GOOGLE_CALENDAR_ENABLED") or "1").strip().lower() not in {
    "0",
    "false",
    "off",
    "no",
}
GOOGLE_CALENDAR_ID = (os.getenv("GOOGLE_CALENDAR_ID") or "").strip()
GOOGLE_CALENDAR_TIMEZONE = (os.getenv("GOOGLE_CALENDAR_TIMEZONE") or "Asia/Tokyo").strip()
GOOGLE_CALENDAR_SERVICE_ACCOUNT_FILE = (os.getenv("GOOGLE_CALENDAR_SERVICE_ACCOUNT_FILE") or "").strip()
GOOGLE_CALENDAR_APPS_SCRIPT_URL = (os.getenv("GOOGLE_CALENDAR_APPS_SCRIPT_URL") or "").strip()
GOOGLE_CALENDAR_APPS_SCRIPT_SECRET = (os.getenv("GOOGLE_CALENDAR_APPS_SCRIPT_SECRET") or "").strip()
_GOOGLE_CALENDAR_SYNC_METHOD = (os.getenv("GOOGLE_CALENDAR_SYNC_METHOD") or "").strip().lower()
GOOGLE_CALENDAR_SYNC_METHOD = (
    _GOOGLE_CALENDAR_SYNC_METHOD
    or ("apps_script" if GOOGLE_CALENDAR_APPS_SCRIPT_URL else "service_account")
)
GOOGLE_CALENDAR_SYNC_STATE_PATH = (
    Path(os.getenv("GOOGLE_CALENDAR_SYNC_STATE_PATH") or "google_calendar_sync_state.json")
)
if not GOOGLE_CALENDAR_SYNC_STATE_PATH.is_absolute():
    GOOGLE_CALENDAR_SYNC_STATE_PATH = ROOT_DIR / GOOGLE_CALENDAR_SYNC_STATE_PATH
GOOGLE_CALENDAR_DEFAULT_DURATION_MINUTES = max(
    parse_optional_int(os.getenv("GOOGLE_CALENDAR_DEFAULT_DURATION_MINUTES"), 60) or 60,
    15,
)
GOOGLE_CALENDAR_MAX_MILESTONES_PER_KIND = max(
    parse_optional_int(os.getenv("GOOGLE_CALENDAR_MAX_MILESTONES_PER_KIND"), 3) or 3,
    1,
)
MESSAGE_URL_PATTERN = re.compile(r"https?://[^\s>]+")
ROLE_MENTION_PATTERN = re.compile(r"<@&\d+>")
TIME_COLON_PATTERN = re.compile(r"(?:(午前|午後)\s*)?(\d{1,2}):(\d{2})")
TIME_JP_PATTERN = re.compile(r"(?:(午前|午後)\s*)?(\d{1,2})時(?:\s*(\d{1,2})分?)?")
LOCATION_PATTERN = re.compile(
    r"(?:会場|場所|開催場所|実施場所|集合場所)[：:\s]+([^\n]+)"
)
BRIEFING_KEYWORDS = ("説明会", "現地説明会", "事前説明会")
PRESENTATION_KEYWORDS = ("プレゼンテーション", "ヒアリング", "審査", "評価会", "選定委員会")
QUESTION_KEYWORDS = ("質問締切", "質問書", "質問期限", "質問受付", "回答期限")


def proposal_helper_module():
    import saga_scraping.script as proposal_script

    return proposal_script


def normalize_lookup_url(url: str) -> str:
    normalized = (url or "").strip()
    if not normalized:
        return ""
    parsed = urllib.parse.urlsplit(normalized)
    path = parsed.path.rstrip("/") or "/"
    return urllib.parse.urlunsplit(
        (
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            path,
            parsed.query,
            "",
        )
    )


def extract_urls_from_text(text: str) -> list[str]:
    urls = []
    seen = set()
    for match in MESSAGE_URL_PATTERN.findall(text or ""):
        candidate = match.rstrip(").,>")
        normalized = normalize_lookup_url(candidate)
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        urls.append(normalized)
    return urls


def extract_message_text(message: dict) -> str:
    parts: list[str] = []
    content = (message.get("content") or "").strip()
    if content:
        parts.append(content)

    for embed in message.get("embeds") or []:
        for value in (
            embed.get("title"),
            embed.get("description"),
            (embed.get("author") or {}).get("name"),
            (embed.get("footer") or {}).get("text"),
        ):
            normalized = (value or "").strip()
            if normalized:
                parts.append(normalized)

        for field in embed.get("fields") or []:
            for value in (field.get("name"), field.get("value")):
                normalized = (value or "").strip()
                if normalized:
                    parts.append(normalized)

        embed_url = (embed.get("url") or "").strip()
        if embed_url:
            parts.append(f"URL: {embed_url}")

    for attachment in message.get("attachments") or []:
        attachment_url = (attachment.get("url") or "").strip()
        if attachment_url:
            parts.append(f"添付: {attachment_url}")

    lines: list[str] = []
    seen = set()
    for part in parts:
        for raw_line in str(part).splitlines():
            line = " ".join(raw_line.split()).strip()
            if not line or line in seen:
                continue
            seen.add(line)
            lines.append(line)
    return "\n".join(lines)


def extract_message_urls(message: dict) -> list[str]:
    urls = extract_urls_from_text(extract_message_text(message))
    for embed in message.get("embeds") or []:
        normalized = normalize_lookup_url((embed.get("url") or "").strip())
        if normalized and normalized not in urls:
            urls.append(normalized)
    for attachment in message.get("attachments") or []:
        normalized = normalize_lookup_url((attachment.get("url") or "").strip())
        if normalized and normalized not in urls:
            urls.append(normalized)
    return urls


def emoji_label(emoji_payload: dict) -> str:
    emoji_id = emoji_payload.get("id")
    emoji_name = (emoji_payload.get("name") or "").strip()
    if emoji_id:
        return f"{emoji_name}:{emoji_id}"
    return emoji_name


def parse_discord_timestamp(raw_value: str) -> dt.datetime:
    return dt.datetime.fromisoformat(raw_value.replace("Z", "+00:00"))


def jump_url_for_message(guild_id: Optional[int], channel_id: int, message_id: int) -> str:
    guild_label = guild_id if guild_id is not None else "@me"
    return f"https://discord.com/channels/{guild_label}/{channel_id}/{message_id}"


def summarize_reactions(message: dict, tracked_emojis: Iterable[str]) -> tuple[list[dict], int]:
    tracked = set(tracked_emojis)
    summary = []
    total = 0
    for reaction in message.get("reactions") or []:
        label = emoji_label(reaction.get("emoji") or {})
        if tracked and label not in tracked:
            continue
        count = int(reaction.get("count") or 0)
        if count <= 0:
            continue
        summary.append({"emoji": label, "count": count})
        total += count
    return summary, total


def derive_message_title(content: str) -> str:
    text = (content or "").strip()
    if not text:
        return "無題の通知"

    bracket_titles = re.findall(r"【([^】]+)】", text)
    if bracket_titles:
        candidate = bracket_titles[-1].strip()
        if candidate and "/" not in candidate:
            return shorten_text(candidate, limit=90)

    for line in text.splitlines():
        normalized = line.strip(" ・-\t")
        if not normalized:
            continue
        if normalized.startswith(("URL:", "検索トピック:", "要約:", "通知区分:", "詳細")):
            continue
        if normalized.startswith("【") and normalized.endswith("】"):
            continue
        return shorten_text(normalized, limit=90)

    return shorten_text(" ".join(text.split()), limit=90)


def deadline_label(deadline_date: Optional[dt.date], today: dt.date) -> str:
    if deadline_date is None:
        return "締切不明"
    days_left = (deadline_date - today).days
    if days_left == 0:
        return f"{deadline_date.isoformat()} (今日)"
    if days_left > 0:
        return f"{deadline_date.isoformat()} (あと{days_left}日)"
    return f"{deadline_date.isoformat()} (期限超過)"


def quote_message_content(content: str, max_chars: int) -> str:
    lines = []
    used_chars = 0

    for raw_line in (content or "").splitlines():
        line = " ".join(raw_line.split()).strip()
        if not line:
            continue

        available = max_chars - used_chars
        if available <= 4:
            break

        if len(line) > available:
            line = line[: available - 3].rstrip() + "..."

        lines.append(f"> {line}")
        used_chars += len(line) + 1
        if used_chars >= max_chars:
            break
        if len(lines) >= 6:
            break

    return "\n".join(lines)


def supporter_has_any_role(supporter: dict, role_ids: set[str]) -> bool:
    if not role_ids:
        return True
    supporter_roles = {str(role_id) for role_id in supporter.get("role_ids", [])}
    return bool(supporter_roles & role_ids)


def build_user_mentions(
    supporters: list[dict],
    *,
    role_ids: set[str],
    max_users: int,
    enabled: bool,
) -> tuple[str, list[str], int]:
    unique_ids = []
    seen = set()
    for supporter in supporters:
        if not supporter_has_any_role(supporter, role_ids):
            continue
        normalized = str(supporter.get("id") or "").strip()
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        unique_ids.append(normalized)

    if not enabled or not unique_ids:
        return "", [], 0

    mention_ids = unique_ids[:max_users]
    extra_count = max(0, len(unique_ids) - len(mention_ids))
    mention_text = " ".join(f"<@{user_id}>" for user_id in mention_ids)
    if extra_count > 0:
        mention_text = f"{mention_text} ほか{extra_count}名"
    return mention_text, mention_ids, extra_count


def build_role_mentions(role_ids: set[str], *, enabled: bool) -> tuple[str, list[str]]:
    normalized_role_ids = sorted(
        {
            str(role_id).strip()
            for role_id in role_ids
            if str(role_id).strip()
        }
    )
    if not enabled or not normalized_role_ids:
        return "", []
    return " ".join(f"<@&{role_id}>" for role_id in normalized_role_ids), normalized_role_ids


def build_role_mention_fallback_content(content: str) -> str:
    updated = re.sub(
        r"通知先ロール:\s*(?:<@&\d+>\s*)+",
        "通知先ロール: (Botにロールメンション権限がないため省略)",
        content,
        count=1,
    )
    return ROLE_MENTION_PATTERN.sub("", updated)


def build_calendar_supporters(supporters: list[dict], role_ids: set[str]) -> list[dict]:
    if not role_ids:
        return []
    return [supporter for supporter in supporters if supporter_has_any_role(supporter, role_ids)]


def build_digest_payloads(candidates: list[dict], *, report_date: dt.date, top_limit: int) -> list[dict]:
    selected = candidates[:top_limit]
    header = {
        "content": (
            f"【コンペ反応リマインド】 {report_date.isoformat()}\n"
            f"リアクション済みでまだ追える案件 {len(selected)}件"
        ),
        "allowed_mentions": {"parse": []},
    }
    if not selected:
        header["content"] += "\n本日の対象はありません。"
        return [header]

    payloads = [header]
    for index, candidate in enumerate(selected, start=1):
        meta = []
        if candidate.get("region"):
            meta.append(str(candidate["region"]))
        if candidate.get("source_label"):
            meta.append(str(candidate["source_label"]))
        if candidate.get("deadline_text"):
            label = candidate.get("deadline_kind") or "締切"
            meta.append(f"{label} {candidate['deadline_text']}")

        role_mention_text, reminder_role_ids = build_role_mentions(
            REMINDER_ROLE_IDS,
            enabled=MENTION_USERS,
        )
        if role_mention_text:
            reminder_line = f"通知先ロール: {role_mention_text}"
            allowed_mentions = {"roles": reminder_role_ids, "parse": []}
        else:
            mention_text, mention_ids, _ = build_user_mentions(
                candidate.get("supporters", []),
                role_ids=set(),
                max_users=MAX_MENTION_USERS,
                enabled=MENTION_USERS,
            )
            reminder_line = f"リマインド対象: {mention_text}" if mention_text else ""
            allowed_mentions = {"users": mention_ids, "parse": []} if mention_ids else {"parse": []}

        quote_text = quote_message_content(candidate.get("message_content", ""), QUOTE_LENGTH)
        content_lines = [
            f"【{index}/{len(selected)}】 {candidate['title']}",
            reminder_line,
            f"  {' / '.join(meta)}" if meta else "",
            (
                f"  反応人数 {candidate['supporter_count']}名"
                f" / リアクション {candidate['total_reactions']}件"
            ),
            (
                "  内訳: "
                + " / ".join(
                    f"{reaction['emoji']} {reaction['count']}"
                    for reaction in candidate["reaction_counts"]
                )
            ),
            f"  期限: {deadline_label(candidate.get('deadline_date'), report_date)}",
            "  元投稿の引用:",
            quote_text or "> （引用できる本文がありません）",
            f"  案件URL: {candidate['url']}" if candidate.get("url") else "",
            f"  元投稿: {candidate['jump_url']}",
        ]
        payloads.append(
            {
                "content": "\n".join(
                    line
                    for line in content_lines
                    if line
                ),
                "allowed_mentions": allowed_mentions,
            }
        )

    split_payloads = []
    for payload in payloads:
        if len(payload["content"]) <= 1800:
            split_payloads.append(payload)
            continue
        for chunk in split_message_for_discord(payload["content"]):
            split_payloads.append({"content": chunk, "allowed_mentions": payload["allowed_mentions"]})
    return split_payloads


def split_message_for_discord(message: str, limit: int = 1800) -> list[str]:
    chunks = []
    remaining = message
    while len(remaining) > limit:
        split_at = remaining.rfind("\n\n", 0, limit)
        if split_at == -1:
            split_at = remaining.rfind("\n", 0, limit)
        if split_at == -1:
            split_at = limit
        chunks.append(remaining[:split_at])
        remaining = remaining[split_at:].lstrip()
    if remaining:
        chunks.append(remaining)
    return chunks


class DiscordRestClient:
    def __init__(self, token: str) -> None:
        self.session = requests.Session()
        self.member_cache: dict[tuple[int, str], dict] = {}
        self.session.headers.update(
            {
                "Authorization": f"Bot {token}",
                "User-Agent": "saga-reaction-digest/0.1",
                "Content-Type": "application/json",
            }
        )

    def request_json(
        self,
        method: str,
        path: str,
        *,
        params: dict | None = None,
        json_body: dict | None = None,
    ):
        url = API_BASE_URL + path
        for _ in range(5):
            response = self.session.request(method, url, params=params, json=json_body, timeout=20)
            if response.status_code == 429:
                payload = response.json()
                time.sleep(float(payload.get("retry_after", 1)) + 0.2)
                continue
            try:
                response.raise_for_status()
            except requests.HTTPError as exc:
                detail = ""
                try:
                    payload = response.json()
                    if isinstance(payload, dict):
                        message = str(payload.get("message") or "").strip()
                        code = payload.get("code")
                        if message and code:
                            detail = f"{message} (code={code})"
                        elif message:
                            detail = message
                except ValueError:
                    detail = response.text.strip()
                if not detail:
                    detail = response.reason or "HTTP error"
                raise requests.HTTPError(
                    f"{response.status_code} {detail} for url: {response.url}",
                    response=response,
                    request=exc.request,
                ) from exc
            if not response.content:
                return None
            return response.json()
        raise RuntimeError(f"Discord API rate limit persisted for {path}")

    def fetch_channel(self, channel_id: int) -> dict:
        return self.request_json("GET", f"/channels/{channel_id}")

    def fetch_guild_member(self, guild_id: int, user_id: str) -> dict:
        cache_key = (guild_id, str(user_id))
        if cache_key in self.member_cache:
            return self.member_cache[cache_key]
        payload = self.request_json("GET", f"/guilds/{guild_id}/members/{user_id}")
        self.member_cache[cache_key] = payload
        return payload

    def fetch_recent_messages(
        self,
        channel_id: int,
        *,
        cutoff: dt.datetime,
        max_messages: int,
    ) -> list[dict]:
        messages = []
        before: Optional[str] = None

        while len(messages) < max_messages:
            remaining = max_messages - len(messages)
            payload = self.request_json(
                "GET",
                f"/channels/{channel_id}/messages",
                params={
                    "limit": min(100, remaining),
                    **({"before": before} if before else {}),
                },
            )
            if not payload:
                break

            stop = False
            for message in payload:
                timestamp = parse_discord_timestamp(message["timestamp"])
                if timestamp < cutoff:
                    stop = True
                    continue
                messages.append(message)
            before = payload[-1]["id"]
            if stop:
                break

        return messages

    def fetch_reaction_users(self, channel_id: int, message_id: int, emoji: str) -> list[dict]:
        users = []
        after: Optional[str] = None
        encoded_emoji = urllib.parse.quote(emoji, safe="")

        while True:
            payload = self.request_json(
                "GET",
                f"/channels/{channel_id}/messages/{message_id}/reactions/{encoded_emoji}",
                params={
                    "limit": 100,
                    "type": 0,
                    **({"after": after} if after else {}),
                },
            )
            if not payload:
                break
            users.extend(payload)
            if len(payload) < 100:
                break
            after = payload[-1]["id"]
        return users

    def send_message(
        self,
        channel_id: int,
        content: str,
        *,
        allowed_mentions: Optional[dict] = None,
    ) -> None:
        self.request_json(
            "POST",
            f"/channels/{channel_id}/messages",
            json_body={
                "content": content,
                **({"allowed_mentions": allowed_mentions} if allowed_mentions is not None else {}),
            },
        )


def build_item_index() -> dict[str, dict]:
    files = discover_data_files()
    items = normalize_items(files, include_prtimes=False)
    return {
        normalize_lookup_url(item.get("url", "")): item
        for item in items
        if normalize_lookup_url(item.get("url", ""))
    }


def resolve_candidate_item(message: dict, item_index: dict[str, dict]) -> Optional[dict]:
    for url in extract_message_urls(message):
        item = item_index.get(url)
        if item:
            return item
    return None


def build_fallback_item(message: dict, today: dt.date) -> Optional[dict]:
    content = extract_message_text(message)
    deadline = extract_deadline_metadata(content, default_year=today.year)
    deadline_date = deadline.get("deadline_date")
    if deadline_date is None or deadline_date < today:
        return None

    urls = extract_message_urls(message)
    return {
        "title": derive_message_title(content),
        "url": urls[0] if urls else "",
        "region": "",
        "source_label": "Discord投稿",
        "deadline_date": deadline_date,
        "deadline_text": str(deadline.get("deadline_text") or deadline_date.isoformat()),
        "deadline_kind": str(deadline.get("deadline_kind") or "締切"),
        "_score": 0,
    }


def parse_time_from_text(text: str) -> Optional[tuple[int, int]]:
    match = TIME_COLON_PATTERN.search(text or "")
    if not match:
        match = TIME_JP_PATTERN.search(text or "")
    if not match:
        return None

    groups = match.groups()
    if len(groups) == 3:
        meridiem, hour_text, minute_text = groups
    else:
        meridiem, hour_text, minute_text = groups[0], groups[1], groups[2]
    hour = int(hour_text)
    minute = int(minute_text or "0")
    if meridiem == "午後" and hour < 12:
        hour += 12
    if meridiem == "午前" and hour == 12:
        hour = 0
    if hour > 23 or minute > 59:
        return None
    return hour, minute


def parse_date_text_locally(date_text: str, default_year: int) -> Optional[dt.datetime]:
    normalized = " ".join((date_text or "").split())

    match = re.search(r"令和(?:元|(\d+))年\s*(\d{1,2})月\s*(\d{1,2})日", normalized)
    if match:
        era_year_text, month_text, day_text = match.groups()
        era_year = 1 if "元年" in normalized else int(era_year_text or "1")
        return dt.datetime(2018 + era_year, int(month_text), int(day_text))

    match = re.search(r"平成(?:元|(\d+))年\s*(\d{1,2})月\s*(\d{1,2})日", normalized)
    if match:
        era_year_text, month_text, day_text = match.groups()
        era_year = 1 if "元年" in normalized else int(era_year_text or "1")
        return dt.datetime(1988 + era_year, int(month_text), int(day_text))

    match = re.search(r"(\d{4})年\s*(\d{1,2})月\s*(\d{1,2})日", normalized)
    if match:
        year_text, month_text, day_text = match.groups()
        return dt.datetime(int(year_text), int(month_text), int(day_text))

    match = re.search(r"(\d{4})[./-](\d{1,2})[./-](\d{1,2})", normalized)
    if match:
        year_text, month_text, day_text = match.groups()
        return dt.datetime(int(year_text), int(month_text), int(day_text))

    match = re.search(r"(\d{1,2})月\s*(\d{1,2})日", normalized)
    if match:
        month_text, day_text = match.groups()
        return dt.datetime(default_year, int(month_text), int(day_text))

    return None


def extract_location_from_text(text: str) -> str:
    match = LOCATION_PATTERN.search(text or "")
    if not match:
        return ""
    return shorten_text(match.group(1).strip(), limit=120)


def find_context_for_date(text: str, date_text: str, keywords: Iterable[str]) -> str:
    normalized = (text or "").replace("\r", "\n")
    if not normalized or not date_text:
        return ""

    lines = normalized.splitlines()
    date_compact = "".join(date_text.split())
    keyword_list = list(keywords)
    for index, line in enumerate(lines):
        compact_line = "".join(line.split())
        if date_compact in compact_line and any(keyword in line for keyword in keyword_list):
            window = lines[max(0, index - 1) : min(len(lines), index + 2)]
            return "\n".join(window)

    for index, line in enumerate(lines):
        if any(keyword in line for keyword in keyword_list):
            window = lines[max(0, index - 1) : min(len(lines), index + 2)]
            joined = "\n".join(window)
            if date_text in joined:
                return joined
    return ""


def normalize_date_text(value: str) -> str:
    normalized = " ".join(str(value or "").split()).strip()
    patterns = (
        r"(令和(?:元|\d+)年\s*\d+月\s*\d+日)",
        r"(平成(?:元|\d+)年\s*\d+月\s*\d+日)",
        r"(\d{4}年\s*\d+月\s*\d+日)",
        r"(\d{4}[./-]\d{1,2}[./-]\d{1,2})",
        r"(\d{1,2}月\s*\d{1,2}日)",
    )
    for pattern in patterns:
        match = re.search(pattern, normalized)
        if match:
            return match.group(1)
    return normalized


def find_date_candidates_for_keywords(
    text: str,
    keywords: Iterable[str],
    *,
    default_year: int,
    max_results: int,
) -> list[dict]:
    proposal_script = proposal_helper_module()
    keyword_list = [keyword for keyword in keywords if keyword]
    if not text or not keyword_list:
        return []

    def normalize_inline(value: str) -> str:
        return " ".join(str(value or "").split()).strip()

    all_milestone_keywords = {
        *proposal_script.APPLICATION_DEADLINE_KEYWORDS,
        *proposal_script.SUBMISSION_DEADLINE_KEYWORDS,
        *QUESTION_KEYWORDS,
        *BRIEFING_KEYWORDS,
        *PRESENTATION_KEYWORDS,
    }
    other_keywords = {keyword for keyword in all_milestone_keywords if keyword not in keyword_list}

    lines = [line.strip() for line in str(text).replace("\r", "\n").splitlines() if line.strip()]
    if not lines:
        return []

    raw_candidates: list[dict] = []
    for index, line in enumerate(lines):
        line_has_keyword = any(keyword in line for keyword in keyword_list)
        line_matches = list(proposal_script.DATE_PATTERN.finditer(line))
        context_candidates: list[tuple[str, int, bool]] = []

        if line_has_keyword and line_matches:
            context_candidates.append((line, index, True))
        elif line_has_keyword:
            if (
                index > 0
                and proposal_script.DATE_PATTERN.search(lines[index - 1])
                and not any(keyword in lines[index - 1] for keyword in other_keywords)
            ):
                context_candidates.append(("\n".join([lines[index - 1], line]), index - 1, False))
            if (
                index + 1 < len(lines)
                and proposal_script.DATE_PATTERN.search(lines[index + 1])
                and not any(keyword in lines[index + 1] for keyword in other_keywords)
            ):
                context_candidates.append(("\n".join([line, lines[index + 1]]), index, False))
        elif line_matches:
            if (
                index > 0
                and any(keyword in lines[index - 1] for keyword in keyword_list)
                and not any(keyword in line for keyword in other_keywords)
            ):
                context_candidates.append(("\n".join([lines[index - 1], line]), index - 1, False))
            if (
                index + 1 < len(lines)
                and any(keyword in lines[index + 1] for keyword in keyword_list)
                and not any(keyword in line for keyword in other_keywords)
            ):
                context_candidates.append(("\n".join([line, lines[index + 1]]), index, False))

        for context, context_index, same_line in context_candidates:
            compact_context = "".join(context.split())
            for match in proposal_script.DATE_PATTERN.finditer(context):
                date_text = normalize_date_text(match.group(1))
                parsed = parse_date_text_locally(date_text, default_year)
                if parsed is None:
                    continue

                compact_date_text = "".join(date_text.split())
                score = 45
                if same_line:
                    score += 15
                score += min(6, sum(1 for keyword in keyword_list if keyword in context))
                if compact_date_text in compact_context:
                    score += 2
                if parse_time_from_text(context):
                    score += 4
                if extract_location_from_text(context):
                    score += 2

                raw_candidates.append(
                    {
                        "date_text": date_text,
                        "parsed": parsed,
                        "context": context,
                        "score": score,
                        "line_index": context_index,
                    }
                )

    deduped: list[dict] = []
    seen = set()
    for candidate in sorted(
        raw_candidates,
        key=lambda item: (
            -int(item["score"]),
            item["parsed"],
            item["line_index"],
            normalize_inline(str(item["context"])),
        ),
    ):
        dedupe_key = (
            candidate["parsed"].date(),
            parse_time_from_text(candidate["context"] or ""),
            extract_location_from_text(candidate["context"] or ""),
            candidate["date_text"],
        )
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        deduped.append(candidate)
        if len(deduped) >= max_results:
            break

    return sorted(
        deduped,
        key=lambda item: (
            item["parsed"],
            parse_time_from_text(item["context"] or "") or (23, 59),
            item["line_index"],
        ),
    )


def compose_source_text(item: dict, message_content: str) -> tuple[str, list[str]]:
    proposal_script = proposal_helper_module()
    parts = [message_content or "", item.get("title", ""), item.get("summary", "")]
    attachment_urls: list[str] = []
    source_url = item.get("url", "")
    if not source_url:
        return "\n".join(part for part in parts if part), attachment_urls

    try:
        html = proposal_script.get_html(source_url)
    except Exception as exc:
        print(f"案件ページ取得に失敗しました: {source_url} {exc}", file=sys.stderr)
        return "\n".join(part for part in parts if part), attachment_urls

    if html:
        page_text = BeautifulSoup(html, "html.parser").get_text("\n", strip=True)
        parts.append(page_text)
        pdf_links, zip_links = proposal_script.discover_attachment_links_from_html(html, source_url)
        attachment_urls.extend(pdf_links)
        attachment_urls.extend(zip_links)

        for attachment_url in attachment_urls[:3]:
            try:
                payload = proposal_script.fetch_url_bytes(attachment_url)
                if attachment_url.lower().endswith(".pdf"):
                    extracted = proposal_script.extract_pdf_text_from_bytes(
                        payload,
                        source_name=attachment_url.rsplit("/", 1)[-1],
                    )
                else:
                    extracted = proposal_script.extract_zip_text_from_bytes(
                        payload,
                        archive_label=attachment_url.rsplit("/", 1)[-1],
                    )
            except Exception as exc:
                print(f"添付取得に失敗しました: {attachment_url} {exc}", file=sys.stderr)
                continue
            if extracted:
                parts.append(extracted)

    return "\n".join(part for part in parts if part), attachment_urls


def build_milestone(
    *,
    code: str,
    label: str,
    date_text: str,
    context: str,
    default_year: int,
) -> Optional[dict]:
    if not date_text:
        return None

    parsed = parse_date_text_locally(date_text, default_year)
    if parsed is None:
        return None

    time_parts = parse_time_from_text(context or date_text)
    location = extract_location_from_text(context)
    milestone = {
        "code": code,
        "label": label,
        "date_text": date_text,
        "location": location,
        "context": context.strip(),
        "start_date": parsed.date(),
        "all_day": time_parts is None,
    }
    if time_parts is not None:
        hour, minute = time_parts
        milestone["start_datetime"] = parsed.replace(hour=hour, minute=minute)
    return milestone


def extract_milestones(candidate: dict) -> list[dict]:
    proposal_script = proposal_helper_module()
    item = candidate.get("item") or {}
    default_year = (item.get("published_date") or dt.date.today()).year
    source_text, attachment_urls = compose_source_text(item, candidate.get("message_content", ""))

    milestone_specs = [
        ("application", "コンペ参加申込締切", proposal_script.APPLICATION_DEADLINE_KEYWORDS),
        ("submission", "資料提出締切", proposal_script.SUBMISSION_DEADLINE_KEYWORDS),
        ("question", "質問締切", QUESTION_KEYWORDS),
        ("briefing", "説明会", BRIEFING_KEYWORDS),
        ("presentation", "プレゼンテーション/審査", PRESENTATION_KEYWORDS),
    ]

    milestones = []
    seen = set()
    for code, label, keywords in milestone_specs:
        for candidate_date in find_date_candidates_for_keywords(
            source_text,
            keywords,
            default_year=default_year,
            max_results=GOOGLE_CALENDAR_MAX_MILESTONES_PER_KIND,
        ):
            milestone = build_milestone(
                code=code,
                label=label,
                date_text=str(candidate_date["date_text"]),
                context=str(candidate_date["context"]),
                default_year=default_year,
            )
            if milestone is None:
                continue
            dedupe_key = (
                milestone["code"],
                milestone["start_date"],
                milestone.get("start_datetime"),
                milestone.get("location", ""),
                " ".join(str(milestone.get("context", "") or "").split()).strip(),
            )
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            milestones.append(milestone)

    if not milestones and item.get("deadline_date"):
        milestones.append(
            {
                "code": "deadline",
                "label": item.get("deadline_kind") or "締切",
                "date_text": item.get("deadline_text") or item["deadline_date"].isoformat(),
                "location": "",
                "context": "",
                "start_date": item["deadline_date"],
                "all_day": True,
            }
        )

    for milestone in milestones:
        milestone["attachment_urls"] = attachment_urls
    return sorted(
        milestones,
        key=lambda item: (
            item.get("start_datetime") or dt.datetime.combine(item["start_date"], dt.time.max),
            item["label"],
        ),
    )


def relative_date_label(target_date: dt.date, today: dt.date) -> str:
    days_left = (target_date - today).days
    if days_left == 0:
        return "今日"
    if days_left == 1:
        return "明日"
    if days_left > 1:
        return f"あと{days_left}日"
    return f"{abs(days_left)}日前"


def format_milestone_for_discord(milestone: dict, today: dt.date) -> str:
    start_date = milestone["start_date"]
    date_text = start_date.isoformat()
    if not milestone.get("all_day", True) and milestone.get("start_datetime"):
        date_text += f" {milestone['start_datetime'].strftime('%H:%M')}"
    location = milestone.get("location", "")
    location_text = f" / 場所: {location}" if location else ""
    return f"- {date_text} ({relative_date_label(start_date, today)}) {milestone['label']}{location_text}"


def prepare_discord_schedule_items(
    candidates: list[dict],
    *,
    report_date: dt.date,
    limit: int,
) -> list[dict]:
    detailed_codes = {"application", "submission", "question", "briefing", "presentation"}
    schedule_items: list[dict] = []

    for candidate in candidates[:limit]:
        try:
            milestones = extract_milestones(candidate)
        except Exception as exc:
            print(f"スケジュール抽出に失敗しました: {candidate.get('title', '')} {exc}", file=sys.stderr)
            milestones = []

        upcoming_milestones = [
            milestone
            for milestone in milestones
            if milestone.get("start_date") and milestone["start_date"] >= report_date
        ]
        has_detailed_schedule = any(milestone.get("code") in detailed_codes for milestone in upcoming_milestones)
        schedule_items.append(
            {
                "candidate": candidate,
                "milestones": upcoming_milestones,
                "has_detailed_schedule": has_detailed_schedule,
                "needs_codex_review": not has_detailed_schedule,
            }
        )

    return schedule_items


def build_discord_schedule_payloads(
    schedule_items: list[dict],
    *,
    report_date: dt.date,
) -> list[dict]:
    role_mention_text, role_ids = build_role_mentions(SCHEDULE_ROLE_IDS, enabled=MENTION_USERS)
    content_lines = [
        f"【Discordコンペスケジュール】 {report_date.isoformat()}",
        f"通知先ロール: {role_mention_text}" if role_mention_text else "",
        f"リアクション済みコンペ {len(schedule_items)}件",
    ]
    payloads = [
        {
            "content": "\n".join(line for line in content_lines if line),
            "allowed_mentions": {"roles": role_ids, "parse": []} if role_ids else {"parse": []},
        }
    ]

    if not schedule_items:
        payloads[0]["content"] += "\n本日のスケジュール対象はありません。"
        return payloads

    for index, item in enumerate(schedule_items, start=1):
        candidate = item["candidate"]
        milestones = item["milestones"]
        schedule_lines = [
            format_milestone_for_discord(milestone, report_date)
            for milestone in milestones
        ]
        if not schedule_lines:
            schedule_lines = ["- 日程未取得"]
        elif item.get("needs_codex_review"):
            schedule_lines.append("- 日程詳細は未取得のため確認待ち")

        meta = []
        if candidate.get("region"):
            meta.append(str(candidate["region"]))
        if candidate.get("source_label"):
            meta.append(str(candidate["source_label"]))

        content_lines = [
            f"【{index}/{len(schedule_items)}】 {candidate['title']}",
            f"  {' / '.join(meta)}" if meta else "",
            f"  反応人数 {candidate['supporter_count']}名 / リアクション {candidate['total_reactions']}件",
            "  予定:",
            *schedule_lines,
            f"  案件URL: {candidate['url']}" if candidate.get("url") else "",
            f"  元投稿: {candidate['jump_url']}",
        ]
        payloads.append({"content": "\n".join(line for line in content_lines if line), "allowed_mentions": {"parse": []}})

    split_payloads = []
    for payload in payloads:
        if len(payload["content"]) <= 1800:
            split_payloads.append(payload)
            continue
        for chunk in split_message_for_discord(payload["content"]):
            split_payloads.append({"content": chunk, "allowed_mentions": payload["allowed_mentions"]})
    return split_payloads


def build_codex_review_payloads(
    schedule_items: list[dict],
    *,
    report_date: dt.date,
    max_items: int,
) -> list[dict]:
    review_items = [item for item in schedule_items if item.get("needs_codex_review")][:max_items]
    if not review_items:
        return []

    role_mention_text, role_ids = build_role_mentions(CODEX_REVIEW_ROLE_IDS, enabled=MENTION_USERS)
    header_lines = [
        f"【Codex確認依頼】 {report_date.isoformat()}",
        f"通知先ロール: {role_mention_text}" if role_mention_text else "",
        f"日程詳細が取れていないリアクション済みコンペ {len(review_items)}件",
    ]
    payloads = [
        {
            "content": "\n".join(line for line in header_lines if line),
            "allowed_mentions": {"roles": role_ids, "parse": []} if role_ids else {"parse": []},
        }
    ]

    for index, item in enumerate(review_items, start=1):
        candidate = item["candidate"]
        milestone_lines = [
            format_milestone_for_discord(milestone, report_date)
            for milestone in item.get("milestones", [])
        ]
        if not milestone_lines:
            milestone_lines = ["- 取得できた日程なし"]
        quote_text = quote_message_content(candidate.get("message_content", ""), 220)
        content_lines = [
            f"【{index}/{len(review_items)}】 {candidate['title']}",
            "  状態: 日程詳細未取得",
            "  取得済み:",
            *milestone_lines,
            f"  案件URL: {candidate['url']}" if candidate.get("url") else "",
            f"  元投稿: {candidate['jump_url']}",
            "  Codex確認メモ: 募集要項/PDFから説明会、参加申込、資料提出、プレゼン日程を確認してください。",
            "  元投稿の引用:",
            quote_text or "> （引用できる本文がありません）",
        ]
        payloads.append({"content": "\n".join(line for line in content_lines if line), "allowed_mentions": {"parse": []}})

    split_payloads = []
    for payload in payloads:
        if len(payload["content"]) <= 1800:
            split_payloads.append(payload)
            continue
        for chunk in split_message_for_discord(payload["content"]):
            split_payloads.append({"content": chunk, "allowed_mentions": payload["allowed_mentions"]})
    return split_payloads


def send_payloads(client: DiscordRestClient, channel_id: int, payloads: list[dict], label: str) -> None:
    for payload in payloads:
        try:
            client.send_message(
                channel_id,
                payload["content"],
                allowed_mentions=payload.get("allowed_mentions"),
            )
        except requests.HTTPError:
            if payload.get("allowed_mentions", {}).get("roles"):
                fallback_content = build_role_mention_fallback_content(payload["content"])
                client.send_message(channel_id, fallback_content, allowed_mentions={"parse": []})
                print(f"{label} はロールメンションを省略して送信しました。", file=sys.stderr)
                continue
            raise


def load_sync_state(path: Path) -> dict:
    if not path.exists():
        return {"events": {}}
    with path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    return {"events": dict(payload.get("events", {}))}


def save_sync_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(state, handle, ensure_ascii=False, indent=2, sort_keys=True)


def resolve_google_calendar_service_account_path() -> Optional[Path]:
    if not GOOGLE_CALENDAR_SERVICE_ACCOUNT_FILE:
        return None
    path = Path(GOOGLE_CALENDAR_SERVICE_ACCOUNT_FILE)
    if not path.is_absolute():
        path = ROOT_DIR / path
    return path


def inspect_google_calendar_configuration() -> dict:
    service_account_path = resolve_google_calendar_service_account_path()
    issues: list[str] = []
    summary_parts: list[str] = []
    service_account_email = ""
    method = GOOGLE_CALENDAR_SYNC_METHOD

    if not GOOGLE_CALENDAR_ENABLED:
        return {
            "enabled": False,
            "ready": False,
            "issues": [],
            "summary": "Google Calendar同期は無効です。",
            "method": method,
            "service_account_path": service_account_path,
            "service_account_email": "",
        }

    if method not in {"service_account", "apps_script"}:
        issues.append(f"GOOGLE_CALENDAR_SYNC_METHOD が不正です: {method}")
    else:
        summary_parts.append(f"method {method}")

    if CALENDAR_ROLE_IDS:
        summary_parts.append(f"calendar_roles {len(CALENDAR_ROLE_IDS)}件")
    else:
        issues.append("DISCORD_GOOGLE_CALENDAR_ROLE_IDS が未設定です。")

    if method == "apps_script":
        if GOOGLE_CALENDAR_APPS_SCRIPT_URL:
            summary_parts.append("apps_script_url OK")
        else:
            issues.append("GOOGLE_CALENDAR_APPS_SCRIPT_URL が未設定です。")
        if GOOGLE_CALENDAR_APPS_SCRIPT_SECRET:
            summary_parts.append("apps_script_secret OK")
        else:
            issues.append("GOOGLE_CALENDAR_APPS_SCRIPT_SECRET が未設定です。")
        if GOOGLE_CALENDAR_ID:
            summary_parts.append("calendar_id OK")
        else:
            summary_parts.append("calendar_id はApps Script側設定を使用")
    elif method == "service_account":
        if GOOGLE_CALENDAR_ID:
            summary_parts.append("calendar_id OK")
        else:
            issues.append("GOOGLE_CALENDAR_ID が未設定です。")

        if service_account_path is None:
            issues.append("GOOGLE_CALENDAR_SERVICE_ACCOUNT_FILE が未設定です。")
        elif not service_account_path.exists():
            issues.append(f"サービスアカウントファイルが見つかりません: {service_account_path}")
        else:
            try:
                payload = json.loads(service_account_path.read_text(encoding="utf-8"))
            except Exception as exc:
                issues.append(f"サービスアカウントJSONを読めません: {exc}")
            else:
                missing_keys = [
                    key
                    for key in ("client_email", "private_key", "token_uri")
                    if not payload.get(key)
                ]
                if missing_keys:
                    issues.append(f"サービスアカウントJSONに必須キーが不足しています: {', '.join(missing_keys)}")
                else:
                    service_account_email = str(payload.get("client_email") or "")
                    summary_parts.append(f"service_account OK ({service_account_path.name})")

    ready = not issues
    summary = (
        "Google Calendar同期設定OK: " + " / ".join(summary_parts)
        if ready
        else "Google Calendar同期は未準備: " + " / ".join(issues)
    )
    return {
        "enabled": True,
        "ready": ready,
        "issues": issues,
        "summary": summary,
        "method": method,
        "service_account_path": service_account_path,
        "service_account_email": service_account_email,
    }


class GoogleCalendarClient:
    def __init__(self, service_account_file: Path, calendar_id: str) -> None:
        from google.auth.transport.requests import Request as GoogleAuthRequest
        from google.oauth2 import service_account

        credentials = service_account.Credentials.from_service_account_file(
            str(service_account_file),
            scopes=[GOOGLE_CALENDAR_SCOPE],
        )
        credentials.refresh(GoogleAuthRequest())
        self.calendar_id = calendar_id
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Authorization": f"Bearer {credentials.token}",
                "Content-Type": "application/json",
            }
        )

    def request_json(
        self,
        method: str,
        path: str,
        *,
        params: dict | None = None,
        json_body: dict | None = None,
    ):
        url = GOOGLE_CALENDAR_API_BASE_URL + path
        response = self.session.request(method, url, params=params, json=json_body, timeout=20)
        response.raise_for_status()
        if not response.content:
            return None
        return response.json()

    def insert_event(self, payload: dict) -> dict:
        return self.request_json(
            "POST",
            f"/calendars/{urllib.parse.quote(self.calendar_id, safe='')}/events",
            params={"sendUpdates": "none"},
            json_body=payload,
        )

    def update_event(self, event_id: str, payload: dict) -> dict:
        return self.request_json(
            "PUT",
            f"/calendars/{urllib.parse.quote(self.calendar_id, safe='')}/events/{urllib.parse.quote(event_id, safe='')}",
            params={"sendUpdates": "none"},
            json_body=payload,
        )

    def delete_event(self, event_id: str) -> None:
        self.request_json(
            "DELETE",
            f"/calendars/{urllib.parse.quote(self.calendar_id, safe='')}/events/{urllib.parse.quote(event_id, safe='')}",
            params={"sendUpdates": "none"},
        )


class GoogleCalendarAppsScriptClient:
    def __init__(self, webhook_url: str, *, calendar_id: str = "", secret: str = "") -> None:
        self.webhook_url = webhook_url
        self.calendar_id = calendar_id
        self.secret = secret
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Content-Type": "application/json",
                "User-Agent": "saga-reaction-digest/0.1",
            }
        )

    def request_json(self, action: str, *, event_id: str = "", payload: dict | None = None) -> dict:
        body = {
            "action": action,
            "secret": self.secret,
            "calendarId": self.calendar_id,
            "eventId": event_id,
            "payload": payload or {},
        }
        response = self.session.post(self.webhook_url, json=body, timeout=30)
        response.raise_for_status()
        data = response.json() if response.content else {}
        if isinstance(data, dict) and data.get("ok") is False:
            raise RuntimeError(str(data.get("error") or "Apps Script webhook returned ok=false"))
        return data if isinstance(data, dict) else {}

    def insert_event(self, payload: dict) -> dict:
        data = self.request_json("upsert", payload=payload)
        event_id = data.get("eventId") or data.get("id")
        if not event_id:
            raise RuntimeError("Apps Script webhook response does not include eventId")
        return {"id": event_id}

    def update_event(self, event_id: str, payload: dict) -> dict:
        data = self.request_json("upsert", event_id=event_id, payload=payload)
        return {"id": data.get("eventId") or data.get("id") or event_id}

    def delete_event(self, event_id: str) -> None:
        self.request_json("delete", event_id=event_id)


def build_google_calendar_client(config_status: dict):
    method = config_status.get("method") or GOOGLE_CALENDAR_SYNC_METHOD
    if method == "apps_script":
        return GoogleCalendarAppsScriptClient(
            GOOGLE_CALENDAR_APPS_SCRIPT_URL,
            calendar_id=GOOGLE_CALENDAR_ID,
            secret=GOOGLE_CALENDAR_APPS_SCRIPT_SECRET,
        )

    service_account_path = config_status["service_account_path"]
    assert isinstance(service_account_path, Path)
    return GoogleCalendarClient(service_account_path, GOOGLE_CALENDAR_ID)


def event_key_for_candidate(candidate: dict, milestone: dict) -> str:
    base = candidate.get("url") or candidate.get("jump_url") or candidate.get("title") or ""
    digest = hashlib.sha1(f"{base}|{milestone['code']}|{milestone['date_text']}".encode("utf-8")).hexdigest()
    return digest[:32]


def build_google_event_payload(candidate: dict, milestone: dict) -> dict:
    attachment_urls = milestone.get("attachment_urls") or []
    description_lines = [
        f"案件名: {candidate['title']}",
        f"マイルストーン: {milestone['label']}",
        f"元投稿: {candidate['jump_url']}",
        f"案件URL: {candidate['url']}" if candidate.get("url") else "",
        f"対象ロール反応者: {', '.join(supporter['name'] for supporter in candidate.get('calendar_supporters', []))}",
        f"根拠: {milestone.get('context', '')}" if milestone.get("context") else "",
    ]
    if attachment_urls:
        description_lines.append("添付資料:")
        description_lines.extend(attachment_urls[:3])

    payload = {
        "summary": f"{milestone['label']}: {candidate['title']}",
        "description": "\n".join(line for line in description_lines if line),
        "location": milestone.get("location", ""),
        "source": {
            "title": candidate["title"],
            "url": candidate.get("url") or candidate["jump_url"],
        },
        "extendedProperties": {
            "private": {
                "sync_source": "discord_reaction_digest",
                "candidate_title": candidate["title"],
                "milestone_code": milestone["code"],
            }
        },
    }

    if milestone.get("all_day", True):
        start_date = milestone["start_date"]
        end_date = start_date + dt.timedelta(days=1)
        payload["start"] = {"date": start_date.isoformat()}
        payload["end"] = {"date": end_date.isoformat()}
    else:
        start_dt = milestone["start_datetime"]
        end_dt = start_dt + dt.timedelta(minutes=GOOGLE_CALENDAR_DEFAULT_DURATION_MINUTES)
        payload["start"] = {"dateTime": start_dt.isoformat(), "timeZone": GOOGLE_CALENDAR_TIMEZONE}
        payload["end"] = {"dateTime": end_dt.isoformat(), "timeZone": GOOGLE_CALENDAR_TIMEZONE}
    return payload


def sync_google_calendar(candidates: list[dict]) -> None:
    config_status = inspect_google_calendar_configuration()
    if not config_status["enabled"]:
        return
    if not config_status["ready"]:
        print(str(config_status["summary"]), file=sys.stderr)
        return
    print(str(config_status["summary"]))
    client = build_google_calendar_client(config_status)
    state = load_sync_state(GOOGLE_CALENDAR_SYNC_STATE_PATH)
    desired_events: dict[str, dict] = {}
    matched_candidates = 0

    for candidate in candidates:
        calendar_supporters = build_calendar_supporters(candidate.get("supporters", []), CALENDAR_ROLE_IDS)
        if not calendar_supporters:
            continue
        matched_candidates += 1
        candidate["calendar_supporters"] = calendar_supporters

        for milestone in extract_milestones(candidate):
            event_key = event_key_for_candidate(candidate, milestone)
            desired_events[event_key] = build_google_event_payload(candidate, milestone)

    print(
        f"Google Calendar同期候補: リアクション対象 {matched_candidates}件 / イベント化 {len(desired_events)}件"
    )

    persisted_events = state.get("events", {})
    updated_state = {"events": {}}

    for event_key, payload in desired_events.items():
        event_id = persisted_events.get(event_key, "")
        try:
            if event_id:
                client.update_event(event_id, payload)
            else:
                created = client.insert_event(payload)
                event_id = created["id"]
            updated_state["events"][event_key] = event_id
        except Exception as exc:
            print(f"Google Calendar同期に失敗しました: {payload['summary']} {exc}", file=sys.stderr)

    for stale_event_key, stale_event_id in persisted_events.items():
        if stale_event_key in desired_events:
            continue
        try:
            client.delete_event(stale_event_id)
        except Exception as exc:
            print(f"Google Calendarの古いイベント削除に失敗しました: {stale_event_id} {exc}", file=sys.stderr)

    save_sync_state(GOOGLE_CALENDAR_SYNC_STATE_PATH, updated_state)


def summarize_supporters(
    client: DiscordRestClient,
    *,
    guild_id: Optional[int],
    channel_id: int,
    message_id: int,
    reaction_counts: list[dict],
) -> tuple[int, list[str], list[str], list[dict]]:
    supporter_names = []
    supporter_ids = set()
    supporters = []
    for reaction in reaction_counts:
        for user in client.fetch_reaction_users(channel_id, message_id, reaction["emoji"]):
            if user.get("bot"):
                continue
            user_id = str(user.get("id") or "")
            if not user_id or user_id in supporter_ids:
                continue
            supporter_ids.add(user_id)
            name = user.get("global_name") or user.get("username") or user_id
            role_ids = []
            if guild_id is not None:
                try:
                    member = client.fetch_guild_member(guild_id, user_id)
                    role_ids = [str(role_id) for role_id in member.get("roles", [])]
                    if member.get("nick"):
                        name = member["nick"]
                except Exception as exc:
                    print(f"Guild member取得に失敗しました: guild={guild_id} user={user_id} {exc}", file=sys.stderr)
            supporter_names.append(name)
            supporters.append(
                {
                    "id": user_id,
                    "name": name,
                    "role_ids": role_ids,
                }
            )
    return len(supporter_ids), supporter_names, [supporter["id"] for supporter in supporters], supporters


def collect_candidates(client: DiscordRestClient) -> list[dict]:
    today = dt.date.today()
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=LOOKBACK_DAYS)
    item_index = build_item_index()
    candidates = []

    for source_channel_id in SOURCE_CHANNEL_IDS:
        try:
            channel = client.fetch_channel(source_channel_id)
            guild_id = parse_optional_int(str(channel.get("guild_id") or "")) if channel.get("guild_id") else None
            messages = client.fetch_recent_messages(
                source_channel_id,
                cutoff=cutoff,
                max_messages=MAX_MESSAGES_PER_CHANNEL,
            )
        except Exception as exc:
            print(f"Discord source channel {source_channel_id} の取得に失敗しました: {exc}", file=sys.stderr)
            continue

        for message in messages:
            reaction_counts, total_reactions = summarize_reactions(message, TRACKED_EMOJIS)
            if total_reactions <= 0:
                continue

            item = resolve_candidate_item(message, item_index)
            score = 0
            if item is not None:
                if not is_opportunity(item, today):
                    continue
                score = score_opportunity(item, today)[0]
            else:
                item = build_fallback_item(message, today)
                if item is None:
                    continue

            try:
                supporter_count, supporter_names, supporter_ids, supporters = summarize_supporters(
                    client,
                    guild_id=guild_id,
                    channel_id=source_channel_id,
                    message_id=int(message["id"]),
                    reaction_counts=reaction_counts,
                )
            except Exception as exc:
                print(
                    f"リアクション参加者の取得に失敗しました: channel={source_channel_id} message={message['id']} {exc}",
                    file=sys.stderr,
                )
                continue

            if supporter_count <= 0:
                continue

            candidates.append(
                {
                    "title": item["title"],
                    "url": item.get("url", ""),
                    "region": item.get("region", ""),
                    "source_label": item.get("source_label", ""),
                    "deadline_date": item.get("deadline_date"),
                    "deadline_text": item.get("deadline_text", ""),
                    "deadline_kind": item.get("deadline_kind", ""),
                    "jump_url": jump_url_for_message(guild_id, source_channel_id, int(message["id"])),
                    "reaction_counts": reaction_counts,
                    "total_reactions": total_reactions,
                    "supporter_count": supporter_count,
                    "supporter_names": supporter_names,
                    "supporter_ids": supporter_ids,
                    "supporters": supporters,
                    "message_content": extract_message_text(message),
                    "item": item,
                    "_score": score,
                }
            )

    candidates.sort(
        key=lambda item: (
            int(item["supporter_count"]),
            int(item["total_reactions"]),
            int(item["_score"]),
            -(item["deadline_date"] - today).days if item.get("deadline_date") else -999,
            item["title"],
        ),
        reverse=True,
    )
    return candidates


def validate_configuration() -> bool:
    if not BOT_TOKEN:
        print("DISCORD_BOT_TOKEN が未設定のため、リアクション日報はスキップします。")
        return False
    if SUMMARY_CHANNEL_ID is None:
        print("DISCORD_DAILY_SUMMARY_CHANNEL_ID が未設定のため、リアクション日報はスキップします。")
        return False
    if not SOURCE_CHANNEL_IDS:
        print("DISCORD_REACTION_SOURCE_CHANNEL_IDS が未設定のため、リアクション日報はスキップします。")
        return False
    return True


def main() -> None:
    if not validate_configuration():
        return

    client = DiscordRestClient(BOT_TOKEN)
    today = dt.date.today()
    try:
        candidates = collect_candidates(client)
    except Exception as exc:
        print(f"リアクション日報の集計に失敗しました: {exc}", file=sys.stderr)
        return

    if not candidates:
        print("リアクション済みかつ募集中の案件はありませんでした。")
        return

    if should_send_digest_notifications():
        payloads = build_digest_payloads(candidates, report_date=today, top_limit=TOP_LIMIT)
        used_role_mention_fallback = False
        try:
            for payload in payloads:
                try:
                    client.send_message(
                        SUMMARY_CHANNEL_ID,
                        payload["content"],
                        allowed_mentions=payload.get("allowed_mentions"),
                    )
                except requests.HTTPError as exc:
                    if payload.get("allowed_mentions", {}).get("roles"):
                        fallback_content = build_role_mention_fallback_content(payload["content"])
                        client.send_message(
                            SUMMARY_CHANNEL_ID,
                            fallback_content,
                            allowed_mentions={"parse": []},
                        )
                        used_role_mention_fallback = True
                        print(
                            "ロールメンション権限が不足しているため、メンションなしで送信しました。 "
                            "Botに `Mention @everyone, @here, and All Roles` 権限を付けるか、"
                            "対象ロールをメンション可能にしてください。",
                            file=sys.stderr,
                        )
                        continue
                    raise exc
            print(f"リアクション日報をDiscordへ送信しました。対象 {len(candidates[:TOP_LIMIT])} 件。")
            if used_role_mention_fallback:
                print("一部の通知はロールメンションを省略して送信しました。")
        except Exception as exc:
            print(f"リアクション日報のDiscord送信に失敗しました: {exc}", file=sys.stderr)

        if DISCORD_SCHEDULE_ENABLED:
            if SCHEDULE_CHANNEL_ID is None:
                print("DISCORD_SCHEDULE_CHANNEL_ID が未設定のため、Discordスケジュール通知をスキップします。", file=sys.stderr)
            else:
                try:
                    schedule_items = prepare_discord_schedule_items(
                        candidates,
                        report_date=today,
                        limit=SCHEDULE_LIMIT,
                    )
                    schedule_payloads = build_discord_schedule_payloads(schedule_items, report_date=today)
                    send_payloads(client, SCHEDULE_CHANNEL_ID, schedule_payloads, "Discordスケジュール")
                    print(f"Discordスケジュールを送信しました。対象 {len(schedule_items)} 件。")

                    if CODEX_REVIEW_ENABLED and CODEX_REVIEW_CHANNEL_ID is not None:
                        review_item_count = min(
                            CODEX_REVIEW_MAX_ITEMS,
                            sum(1 for item in schedule_items if item.get("needs_codex_review")),
                        )
                        review_payloads = build_codex_review_payloads(
                            schedule_items,
                            report_date=today,
                            max_items=CODEX_REVIEW_MAX_ITEMS,
                        )
                        if review_payloads:
                            send_payloads(client, CODEX_REVIEW_CHANNEL_ID, review_payloads, "Codex確認依頼")
                            print(f"Codex確認依頼を送信しました。対象 {review_item_count} 件。")
                except Exception as exc:
                    print(f"Discordスケジュール通知に失敗しました: {exc}", file=sys.stderr)
    else:
        print(
            "手動実行のため、リアクション日報・Discordスケジュール・Codex確認依頼の送信をスキップします。"
        )
        print("送信する場合は `./run.sh --automation` または `SCRAPING_RUN_CONTEXT=automation` を使ってください。")

    if GOOGLE_CALENDAR_ENABLED and not (DISCORD_SCHEDULE_ENABLED and DISCORD_SCHEDULE_REPLACE_GOOGLE):
        try:
            sync_google_calendar(candidates)
        except Exception as exc:
            print(f"Google Calendar同期に失敗しました: {exc}", file=sys.stderr)
    elif GOOGLE_CALENDAR_ENABLED and DISCORD_SCHEDULE_ENABLED and DISCORD_SCHEDULE_REPLACE_GOOGLE:
        print("Discordスケジュール運用中のため、Google Calendar同期はスキップしました。")


if __name__ == "__main__":
    main()
