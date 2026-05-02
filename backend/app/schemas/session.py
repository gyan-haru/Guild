from __future__ import annotations

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.search import CitationRead
from app.schemas.suggestion import TeamVariantRead


class ProposalSessionCreateRequest(BaseModel):
    competition_id: UUID
    title: Optional[str] = Field(default=None, max_length=255)
    concept_text: Optional[str] = None
    direction_notes: Optional[str] = None
    current_stage: str = Field(default="discovery", max_length=50)
    created_by: str = Field(..., max_length=255)


class ChatMessageRead(BaseModel):
    id: UUID
    role: str
    message_text: str
    citations_json: list[CitationRead]
    created_at: datetime


class ProposalSessionRead(BaseModel):
    id: UUID
    competition_id: UUID
    title: str
    current_stage: str
    concept_text: Optional[str] = None
    direction_notes: Optional[str] = None
    status: str
    created_by: str
    created_at: datetime
    updated_at: datetime
    messages: list[ChatMessageRead]


class SessionChatRequest(BaseModel):
    message: str
    actor_id: str = Field(..., max_length=255)
    requested_stage: Optional[str] = Field(default=None, max_length=50)
    access_scope: str = Field(default="community", max_length=50)
    top_k_citations: int = Field(default=3, ge=1, le=10)
    include_team_suggestions: bool = False


class SessionChatResponse(BaseModel):
    session_id: UUID
    current_stage: str
    assistant_message: ChatMessageRead
    philosophy_warnings: list[str]
    questions: list[str]
    next_points: list[str]
    team_suggestions: list[TeamVariantRead]
    fallback_used: bool

