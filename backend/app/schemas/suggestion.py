from __future__ import annotations

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel

from app.schemas.search import CitationRead


class RoleAssignmentRead(BaseModel):
    role_key: str
    role_label: str
    member_id: Optional[UUID] = None
    member_name: Optional[str] = None
    organization: Optional[str] = None
    availability_score: float
    compatibility_score: float
    role_fit_score: float
    final_score: float
    rationale: str
    philosophy_warning: Optional[str] = None


class TeamVariantRead(BaseModel):
    variant_key: str
    title: str
    summary: str
    team_score: float
    assignments: list[RoleAssignmentRead]
    missing_roles: list[str]
    warnings: list[str]
    risk_comments: list[str]


class TeamSuggestionResponse(BaseModel):
    suggestion_id: Optional[UUID] = None
    competition_id: UUID
    evaluation_id: Optional[UUID] = None
    version_no: int
    generated_at: datetime
    required_roles: list[str]
    variants: list[TeamVariantRead]
    citations: list[CitationRead]

