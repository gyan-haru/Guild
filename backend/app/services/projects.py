from __future__ import annotations

from decimal import Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import Competition, Evaluation, Idea, Meeting, Presentation, Project, TeamSuggestion
from app.schemas.evaluation import EvaluationRead
from app.schemas.opportunity import OpportunityRead
from app.schemas.project import (
    ProjectCreateRequest,
    ProjectCreateResponse,
    ProjectDetailRead,
    ProjectRead,
)
from app.services.audit import enqueue_audit_log
from app.services.opportunities import _to_opportunity_read

FINAL_PROJECT_STATUSES = {"submitted", "archived", "declined"}


def _to_project_read(project: Project) -> ProjectRead:
    return ProjectRead.model_validate(project)


def _next_actions(project: Project) -> list[str]:
    if project.status == "intake":
        return ["座組候補を生成する", "企画の種を登録する"]
    if project.status == "screening":
        return ["応募可否を人間レビューする", "初期企画案を整理する"]
    if project.status == "ideation":
        return ["壁打ち結果を会議に持ち込む", "座組候補を更新する"]
    if project.status == "team_review":
        return ["座組候補を人間が確認する", "声がけ前に同意範囲を確認する"]
    if project.status == "drafting":
        return ["deckまたは提案書ドラフトを生成する", "外部共有前レビューを行う"]
    return ["次の人間レビュー項目を確認する"]


def _active_project_for_thread(db: Session, discord_thread_id: Optional[str]) -> Optional[Project]:
    if not discord_thread_id:
        return None
    stmt = (
        select(Project)
        .where(Project.discord_thread_id == discord_thread_id)
        .where(~Project.status.in_(FINAL_PROJECT_STATUSES))
        .order_by(Project.updated_at.desc())
        .limit(1)
    )
    return db.scalar(stmt)


def _active_project_for_channel(db: Session, discord_channel_id: Optional[str]) -> Optional[Project]:
    if not discord_channel_id:
        return None
    stmt = (
        select(Project)
        .where(Project.discord_channel_id == discord_channel_id)
        .where(~Project.status.in_(FINAL_PROJECT_STATUSES))
        .order_by(Project.updated_at.desc())
        .limit(2)
    )
    projects = list(db.scalars(stmt).all())
    if len(projects) > 1:
        raise ValueError("multiple active projects found for this discord_channel_id; provide project_id explicitly")
    return projects[0] if projects else None


def resolve_project_for_discord(
    db: Session,
    *,
    discord_thread_id: Optional[str] = None,
    discord_channel_id: Optional[str] = None,
) -> ProjectDetailRead:
    if not discord_thread_id and not discord_channel_id:
        raise ValueError("discord_thread_id or discord_channel_id is required")
    project = _active_project_for_thread(db, discord_thread_id)
    if project is None:
        project = _active_project_for_channel(db, discord_channel_id)
    if project is None:
        raise ValueError("active project not found for this discord context")
    return get_project_detail(db, project.id)


def create_project(db: Session, payload: ProjectCreateRequest) -> ProjectCreateResponse:
    opportunity = db.get(Competition, payload.opportunity_id)
    if opportunity is None:
        raise ValueError("opportunity not found")

    existing = _active_project_for_thread(db, payload.discord_thread_id)
    if existing is not None:
        raise ValueError("active project already exists for this discord_thread_id")

    project = Project(
        opportunity_id=opportunity.id,
        title=payload.title or opportunity.title,
        status="intake",
        concept_text=payload.concept_text,
        metadata_json=payload.metadata,
        discord_guild_id=payload.discord_guild_id,
        discord_channel_id=payload.discord_channel_id,
        discord_thread_id=payload.discord_thread_id,
        created_by=payload.created_by,
    )
    db.add(project)
    db.flush()

    enqueue_audit_log(
        db,
        event_type="guild.project.created",
        entity_type="project",
        actor_id=payload.created_by,
        entity_id=str(project.id),
        payload={
            "opportunity_id": str(opportunity.id),
            "discord_guild_id": payload.discord_guild_id,
            "discord_channel_id": payload.discord_channel_id,
            "discord_thread_id": payload.discord_thread_id,
        },
    )

    return ProjectCreateResponse(
        **_to_project_read(project).model_dump(),
        human_review_required=False,
        next_actions=_next_actions(project),
    )


