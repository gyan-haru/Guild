from __future__ import annotations

import unittest
from datetime import datetime, timezone
from typing import Any
from unittest.mock import patch
from uuid import UUID, uuid4

from fastapi import HTTPException

from app.api.routes.projects import create_project_route, resolve_project_route
from app.models import AuditLog, Competition, Project
from app.schemas.project import ProjectCreateRequest
from app.services.projects import resolve_project_for_discord


class FakeScalarResult:
    def __init__(self, items: list[Any]) -> None:
        self.items = items

    def all(self) -> list[Any]:
        return self.items


class FakeSession:
    def __init__(
        self,
        *,
        competitions: dict[UUID, Competition] | None = None,
        scalar_results: list[Any] | None = None,
        scalars_results: list[list[Any]] | None = None,
    ) -> None:
        self.competitions = competitions or {}
        self.projects: dict[UUID, Project] = {}
        self.scalar_results = list(scalar_results or [])
        self.scalars_results = list(scalars_results or [])
        self.added: list[Any] = []
        self.committed = False
        self.rolled_back = False

    def get(self, model: Any, object_id: UUID) -> Any:
        if model is Competition:
            return self.competitions.get(object_id)
        if model is Project:
            return self.projects.get(object_id)
        return None

    def scalar(self, statement: Any) -> Any:
        if self.scalar_results:
            return self.scalar_results.pop(0)
        return None

    def scalars(self, statement: Any) -> FakeScalarResult:
        if self.scalars_results:
            return FakeScalarResult(self.scalars_results.pop(0))
        return FakeScalarResult([])

    def add(self, instance: Any) -> None:
        self.added.append(instance)
        if isinstance(instance, Project) and instance.id is not None:
            self.projects[instance.id] = instance

    def flush(self) -> None:
        now = datetime.now(timezone.utc)
        for instance in self.added:
            if isinstance(instance, Project):
                if instance.id is None:
                    instance.id = uuid4()
                instance.created_at = getattr(instance, "created_at", None) or now
                instance.updated_at = getattr(instance, "updated_at", None) or now
                instance.schedule_json = instance.schedule_json or {}
                instance.metadata_json = instance.metadata_json or {}
                self.projects[instance.id] = instance
            if isinstance(instance, AuditLog):
                if instance.id is None:
                    instance.id = uuid4()
                instance.created_at = getattr(instance, "created_at", None) or now
                instance.payload_json = instance.payload_json or {}

    def commit(self) -> None:
        self.committed = True

    def rollback(self) -> None:
        self.rolled_back = True


def competition_fixture(competition_id: UUID) -> Competition:
    now = datetime.now(timezone.utc)
    return Competition(
        id=competition_id,
        title="地域回遊企画プロポーザル",
        host="佐賀県",
        category="community",
        status="discovered",
        summary="地域回遊を促す企画募集",
        requirements_text="協働体制、KPI、広報設計が必要",
        source_url="https://example.com/opportunities/1",
        source_hash="source-hash-1",
        created_at=now,
        updated_at=now,
    )


def project_fixture(*, project_id: UUID | None = None, opportunity_id: UUID | None = None, channel_id: str = "channel-1") -> Project:
    now = datetime.now(timezone.utc)
    return Project(
        id=project_id or uuid4(),
        opportunity_id=opportunity_id or uuid4(),
        title="地域回遊プロジェクト",
        status="intake",
        concept_text=None,
        summary_text=None,
        schedule_json={},
        metadata_json={},
        discord_guild_id="guild-1",
        discord_channel_id=channel_id,
        discord_thread_id=None,
        created_by="test",
        created_at=now,
        updated_at=now,
    )


class ProjectApiTests(unittest.TestCase):
    def test_create_project_route_persists_project_and_commits(self) -> None:
        competition_id = uuid4()
        db = FakeSession(
            competitions={competition_id: competition_fixture(competition_id)},
            scalar_results=[None],
        )
        payload = ProjectCreateRequest(
            opportunity_id=competition_id,
            title="地域回遊プロジェクト",
            concept_text="空き店舗を使って親子が回遊する企画",
            discord_guild_id="guild-1",
            discord_channel_id="channel-1",
            discord_thread_id="thread-1",
            created_by="discord:123",
            metadata={"source": "test"},
        )

        response = create_project_route(payload, db=db)  # type: ignore[arg-type]

        self.assertTrue(db.committed)
        self.assertFalse(db.rolled_back)
        self.assertEqual(response.opportunity_id, competition_id)
        self.assertEqual(response.title, "地域回遊プロジェクト")
        self.assertEqual(response.status, "intake")
        self.assertIn("座組候補を生成する", response.next_actions)

        created_project = next(instance for instance in db.added if isinstance(instance, Project))
        self.assertEqual(created_project.discord_thread_id, "thread-1")
        self.assertEqual(created_project.metadata_json, {"source": "test"})

    def test_resolve_project_for_discord_prefers_thread_over_channel(self) -> None:
        thread_project = project_fixture(channel_id="channel-parent")
        channel_project = project_fixture(channel_id="channel-parent")
        db = FakeSession(
            scalar_results=[thread_project],
            scalars_results=[[channel_project]],
        )

        with patch("app.services.projects.get_project_detail", return_value={"id": str(thread_project.id)}) as get_detail:
            result = resolve_project_for_discord(
                db,  # type: ignore[arg-type]
                discord_thread_id="thread-1",
                discord_channel_id="channel-parent",
            )

        self.assertEqual(result, {"id": str(thread_project.id)})
        get_detail.assert_called_once_with(db, thread_project.id)
        self.assertEqual(len(db.scalars_results), 1)

    def test_resolve_project_for_discord_rejects_ambiguous_channel(self) -> None:
        db = FakeSession(
            scalar_results=[None],
            scalars_results=[[project_fixture(channel_id="channel-1"), project_fixture(channel_id="channel-1")]],
        )

        with self.assertRaisesRegex(ValueError, "multiple active projects"):
            resolve_project_for_discord(
                db,  # type: ignore[arg-type]
                discord_channel_id="channel-1",
            )

    def test_resolve_project_route_returns_404_without_discord_context(self) -> None:
        db = FakeSession()

        with self.assertRaises(HTTPException) as context:
            resolve_project_route(discord_thread_id=None, discord_channel_id=None, db=db)  # type: ignore[arg-type]

        self.assertEqual(context.exception.status_code, 404)
        self.assertIn("discord_thread_id or discord_channel_id is required", str(context.exception.detail))


if __name__ == "__main__":
    unittest.main()
