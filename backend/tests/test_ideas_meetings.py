from __future__ import annotations

import unittest
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from app.api.routes.projects import create_project_idea_route, create_project_meeting_route
from app.models import AuditLog, Competition, Idea, Meeting, Project
from app.schemas.project import ProjectIdeaCreateRequest, ProjectMeetingRequest


class FakeSession:
    def __init__(
        self,
        *,
        projects: dict[UUID, Project] | None = None,
        competitions: dict[UUID, Competition] | None = None,
    ) -> None:
        self.projects = projects or {}
        self.competitions = competitions or {}
        self.added: list[Any] = []
        self.committed = False
        self.rolled_back = False

    def get(self, model: Any, object_id: UUID) -> Any:
        if model is Project:
            return self.projects.get(object_id)
        if model is Competition:
            return self.competitions.get(object_id)
        return None

    def add(self, instance: Any) -> None:
        self.added.append(instance)

    def flush(self) -> None:
        now = datetime.now(timezone.utc)
        for instance in self.added:
            if isinstance(instance, (Idea, Meeting, AuditLog)):
                if instance.id is None:
                    instance.id = uuid4()
                instance.created_at = getattr(instance, "created_at", None) or now
            if isinstance(instance, Meeting):
                instance.updated_at = getattr(instance, "updated_at", None) or now
            if isinstance(instance, AuditLog):
                instance.payload_json = instance.payload_json or {}

    def commit(self) -> None:
        self.committed = True

    def rollback(self) -> None:
        self.rolled_back = True


def competition_fixture(*, competition_id: UUID | None = None) -> Competition:
    now = datetime.now(timezone.utc)
    return Competition(
        id=competition_id or uuid4(),
        external_id="saga-idea-001",
        title="地域回遊企画プロポーザル",
        host="佐賀県",
        category="community",
        status="discovered",
        deadline_at=now,
        summary="商店街を回遊する地域企画を募集",
        requirements_text="協働体制、KPI、広報設計が必要",
        source_url="https://example.com/opportunities/idea-1",
        source_hash="idea-source-hash",
        created_at=now,
        updated_at=now,
    )


def project_fixture(
    *,
    project_id: UUID | None = None,
    opportunity_id: UUID | None = None,
    status: str = "intake",
    concept_text: str | None = None,
) -> Project:
    now = datetime.now(timezone.utc)
    return Project(
        id=project_id or uuid4(),
        opportunity_id=opportunity_id or uuid4(),
        title="地域回遊プロジェクト",
        status=status,
        concept_text=concept_text,
        summary_text=None,
        schedule_json={},
        metadata_json={},
        discord_guild_id="guild-1",
        discord_channel_id="channel-1",
        discord_thread_id="thread-1",
        created_by="test",
        created_at=now,
        updated_at=now,
    )


class IdeasMeetingsServiceTests(unittest.TestCase):
    def test_create_project_idea_route_saves_card_and_moves_project_to_ideation(self) -> None:
        competition = competition_fixture()
        project = project_fixture(opportunity_id=competition.id, status="intake")
        db = FakeSession(projects={project.id: project}, competitions={competition.id: competition})
        payload = ProjectIdeaCreateRequest(
            raw_text="地域の商店街を回遊する参加型イベントをつくりたい。",
            source="discord:/idea",
            discord_message_id="message-1",
            created_by="discord:123",
        )

        response = create_project_idea_route(project.id, payload, db=db)  # type: ignore[arg-type]

        self.assertTrue(db.committed)
        self.assertFalse(db.rolled_back)
        self.assertEqual(project.status, "ideation")
        self.assertEqual(project.concept_text, payload.raw_text)
        self.assertEqual(response.project_id, project.id)
        self.assertIn("地域の商店街", response.core_concept or "")
        self.assertEqual(response.related_links, [competition.source_url])
        self.assertIn("主な対象者は誰ですか？", response.next_questions)
        self.assertIn("案件要件との対応がまだ薄い可能性があります。要件に対する打ち返しを追加してください。", response.warnings)

        saved_idea = next(instance for instance in db.added if isinstance(instance, Idea))
        self.assertEqual(saved_idea.raw_text, payload.raw_text)
        self.assertEqual(saved_idea.source, "discord:/idea")
        self.assertTrue(any(isinstance(instance, AuditLog) for instance in db.added))

    def test_create_project_idea_route_keeps_existing_concept_text(self) -> None:
        competition = competition_fixture()
        project = project_fixture(opportunity_id=competition.id, status="screening", concept_text="最初のコンセプト")
        db = FakeSession(projects={project.id: project}, competitions={competition.id: competition})
        payload = ProjectIdeaCreateRequest(raw_text="地域回遊の第2案", created_by="discord:123")

        create_project_idea_route(project.id, payload, db=db)  # type: ignore[arg-type]

        self.assertTrue(db.committed)
        self.assertEqual(project.status, "ideation")
        self.assertEqual(project.concept_text, "最初のコンセプト")

    def test_create_project_meeting_route_summarizes_notes_and_requires_human_review(self) -> None:
        project = project_fixture(status="team_review")
        db = FakeSession(projects={project.id: project})
        payload = ProjectMeetingRequest(
            mode="summary",
            title="初回企画会議",
            participants=["山田", "佐藤"],
            raw_notes="\n".join(
                [
                    "決定: 商店街回遊を第一候補にする",
                    "未決: 予算配分を確認する",
                    "TODO: 山田が協力店舗へ連絡する",
                    "課題: 雨天時導線を要検討",
                ]
            ),
            discord_message_id="message-2",
        )

        response = create_project_meeting_route(project.id, payload, db=db)  # type: ignore[arg-type]

        self.assertTrue(db.committed)
        self.assertFalse(db.rolled_back)
        self.assertEqual(project.status, "planning")
        self.assertTrue(response.human_review_required)
        self.assertIn("決定: 商店街回遊を第一候補にする", response.decisions)
        self.assertIn("未決: 予算配分を確認する", response.open_questions)
        self.assertTrue(any("協力店舗へ連絡" in item["title"] for item in response.action_items))

        saved_meeting = next(instance for instance in db.added if isinstance(instance, Meeting))
        self.assertEqual(saved_meeting.title, "初回企画会議")
        self.assertEqual(saved_meeting.participants_json, ["山田", "佐藤"])
        self.assertTrue(any(isinstance(instance, AuditLog) for instance in db.added))

    def test_create_project_meeting_route_registers_schedule_mode_prompt(self) -> None:
        project = project_fixture(status="ideation")
        db = FakeSession(projects={project.id: project})
        payload = ProjectMeetingRequest(
            mode="schedule",
            title="壁打ち会議",
            purpose_text="初期案の面白さと実行可能性を確認する",
            duration_minutes=60,
        )

        response = create_project_meeting_route(project.id, payload, db=db)  # type: ignore[arg-type]

        self.assertTrue(db.committed)
        self.assertEqual(project.status, "planning")
        self.assertEqual(response.summary_text, "初期案の面白さと実行可能性を確認する")
        self.assertEqual(response.decisions, [])
        self.assertEqual(response.action_items, [])
        self.assertEqual(response.open_questions, ["会議後に /summary で決定事項と次アクションを記録してください。"])
        self.assertTrue(response.human_review_required)


if __name__ == "__main__":
    unittest.main()
