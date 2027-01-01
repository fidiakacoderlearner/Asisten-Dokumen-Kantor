"""Initial schema migration for PT Contoh Sejahtera document assistant.

Follows docs/DATABASE.md exactly:
- users, documents, document_chunks, extracted_fields
- threads, messages, action_drafts
- agent_logs

Enables the pgvector extension. Vector dimension: 768.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2027-01-01
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Enable pgvector extension (Neon supports it).
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("username", sa.Text(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index(
        op.f("ix_users_username"), "users", ["username"], unique=True
    )
    op.create_check_constraint(
        "ck_users_role",
        "users",
        "role IN ('admin', 'finance_manager', 'employee')",
    )

    op.create_table(
        "documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("filename", sa.Text(), nullable=False),
        sa.Column("file_type", sa.Text(), nullable=False),
        sa.Column("category", sa.Text(), nullable=False),
        sa.Column("language", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("uploaded_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "uploaded_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("file_path", sa.Text(), nullable=False),
        sa.Column("metadata", postgresql.JSONB(), nullable=True),
        sa.ForeignKeyConstraint(["uploaded_by"], ["users.id"]),
    )
    op.create_check_constraint("ck_documents_file_type", "documents", "file_type IN ('pdf', 'scan', 'photo')")
    op.create_check_constraint("ck_documents_category", "documents", "category IN ('letter', 'invoice', 'contract', 'policy', 'minutes')")
    op.create_check_constraint("ck_documents_language", "documents", "language IN ('id', 'en')")
    op.create_check_constraint("ck_documents_status", "documents", "status IN ('queued', 'processing', 'parsed', 'error')")
    op.create_index(op.f("ix_documents_uploaded_by"), "documents", ["uploaded_by"])

    op.create_table(
        "document_chunks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("embedding", Vector(768), nullable=False),
        sa.Column("page", sa.Integer(), nullable=True),
        sa.Column("source_snippet", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"]),
    )
    op.create_check_constraint("ck_chunks_chunk_index", "document_chunks", "chunk_index >= 0")
    op.create_index(op.f("ix_chunks_document_id"), "document_chunks", ["document_id"])

    op.create_table(
        "extracted_fields",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("field_name", sa.Text(), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("source_page", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"]),
    )
    op.create_index(op.f("ix_extracted_fields_document_id"), "extracted_fields", ["document_id"])

    op.create_table(
        "threads",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
    )
    op.create_index(op.f("ix_threads_user_id"), "threads", ["user_id"])

    op.create_table(
        "messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("thread_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("sources", postgresql.JSONB(), nullable=True),
        sa.Column(
            "created_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["thread_id"], ["threads.id"]),
    )
    op.create_check_constraint("ck_messages_role", "messages", "role IN ('user', 'assistant', 'agent')")
    op.create_index(op.f("ix_messages_thread_id"), "messages", ["thread_id"])

    op.create_table(
        "action_drafts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("thread_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("draft_type", sa.Text(), nullable=False),
        sa.Column("department", sa.Text(), nullable=True),
        sa.Column("recipient", sa.Text(), nullable=True),
        sa.Column("preview", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default=sa.text("'pending'")),
        sa.Column("approved_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("approved_at", postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["thread_id"], ["threads.id"]),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"]),
        sa.ForeignKeyConstraint(["approved_by"], ["users.id"]),
    )
    op.create_check_constraint("ck_drafts_draft_type", "action_drafts", "draft_type IN ('email', 'reminder', 'task', 'routing')")
    op.create_check_constraint("ck_drafts_department", "action_drafts", "department IS NULL OR department IN ('finance', 'hr', 'legal', 'general')")
    op.create_check_constraint("ck_drafts_status", "action_drafts", "status IN ('pending', 'approved', 'rejected')")
    op.create_index(op.f("ix_drafts_thread_id"), "action_drafts", ["thread_id"])
    op.create_index(op.f("ix_drafts_document_id"), "action_drafts", ["document_id"])

    op.create_table(
        "agent_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("thread_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("task_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("agent", sa.Text(), nullable=False),
        sa.Column("step", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("error_code", sa.Text(), nullable=True),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("completion_tokens", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("latency_ms", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("cost_usd", sa.Float(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "created_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["thread_id"], ["threads.id"]),
    )
    op.create_check_constraint("ck_logs_agent", "agent_logs", "agent IN ('coordinator', 'reader', 'search', 'action', 'checker')")
    op.create_check_constraint("ck_logs_step", "agent_logs", "step BETWEEN 0 AND 10")
    op.create_check_constraint("ck_logs_status", "agent_logs", "status IN ('success', 'error')")
    op.create_index(op.f("ix_logs_thread_id"), "agent_logs", ["thread_id"])


def downgrade() -> None:
    op.drop_table("agent_logs")
    op.drop_table("action_drafts")
    op.drop_table("messages")
    op.drop_table("threads")
    op.drop_table("extracted_fields")
    op.drop_table("document_chunks")
    op.drop_table("documents")
    op.drop_table("users")
    op.execute("DROP EXTENSION IF EXISTS vector")
