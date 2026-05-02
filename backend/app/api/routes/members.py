from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.member import MemberListResponse, MemberSyncRequest, MemberSyncResponse
from app.services.audit import record_audit_log_safe
from app.services.members import list_members, sync_members

router = APIRouter(prefix="/members", tags=["members"])


@router.post("/sync", response_model=MemberSyncResponse)
def sync_members_route(
    payload: MemberSyncRequest,
    db: Session = Depends(get_db),
) -> MemberSyncResponse:
    try:
        response = sync_members(db, payload)
        db.commit()
        return response
    except Exception as exc:
        db.rollback()
        record_audit_log_safe(
            event_type="member.sync.failed",
            entity_type="member_batch",
            actor_id=payload.actor_id,
            payload={
                "source_name": payload.source_name,
                "csv_path": payload.csv_path,
                "disable_missing": payload.disable_missing,
                "error": str(exc),
            },
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("", response_model=MemberListResponse)
def list_members_route(
    *,
    db: Session = Depends(get_db),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    is_active: Optional[bool] = Query(default=None),
    q: Optional[str] = Query(default=None),
) -> MemberListResponse:
    items, total = list_members(db, limit=limit, offset=offset, is_active=is_active, q=q)
    return MemberListResponse(items=items, total=total, limit=limit, offset=offset)

