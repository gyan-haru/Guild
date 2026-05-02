from __future__ import annotations

import csv
from io import StringIO
from pathlib import Path
from typing import Any, Optional

from fastapi.encoders import jsonable_encoder
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import Member
from app.schemas.member import MemberSyncRequest, MemberSyncResponse
from app.services.audit import enqueue_audit_log


CSV_REQUIRED_COLUMNS = {"name", "member_type"}


def _load_csv_text(request: MemberSyncRequest) -> str:
    if request.csv_content:
        return request.csv_content

    if not request.csv_path:
        raise ValueError("csv_path or csv_content is required")

    csv_path = Path(request.csv_path).expanduser()
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")
    return csv_path.read_text(encoding="utf-8")


def _split_tags(value: Optional[str]) -> list[str]:
    if not value:
        return []
    return [item.strip() for item in value.split(";") if item.strip()]


def _parse_bool(value: Optional[str], default: bool = True) -> bool:
    if value is None or value == "":
        return default
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "y"}:
        return True
    if normalized in {"0", "false", "no", "n"}:
        return False
    raise ValueError(f"Invalid boolean value: {value}")


def _parse_optional_int(value: Optional[str]) -> Optional[int]:
    if value is None or value == "":
        return None
    return int(value)


def _normalize_member_row(row: dict[str, Optional[str]], row_index: int) -> dict[str, Any]:
    if not CSV_REQUIRED_COLUMNS.issubset(set(row.keys())):
        missing = sorted(CSV_REQUIRED_COLUMNS.difference(set(row.keys())))
        raise ValueError(f"Missing CSV columns: {', '.join(missing)}")

    name = (row.get("name") or "").strip()
    member_type = (row.get("member_type") or "").strip()
    if not name or not member_type:
        raise ValueError(f"Row {row_index}: name and member_type are required")

    availability_json = {
        "status": (row.get("availability_status") or "unknown").strip() or "unknown",
        "hours_per_week": _parse_optional_int(row.get("availability_hours_per_week")),
    }
    return {
        "external_key": (row.get("external_key") or "").strip() or None,
        "name": name,
        "member_type": member_type,
        "organization": (row.get("organization") or "").strip() or None,
        "skills_json": _split_tags(row.get("skills")),
        "interests_json": _split_tags(row.get("interests")),
        "availability_json": availability_json,
        "experience_text": (row.get("experience_text") or "").strip() or None,
        "visibility_scope": (row.get("visibility_scope") or "community").strip() or "community",
        "is_active": _parse_bool(row.get("is_active"), default=True),
    }


def _find_existing_member(db: Session, normalized: dict[str, Any]) -> Optional[Member]:
    conditions = [Member.name == normalized["name"]]
    if normalized["external_key"]:
        conditions.insert(0, Member.external_key == normalized["external_key"])

    stmt = select(Member).where(or_(*conditions)).order_by(Member.updated_at.desc()).limit(1)
    return db.scalar(stmt)


def _member_changed(existing: Member, normalized: dict[str, Any]) -> bool:
    comparable = {
        "external_key": existing.external_key,
        "name": existing.name,
        "member_type": existing.member_type,
        "organization": existing.organization,
        "skills_json": jsonable_encoder(existing.skills_json),
        "interests_json": jsonable_encoder(existing.interests_json),
        "availability_json": jsonable_encoder(existing.availability_json),
        "experience_text": existing.experience_text,
        "visibility_scope": existing.visibility_scope,
        "is_active": existing.is_active,
    }
    return comparable != normalized


def _apply_member_values(member: Member, normalized: dict[str, Any]) -> None:
    for key, value in normalized.items():
        setattr(member, key, value)


def sync_members(db: Session, request: MemberSyncRequest) -> MemberSyncResponse:
    csv_text = _load_csv_text(request)
    reader = csv.DictReader(StringIO(csv_text))
    if not reader.fieldnames:
        raise ValueError("CSV header is required")

    created = 0
    updated = 0
    unchanged = 0
    disabled = 0
    total_rows = 0
    seen_external_keys: set[str] = set()

    for row_index, row in enumerate(reader, start=2):
        normalized = _normalize_member_row(row, row_index)
        total_rows += 1
        if normalized["external_key"]:
            seen_external_keys.add(normalized["external_key"])

        existing = _find_existing_member(db, normalized)
        if existing is None:
            member = Member(**normalized)
            db.add(member)
            created += 1
        elif _member_changed(existing, normalized):
            _apply_member_values(existing, normalized)
            updated += 1
        else:
            unchanged += 1
        db.flush()

    if request.disable_missing and seen_external_keys:
        stmt = select(Member).where(
            Member.external_key.is_not(None),
            Member.external_key.not_in(sorted(seen_external_keys)),
            Member.is_active.is_(True),
        )
        members_to_disable = db.scalars(stmt).all()
        for member in members_to_disable:
            member.is_active = False
        disabled = len(members_to_disable)

    enqueue_audit_log(
        db,
        event_type="member.sync.completed",
        entity_type="member_batch",
        actor_id=request.actor_id,
        payload={
            "source_name": request.source_name,
            "created": created,
            "updated": updated,
            "unchanged": unchanged,
            "disabled": disabled,
            "total_rows": total_rows,
            "disable_missing": request.disable_missing,
        },
    )
    return MemberSyncResponse(
        created=created,
        updated=updated,
        unchanged=unchanged,
        disabled=disabled,
        total_rows=total_rows,
        source_name=request.source_name,
    )


def list_members(
    db: Session,
    *,
    limit: int,
    offset: int,
    is_active: Optional[bool] = None,
    q: Optional[str] = None,
) -> tuple[list[Member], int]:
    stmt = select(Member)
    if is_active is not None:
        stmt = stmt.where(Member.is_active.is_(is_active))
    if q:
        keyword = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Member.name.ilike(keyword),
                Member.organization.ilike(keyword),
                Member.experience_text.ilike(keyword),
            )
        )

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = db.scalar(count_stmt) or 0
    items = db.scalars(
        stmt.order_by(Member.updated_at.desc(), Member.created_at.desc()).offset(offset).limit(limit)
    ).all()
    return items, total

