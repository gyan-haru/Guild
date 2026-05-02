from __future__ import annotations

from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.suggestion import TeamSuggestionResponse
from app.services.audit import record_audit_log_safe
from app.services.team_suggestions import generate_team_suggestions

router = APIRouter(prefix="/suggestions", tags=["suggestions"])


@router.get("/{competition_id}", response_model=TeamSuggestionResponse)
def get_team_suggestions_route(
    competition_id: UUID,
    *,
    actor_id: Optional[str] = Query(default=None),
    access_scope: str = Query(default="community"),
    db: Session = Depends(get_db),
) -> TeamSuggestionResponse:
    try:
        response = generate_team_suggestions(
            db,
            competition_id=competition_id,
            actor_id=actor_id,
            access_scope=access_scope,
            persist_result=True,
        )
        db.commit()
        return response
    except Exception as exc:
        db.rollback()
        record_audit_log_safe(
            event_type="suggestion.failed",
            entity_type="team_suggestion",
            actor_id=actor_id,
            entity_id=str(competition_id),
            payload={"error": str(exc)},
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc

