from __future__ import annotations

from datetime import datetime

from app.discord_bot.api_client import GuildOSApiClient
from app.discord_bot import formatters


def register_commands(bot: object, client: GuildOSApiClient | None = None) -> None:
    """Register slash commands on a discord.py bot.

    This function imports discord lazily so the backend API can run without
    Discord dependencies being active.
    """

    import discord
    from discord import app_commands

    api = client or GuildOSApiClient()

    def discord_context_ids(interaction: discord.Interaction) -> tuple[str | None, str | None]:
        channel = interaction.channel
        if isinstance(channel, discord.Thread):
            return str(channel.id), str(channel.parent_id) if channel.parent_id else None
        if channel is not None:
            return None, str(channel.id)
        return None, None

    async def resolve_project_id(interaction: discord.Interaction, project_id: str = "") -> str:
        if project_id.strip():
            return project_id.strip()
        thread_id, channel_id = discord_context_ids(interaction)
        data = api.resolve_project(discord_thread_id=thread_id, discord_channel_id=channel_id)
        return str(data["id"])

    @bot.tree.error
    async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError) -> None:
        message = f"処理に失敗しました。入力内容を確認して再試行してください。\n詳細: {str(error)[:180]}"
        if interaction.response.is_done():
            await interaction.followup.send(message, ephemeral=True)
        else:
            await interaction.response.send_message(message, ephemeral=True)

    @bot.tree.command(name="opportunity_add", description="手動で機会情報を登録します")
    @app_commands.describe(title="案件名", host="主催者", source_url="詳細URL", summary="概要")
    async def opportunity_add(interaction: discord.Interaction, title: str, host: str, source_url: str, summary: str = "") -> None:
        await interaction.response.defer(ephemeral=True)
        data = api.create_opportunity(
            {
                "source_name": "discord_manual",
                "actor_id": f"discord:{interaction.user.id}",
                "items": [{"title": title, "host": host, "source_url": source_url, "summary": summary}],
            }
        )
        await interaction.followup.send(formatters.format_opportunity_response(data), ephemeral=True)

    @bot.tree.command(name="project_create", description="案件からプロジェクト作業場を作ります")
    @app_commands.describe(opportunity_id="opportunity_idまたはcompetition_id", title="任意のプロジェクト名", concept="初期コンセプト")
    async def project_create(
        interaction: discord.Interaction,
        opportunity_id: str,
        title: str = "",
        concept: str = "",
    ) -> None:
        await interaction.response.defer()
        thread_id, channel_id = discord_context_ids(interaction)
        data = api.create_project(
            {
                "opportunity_id": opportunity_id,
                "title": title or None,
                "concept_text": concept or None,
                "discord_guild_id": str(interaction.guild_id) if interaction.guild_id else None,
                "discord_channel_id": channel_id,
                "discord_thread_id": thread_id,
                "created_by": f"discord:{interaction.user.id}",
                "metadata": {"source": "discord:/project_create"},
            }
        )
        await interaction.followup.send(formatters.format_project_response(data))

    @bot.tree.command(name="idea", description="企画の種を登録して企画カードを作ります")
    async def idea(interaction: discord.Interaction, text: str, project_id: str = "") -> None:
        await interaction.response.defer()
        resolved_project_id = await resolve_project_id(interaction, project_id)
        data = api.create_idea(
            resolved_project_id,
            {"raw_text": text, "source": "discord:/idea", "created_by": f"discord:{interaction.user.id}"},
        )
        await interaction.followup.send(formatters.format_idea_response(data))

    @bot.tree.command(name="team", description="座組候補を生成します")
    async def team(interaction: discord.Interaction, project_id: str = "") -> None:
        await interaction.response.defer()
        resolved_project_id = await resolve_project_id(interaction, project_id)
        data = api.suggest_team(resolved_project_id, {"actor_id": f"discord:{interaction.user.id}"})
        await interaction.followup.send(formatters.format_team_response(data))

    @bot.tree.command(name="summary", description="議事録を要約します")
    async def summary(interaction: discord.Interaction, notes: str, project_id: str = "") -> None:
        await interaction.response.defer()
        resolved_project_id = await resolve_project_id(interaction, project_id)
        data = api.create_meeting(resolved_project_id, {"mode": "summary", "title": "Discord議事録", "raw_notes": notes})
        await interaction.followup.send(formatters.format_meeting_response(data))

    @bot.tree.command(name="meeting", description="会議予定を登録します")
    async def meeting(interaction: discord.Interaction, purpose: str, duration_minutes: int = 60, project_id: str = "") -> None:
        await interaction.response.defer()
        resolved_project_id = await resolve_project_id(interaction, project_id)
        data = api.create_meeting(
            resolved_project_id,
            {
                "mode": "schedule",
                "title": "Discord会議",
                "purpose_text": purpose,
                "duration_minutes": duration_minutes,
            },
        )
        await interaction.followup.send(formatters.format_meeting_response(data))

    @bot.tree.command(name="schedule", description="締切から逆算スケジュールを作ります")
    async def schedule(interaction: discord.Interaction, deadline_at: str, tasks: str, project_id: str = "") -> None:
        await interaction.response.defer()
        task_items = [{"title": item.strip(), "duration_days": 1} for item in tasks.split(",") if item.strip()]
        # Validate ISO-ish datetime early so Discord users get a clear input error.
        datetime.fromisoformat(deadline_at.replace("Z", "+00:00"))
        resolved_project_id = await resolve_project_id(interaction, project_id)
        data = api.generate_schedule(
            resolved_project_id,
            {"deadline_at": deadline_at, "tasks": task_items or [{"title": "提案準備", "duration_days": 1}]},
        )
        await interaction.followup.send(formatters.format_schedule_response(data))

    @bot.tree.command(name="deck", description="提案デッキを生成します")
    async def deck(interaction: discord.Interaction, title: str = "", project_id: str = "") -> None:
        await interaction.response.defer()
        resolved_project_id = await resolve_project_id(interaction, project_id)
        data = api.generate_deck(resolved_project_id, {"title": title or None, "created_by": f"discord:{interaction.user.id}"})
        await interaction.followup.send(formatters.format_deck_response(data))

    @bot.tree.command(name="archive", description="プロジェクトの結果を保存します")
    async def archive(interaction: discord.Interaction, result_status: str, final_summary: str, project_id: str = "") -> None:
        await interaction.response.defer()
        resolved_project_id = await resolve_project_id(interaction, project_id)
        data = api.archive_project(
            resolved_project_id,
            {
                "result_status": result_status,
                "final_summary": final_summary,
                "created_by": f"discord:{interaction.user.id}",
            },
        )
        await interaction.followup.send(formatters.format_archive_response(data))
