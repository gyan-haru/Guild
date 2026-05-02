from __future__ import annotations

import asyncio
import datetime as dt
import logging
import os
from copy import deepcopy
from pathlib import Path
from typing import Dict, List, Optional
from zoneinfo import ZoneInfo

import discord
from discord import app_commands
from discord.ext import commands, tasks

from saga_scraping.discord_reaction_bot_utils import (
    DEFAULT_TRACKED_EMOJIS,
    build_daily_summary_chunks,
    default_state,
    derive_message_title,
    load_state,
    load_local_project_env,
    parse_emoji_csv,
    parse_optional_int,
    resolve_message_reference,
    save_state,
    shorten_text,
)
from saga_scraping.paths import PROJECT_ROOT


ROOT_DIR = PROJECT_ROOT
load_local_project_env(ROOT_DIR)

DEFAULT_STATE_PATH = ROOT_DIR / "discord_reaction_bot_state.json"
BOT_TOKEN = (os.getenv("DISCORD_BOT_TOKEN") or "").strip()
GUILD_ID = parse_optional_int(os.getenv("DISCORD_GUILD_ID"))
DEFAULT_SUMMARY_CHANNEL_ID = parse_optional_int(os.getenv("DISCORD_DAILY_SUMMARY_CHANNEL_ID"))
SUMMARY_HOUR = parse_optional_int(os.getenv("DISCORD_DAILY_SUMMARY_HOUR"), 9) or 9
SUMMARY_MINUTE = parse_optional_int(os.getenv("DISCORD_DAILY_SUMMARY_MINUTE"), 0) or 0
SUMMARY_TIMEZONE_NAME = (os.getenv("DISCORD_DAILY_SUMMARY_TIMEZONE") or "Asia/Tokyo").strip()
TRACKED_EMOJIS = parse_emoji_csv(os.getenv("DISCORD_REACTION_EMOJIS"), DEFAULT_TRACKED_EMOJIS)
TOP_IDEA_LIMIT = max(parse_optional_int(os.getenv("DISCORD_TOP_IDEA_LIMIT"), 10) or 10, 1)
LOG_LEVEL = (os.getenv("DISCORD_BOT_LOG_LEVEL") or "INFO").upper()

raw_state_path = (os.getenv("DISCORD_REACTION_STATE_PATH") or "").strip()
STATE_PATH = Path(raw_state_path) if raw_state_path else DEFAULT_STATE_PATH
if not STATE_PATH.is_absolute():
    STATE_PATH = ROOT_DIR / STATE_PATH

SUMMARY_TIMEZONE = ZoneInfo(SUMMARY_TIMEZONE_NAME)


logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
LOGGER = logging.getLogger("discord_reaction_bot")


intents = discord.Intents.default()
intents.guilds = True
intents.messages = True
intents.reactions = True
intents.members = True
intents.message_content = True

bot = commands.Bot(command_prefix="!", intents=intents)
state_lock = asyncio.Lock()
bot_state = load_state(STATE_PATH)
if not isinstance(bot_state, dict):
    bot_state = default_state()


def current_time() -> dt.datetime:
    return dt.datetime.now(SUMMARY_TIMEZONE)


def tracked_message_key(message_id: int) -> str:
    return str(message_id)


async def save_current_state() -> None:
    async with state_lock:
        save_state(STATE_PATH, bot_state)


async def upsert_tracked_message(entry: Dict[str, object]) -> None:
    async with state_lock:
        bot_state.setdefault("tracked_messages", {})
        bot_state["tracked_messages"][tracked_message_key(int(entry["message_id"]))] = entry
        save_state(STATE_PATH, bot_state)


async def delete_tracked_message(message_id: int) -> bool:
    async with state_lock:
        tracked_messages = bot_state.setdefault("tracked_messages", {})
        removed = tracked_messages.pop(tracked_message_key(message_id), None)
        if removed is not None:
            save_state(STATE_PATH, bot_state)
            return True
        return False


async def mark_daily_summary_sent(channel_id: int, report_date: dt.date) -> None:
    async with state_lock:
        bot_state.setdefault("last_daily_summary", {})
        bot_state["last_daily_summary"][str(channel_id)] = report_date.isoformat()
        save_state(STATE_PATH, bot_state)


