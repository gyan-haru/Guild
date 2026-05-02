from __future__ import annotations

import unittest
from datetime import datetime, timezone
from typing import Any
from unittest.mock import patch
from uuid import UUID, uuid4

from app.api.routes.projects import generate_project_team_suggestions_route
from app.models import AuditLog, Project
from app.schemas.project import ProjectTeamSuggestionRequest
from app.schemas.suggestion import RoleAssignmentRead, TeamSuggestionResponse, TeamVariantRead


class FakeSession:
    def __init__(self, *, projects: dict[UUID, Project] | None = None) -> None:
        self.projects = projects or {}
        self.added: list[Any] = []
        self.committed = False
        self.rolled_back = False

    def get(self, model: Any, object_id: UUID) -> Any:
        if model is Project:
            return self.projects.get(object_id)
        return None

    def add(self, instance: Any) -> None:
        self.added.append(instance)

    def commit(self) -> None:
        self.committed = True

    def rollback(self) -> None:
        self.rolled_back = True


def project_fixture(*, status: str = "intake") -> Project:
    now = datetime.now(timezone.utc)
    return Project(
        id=uuid4(),
        opportunity_id=uuid4(),
        title="地域回遊プロジェクト",
        status=status,
        concept_text=None,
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


def assignment_fixture(role_label: str, member_name: str) -> RoleAssignmentRead:
    return RoleAssignmentRead(
        role_key=role_label.lower(),
        role_label=role_label,
        member_id=uuid4(),
        member_name=member_name,
        organization="企画ギルド",
        availability_score=0.8,
        compatibility_score=0.7,
        role_fit_score=0.9,
        final_score=0.82,
        rationale=f"{role_label} としてのスキル一致度をもとに算出しています。",
        philosophy_warning=None,
    )


def variant_fixture(
    *,
    variant_key: str,
    title: str,
    role_label: str,
    member_name: str,
    missing_roles: list[str] | None = None,
    warnings: list[str] | None = None,
    risk_comments: list[str] | None = None,
) -> TeamVariantRead:
    return TeamVariantRead(
        variant_key=variant_key,
        title=title,
        summary=f"{title} の候補チーム案です。",
        team_score=0.82,
        assignments=[assignment_fixture(role_label, member_name)],
        missing_roles=missing_roles or [],
        warnings=warnings or [],
        risk_comments=risk_comments or ["人間レビュー前提で、声がけ順序と兼務可否を確認してください。"],
    )


def team_suggestion_response(*, project: Project) -> TeamSuggestionResponse:
    return TeamSuggestionResponse(
        suggestion_id=uuid4(),
        competition_id=project.opportunity_id,
        evaluation_id=None,
        version_no=3,
        generated_at=datetime.now(timezone.utc),
        required_roles=["実行オペレーション", "企画責任者", "リサーチ"],
        variants=[
            variant_fixture(
                variant_key="stable",
                title="安定実行型",
                role_label="企画責任者",
                member_name="山田企画",
            ),
            variant_fixture(
                variant_key="concept_first",
                title="企画先行型",
                role_label="リサーチ",
                member_name="佐藤リサーチ",
                missing_roles=["実行オペレーション"],
                warnings=["実行オペレーション に適した候補が不足しています。"],
                risk_comments=["稼働に余裕が少ない候補が含まれます。"],
            ),
            variant_fixture(
                variant_key="lean",
                title="最小構成型",
                role_label="PM / ディレクター",
                member_name="田中PM",
            ),
        ],
        citations=[],
    )


class TeamSuggestionProjectApiTests(unittest.TestCase):
    def test_project_team_suggestion_route_persists_review_contract(self) -> None:
        project = project_fixture(status="intake")
        db = FakeSession(projects={project.id: project})
        payload = ProjectTeamSuggestionRequest(actor_id="discord:123", max_variants=2)
        fake_response = team_suggestion_response(project=project)

        with patch("app.services.guild_teams.generate_team_suggestions", return_value=fake_response) as generator:
            response = generate_project_team_suggestions_route(project.id, payload, db=db)  # type: ignore[arg-type]

        generator.assert_called_once_with(
            db,
            competition_id=project.opportunity_id,
            project_id=project.id,
            actor_id="discord:123",
            access_scope="community",
            persist_result=True,
        )
        self.assertTrue(db.committed)
        self.assertFalse(db.rolled_back)
        self.assertEqual(project.status, "team_review")
        self.assertEqual(response.project_id, project.id)
        self.assertEqual(response.opportunity_id, project.opportunity_id)
        self.assertEqual(response.version_no, 3)
        self.assertEqual(len(response.variants), 2)
        self.assertTrue(response.human_review_required)
        self.assertEqual(response.recommended_outreach_order[:3], ["企画責任者", "実行オペレーション", "リサーチ"])
        self.assertIn("稼働に余裕が少ない候補が含まれます。", response.risks)
        self.assertIn("実行オペレーション が未充足です。", response.risks)
        self.assertIn("実行オペレーション に適した候補が不足しています。", response.warnings)
        self.assertTrue(any(isinstance(instance, AuditLog) for instance in db.added))

    def test_project_team_suggestion_route_does_not_downgrade_existing_status(self) -> None:
        project = project_fixture(status="drafting")
        db = FakeSession(projects={project.id: project})
        payload = ProjectTeamSuggestionRequest(actor_id="discord:123", max_variants=1)

        with patch("app.services.guild_teams.generate_team_suggestions", return_value=team_suggestion_response(project=project)):
            response = generate_project_team_suggestions_route(project.id, payload, db=db)  # type: ignore[arg-type]

        self.assertTrue(db.committed)
        self.assertEqual(project.status, "drafting")
        self.assertTrue(response.human_review_required)

    def test_project_team_suggestion_route_rolls_back_when_project_is_missing(self) -> None:
        db = FakeSession(projects={})
        payload = ProjectTeamSuggestionRequest(actor_id="discord:123")

        with patch("app.api.routes.projects.record_audit_log_safe") as record_safe:
            with self.assertRaises(Exception) as context:
                generate_project_team_suggestions_route(uuid4(), payload, db=db)  # type: ignore[arg-type]

        self.assertTrue(db.rolled_back)
        self.assertFalse(db.committed)
        self.assertIn("project not found", str(context.exception))
        record_safe.assert_called_once()


if __name__ == "__main__":
    unittest.main()