def _latest_evaluation(db: Session, opportunity_id: UUID) -> Optional[Evaluation]:
    stmt = (
        select(Evaluation)
        .where(Evaluation.competition_id == opportunity_id)
        .order_by(Evaluation.created_at.desc())
        .limit(1)
    )
    return db.scalar(stmt)


def _latest_team_suggestion(db: Session, project: Project) -> Optional[TeamSuggestion]:
    stmt = (
        select(TeamSuggestion)
        .where(or_(TeamSuggestion.project_id == project.id, TeamSuggestion.competition_id == project.opportunity_id))
        .order_by(TeamSuggestion.created_at.desc())
        .limit(1)
    )
    return db.scalar(stmt)


def _evaluation_read(evaluation: Optional[Evaluation]) -> Optional[EvaluationRead]:
    if evaluation is None:
        return None
    return EvaluationRead(
        id=evaluation.id,
        competition_id=evaluation.competition_id,
        score=float(evaluation.score),
        status=evaluation.status,
        explanation=evaluation.summary,
        confidence=float(evaluation.confidence or Decimal("0")),
        score_breakdown_json=evaluation.score_breakdown_json,
        blockers_json=evaluation.blockers_json,
        citations_json=evaluation.citations_json,
        recommended_next_action=evaluation.recommended_next_action,
        created_by=evaluation.created_by,
        created_at=evaluation.created_at,
    )


def _review_flags(
    *,
    project: Project,
    evaluation: Optional[Evaluation],
    team_suggestion: Optional[TeamSuggestion],
    presentations: list[Presentation],
) -> list[str]:
    flags: list[str] = []
    if project.status in {"team_review", "human_review"}:
        flags.append("project_status_requires_human_review")
    if evaluation is not None and evaluation.status == "applicable":
        flags.append("applicable_evaluation_requires_human_review")
    if team_suggestion is not None:
        flags.append("team_suggestion_requires_human_review_before_outreach")
    if any(presentation.review_status != "approved" for presentation in presentations):
        flags.append("presentation_requires_review_before_external_share")
    return flags


def get_project_detail(db: Session, project_id: UUID) -> ProjectDetailRead:
    project = db.get(Project, project_id)
    if project is None:
        raise ValueError("project not found")

    opportunity = db.get(Competition, project.opportunity_id)
    if opportunity is None:
        raise ValueError("opportunity not found")

    evaluation = _latest_evaluation(db, project.opportunity_id)
    team_suggestion = _latest_team_suggestion(db, project)
    ideas = db.scalars(select(Idea).where(Idea.project_id == project.id).order_by(Idea.created_at.desc())).all()
    meetings = db.scalars(select(Meeting).where(Meeting.project_id == project.id).order_by(Meeting.created_at.desc())).all()
    presentations = db.scalars(
        select(Presentation).where(Presentation.project_id == project.id).order_by(Presentation.created_at.desc())
    ).all()

    flags = _review_flags(
        project=project,
        evaluation=evaluation,
        team_suggestion=team_suggestion,
        presentations=list(presentations),
    )

    latest_team_suggestion = None
    if team_suggestion is not None:
        latest_team_suggestion = {
            "id": str(team_suggestion.id),
            "competition_id": str(team_suggestion.competition_id),
            "project_id": str(team_suggestion.project_id) if team_suggestion.project_id else None,
            "version_no": team_suggestion.version_no,
            "summary": team_suggestion.summary,
            "suggestion": team_suggestion.suggestion_json,
            "created_at": team_suggestion.created_at.isoformat(),
        }

    return ProjectDetailRead(
        **_to_project_read(project).model_dump(),
        opportunity=_to_opportunity_read(opportunity),
        latest_evaluation=_evaluation_read(evaluation),
        latest_team_suggestion=latest_team_suggestion,
        ideas=list(ideas),
        meetings=list(meetings),
        presentations=list(presentations),
        review_flags=flags,
        next_actions=_next_actions(project),
        human_review_required=bool(flags),
    )