async def was_daily_summary_sent(channel_id: int, report_date: dt.date) -> bool:
    async with state_lock:
        last_sent = bot_state.get("last_daily_summary", {}).get(str(channel_id), "")
    return last_sent == report_date.isoformat()


async def get_state_snapshot() -> dict:
    async with state_lock:
        return deepcopy(bot_state)


async def resolve_channel(channel_id: int) -> Optional[discord.abc.Messageable]:
    channel = bot.get_channel(channel_id)
    if channel is not None:
        return channel

    try:
        return await bot.fetch_channel(channel_id)
    except discord.DiscordException as exc:
        LOGGER.warning("Channel %s could not be loaded: %s", channel_id, exc)
        return None


def coerce_display_name(user: discord.abc.User) -> str:
    display_name = getattr(user, "display_name", None)
    global_name = getattr(user, "global_name", None)
    return display_name or global_name or user.name


async def fetch_reaction_snapshot(entry: Dict[str, object]) -> Optional[dict]:
    channel_id = int(entry["channel_id"])
    message_id = int(entry["message_id"])
    channel = await resolve_channel(channel_id)
    if channel is None or not hasattr(channel, "fetch_message"):
        return None

    try:
        message = await channel.fetch_message(message_id)
    except discord.NotFound:
        LOGGER.warning("Tracked message %s was not found in channel %s.", message_id, channel_id)
        return None
    except discord.DiscordException as exc:
        LOGGER.warning("Tracked message %s could not be fetched: %s", message_id, exc)
        return None

    emoji_filter = list(entry.get("emoji_filter") or TRACKED_EMOJIS)
    reaction_counts: List[dict] = []
    supporter_names: List[str] = []
    supporter_ids = set()

    for reaction in message.reactions:
        emoji_label = str(reaction.emoji)
        if emoji_filter and emoji_label not in emoji_filter:
            continue

        users = []
        try:
            async for user in reaction.users(limit=None):
                if user.bot:
                    continue
                display_name = coerce_display_name(user)
                users.append({"id": user.id, "display_name": display_name})
        except discord.DiscordException as exc:
            LOGGER.warning(
                "Failed to fetch users for reaction %s on message %s: %s",
                emoji_label,
                message_id,
                exc,
            )
            continue

        unique_users = []
        seen_user_ids = set()
        for user in users:
            if user["id"] in seen_user_ids:
                continue
            seen_user_ids.add(user["id"])
            unique_users.append(user)

        for user in unique_users:
            if user["id"] in supporter_ids:
                continue
            supporter_ids.add(user["id"])
            supporter_names.append(user["display_name"])

        if not unique_users:
            continue

        reaction_counts.append(
            {
                "emoji": emoji_label,
                "count": len(unique_users),
                "users": [user["display_name"] for user in unique_users],
            }
        )

    total_reactions = sum(item["count"] for item in reaction_counts)
    title_override = str(entry.get("title_override", "")).strip()
    fallback_title = f"メッセージ {message_id}"
    derived_title = derive_message_title(message.content, fallback_title)
    if title_override:
        derived_title = shorten_text(title_override, limit=90)

    return {
        "message_id": message.id,
        "channel_id": channel_id,
        "guild_id": message.guild.id if message.guild else int(entry.get("guild_id", 0)),
        "title": derived_title,
        "jump_url": message.jump_url,
        "supporter_count": len(supporter_ids),
        "supporter_names": supporter_names,
        "total_reactions": total_reactions,
        "reaction_counts": reaction_counts,
    }


async def build_guild_snapshots(guild_id: Optional[int] = None) -> List[dict]:
    state_snapshot = await get_state_snapshot()
    tracked_messages = list(state_snapshot.get("tracked_messages", {}).values())
    if guild_id is not None:
        tracked_messages = [
            entry for entry in tracked_messages if int(entry.get("guild_id", 0)) == int(guild_id)
        ]

    if not tracked_messages:
        return []

    snapshots = await asyncio.gather(
        *(fetch_reaction_snapshot(dict(entry)) for entry in tracked_messages),
        return_exceptions=False,
    )
    return [snapshot for snapshot in snapshots if snapshot]


