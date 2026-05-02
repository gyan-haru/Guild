"""add proposal documents

Revision ID: 20260418_0004
Revises: 20260417_0003
Create Date: 2026-04-18 09:00:00.000000
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision = "20260418_0004"
down_revision = "20260417_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "proposal_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("session_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("format", sa.String(length=50), nullable=False, server_default="markdown"),
        sa.Column("storage_path", sa.String(length=2048), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["session_id"], ["proposal_sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_proposal_documents_session_id", "proposal_documents", ["session_id"], unique=False)
    op.create_index("ix_proposal_documents_version_no", "proposal_documents", ["version_no"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_proposal_documents_version_no", table_name="proposal_documents")
    op.drop_index("ix_proposal_documents_session_id", table_name="proposal_documents")
    op.drop_table("proposal_documents")
