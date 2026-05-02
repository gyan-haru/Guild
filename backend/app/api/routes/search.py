from __future__ import annotations

from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.search import SearchResponse
from app.services.audit import record_audit_log_safe
from app.services.rag import search_knowledge

router = APIRouter(tags=["search"])


@router.get("/search", response_model=SearchResponse)
def search_route(
    *,
    query: str = Query(..., min_length=1),
    competition_id: Optional[UUID] = Query(default=None),
    access_scope: str = Query(default="community"),
    top_k: int = Query(default=5, ge=1, le=10),
    actor_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> SearchResponse:
    try:
        response = search_knowledge(
            db,
            query=query,
            competition_id=competition_id,
            access_scope=access_scope,
            top_k=top_k,
            actor_id=actor_id,
        )
        db.commit()
        return response
    except Exception as exc:
        db.rollback()
        record_audit_log_safe(
            event_type="search.failed",
            entity_type="knowledge_search",
            actor_id=actor_id,
            entity_id=str(competition_id) if competition_id else None,
            payload={"query": query, "access_scope": access_scope, "error": str(exc)},
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc
