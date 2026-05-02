from __future__ import annotations

from typing import Optional

from sqlalchemy.orm import Session

from app.models import Competition
from app.schemas.competition import CompetitionImportItem, CompetitionImportRequest
from app.schemas.opportunity import (
    OpportunityImportItem,
    OpportunityImportRequest,
    OpportunityImportResponse,
    OpportunityImportResult,
    OpportunityListResponse,
    OpportunityRead,
)
from app.services.competitions import import_competitions, list_competitions


def _append_metadata_to_requirements(item: OpportunityImportItem) -> str | None:
    parts: list[str] = []
    if item.requirements_text:
        parts.append(item.requirements_text.strip())

    metadata_lines: list[str] = [f"機会種別: {item.type}"]
    if item.budget_amount is not None:
        metadata_lines.append(f"予算: {item.budget_amount}円")
    if item.attachments:
        metadata_lines.append("添付資料:")
        for attachment in item.attachments:
            metadata_lines.append(f"- {attachment.file_name}: {attachment.source_url}")

    if metadata_lines:
        parts.append("\n".join(metadata_lines))

    return "\n\n".join(part for part in parts if part) or None


def _to_competition_item(item: OpportunityImportItem) -> CompetitionImportItem:
    category = item.category
    if item.type in {"event", "press_release", "other"}:
        category = item.type
    elif not category:
        category = "competition"
    return CompetitionImportItem(
        external_id=item.external_id,
        title=item.title,
        host=item.host,
        category=category,
        status=item.status,
        deadline_at=item.deadline_at,
        summary=item.summary,
        requirements_text=_append_metadata_to_requirements(item),
        source_url=item.source_url,
    )


def import_opportunities(db: Session, payload: OpportunityImportRequest) -> OpportunityImportResponse:
    competition_payload = CompetitionImportRequest(
        competitions=[_to_competition_item(item) for item in payload.items],
        source_name=payload.source_name,
        actor_id=payload.actor_id,
    )
    response = import_competitions(db, competition_payload)

    warnings: list[str] = []
    if payload.notify_discord:
        warnings.append("notify_discord is accepted but Discord notification is handled by the external notifier in Phase 1")
    if any(item.budget_amount is not None for item in payload.items):
        warnings.append("budget_amount is stored in requirements_text until a dedicated budget column is added")
    if any(item.attachments for item in payload.items):
        warnings.append("attachments are stored as references in requirements_text until document ingestion is connected")

    return OpportunityImportResponse(
        created=response.created,
        updated=response.updated,
        unchanged=response.unchanged,
        source_name=response.source_name,
        results=[
            OpportunityImportResult(
                opportunity_id=result.competition_id,
                competition_id=result.competition_id,
                source_url=result.source_url,
                action=result.action,
            )
            for result in response.results
        ],
        warnings=warnings,
    )


def _to_opportunity_read(competition: Competition) -> OpportunityRead:
    opportunity_type = competition.category if competition.category in {"event", "press_release", "other"} else "competition"
    return OpportunityRead(
        opportunity_id=competition.id,
        competition_id=competition.id,
        external_id=competition.external_id,
        type=opportunity_type,
        title=competition.title,
        host=competition.host,
        category=competition.category,
        status=competition.status,
        deadline_at=competition.deadline_at,
        summary=competition.summary,
        requirements_text=competition.requirements_text,
        source_url=competition.source_url,
        created_at=competition.created_at,
        updated_at=competition.updated_at,
    )


def list_opportunities(
    db: Session,
    *,
    limit: int,
    offset: int,
    status: Optional[str] = None,
    host: Optional[str] = None,
    q: Optional[str] = None,
) -> OpportunityListResponse:
    competitions, total = list_competitions(db, limit=limit, offset=offset, status=status, host=host, q=q)
    return OpportunityListResponse(
        items=[_to_opportunity_read(competition) for competition in competitions],
        total=total,
        limit=limit,
        offset=offset,
    )
