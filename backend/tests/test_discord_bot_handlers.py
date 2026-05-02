from __future__ import annotations

import unittest
from types import SimpleNamespace
from typing import Any

from app.discord_bot.commands import register_commands


class FakeTree:
    def __init__(self) -> None:
        self.commands: dict[str, Any] = {}
        self.error_handler: Any = None

    def error(self, handler: Any) -> Any:
        self.error_handler = handler
        return handler

    def command(self, *, name: str, description: str) -> Any:
        def decorator(handler: Any) -> Any:
            self.commands[name] = handler
            return handler

        return decorator


class FakeBot:
    def __init__(self) -> None:
        self.tree = FakeTree()


class FakeResponse:
    def __init__(self) -> None:
        self.deferred = False
        self.ephemeral: bool | None = None
        self.messages: list[dict[str, Any]] = []

    async def defer(self, *, ephemeral: bool = False) -> None:
        self.deferred = True
        self.ephemeral = ephemeral

    def is_done(self) -> bool:
        return self.deferred or bool(self.messages)

    async def send_message(self, message: str, *, ephemeral: bool = False) -> None:
        self.messages.append({"message": message, "ephemeral": ephemeral})


class FakeFollowup:
    def __init__(self) -> None:
        self.messages: list[dict[str, Any]] = []

    async def send(self, message: str, *, ephemeral: bool = False) -> None:
        self.messages.append({"message": message, "ephemeral": ephemeral})


class FakeChannel:
    def __init__(self, channel_id: str) -> None:
        self.id = channel_id


class FakeInteraction:
    def __init__(self, *, channel_id: str = "channel-1", guild_id: int = 123, user_id: int = 456) -> None:
        self.channel = FakeChannel(channel_id)
        self.guild_id = guild_id
        self.user = SimpleNamespace(id=user_id)
        self.response = FakeResponse()
        self.followup = FakeFollowup()


class FakeGuildOSApiClient:
    def __init__(self) -> None:
        self.created_projects: list[dict[str, Any]] = []
        self.resolve_calls: list[dict[str, Any]] = []
        self.created_ideas: list[dict[str, Any]] = []

    def create_project(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.created_projects.append(payload)
        return {
            "id": "project-1",
            "title": payload.get("title") or "案件プロジェクト",
            "status": "intake",
            "next_actions": ["座組候補を生成する", "企画の種を登録する"],
        }

    def resolve_project(self, *, discord_thread_id: str | None = None, discord_channel_id: str | None = None) -> dict[str, Any]:
        self.resolve_calls.append(
            {
                "discord_thread_id": discord_thread_id,
                "discord_channel_id": discord_channel_id,
            }
        )
        return {"id": "resolved-project"}

    def create_idea(self, project_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        self.created_ideas.append({"project_id": project_id, "payload": payload})
        return {
            "idea_id": "idea-1",
            "project_id": project_id,
            "core_concept": "地域を遊び場にする",
            "summary_text": payload["raw_text"],
            "expected_value": "関係人口の増加",
            "related_links": [],
            "next_questions": ["誰に最初に届けますか？"],
            "warnings": [],
        }


class DiscordBotHandlerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.bot = FakeBot()
        self.api = FakeGuildOSApiClient()
        register_commands(self.bot, self.api)

    async def test_project_create_passes_discord_context_to_api(self) -> None:
        interaction = FakeInteraction(channel_id="channel-99", guild_id=777, user_id=888)

        await self.bot.tree.commands["project_create"](
            interaction,
            opportunity_id="00000000-0000-0000-0000-000000000001",
            title="地域回遊プロジェクト",
            concept="空き店舗を使って親子が回遊する企画",
        )

        self.assertTrue(interaction.response.deferred)
        self.assertEqual(
            self.api.created_projects,
            [
                {
                    "opportunity_id": "00000000-0000-0000-0000-000000000001",
                    "title": "地域回遊プロジェクト",
                    "concept_text": "空き店舗を使って親子が回遊する企画",
                    "discord_guild_id": "777",
                    "discord_channel_id": "channel-99",
                    "discord_thread_id": None,
                    "created_by": "discord:888",
                    "metadata": {"source": "discord:/project_create"},
                }
            ],
        )
        self.assertIn("プロジェクトを作成しました", interaction.followup.messages[0]["message"])

    async def test_idea_resolves_project_from_channel_when_project_id_is_omitted(self) -> None:
        interaction = FakeInteraction(channel_id="channel-42")

        await self.bot.tree.commands["idea"](interaction, text="夜の商店街を舞台にした親子回遊企画")

        self.assertEqual(
            self.api.resolve_calls,
            [{"discord_thread_id": None, "discord_channel_id": "channel-42"}],
        )
        self.assertEqual(self.api.created_ideas[0]["project_id"], "resolved-project")
        self.assertEqual(self.api.created_ideas[0]["payload"]["source"], "discord:/idea")

    async def test_idea_uses_explicit_project_id_without_resolving_context(self) -> None:
        interaction = FakeInteraction(channel_id="channel-42")

        await self.bot.tree.commands["idea"](
            interaction,
            text="高校生と企業が混ざる公開企画会議",
            project_id="explicit-project",
        )

        self.assertEqual(self.api.resolve_calls, [])
        self.assertEqual(self.api.created_ideas[0]["project_id"], "explicit-project")


if __name__ == "__main__":
    unittest.main()
