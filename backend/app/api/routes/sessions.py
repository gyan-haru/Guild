from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.session import ProposalSessionCreateRequest, ProposalSessionRead, SessionChatRequest, SessionChatResponse
from app.services.audit import record_audit_log_safe
from app.services.sessions import chat_with_session, create_session, get_session

router = APIRouter(prefix="/sessions", tags=["sessions"])


@router.post("", response_model=ProposalSessionRead)
def create_session_route(
    payload: ProposalSessionCreateRequest,
    db: Session = Depends(get_db),
) -> ProposalSessionRead:
    try:
        response = create_session(db, payload)
        db.commit()
        return response
    except Exception as exc:
        db.rollback()
        record_audit_log_safe(
            event_type="session.failed",
            entity_type="proposal_session",
            actor_id=payload.created_by,
            entity_id=str(payload.competition_id),
            payload={"error": str(exc)},
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{session_id}/chat", response_model=SessionChatResponse)
def chat_with_session_route(
    session_id: UUID,
    payload: SessionChatRequest,
    db: Session = Depends(get_db),
) -> SessionChatResponse:
    try:
        response = chat_with_session(db, session_id=session_id, payload=payload)
        db.commit()
        return response
    except Exception as exc:
        db.rollback()
        record_audit_log_safe(
            event_type="chat.failed",
            entity_type="proposal_session",
            actor_id=payload.actor_id,
            entity_id=str(session_id),
            payload={"error": str(exc)},
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{session_id}", response_model=ProposalSessionRead)
def get_session_route(session_id: UUID, db: Session = Depends(get_db)) -> ProposalSessionRead:
    try:
        return get_session(db, session_id)
    except Exception as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

