from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.proposal import ProposalDocumentRead, ProposalGenerateRequest
from app.services.audit import record_audit_log_safe
from app.services.proposals import generate_proposal_document

router = APIRouter(prefix="/proposals", tags=["proposals"])


@router.post("/{competition_id}", response_model=ProposalDocumentRead)
def generate_proposal_route(
    competition_id: UUID,
    payload: ProposalGenerateRequest,
    db: Session = Depends(get_db),
) -> ProposalDocumentRead:
    try:
        response = generate_proposal_document(db, competition_id=competition_id, request=payload)
        db.commit()
        return response
    except Exception as exc:
        db.rollback()
        record_audit_log_safe(
            event_type="proposal.failed",
            entity_type="proposal_document",
            actor_id=payload.actor_id,
            entity_id=str(payload.session_id),
            payload={"competition_id": str(competition_id), "error": str(exc)},
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc
