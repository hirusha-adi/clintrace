"""Initial schema for ClinTrace metadata tables."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sources",
        sa.Column("id", sa.String(length=128), primary_key=True),
        sa.Column("name", sa.String(length=256), nullable=False),
        sa.Column("organisation", sa.String(length=256), nullable=False, server_default=""),
        sa.Column("source_type", sa.String(length=64), nullable=False),
        sa.Column("jurisdiction", sa.String(length=64), nullable=False, server_default="international"),
        sa.Column("authority_tier", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("base_url", sa.String(length=1024)),
        sa.Column("licence", sa.String(length=256)),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
    )

    op.create_table(
        "source_releases",
        sa.Column("id", sa.String(length=128), primary_key=True),
        sa.Column("source_id", sa.String(length=128), sa.ForeignKey("sources.id"), nullable=False),
        sa.Column("version", sa.String(length=128), nullable=False),
        sa.Column("published_at", sa.Date()),
        sa.Column("updated_at", sa.Date()),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("checksum", sa.String(length=128)),
        sa.Column("local_path", sa.String(length=2048)),
        sa.Column("status", sa.String(length=32), server_default="active"),
        sa.Column("metadata_json", sa.JSON()),
    )
    op.create_index("ix_source_releases_source_id", "source_releases", ["source_id"])

    op.create_table(
        "documents",
        sa.Column("id", sa.String(length=256), primary_key=True),
        sa.Column("source_id", sa.String(length=128), sa.ForeignKey("sources.id"), nullable=False),
        sa.Column("source_release_id", sa.String(length=128), sa.ForeignKey("source_releases.id")),
        sa.Column("external_id", sa.String(length=512), nullable=False),
        sa.Column("title", sa.String(length=1024), nullable=False),
        sa.Column("document_type", sa.String(length=64), nullable=False),
        sa.Column("jurisdiction", sa.String(length=64), server_default="international"),
        sa.Column("evidence_type", sa.String(length=64), server_default="background_reference"),
        sa.Column("publication_date", sa.Date()),
        sa.Column("updated_date", sa.Date()),
        sa.Column("version", sa.String(length=128)),
        sa.Column("source_url", sa.String(length=2048)),
        sa.Column("licence", sa.String(length=256)),
        sa.Column("status", sa.String(length=32), server_default="active"),
        sa.Column("retracted", sa.Boolean(), server_default=sa.text("false")),
        sa.Column("superseded_by", sa.String(length=256)),
        sa.Column("checksum", sa.String(length=128)),
        sa.Column("raw_path", sa.String(length=2048)),
        sa.Column("normalized_path", sa.String(length=2048)),
        sa.Column("pmid", sa.String(length=32)),
        sa.Column("pmcid", sa.String(length=32)),
        sa.Column("doi", sa.String(length=256)),
        sa.Column("metadata_json", sa.JSON()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.UniqueConstraint("source_id", "external_id", name="uq_doc_source_external"),
    )
    op.create_index("ix_documents_source_id", "documents", ["source_id"])
    op.create_index("ix_documents_status", "documents", ["status"])
    op.create_index("ix_documents_retracted", "documents", ["retracted"])
    op.create_index("ix_documents_pmid", "documents", ["pmid"])
    op.create_index("ix_documents_pmcid", "documents", ["pmcid"])
    op.create_index("ix_documents_doi", "documents", ["doi"])

    op.create_table(
        "chunks",
        sa.Column("id", sa.String(length=512), primary_key=True),
        sa.Column("document_id", sa.String(length=256), sa.ForeignKey("documents.id"), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("section_path", sa.JSON()),
        sa.Column("heading", sa.String(length=1024)),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("token_count", sa.Integer(), server_default="0"),
        sa.Column("character_count", sa.Integer(), server_default="0"),
        sa.Column("embedding_model", sa.String(length=256)),
        sa.Column("embedding_status", sa.String(length=32), server_default="pending"),
        sa.Column("content_checksum", sa.String(length=128), nullable=False),
        sa.Column("metadata_json", sa.JSON()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.UniqueConstraint("document_id", "chunk_index", name="uq_chunk_doc_index"),
    )
    op.create_index("ix_chunks_document_id", "chunks", ["document_id"])
    op.create_index("ix_chunks_embedding_status", "chunks", ["embedding_status"])

    op.create_table(
        "ingestion_jobs",
        sa.Column("id", sa.String(length=128), primary_key=True),
        sa.Column("source_id", sa.String(length=128), sa.ForeignKey("sources.id")),
        sa.Column("job_type", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), server_default="pending"),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("last_checkpoint", sa.String(length=512)),
        sa.Column("records_scanned", sa.Integer(), server_default="0"),
        sa.Column("documents_created", sa.Integer(), server_default="0"),
        sa.Column("documents_updated", sa.Integer(), server_default="0"),
        sa.Column("chunks_created", sa.Integer(), server_default="0"),
        sa.Column("records_skipped", sa.Integer(), server_default="0"),
        sa.Column("errors_count", sa.Integer(), server_default="0"),
        sa.Column("configuration_json", sa.JSON()),
        sa.Column("report_json", sa.JSON()),
    )
    op.create_index("ix_ingestion_jobs_source_id", "ingestion_jobs", ["source_id"])
    op.create_index("ix_ingestion_jobs_status", "ingestion_jobs", ["status"])

    op.create_table(
        "query_records",
        sa.Column("id", sa.String(length=128), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("query_hash", sa.String(length=128), nullable=False),
        sa.Column("redacted_query", sa.Text()),
        sa.Column("query_mode", sa.String(length=64)),
        sa.Column("jurisdiction", sa.String(length=64)),
        sa.Column("retrieval_configuration", sa.JSON()),
        sa.Column("retrieved_chunk_ids", sa.JSON()),
        sa.Column("answer_generated", sa.Boolean(), server_default=sa.text("false")),
        sa.Column("latency_ms", sa.Float()),
    )
    op.create_index("ix_query_records_query_hash", "query_records", ["query_hash"])

    op.create_table(
        "evaluation_runs",
        sa.Column("id", sa.String(length=128), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")),
        sa.Column("dataset_path", sa.String(length=1024), nullable=False),
        sa.Column("metrics_json", sa.JSON()),
        sa.Column("report_path", sa.String(length=2048)),
        sa.Column("status", sa.String(length=32), server_default="completed"),
    )


def downgrade() -> None:
    op.drop_table("evaluation_runs")
    op.drop_table("query_records")
    op.drop_table("ingestion_jobs")
    op.drop_table("chunks")
    op.drop_table("documents")
    op.drop_table("source_releases")
    op.drop_table("sources")
