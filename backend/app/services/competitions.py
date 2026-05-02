from __future__ import annotations

import hashlib
import json
from typing import Optional

from fastapi.encoders import jsonable_encoder
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import Competition
from app.schemas.competition import (
    CompetitionImportItem,
    CompetitionImportItemResult,
    CompetitionImportRequest,
    CompetitionImportResponse,
)
from app.services.audit import enqueue_audit_log


def _competition_hash(item: CompetitionImportItem) -> str:
    payload = json.dumps(jsonable_encoder(item), ensure_ascii=True, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _find_existing_competition(db: Session, item: CompetitionImportItem) -> Optional[Competition]:
    conditions = [Competition.source_url == item.source_url]
    if item.external_id:
        conditions.append(Competition.external_id == item.external_id)
    stmt = select(Competition).where(or_(*conditions)).order_by(Competition.updated_at.desc()).limit(1)
    return db.scalar(stmt)


def _apply_competition_values(competition: Competition, item: CompetitionImportItem, source_hash: str) -> None:
    competition.external_id = item.external_id
    competition.title = item.title
    competition.host = item.host
    competition.category = item.category
    competition.status = item.status
    competition.deadline_at = item.deadline_at
    competition.summary = item.summary
    competition.requirements_text = item.requirements_text
    competition.source_url = item.source_url
    competition.source_hash = source_hash


def import_competitions(db: Session, payload: CompetitionImportRequest) -> CompetitionImportResponse:
    created = 0
    updated = 0
    unchanged = 0
    results: list[CompetitionImportItemResult] = []

    for item in payload.competitions:
        source_hash = _competition_hash(item)
        existing = _find_existing_competition(db, item)

        if existing is None:
            competition = Competition(source_hash=source_hash, source_url=item.source_url)
            _apply_competition_values(competition, item, source_hash)
            db.add(competition)
            db.flush()
            created += 1
            action = "created"
        elif existing.source_hash == source_hash:
            competition = existing
            unchanged += 1
            action = "unchanged"
        else:
            competition = existing
            _apply_competition_values(competition, item, source_hash)
            db.flush()
            updated += 1
            action = "updated"

        results.append(
            CompetitionImportItemResult(
                competition_id=competition.id,
                source_url=competition.source_url,
                action=action,
            )
        )

    enqueue_audit_log(
        db,
        event_type="competition.import.completed",
        entity_type="competition_batch",
        actor_id=payload.actor_id,
        payload={
            "source_name": payload.source_name,
            "created": created,
            "updated": updated,
            "unchanged": unchanged,
            "count": len(payload.competitions),
            "competition_ids": [str(item.competition_id) for item in results],
        },
    )
    return CompetitionImportResponse(
        created=created,
        updated=updated,
        unchanged=unchanged,
        source_name=payload.source_name,
        results=results,
    )


def list_competitions(
    db: Session,
    *,
    limit: int,
    offset: int,
    status: Optional[str] = None,
    host: Optional[str] = None,
    q: Optional[str] = None,
) -> tuple[list[Competition], int]:
    stmt = select(Competition)
    if status:
        stmt = stmt.where(Competition.status == status)
    if host:
        stmt = stmt.where(Competition.host == host)
    if q:
        keyword = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Competition.title.ilike(keyword),
                Competition.summary.ilike(keyword),
                Competition.requirements_text.ilike(keyword),
            )
        )

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = db.scalar(count_stmt) or 0
    items = db.scalars(
        stmt.order_by(Competition.updated_at.desc(), Competition.created_at.desc()).offset(offset).limit(limit)
    ).all()
    return items, total

