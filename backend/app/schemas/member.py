from __future__ import annotations

from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class MemberSyncRequest(BaseModel):
    csv_path: Optional[str] = None
    csv_content: Optional[str] = None
    source_name: str = Field(default="manual_csv", max_length=100)
    actor_id: Optional[str] = Field(default=None, max_length=255)
    disable_missing: bool = False

    @model_validator(mode="after")
    def validate_source(self) -> "MemberSyncRequest":
        if not self.csv_path and not self.csv_content:
            raise ValueError("csv_path or csv_content is required")
        return self


class MemberSyncResponse(BaseModel):
    created: int
    updated: int
    unchanged: int
    disabled: int
    total_rows: int
    source_name: str


class MemberRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    external_key: Optional[str]
    name: str
    member_type: str
    organization: Optional[str]
    skills_json: list[Any]
    interests_json: list[Any]
    availability_json: dict[str, Any]
    experience_text: Optional[str]
    visibility_scope: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class MemberListResponse(BaseModel):
    items: list[MemberRead]
    total: int
    limit: int
    offset: int

