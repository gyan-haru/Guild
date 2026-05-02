from __future__ import annotations

from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.competition import CompetitionImportRequest, CompetitionImportResponse, CompetitionListResponse
from app.schemas.document import CompetitionDocumentImportRequest, CompetitionDocumentImportResponse
from app.services.rag import ingest_competition_document
from app.services.audit import record_audit_log_safe
from app.services.competitions import import_competitions, list_competitions
from app.models import Competition

router = APIRouter(prefix="/competitions", tags=["competitions"])


@router.post("/import", response_model=CompetitionImportResponse, status_code=status.HTTP_200_OK)
def import_competitions_route(
    payload: CompetitionImportRequest,
    db: Session = Depends(get_db),
) -> CompetitionImportResponse:
    try:
        response = import_competitions(db, payload)
        db.commit()
        return response
    except Exception as exc:
        db.rollback()
        record_audit_log_safe(
            event_type="competition.import.failed",
            entity_type="competition_batch",
            actor_id=payload.actor_id,
            payload={
                "source_name": payload.source_name,
                "error": str(exc),
                "count": len(payload.competitions),
            },
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("", response_model=CompetitionListResponse)
def list_competitions_route(
    *,
    db: Session = Depends(get_db),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    status: Optional[str] = Query(default=None),
    host: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
) -> CompetitionListResponse:
    items, total = list_competitions(db, limit=limit, offset=offset, status=status, host=host, q=q)
    return CompetitionListResponse(items=items, total=total, limit=limit, offset=offset)


@router.post("/{competition_id}/documents", response_model=CompetitionDocumentImportResponse)
def import_competition_document_route(
    competition_id: UUID,
    payload: CompetitionDocumentImportRequest,
    db: Session = Depends(get_db),
) -> CompetitionDocumentImportResponse:
    competition = db.get(Competition, competition_id)
    if competition is None:
        raise HTTPException(status_code=404, detail="competition not found")

    try:
        response = ingest_competition_document(db, competition=competition, request=payload)
        db.commit()
        return response
    except Exception as exc:
        db.rollback()
        record_audit_log_safe(
            event_type="document.ingest.failed",
            entity_type="competition_document",
            actor_id=payload.actor_id,
            entity_id=str(competition_id),
            payload={"file_name": payload.file_name, "error": str(exc)},
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc
