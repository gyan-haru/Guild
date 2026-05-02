from __future__ import annotations

from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.philosophy import PhilosophyRuleCreate, PhilosophyRuleRead, PhilosophyRuleUpdate
from app.services.philosophy import create_rule, delete_rule, get_rule, list_rules, update_rule

router = APIRouter(prefix="/philosophy-rules", tags=["philosophy"])


@router.post("", response_model=PhilosophyRuleRead, status_code=status.HTTP_201_CREATED)
def create_rule_route(
    payload: PhilosophyRuleCreate,
    actor_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> PhilosophyRuleRead:
    rule = create_rule(db, payload=payload, actor_id=actor_id)
    db.commit()
    db.refresh(rule)
    return PhilosophyRuleRead.model_validate(rule)


@router.get("", response_model=list[PhilosophyRuleRead])
def list_rules_route(
    include_inactive: bool = Query(default=True),
    db: Session = Depends(get_db),
) -> list[PhilosophyRuleRead]:
    return [PhilosophyRuleRead.model_validate(rule) for rule in list_rules(db, include_inactive=include_inactive)]


@router.get("/{rule_id}", response_model=PhilosophyRuleRead)
def get_rule_route(rule_id: UUID, db: Session = Depends(get_db)) -> PhilosophyRuleRead:
    rule = get_rule(db, rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="philosophy rule not found")
    return PhilosophyRuleRead.model_validate(rule)


@router.patch("/{rule_id}", response_model=PhilosophyRuleRead)
def update_rule_route(
    rule_id: UUID,
    payload: PhilosophyRuleUpdate,
    actor_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> PhilosophyRuleRead:
    rule = get_rule(db, rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="philosophy rule not found")
    updated_rule = update_rule(db, rule=rule, payload=payload, actor_id=actor_id)
    db.commit()
    db.refresh(updated_rule)
    return PhilosophyRuleRead.model_validate(updated_rule)


@router.delete("/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_rule_route(
    rule_id: UUID,
    actor_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> Response:
    rule = get_rule(db, rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="philosophy rule not found")
    delete_rule(db, rule=rule, actor_id=actor_id)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)

