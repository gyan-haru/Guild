from __future__ import annotations

import discord
from discord import app_commands

from app.discord_bot.commands import register_commands
from app.discord_bot.settings import discord_guild_id, discord_token


def build_bot() -> discord.Client:
    intents = discord.Intents.default()
    bot = discord.Client(intents=intents)
    bot.tree = app_commands.CommandTree(bot)
    register_commands(bot)
    return bot


def run_bot() -> None:
    token = discord_token()
    if not token:
        raise RuntimeError("DISCORD_BOT_TOKEN is required")
    bot = build_bot()

    @bot.event
    async def on_ready() -> None:
        guild_id = discord_guild_id()
        if guild_id:
            guild = discord.Object(id=int(guild_id))
            bot.tree.copy_global_to(guild=guild)
            await bot.tree.sync(guild=guild)
        else:
            await bot.tree.sync()
        print(f"Guild OS bot logged in as {bot.user}")

    bot.run(token)
