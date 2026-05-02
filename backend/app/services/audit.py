from __future__ import annotations

import logging
from typing import Any, Optional

from fastapi.encoders import jsonable_encoder
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models import AuditLog

logger = logging.getLogger(__name__)


def enqueue_audit_log(
    db: Session,
    *,
    event_type: str,
    entity_type: str,
    actor_id: Optional[str] = None,
    entity_id: Optional[str] = None,
    payload: Optional[dict[str, Any]] = None,
) -> AuditLog:
    log = AuditLog(
        event_type=event_type,
        actor_id=actor_id,
        entity_type=entity_type,
        entity_id=entity_id,
        payload_json=jsonable_encoder(payload or {}),
    )
    db.add(log)
    return log


def record_audit_log_safe(
    *,
    event_type: str,
    entity_type: str,
    actor_id: Optional[str] = None,
    entity_id: Optional[str] = None,
    payload: Optional[dict[str, Any]] = None,
) -> None:
    try:
        with SessionLocal() as db:
            db.add(
                AuditLog(
                    event_type=event_type,
                    actor_id=actor_id,
                    entity_type=entity_type,
                    entity_id=entity_id,
                    payload_json=jsonable_encoder(payload or {}),
                )
            )
            db.commit()
    except Exception:
        logger.exception(
            "Failed to persist audit log",
            extra={
                "event_type": event_type,
                "entity_type": entity_type,
                "entity_id": entity_id,
                "actor_id": actor_id,
                "payload": jsonable_encoder(payload or {}),
            },
        )
