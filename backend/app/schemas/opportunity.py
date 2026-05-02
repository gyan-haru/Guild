from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class OpportunityAttachment(BaseModel):
    file_name: str = Field(..., max_length=255)
    source_url: str = Field(..., max_length=2048)


class OpportunityImportItem(BaseModel):
    external_id: Optional[str] = Field(default=None, max_length=255)
    type: Literal["competition", "press_release", "event", "other"] = "competition"
    title: str = Field(..., max_length=255)
    host: str = Field(..., max_length=255)
    category: Optional[str] = Field(default=None, max_length=100)
    status: str = Field(default="discovered", max_length=50)
    deadline_at: Optional[datetime] = None
    budget_amount: Optional[int] = Field(default=None, ge=0)
    summary: Optional[str] = None
    requirements_text: Optional[str] = None
    source_url: str = Field(..., max_length=2048)
    attachments: list[OpportunityAttachment] = Field(default_factory=list)


class OpportunityImportRequest(BaseModel):
    source_name: str = Field(default="guild_os", max_length=100)
    notify_discord: bool = False
    actor_id: Optional[str] = Field(default=None, max_length=255)
    items: list[OpportunityImportItem] = Field(..., min_length=1)


class OpportunityImportResult(BaseModel):
    opportunity_id: UUID
    competition_id: UUID
    source_url: str
    action: Literal["created", "updated", "unchanged"]


class OpportunityImportResponse(BaseModel):
    created: int
    updated: int
    unchanged: int
    source_name: str
    results: list[OpportunityImportResult]
    warnings: list[str] = Field(default_factory=list)


class OpportunityRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    opportunity_id: UUID
    competition_id: UUID
    external_id: Optional[str]
    type: str
    title: str
    host: str
    category: Optional[str]
    status: str
    deadline_at: Optional[datetime]
    summary: Optional[str]
    requirements_text: Optional[str]
    source_url: str
    created_at: datetime
    updated_at: datetime


class OpportunityListResponse(BaseModel):
    items: list[OpportunityRead]
    total: int
    limit: int
    offset: int
