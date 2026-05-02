"""add documents and evaluation confidence

Revision ID: 20260417_0002
Revises: 20260417_0001
Create Date: 2026-04-17 00:30:00.000000
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision = "20260417_0002"
down_revision = "20260417_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "competition_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("competition_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document_role", sa.String(length=50), nullable=False, server_default="attachment"),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("file_type", sa.String(length=100), nullable=False),
        sa.Column("storage_path", sa.String(length=2048), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("parsed_text", sa.Text(), nullable=True),
        sa.Column("access_scope", sa.String(length=50), nullable=False, server_default="community"),
        sa.Column("source_url", sa.String(length=2048), nullable=True),
        sa.Column("content_hash", sa.String(length=128), nullable=False),
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["competition_id"], ["competitions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_competition_documents_competition_id",
        "competition_documents",
        ["competition_id"],
        unique=False,
    )
    op.create_index(
        "ix_competition_documents_access_scope",
        "competition_documents",
        ["access_scope"],
        unique=False,
    )
    op.create_index(
        "ix_competition_documents_document_role",
        "competition_documents",
        ["document_role"],
        unique=False,
    )

    op.create_table(
        "document_chunks",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("competition_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("content_text", sa.Text(), nullable=False),
        sa.Column(
            "embedding_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("token_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("access_scope", sa.String(length=50), nullable=False, server_default="community"),
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["competition_id"], ["competitions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["document_id"], ["competition_documents.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_document_chunks_document_id", "document_chunks", ["document_id"], unique=False)
    op.create_index("ix_document_chunks_competition_id", "document_chunks", ["competition_id"], unique=False)
    op.create_index("ix_document_chunks_access_scope", "document_chunks", ["access_scope"], unique=False)

    op.add_column(
        "evaluations",
        sa.Column("confidence", sa.Numeric(precision=5, scale=4), nullable=False, server_default="0.5000"),
    )
    op.add_column(
        "evaluations",
        sa.Column(
            "citations_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column("evaluations", sa.Column("recommended_next_action", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("evaluations", "recommended_next_action")
    op.drop_column("evaluations", "citations_json")
    op.drop_column("evaluations", "confidence")

    op.drop_index("ix_document_chunks_access_scope", table_name="document_chunks")
    op.drop_index("ix_document_chunks_competition_id", table_name="document_chunks")
    op.drop_index("ix_document_chunks_document_id", table_name="document_chunks")
    op.drop_table("document_chunks")

    op.drop_index("ix_competition_documents_document_role", table_name="competition_documents")
    op.drop_index("ix_competition_documents_access_scope", table_name="competition_documents")
    op.drop_index("ix_competition_documents_competition_id", table_name="competition_documents")
    op.drop_table("competition_documents")

