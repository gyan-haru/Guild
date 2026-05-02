from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.schemas.opportunity import OpportunityImportRequest, OpportunityImportResponse, OpportunityListResponse
from app.services.audit import record_audit_log_safe
from app.services.opportunities import import_opportunities, list_opportunities

router = APIRouter(prefix="/opportunities", tags=["guild-os opportunities"])


def verify_guild_os_api_key(x_api_key: Optional[str] = Header(default=None)) -> None:
    settings = get_settings()
    if settings.guild_os_api_key and x_api_key != settings.guild_os_api_key:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid guild os api key")


@router.post("", response_model=OpportunityImportResponse, status_code=status.HTTP_200_OK)
def import_opportunities_route(
    payload: OpportunityImportRequest,
    _: None = Depends(verify_guild_os_api_key),
    db: Session = Depends(get_db),
) -> OpportunityImportResponse:
    try:
        response = import_opportunities(db, payload)
        db.commit()
        return response
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        record_audit_log_safe(
            event_type="guild.opportunity.import_failed",
            entity_type="opportunity_batch",
            actor_id=payload.actor_id,
            payload={
                "source_name": payload.source_name,
                "count": len(payload.items),
                "error": str(exc),
            },
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("", response_model=OpportunityListResponse)
def list_opportunities_route(
    *,
    db: Session = Depends(get_db),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    status: Optional[str] = Query(default=None),
    host: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
) -> OpportunityListResponse:
    return list_opportunities(db, limit=limit, offset=offset, status=status, host=host, q=q)
