from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.evaluation import EvaluationRead
from app.schemas.opportunity import OpportunityRead
from app.schemas.search import CitationRead
from app.schemas.suggestion import TeamVariantRead


class ProjectCreateRequest(BaseModel):
    opportunity_id: UUID
    title: Optional[str] = Field(default=None, max_length=255)
    concept_text: Optional[str] = None
    discord_guild_id: Optional[str] = Field(default=None, max_length=255)
    discord_channel_id: Optional[str] = Field(default=None, max_length=255)
    discord_thread_id: Optional[str] = Field(default=None, max_length=255)
    created_by: Optional[str] = Field(default=None, max_length=255)
    metadata: dict[str, Any] = Field(default_factory=dict)


class ProjectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    opportunity_id: UUID
    title: str
    status: str
    concept_text: Optional[str]
    summary_text: Optional[str]
    schedule_json: dict[str, Any]
    metadata_json: dict[str, Any]
    discord_guild_id: Optional[str]
    discord_channel_id: Optional[str]
    discord_thread_id: Optional[str]
    created_by: Optional[str]
    created_at: datetime
    updated_at: datetime


class ProjectCreateResponse(ProjectRead):
    human_review_required: bool
    next_actions: list[str]


class IdeaRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    raw_text: str
    summary_text: str
    core_concept: Optional[str]
    expected_value: Optional[str]
    related_links_json: list[Any]
    next_questions_json: list[Any]
    source: str
    discord_message_id: Optional[str]
    created_by: Optional[str]
    created_at: datetime


class MeetingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    title: str
    purpose_text: Optional[str]
    scheduled_at: Optional[datetime]
    duration_minutes: Optional[int]
    participants_json: list[Any]
    raw_notes: Optional[str]
    summary_text: Optional[str]
    decisions_json: list[Any]
    open_questions_json: list[Any]
    action_items_json: list[Any]
    discord_message_id: Optional[str]
    created_at: datetime
    updated_at: datetime


class PresentationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    file_name: str
    storage_path: str
    download_url: Optional[str]
    source_snapshot_json: dict[str, Any]
    pii_scan_json: dict[str, Any]
    review_status: str
    created_by: Optional[str]
    created_at: datetime


class ProjectDetailRead(ProjectRead):
    opportunity: OpportunityRead
    latest_evaluation: Optional[EvaluationRead]
    latest_team_suggestion: Optional[dict[str, Any]]
    ideas: list[IdeaRead]
    meetings: list[MeetingRead]
    presentations: list[PresentationRead]
    review_flags: list[str]
    next_actions: list[str]
    human_review_required: bool


class ProjectTeamSuggestionRequest(BaseModel):
    actor_id: Optional[str] = Field(default=None, max_length=255)
    access_scope: str = Field(default="community", max_length=50)
    strategy: str = Field(default="balanced", max_length=50)
    max_variants: int = Field(default=3, ge=1, le=3)
    include_contact_text: bool = False


class ProjectTeamSuggestionResponse(BaseModel):
    project_id: UUID
    opportunity_id: UUID
    suggestion_id: Optional[UUID]
    evaluation_id: Optional[UUID]
    version_no: int
    generated_at: datetime
    required_roles: list[str]
    variants: list[TeamVariantRead]
    citations: list[CitationRead]
    recommended_outreach_order: list[str]
    risks: list[str]
    warnings: list[str]
    human_review_required: bool


class ProjectIdeaCreateRequest(BaseModel):
    raw_text: str = Field(..., min_length=1)
    source: str = Field(default="api", max_length=100)
    discord_message_id: Optional[str] = Field(default=None, max_length=255)
    created_by: Optional[str] = Field(default=None, max_length=255)


class ProjectIdeaCreateResponse(BaseModel):
    idea_id: UUID
    project_id: UUID
    core_concept: Optional[str]
    summary_text: str
    expected_value: Optional[str]
    related_links: list[str]
    next_questions: list[str]
    warnings: list[str]


class ProjectMeetingRequest(BaseModel):
    mode: Literal["schedule", "summary"] = "summary"
    title: str = Field(..., max_length=255)
    purpose_text: Optional[str] = None
    scheduled_at: Optional[datetime] = None
    duration_minutes: Optional[int] = Field(default=None, ge=1, le=480)
    participants: list[str] = Field(default_factory=list)
    raw_notes: Optional[str] = None
    discord_message_id: Optional[str] = Field(default=None, max_length=255)


class ProjectMeetingResponse(BaseModel):
    meeting_id: UUID
    project_id: UUID
    summary_text: Optional[str]
    decisions: list[str]
    open_questions: list[str]
    action_items: list[dict[str, Any]]
    human_review_required: bool


class ProjectScheduleTask(BaseModel):
    title: str = Field(..., max_length=255)
    duration_days: int = Field(default=1, ge=1, le=60)


class ProjectScheduleRequest(BaseModel):
    deadline_at: datetime
    tasks: list[ProjectScheduleTask] = Field(..., min_length=1)
    buffer_days: int = Field(default=2, ge=0, le=30)


class ProjectScheduleItem(BaseModel):
    title: str
    start_date: date
    end_date: date


class ProjectScheduleResponse(BaseModel):
    project_id: UUID
    timezone: str
    schedule: list[ProjectScheduleItem]
    warnings: list[str]


class ProjectDeckRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=255)
    include_team: bool = True
    include_schedule: bool = True
    format: Literal["pptx"] = "pptx"
    created_by: Optional[str] = Field(default=None, max_length=255)


class ProjectDeckResponse(BaseModel):
    presentation_id: UUID
    project_id: UUID
    file_name: str
    download_url: str
    review_status: str
    pii_scan: dict[str, Any]
    human_review_required: bool


class ProjectArchiveRequest(BaseModel):
    result_status: str = Field(..., max_length=50)
    final_summary: str
    outcome_notes: Optional[str] = None
    linked_file_ids: list[UUID] = Field(default_factory=list)
    created_by: Optional[str] = Field(default=None, max_length=255)


class ProjectArchiveResponse(BaseModel):
    project_id: UUID
    archive_status: str
    knowledge_index_status: str
    next_actions: list[str]
