from __future__ import annotations

from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import PhilosophyRule
from app.schemas.philosophy import PhilosophyRuleCreate, PhilosophyRuleUpdate
from app.services.audit import enqueue_audit_log


def create_rule(
    db: Session,
    *,
    payload: PhilosophyRuleCreate,
    actor_id: Optional[str] = None,
) -> PhilosophyRule:
    rule = PhilosophyRule(**payload.model_dump())
    db.add(rule)
    db.flush()
    enqueue_audit_log(
        db,
        event_type="philosophy_rule.created",
        entity_type="philosophy_rule",
        entity_id=str(rule.id),
        actor_id=actor_id,
        payload=payload.model_dump(),
    )
    return rule


def list_rules(db: Session, *, include_inactive: bool = True) -> list[PhilosophyRule]:
    stmt = select(PhilosophyRule).order_by(PhilosophyRule.updated_at.desc(), PhilosophyRule.created_at.desc())
    if not include_inactive:
        stmt = stmt.where(PhilosophyRule.is_active.is_(True))
    return db.scalars(stmt).all()


def get_rule(db: Session, rule_id: UUID) -> Optional[PhilosophyRule]:
    return db.get(PhilosophyRule, rule_id)


def update_rule(
    db: Session,
    *,
    rule: PhilosophyRule,
    payload: PhilosophyRuleUpdate,
    actor_id: Optional[str] = None,
) -> PhilosophyRule:
    changes = payload.model_dump(exclude_unset=True)
    for key, value in changes.items():
        setattr(rule, key, value)
    db.flush()
    enqueue_audit_log(
        db,
        event_type="philosophy_rule.updated",
        entity_type="philosophy_rule",
        entity_id=str(rule.id),
        actor_id=actor_id,
        payload=changes,
    )
    return rule


def delete_rule(
    db: Session,
    *,
    rule: PhilosophyRule,
    actor_id: Optional[str] = None,
) -> None:
    enqueue_audit_log(
        db,
        event_type="philosophy_rule.deleted",
        entity_type="philosophy_rule",
        entity_id=str(rule.id),
        actor_id=actor_id,
        payload={"name": rule.name},
    )
    db.delete(rule)

