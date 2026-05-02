from __future__ import annotations

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.schemas.search import CitationRead


class ProposalGenerateRequest(BaseModel):
    session_id: UUID
    actor_id: Optional[str] = Field(default=None, max_length=255)
    access_scope: str = Field(default="community", max_length=50)
    top_k_citations: int = Field(default=5, ge=1, le=10)
    format: str = Field(default="markdown", max_length=50)

    @model_validator(mode="after")
    def validate_format(self) -> "ProposalGenerateRequest":
        if self.format != "markdown":
            raise ValueError("only markdown output is supported")
        return self


class ProposalSectionRead(BaseModel):
    section_key: str
    title: str
    body_markdown: str
    input_summary: list[str]
    citations: list[CitationRead]


class ProposalDocumentRead(BaseModel):
    id: UUID
    competition_id: UUID
    session_id: UUID
    version_no: int
    format: str
    storage_path: str
    summary: str
    created_at: datetime
    markdown_content: str
    supporting_files: list[str]
    sections: list[ProposalSectionRead]
    fallback_used: bool
    masking_applied: bool
