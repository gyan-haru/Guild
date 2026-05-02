from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class CompetitionImportItem(BaseModel):
    external_id: Optional[str] = Field(default=None, max_length=255)
    title: str = Field(..., max_length=255)
    host: str = Field(..., max_length=255)
    category: Optional[str] = Field(default=None, max_length=100)
    status: str = Field(default="discovered", max_length=50)
    deadline_at: Optional[datetime] = None
    summary: Optional[str] = None
    requirements_text: Optional[str] = None
    source_url: str = Field(..., max_length=2048)


class CompetitionImportRequest(BaseModel):
    competitions: list[CompetitionImportItem] = Field(..., min_length=1)
    source_name: str = Field(default="manual_import", max_length=100)
    actor_id: Optional[str] = Field(default=None, max_length=255)


class CompetitionImportItemResult(BaseModel):
    competition_id: UUID
    source_url: str
    action: Literal["created", "updated", "unchanged"]


class CompetitionImportResponse(BaseModel):
    created: int
    updated: int
    unchanged: int
    source_name: str
    results: list[CompetitionImportItemResult]


class CompetitionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    external_id: Optional[str]
    title: str
    host: str
    category: Optional[str]
    status: str
    deadline_at: Optional[datetime]
    summary: Optional[str]
    requirements_text: Optional[str]
    source_url: str
    source_hash: str
    created_at: datetime
    updated_at: datetime


class CompetitionListResponse(BaseModel):
    items: list[CompetitionRead]
    total: int
    limit: int
    offset: int

