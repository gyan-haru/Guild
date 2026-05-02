from __future__ import annotations

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class PhilosophyRuleCreate(BaseModel):
    name: str = Field(..., max_length=255)
    description: str
    rule_type: str = Field(..., max_length=50)
    severity: str = Field(..., max_length=50)
    is_active: bool = True


class PhilosophyRuleUpdate(BaseModel):
    name: Optional[str] = Field(default=None, max_length=255)
    description: Optional[str] = None
    rule_type: Optional[str] = Field(default=None, max_length=50)
    severity: Optional[str] = Field(default=None, max_length=50)
    is_active: Optional[bool] = None


class PhilosophyRuleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    description: str
    rule_type: str
    severity: str
    is_active: bool
    created_at: datetime
    updated_at: datetime

