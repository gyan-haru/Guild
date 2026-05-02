from __future__ import annotations

from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class CitationRead(BaseModel):
    citation_id: str
    document_id: Optional[UUID] = None
    competition_id: Optional[UUID] = None
    source_type: str
    document_role: str
    file_name: str
    source_url: Optional[str] = None
    chunk_index: int
    snippet: str
    score: float
    access_scope: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class SearchResponse(BaseModel):
    query: str
    answer: str
    total_hits: int
    fallback_used: bool
    citations: list[CitationRead]

