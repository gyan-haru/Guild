from __future__ import annotations

from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class CompetitionDocumentImportRequest(BaseModel):
    file_name: str = Field(..., max_length=255)
    file_type: str = Field(default="text/plain", max_length=100)
    document_role: str = Field(default="attachment", max_length=50)
    source_url: Optional[str] = Field(default=None, max_length=2048)
    access_scope: str = Field(default="community", max_length=50)
    content: Optional[str] = None
    file_path: Optional[str] = None
    actor_id: Optional[str] = Field(default=None, max_length=255)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_source(self) -> "CompetitionDocumentImportRequest":
        if not self.content and not self.file_path:
            raise ValueError("content or file_path is required")
        return self


class CompetitionDocumentImportResponse(BaseModel):
    document_id: UUID
    competition_id: UUID
    action: str
    chunk_count: int
    fallback_used: bool
    file_name: str
    access_scope: str
    storage_path: str


class CompetitionDocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    competition_id: UUID
    document_role: str
    file_name: str
    file_type: str
    storage_path: str
    page_count: Optional[int]
    parsed_text: Optional[str]
    access_scope: str
    source_url: Optional[str]
    content_hash: str
    metadata_json: dict[str, Any]
    created_at: datetime
    updated_at: datetime

