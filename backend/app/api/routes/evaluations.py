from __future__ import annotations

from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.evaluation import EvaluationListResponse, EvaluationRead, EvaluationRequest
from app.services.audit import record_audit_log_safe
from app.services.evaluations import create_evaluation, list_evaluations

router = APIRouter(prefix="/evaluations", tags=["evaluations"])


@router.post("/{competition_id}", response_model=EvaluationRead)
def create_evaluation_route(
    competition_id: UUID,
    payload: EvaluationRequest,
    db: Session = Depends(get_db),
) -> EvaluationRead:
    try:
        response = create_evaluation(db, competition_id=competition_id, request=payload)
        db.commit()
        return response
    except Exception as exc:
        db.rollback()
        record_audit_log_safe(
            event_type="evaluation.failed",
            entity_type="evaluation",
            actor_id=payload.actor_id,
            entity_id=str(competition_id),
            payload={"error": str(exc)},
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("", response_model=EvaluationListResponse)
def list_evaluations_route(
    *,
    db: Session = Depends(get_db),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    competition_id: Optional[UUID] = Query(default=None),
    status: Optional[str] = Query(default=None),
) -> EvaluationListResponse:
    items, total = list_evaluations(db, limit=limit, offset=offset, competition_id=competition_id, status=status)
    return EvaluationListResponse(items=items, total=total, limit=limit, offset=offset)

