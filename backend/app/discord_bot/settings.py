from __future__ import annotations

from app.core.config import get_settings


def discord_token() -> str:
    return get_settings().discord_bot_token


def discord_guild_id() -> str:
    return get_settings().discord_guild_id


def api_base_url() -> str:
    return get_settings().guild_os_api_base_url.rstrip("/")


def api_key() -> str:
    return get_settings().guild_os_api_key