async def collect_summary_targets() -> Dict[int, List[dict]]:
    state_snapshot = await get_state_snapshot()
    tracked_messages = list(state_snapshot.get("tracked_messages", {}).values())
    targets: Dict[int, List[dict]] = {}

    for entry in tracked_messages:
        summary_channel_id = int(entry.get("summary_channel_id") or 0)
        if summary_channel_id <= 0:
            if DEFAULT_SUMMARY_CHANNEL_ID is None:
                continue
            summary_channel_id = DEFAULT_SUMMARY_CHANNEL_ID
        targets.setdefault(summary_channel_id, []).append(dict(entry))

    return targets


async def send_summary_to_channel(
    channel_id: int,
    tracked_entries: List[dict],
    *,
    report_date: dt.date,
) -> bool:
    channel = await resolve_channel(channel_id)
    if channel is None or not isinstance(channel, discord.abc.Messageable):
        return False

    snapshots = await asyncio.gather(
        *(fetch_reaction_snapshot(dict(entry)) for entry in tracked_entries),
        return_exceptions=False,
    )
    summary_snapshots = [snapshot for snapshot in snapshots if snapshot]
    if not summary_snapshots:
        LOGGER.info("No reaction snapshots available for channel %s.", channel_id)
        return False

    pages = build_daily_summary_chunks(
        summary_snapshots,
        report_date=report_date,
        top_limit=TOP_IDEA_LIMIT,
    )
    for page in pages:
        await channel.send(page)
    return True


async def post_daily_summaries(*, report_date: Optional[dt.date] = None) -> int:
    report_date = report_date or current_time().date()
    sent_count = 0
    targets = await collect_summary_targets()
    for channel_id, tracked_entries in targets.items():
        if await was_daily_summary_sent(channel_id, report_date):
            continue
        sent = await send_summary_to_channel(channel_id, tracked_entries, report_date=report_date)
        if sent:
            await mark_daily_summary_sent(channel_id, report_date)
            sent_count += 1
    return sent_count


@tasks.loop(minutes=1)
async def daily_summary_scheduler() -> None:
    now = current_time()
    if now.hour != SUMMARY_HOUR or now.minute != SUMMARY_MINUTE:
        return

    targets = await collect_summary_targets()
    if not targets:
        return

    for channel_id, tracked_entries in targets.items():
        if await was_daily_summary_sent(channel_id, now.date()):
            continue
        sent = await send_summary_to_channel(channel_id, tracked_entries, report_date=now.date())
        if sent:
            await mark_daily_summary_sent(channel_id, now.date())


@daily_summary_scheduler.before_loop
async def before_daily_summary_scheduler() -> None:
    await bot.wait_until_ready()


@bot.event
async def on_ready() -> None:
    LOGGER.info(
        "Discord reaction bot is ready as %s. Tracking %s messages.",
        bot.user,
        len(bot_state.get("tracked_messages", {})),
    )


@bot.event
async def setup_hook() -> None:
    if GUILD_ID is not None:
        guild = discord.Object(id=GUILD_ID)
        bot.tree.copy_global_to(guild=guild)
        await bot.tree.sync(guild=guild)
        LOGGER.info("Slash commands synced to guild %s.", GUILD_ID)
    else:
        await bot.tree.sync()
        LOGGER.info("Global slash commands synced.")

    if not daily_summary_scheduler.is_running():
        daily_summary_scheduler.start()


