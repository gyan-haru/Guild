from __future__ import annotations

from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.search import CitationRead


class EvaluationRequest(BaseModel):
    actor_id: Optional[str] = Field(default=None, max_length=255)
    access_scope: str = Field(default="community", max_length=50)
    top_k_citations: int = Field(default=3, ge=1, le=10)


class EvaluationRead(BaseModel):
    id: UUID
    competition_id: UUID
    score: float
    status: str
    explanation: str
    confidence: float
    score_breakdown_json: dict[str, Any]
    blockers_json: list[Any]
    citations_json: list[CitationRead]
    recommended_next_action: Optional[str] = None
    created_by: str
    created_at: datetime


class EvaluationListResponse(BaseModel):
    items: list[EvaluationRead]
    total: int
    limit: int
    offset: int

