"""add team and chat tables

Revision ID: 20260417_0003
Revises: 20260417_0002
Create Date: 2026-04-17 01:00:00.000000
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision = "20260417_0003"
down_revision = "20260417_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "member_collaboration_notes",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("member_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("partner_member_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("note_type", sa.String(length=50), nullable=False),
        sa.Column("score", sa.Numeric(precision=5, scale=4), nullable=True),
        sa.Column("note_text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["member_id"], ["members.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["partner_member_id"], ["members.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_member_collaboration_notes_member_id",
        "member_collaboration_notes",
        ["member_id"],
        unique=False,
    )
    op.create_index(
        "ix_member_collaboration_notes_partner_member_id",
        "member_collaboration_notes",
        ["partner_member_id"],
        unique=False,
    )
    op.create_index(
        "ix_member_collaboration_notes_note_type",
        "member_collaboration_notes",
        ["note_type"],
        unique=False,
    )

    op.create_table(
        "team_suggestions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("competition_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("evaluation_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("version_no", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "suggestion_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["competition_id"], ["competitions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["evaluation_id"], ["evaluations.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_team_suggestions_competition_id", "team_suggestions", ["competition_id"], unique=False)
    op.create_index("ix_team_suggestions_evaluation_id", "team_suggestions", ["evaluation_id"], unique=False)

    op.create_table(
        "proposal_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("competition_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("current_stage", sa.String(length=50), nullable=False, server_default="discovery"),
        sa.Column("concept_text", sa.Text(), nullable=True),
        sa.Column("direction_notes", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=50), nullable=False, server_default="active"),
        sa.Column("created_by", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["competition_id"], ["competitions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_proposal_sessions_competition_id", "proposal_sessions", ["competition_id"], unique=False)
    op.create_index("ix_proposal_sessions_current_stage", "proposal_sessions", ["current_stage"], unique=False)
    op.create_index("ix_proposal_sessions_status", "proposal_sessions", ["status"], unique=False)

    op.create_table(
        "chat_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("session_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role", sa.String(length=50), nullable=False),
        sa.Column("message_text", sa.Text(), nullable=False),
        sa.Column(
            "citations_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["session_id"], ["proposal_sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_chat_messages_session_id", "chat_messages", ["session_id"], unique=False)
    op.create_index("ix_chat_messages_role", "chat_messages", ["role"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_chat_messages_role", table_name="chat_messages")
    op.drop_index("ix_chat_messages_session_id", table_name="chat_messages")
    op.drop_table("chat_messages")

    op.drop_index("ix_proposal_sessions_status", table_name="proposal_sessions")
    op.drop_index("ix_proposal_sessions_current_stage", table_name="proposal_sessions")
    op.drop_index("ix_proposal_sessions_competition_id", table_name="proposal_sessions")
    op.drop_table("proposal_sessions")

    op.drop_index("ix_team_suggestions_evaluation_id", table_name="team_suggestions")
    op.drop_index("ix_team_suggestions_competition_id", table_name="team_suggestions")
    op.drop_table("team_suggestions")

    op.drop_index("ix_member_collaboration_notes_note_type", table_name="member_collaboration_notes")
    op.drop_index("ix_member_collaboration_notes_partner_member_id", table_name="member_collaboration_notes")
    op.drop_index("ix_member_collaboration_notes_member_id", table_name="member_collaboration_notes")
    op.drop_table("member_collaboration_notes")