@bot.tree.command(name="track_idea", description="企画メッセージのリアクション集計を追跡します。")
@app_commands.guild_only()
@app_commands.default_permissions(manage_guild=True)
@app_commands.describe(
    message="メッセージIDまたはDiscordメッセージURL",
    source_channel="IDだけを入れる場合の元チャンネル",
    summary_channel="日次サマリの投稿先。未指定なら既定値を使います",
    title="日報に出す企画タイトルを上書きしたい場合のみ入力します",
    emoji_filter="追跡する絵文字をカンマ区切りで指定します。例: 👍,❤️,🔥",
)
async def track_idea(
    interaction: discord.Interaction,
    message: str,
    source_channel: Optional[discord.TextChannel] = None,
    summary_channel: Optional[discord.TextChannel] = None,
    title: Optional[str] = None,
    emoji_filter: Optional[str] = None,
) -> None:
    fallback_channel_id = source_channel.id if source_channel else interaction.channel_id
    try:
        channel_id, message_id = resolve_message_reference(message, fallback_channel_id=fallback_channel_id)
    except ValueError as exc:
        await interaction.response.send_message(str(exc), ephemeral=True)
        return

    channel = await resolve_channel(channel_id)
    if channel is None or not hasattr(channel, "fetch_message"):
        await interaction.response.send_message("指定したチャンネルを読み込めませんでした。", ephemeral=True)
        return

    try:
        target_message = await channel.fetch_message(message_id)
    except discord.NotFound:
        await interaction.response.send_message("そのメッセージは見つかりませんでした。", ephemeral=True)
        return
    except discord.DiscordException as exc:
        await interaction.response.send_message(f"メッセージ取得に失敗しました: {exc}", ephemeral=True)
        return

    tracked_entry = {
        "guild_id": interaction.guild_id,
        "channel_id": channel_id,
        "message_id": message_id,
        "summary_channel_id": summary_channel.id if summary_channel else None,
        "title_override": (title or "").strip(),
        "emoji_filter": parse_emoji_csv(emoji_filter, TRACKED_EMOJIS),
        "tracked_at": current_time().isoformat(timespec="seconds"),
        "tracked_by_user_id": interaction.user.id,
    }
    await upsert_tracked_message(tracked_entry)

    summary_target = (
        summary_channel.mention
        if summary_channel is not None
        else f"<#{DEFAULT_SUMMARY_CHANNEL_ID}>"
        if DEFAULT_SUMMARY_CHANNEL_ID is not None
        else "未設定"
    )
    preview_title = derive_message_title(target_message.content, f"メッセージ {message_id}")
    await interaction.response.send_message(
        (
            f"追跡を開始しました。\n"
            f"企画: {preview_title}\n"
            f"メッセージ: {target_message.jump_url}\n"
            f"日次通知先: {summary_target}\n"
            f"対象リアクション: {', '.join(tracked_entry['emoji_filter'])}"
        ),
        ephemeral=True,
    )


@bot.tree.command(name="untrack_idea", description="追跡中の企画メッセージを解除します。")
@app_commands.guild_only()
@app_commands.default_permissions(manage_guild=True)
@app_commands.describe(message_id="追跡解除するメッセージID")
async def untrack_idea(interaction: discord.Interaction, message_id: str) -> None:
    try:
        _, resolved_message_id = resolve_message_reference(message_id, fallback_channel_id=interaction.channel_id)
    except ValueError as exc:
        await interaction.response.send_message(str(exc), ephemeral=True)
        return

    removed = await delete_tracked_message(resolved_message_id)
    if not removed:
        await interaction.response.send_message("そのメッセージは追跡対象に入っていません。", ephemeral=True)
        return

    await interaction.response.send_message(
        f"メッセージ `{resolved_message_id}` の追跡を解除しました。",
        ephemeral=True,
    )


@bot.tree.command(name="list_tracked_ideas", description="追跡中の企画メッセージ一覧を表示します。")
@app_commands.guild_only()
async def list_tracked_ideas(interaction: discord.Interaction) -> None:
    state_snapshot = await get_state_snapshot()
    entries = [
        dict(entry)
        for entry in state_snapshot.get("tracked_messages", {}).values()
        if int(entry.get("guild_id", 0)) == int(interaction.guild_id or 0)
    ]
    if not entries:
        await interaction.response.send_message("このサーバーではまだ企画追跡が登録されていません。", ephemeral=True)
        return

    entries.sort(key=lambda item: item.get("tracked_at", ""), reverse=True)
    lines = ["現在の追跡企画:"]
    for entry in entries[:20]:
        summary_channel_id = int(entry.get("summary_channel_id") or 0)
        summary_target = f"<#{summary_channel_id}>" if summary_channel_id > 0 else (
            f"<#{DEFAULT_SUMMARY_CHANNEL_ID}>" if DEFAULT_SUMMARY_CHANNEL_ID else "未設定"
        )
        lines.append(
            (
                f"- `{entry['message_id']}` in <#{entry['channel_id']}>"
                f" / 通知先 {summary_target}"
                f" / 絵文字 {', '.join(entry.get('emoji_filter') or TRACKED_EMOJIS)}"
            )
        )

    await interaction.response.send_message("\n".join(lines), ephemeral=True)


