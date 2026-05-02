from __future__ import annotations

import datetime as dt
import json
import os
import re
from pathlib import Path
from typing import Iterable, Mapping, Optional, Sequence, Tuple


DEFAULT_TRACKED_EMOJIS = ("👍", "❤️", "🔥", "✅", "👀")
ENV_ASSIGNMENT_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
MESSAGE_URL_PATTERN = re.compile(
    r"https?://(?:ptb\.|canary\.)?discord(?:app)?\.com/channels/\d+/(\d+)/(\d+)"
)


def default_state() -> dict:
    return {
        "tracked_messages": {},
        "last_daily_summary": {},
    }


def load_state(path: Path) -> dict:
    if not path.exists():
        return default_state()

    with path.open("r", encoding="utf-8") as handle:
        raw_state = json.load(handle)

    state = default_state()
    state["tracked_messages"] = dict(raw_state.get("tracked_messages", {}))
    state["last_daily_summary"] = dict(raw_state.get("last_daily_summary", {}))
    return state


def save_state(path: Path, state: Mapping[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(state, handle, ensure_ascii=False, indent=2, sort_keys=True)


def parse_env_assignment(raw_line: str) -> Tuple[Optional[str], Optional[str]]:
    line = raw_line.rstrip("\r").strip()
    if not line or line.startswith("#"):
        return None, None

    if line.startswith("export "):
        line = line[len("export ") :].strip()

    if not ENV_ASSIGNMENT_PATTERN.match(line):
        return None, None

    key, value = line.split("=", 1)
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] == '"':
        value = value[1:-1]
        value = value.replace("\\n", "\n").replace("\\r", "\r").replace("\\t", "\t").replace('\\"', '"')
    elif len(value) >= 2 and value[0] == value[-1] == "'":
        value = value[1:-1]

    return key, value


def load_env_file(
    path: Path,
    *,
    loaded_keys: set[str],
    override_existing: bool = False,
) -> None:
    if not path.exists():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        key, value = parse_env_assignment(raw_line)
        if key is None:
            continue

        if key in os.environ:
            current_value = os.environ.get(key)
            if current_value in (None, ""):
                os.environ[key] = value or ""
                loaded_keys.add(key)
                continue
            if not override_existing:
                continue
            if key not in loaded_keys:
                continue

        os.environ[key] = value or ""
        loaded_keys.add(key)


def load_local_project_env(project_root: Path) -> None:
    loaded_keys: set[str] = set()
    load_env_file(project_root / ".env", loaded_keys=loaded_keys)

    app_env = (os.getenv("APP_ENV") or "").strip()
    if app_env:
        load_env_file(
            project_root / f".env.{app_env}",
            loaded_keys=loaded_keys,
            override_existing=True,
        )

    load_env_file(project_root / ".env.local", loaded_keys=loaded_keys, override_existing=True)

    app_env = (os.getenv("APP_ENV") or "").strip()
    if app_env:
        load_env_file(
            project_root / f".env.{app_env}.local",
            loaded_keys=loaded_keys,
            override_existing=True,
        )


def parse_optional_int(raw_value: Optional[str], default: Optional[int] = None) -> Optional[int]:
    value = (raw_value or "").strip()
    if not value:
        return default
    return int(value)


def parse_emoji_csv(
    raw_value: Optional[str],
    fallback: Optional[Sequence[str]] = None,
) -> list[str]:
    fallback_values = list(fallback or DEFAULT_TRACKED_EMOJIS)
    value = (raw_value or "").strip()
    if not value:
        return fallback_values

    seen = set()
    emojis = []
    for part in value.split(","):
        emoji = part.strip()
        if not emoji or emoji in seen:
            continue
        seen.add(emoji)
        emojis.append(emoji)
    return emojis or fallback_values


def resolve_message_reference(
    raw_value: str,
    fallback_channel_id: Optional[int] = None,
) -> Tuple[Optional[int], int]:
    value = (raw_value or "").strip()
    if not value:
        raise ValueError("メッセージIDかDiscordメッセージURLを入力してください。")

    if value.isdigit():
        if fallback_channel_id is None:
            raise ValueError("別チャンネルのメッセージを指定する場合はURLか source_channel を使ってください。")
        return fallback_channel_id, int(value)

    match = MESSAGE_URL_PATTERN.search(value)
    if match:
        channel_id, message_id = match.groups()
        return int(channel_id), int(message_id)

    raise ValueError("メッセージIDかDiscordメッセージURLの形式で指定してください。")


def derive_message_title(content: str, fallback: str) -> str:
    normalized = " ".join((content or "").split())
    if normalized:
        return shorten_text(normalized, limit=90)
    return shorten_text(fallback, limit=90)


def shorten_text(text: str, limit: int = 90) -> str:
    normalized = " ".join((text or "").split())
    if len(normalized) <= limit:
        return normalized
    return normalized[: limit - 3].rstrip() + "..."


def build_daily_summary_chunks(
    snapshots: Iterable[Mapping[str, object]],
    *,
    report_date: dt.date,
    top_limit: int = 10,
    max_chars: int = 1900,
) -> list[str]:
    snapshot_list = list(snapshots)
    snapshot_list.sort(
        key=lambda item: (
            int(item.get("supporter_count", 0)),
            int(item.get("total_reactions", 0)),
            str(item.get("title", "")),
        ),
        reverse=True,
    )
    if top_limit > 0:
        snapshot_list = snapshot_list[:top_limit]

    total_supporters = sum(int(item.get("supporter_count", 0)) for item in snapshot_list)
    total_reactions = sum(int(item.get("total_reactions", 0)) for item in snapshot_list)
    header = (
        f"【企画リアクション日報】 {report_date.isoformat()}\n"
        f"対象企画 {len(snapshot_list)}件 / 支持者のべ {total_supporters}名 / リアクション合計 {total_reactions}件"
    )

    if not snapshot_list:
        return [header + "\nまだ追跡中の企画はありません。"]

    blocks = []
    for index, snapshot in enumerate(snapshot_list, start=1):
        breakdown = format_reaction_breakdown(snapshot.get("reaction_counts", []))
        supporters = list(snapshot.get("supporter_names", []))
        supporter_preview = ", ".join(supporters[:8])
        extra_supporters = len(supporters) - min(len(supporters), 8)
        supporter_line = ""
        if supporter_preview:
            suffix = f" ほか{extra_supporters}名" if extra_supporters > 0 else ""
            supporter_line = f"反応した人: {supporter_preview}{suffix}"

        block_lines = [
            (
                f"{index}. {snapshot.get('title', '無題の企画')}\n"
                f"支持者 {snapshot.get('supporter_count', 0)}名 / リアクション {snapshot.get('total_reactions', 0)}件"
            ),
            f"内訳: {breakdown}" if breakdown else "",
            supporter_line,
            f"元メッセージ: {snapshot.get('jump_url', '')}",
        ]
        blocks.append("\n".join(line for line in block_lines if line))

    pages = []
    current_blocks = []
    current_header = header
    current_length = len(current_header)

    for block in blocks:
        separator_length = 2 if current_blocks else 1
        if current_blocks and current_length + separator_length + len(block) > max_chars:
            pages.append(current_header + "\n" + "\n\n".join(current_blocks))
            current_blocks = [block]
            current_header = header + f"\n続き {len(pages) + 1} / {max(len(blocks), 1)}"
            current_length = len(current_header) + 1 + len(block)
            continue

        current_blocks.append(block)
        current_length += separator_length + len(block)

    if current_blocks:
        pages.append(current_header + "\n" + "\n\n".join(current_blocks))

    return pages


def format_reaction_breakdown(reaction_counts: Iterable[Mapping[str, object]]) -> str:
    parts = []
    for reaction in reaction_counts:
        emoji = str(reaction.get("emoji", "")).strip()
        count = int(reaction.get("count", 0))
        if not emoji or count <= 0:
            continue
        parts.append(f"{emoji} {count}")
    return " / ".join(parts)
