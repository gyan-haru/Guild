from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Optional
from uuid import UUID as PythonUUID
from uuid import uuid4

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class UpdatedAtMixin:
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class Competition(TimestampMixin, UpdatedAtMixin, Base):
    __tablename__ = "competitions"
    __table_args__ = (
        Index("ix_competitions_deadline_at", "deadline_at"),
        Index("ix_competitions_status", "status"),
    )

    id: Mapped[PythonUUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    external_id: Mapped[Optional[str]] = mapped_column(String(255))
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    host: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[Optional[str]] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(50), default="discovered", nullable=False)
    deadline_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    summary: Mapped[Optional[str]] = mapped_column(Text)
    requirements_text: Mapped[Optional[str]] = mapped_column(Text)
    source_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    source_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)


class Member(TimestampMixin, UpdatedAtMixin, Base):
    __tablename__ = "members"
    __table_args__ = (
        Index("ix_members_external_key", "external_key"),
        Index("ix_members_is_active", "is_active"),
    )

    id: Mapped[PythonUUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    external_key: Mapped[Optional[str]] = mapped_column(String(255))
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    member_type: Mapped[str] = mapped_column(String(100), nullable=False)
    organization: Mapped[Optional[str]] = mapped_column(String(255))
    skills_json: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    interests_json: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    availability_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    experience_text: Mapped[Optional[str]] = mapped_column(Text)
    visibility_scope: Mapped[str] = mapped_column(String(50), nullable=False, default="community")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class PhilosophyRule(TimestampMixin, UpdatedAtMixin, Base):
    __tablename__ = "philosophy_rules"
    __table_args__ = (Index("ix_philosophy_rules_is_active", "is_active"),)

    id: Mapped[PythonUUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    rule_type: Mapped[str] = mapped_column(String(50), nullable=False)
    severity: Mapped[str] = mapped_column(String(50), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Evaluation(TimestampMixin, Base):
    __tablename__ = "evaluations"
    __table_args__ = (
        Index("ix_evaluations_competition_id", "competition_id"),
        Index("ix_evaluations_status", "status"),
    )

    id: Mapped[PythonUUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    competition_id: Mapped[PythonUUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("competitions.id", ondelete="CASCADE"),
        nullable=False,
    )
    score: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    status: Mapped[str] = mapped_column(String(50), nullable=False)
    score_breakdown_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    confidence: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False, default=Decimal("0.5000"))
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    blockers_json: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    citations_json: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    recommended_next_action: Mapped[Optional[str]] = mapped_column(Text)
    created_by: Mapped[str] = mapped_column(String(255), nullable=False)


class AuditLog(TimestampMixin, Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_created_at", "created_at"),
        Index("ix_audit_logs_event_type", "event_type"),
    )

    id: Mapped[PythonUUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    actor_id: Mapped[Optional[str]] = mapped_column(String(255))
    entity_type: Mapped[str] = mapped_column(String(100), nullable=False)
    entity_id: Mapped[Optional[str]] = mapped_column(String(255))
    payload_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )


class CompetitionDocument(TimestampMixin, UpdatedAtMixin, Base):
    __tablename__ = "competition_documents"
    __table_args__ = (
        Index("ix_competition_documents_competition_id", "competition_id"),
        Index("ix_competition_documents_access_scope", "access_scope"),
        Index("ix_competition_documents_document_role", "document_role"),
    )

    id: Mapped[PythonUUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    competition_id: Mapped[PythonUUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("competitions.id", ondelete="CASCADE"),
        nullable=False,
    )
    document_role: Mapped[str] = mapped_column(String(50), nullable=False, default="attachment")
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_type: Mapped[str] = mapped_column(String(100), nullable=False)
    storage_path: Mapped[str] = mapped_column(String(2048), nullable=False)
    page_count: Mapped[Optional[int]] = mapped_column(Integer)
    parsed_text: Mapped[Optional[str]] = mapped_column(Text)
    access_scope: Mapped[str] = mapped_column(String(50), nullable=False, default="community")
    source_url: Mapped[Optional[str]] = mapped_column(String(2048))
    content_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )


class DocumentChunk(TimestampMixin, Base):
    __tablename__ = "document_chunks"
    __table_args__ = (
        Index("ix_document_chunks_document_id", "document_id"),
        Index("ix_document_chunks_competition_id", "competition_id"),
        Index("ix_document_chunks_access_scope", "access_scope"),
    )

    id: Mapped[PythonUUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    document_id: Mapped[PythonUUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("competition_documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    competition_id: Mapped[PythonUUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("competitions.id", ondelete="CASCADE"),
        nullable=False,
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content_text: Mapped[str] = mapped_column(Text, nullable=False)
    embedding_json: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    token_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    access_scope: Mapped[str] = mapped_column(String(50), nullable=False, default="community")
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )


class MemberCollaborationNote(TimestampMixin, Base):
    __tablename__ = "member_collaboration_notes"
    __table_args__ = (
        Index("ix_member_collaboration_notes_member_id", "member_id"),
        Index("ix_member_collaboration_notes_partner_member_id", "partner_member_id"),
        Index("ix_member_collaboration_notes_note_type", "note_type"),
    )

    id: Mapped[PythonUUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    member_id: Mapped[PythonUUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("members.id", ondelete="CASCADE"),
        nullable=False,
    )
    partner_member_id: Mapped[Optional[PythonUUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("members.id", ondelete="CASCADE"),
    )
    note_type: Mapped[str] = mapped_column(String(50), nullable=False)
    score: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 4))
    note_text: Mapped[str] = mapped_column(Text, nullable=False)


class TeamSuggestion(TimestampMixin, Base):
    __tablename__ = "team_suggestions"
    __table_args__ = (
        Index("ix_team_suggestions_competition_id", "competition_id"),
        Index("ix_team_suggestions_evaluation_id", "evaluation_id"),
        Index("ix_team_suggestions_project_id", "project_id"),
    )

    id: Mapped[PythonUUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    competition_id: Mapped[PythonUUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("competitions.id", ondelete="CASCADE"),
        nullable=False,
    )
    evaluation_id: Mapped[Optional[PythonUUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("evaluations.id", ondelete="SET NULL"),
    )
    project_id: Mapped[Optional[PythonUUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="SET NULL"),
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    suggestion_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    summary: Mapped[str] = mapped_column(Text, nullable=False)


class ProposalSession(TimestampMixin, UpdatedAtMixin, Base):
    __tablename__ = "proposal_sessions"
    __table_args__ = (
        Index("ix_proposal_sessions_competition_id", "competition_id"),
        Index("ix_proposal_sessions_current_stage", "current_stage"),
        Index("ix_proposal_sessions_status", "status"),
    )

    id: Mapped[PythonUUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    competition_id: Mapped[PythonUUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("competitions.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    current_stage: Mapped[str] = mapped_column(String(50), nullable=False, default="discovery")
    concept_text: Mapped[Optional[str]] = mapped_column(Text)
    direction_notes: Mapped[Optional[str]] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="active")
    created_by: Mapped[str] = mapped_column(String(255), nullable=False)


class ChatMessage(TimestampMixin, Base):
    __tablename__ = "chat_messages"
    __table_args__ = (
        Index("ix_chat_messages_session_id", "session_id"),
        Index("ix_chat_messages_role", "role"),
    )

    id: Mapped[PythonUUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    session_id: Mapped[PythonUUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("proposal_sessions.id", ondelete="CASCADE"),
        nullable=False,
    )
    role: Mapped[str] = mapped_column(String(50), nullable=False)
    message_text: Mapped[str] = mapped_column(Text, nullable=False)
    citations_json: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))


class ProposalDocument(TimestampMixin, Base):
    __tablename__ = "proposal_documents"
    __table_args__ = (
        Index("ix_proposal_documents_session_id", "session_id"),
        Index("ix_proposal_documents_version_no", "version_no"),
    )

    id: Mapped[PythonUUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    session_id: Mapped[PythonUUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("proposal_sessions.id", ondelete="CASCADE"),
        nullable=False,
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    format: Mapped[str] = mapped_column(String(50), nullable=False, default="markdown")
    storage_path: Mapped[str] = mapped_column(String(2048), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)


class Project(TimestampMixin, UpdatedAtMixin, Base):
    __tablename__ = "projects"
    __table_args__ = (
        Index("ix_projects_opportunity_id", "opportunity_id"),
        Index("ix_projects_status", "status"),
        Index("ix_projects_discord_thread_id", "discord_thread_id"),
    )

    id: Mapped[PythonUUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    opportunity_id: Mapped[PythonUUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("competitions.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="intake")
    concept_text: Mapped[Optional[str]] = mapped_column(Text)
    summary_text: Mapped[Optional[str]] = mapped_column(Text)
    schedule_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    discord_guild_id: Mapped[Optional[str]] = mapped_column(String(255))
    discord_channel_id: Mapped[Optional[str]] = mapped_column(String(255))
    discord_thread_id: Mapped[Optional[str]] = mapped_column(String(255))
    created_by: Mapped[Optional[str]] = mapped_column(String(255))


class Idea(TimestampMixin, Base):
    __tablename__ = "ideas"
    __table_args__ = (
        Index("ix_ideas_project_id", "project_id"),
        Index("ix_ideas_created_at", "created_at"),
    )

    id: Mapped[PythonUUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    project_id: Mapped[PythonUUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    summary_text: Mapped[str] = mapped_column(Text, nullable=False)
    core_concept: Mapped[Optional[str]] = mapped_column(Text)
    expected_value: Mapped[Optional[str]] = mapped_column(Text)
    related_links_json: Mapped[list[Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
    )
    next_questions_json: Mapped[list[Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
    )
    source: Mapped[str] = mapped_column(String(100), nullable=False, default="api")
    discord_message_id: Mapped[Optional[str]] = mapped_column(String(255))
    created_by: Mapped[Optional[str]] = mapped_column(String(255))


class Meeting(TimestampMixin, UpdatedAtMixin, Base):
    __tablename__ = "meetings"
    __table_args__ = (
        Index("ix_meetings_project_id", "project_id"),
        Index("ix_meetings_scheduled_at", "scheduled_at"),
    )

    id: Mapped[PythonUUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    project_id: Mapped[PythonUUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    purpose_text: Mapped[Optional[str]] = mapped_column(Text)
    scheduled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    duration_minutes: Mapped[Optional[int]] = mapped_column(Integer)
    participants_json: Mapped[list[Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
    )
    raw_notes: Mapped[Optional[str]] = mapped_column(Text)
    summary_text: Mapped[Optional[str]] = mapped_column(Text)
    decisions_json: Mapped[list[Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
    )
    open_questions_json: Mapped[list[Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
    )
    action_items_json: Mapped[list[Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
    )
    discord_message_id: Mapped[Optional[str]] = mapped_column(String(255))


class Presentation(TimestampMixin, Base):
    __tablename__ = "presentations"
    __table_args__ = (
        Index("ix_presentations_project_id", "project_id"),
        Index("ix_presentations_review_status", "review_status"),
    )

    id: Mapped[PythonUUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    project_id: Mapped[PythonUUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_path: Mapped[str] = mapped_column(String(2048), nullable=False)
    download_url: Mapped[Optional[str]] = mapped_column(String(2048))
    source_snapshot_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    pii_scan_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    review_status: Mapped[str] = mapped_column(String(50), nullable=False, default="needs_review")
    created_by: Mapped[Optional[str]] = mapped_column(String(255))