@bot.tree.command(name="idea_summary", description="追跡中の企画リアクションをその場でプレビューします。")
@app_commands.guild_only()
@app_commands.describe(message_id="特定メッセージだけ見たい場合に指定します")
async def idea_summary(
    interaction: discord.Interaction,
    message_id: Optional[str] = None,
) -> None:
    await interaction.response.defer(ephemeral=True, thinking=True)

    if message_id:
        try:
            _, resolved_message_id = resolve_message_reference(message_id, fallback_channel_id=interaction.channel_id)
        except ValueError as exc:
            await interaction.followup.send(str(exc), ephemeral=True)
            return

        state_snapshot = await get_state_snapshot()
        entry = state_snapshot.get("tracked_messages", {}).get(tracked_message_key(resolved_message_id))
        if not entry:
            await interaction.followup.send("そのメッセージは追跡対象に入っていません。", ephemeral=True)
            return
        snapshot = await fetch_reaction_snapshot(dict(entry))
        snapshots = [snapshot] if snapshot else []
    else:
        snapshots = await build_guild_snapshots(guild_id=interaction.guild_id)

    pages = build_daily_summary_chunks(
        snapshots,
        report_date=current_time().date(),
        top_limit=TOP_IDEA_LIMIT if not message_id else 1,
    )
    for page in pages:
        await interaction.followup.send(page, ephemeral=True)


@bot.tree.command(name="post_daily_summary", description="日次サマリを今すぐ投稿します。")
@app_commands.guild_only()
@app_commands.default_permissions(manage_guild=True)
@app_commands.describe(summary_channel="投稿先チャンネル。未指定なら追跡設定または既定値を使います")
async def post_daily_summary(
    interaction: discord.Interaction,
    summary_channel: Optional[discord.TextChannel] = None,
) -> None:
    await interaction.response.defer(ephemeral=True, thinking=True)

    if summary_channel is not None:
        state_snapshot = await get_state_snapshot()
        tracked_entries = [
            dict(entry)
            for entry in state_snapshot.get("tracked_messages", {}).values()
            if int(entry.get("guild_id", 0)) == int(interaction.guild_id or 0)
            and (
                int(entry.get("summary_channel_id") or 0) == summary_channel.id
                or (
                    not entry.get("summary_channel_id")
                    and DEFAULT_SUMMARY_CHANNEL_ID == summary_channel.id
                )
            )
        ]
        if not tracked_entries:
            await interaction.followup.send("そのチャンネル向けの追跡企画はまだありません。", ephemeral=True)
            return

        sent = await send_summary_to_channel(
            summary_channel.id,
            tracked_entries,
            report_date=current_time().date(),
        )
        if sent:
            await mark_daily_summary_sent(summary_channel.id, current_time().date())
        await interaction.followup.send(
            f"{summary_channel.mention} に日次サマリを投稿しました。" if sent else "投稿対象がありませんでした。",
            ephemeral=True,
        )
        return

    sent_count = await post_daily_summaries(report_date=current_time().date())
    if sent_count <= 0:
        await interaction.followup.send(
            "投稿先チャンネルが未設定か、投稿できる追跡企画がまだありません。",
            ephemeral=True,
        )
        return

    await interaction.followup.send(
        f"{sent_count} チャンネルに日次サマリを投稿しました。",
        ephemeral=True,
    )


def validate_environment() -> None:
    if not BOT_TOKEN:
        raise SystemExit("DISCORD_BOT_TOKEN を .env に設定してください。")


def main() -> None:
    validate_environment()
    bot.run(BOT_TOKEN, log_handler=None)


if __name__ == "__main__":
    main()
