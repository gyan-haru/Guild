from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from app.models import Project
from app.schemas.project import ProjectTeamSuggestionRequest, ProjectTeamSuggestionResponse
from app.services.audit import enqueue_audit_log
from app.services.team_suggestions import generate_team_suggestions


def _unique(values: list[str]) -> list[str]:
    return list(dict.fromkeys(value for value in values if value))


def _recommended_outreach_order(response_required_roles: list[str]) -> list[str]:
    priority = ["企画責任者", "PM / ディレクター", "実行オペレーション", "リサーチ"]
    ordered = [role for role in priority if role in response_required_roles]
    ordered.extend(role for role in response_required_roles if role not in ordered)
    return ordered


def generate_project_team_suggestions(
    db: Session,
    *,
    project_id: UUID,
    payload: ProjectTeamSuggestionRequest,
) -> ProjectTeamSuggestionResponse:
    project = db.get(Project, project_id)
    if project is None:
        raise ValueError("project not found")

    response = generate_team_suggestions(
        db,
        competition_id=project.opportunity_id,
        project_id=project.id,
        actor_id=payload.actor_id,
        access_scope=payload.access_scope,
        persist_result=True,
    )

    variants = response.variants[: payload.max_variants]
    risks = _unique(
        [
            risk
            for variant in variants
            for risk in [*variant.risk_comments, *[f"{role} が未充足です。" for role in variant.missing_roles]]
        ]
    )
    warnings = _unique([warning for variant in variants for warning in variant.warnings])

    if project.status == "intake":
        project.status = "team_review"

    enqueue_audit_log(
        db,
        event_type="guild.team_suggestion.created",
        entity_type="project",
        actor_id=payload.actor_id,
        entity_id=str(project.id),
        payload={
            "opportunity_id": str(project.opportunity_id),
            "suggestion_id": str(response.suggestion_id) if response.suggestion_id else None,
            "variant_count": len(variants),
            "human_review_required": True,
        },
    )

    return ProjectTeamSuggestionResponse(
        project_id=project.id,
        opportunity_id=project.opportunity_id,
        suggestion_id=response.suggestion_id,
        evaluation_id=response.evaluation_id,
        version_no=response.version_no,
        generated_at=response.generated_at,
        required_roles=response.required_roles,
        variants=variants,
        citations=response.citations,
        recommended_outreach_order=_recommended_outreach_order(response.required_roles),
        risks=risks,
        warnings=warnings,
        human_review_required=True,
    )
