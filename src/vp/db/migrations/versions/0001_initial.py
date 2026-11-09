"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-09-21
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "jobs",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("tenant_id", sa.String(64), index=True, nullable=False),
        sa.Column("title", sa.String(512), default="", nullable=False),
        sa.Column("state", sa.String(32), default="created", nullable=False),
        sa.Column("format", sa.String(16), default="long_form", nullable=False),
        sa.Column("language", sa.String(8), default="en", nullable=False),
        sa.Column("stack_profile", sa.String(64), default="offline_fake", nullable=False),
        sa.Column("style_profile", sa.String(64), default="", nullable=False),
        sa.Column("resolved_targets_hash", sa.String(64), default="", nullable=False),
        sa.Column("stack_profile_hash", sa.String(64), default="", nullable=False),
        sa.Column("style_profile_hash", sa.String(64), default="", nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )

    op.create_table(
        "stage_runs",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("tenant_id", sa.String(64), index=True, nullable=False),
        sa.Column("job_id", sa.String(40), sa.ForeignKey("jobs.id"), index=True, nullable=False),
        sa.Column("stage", sa.String(64), nullable=False),
        sa.Column("adapter_id", sa.String(128), nullable=True),
        sa.Column("adapter_version", sa.String(32), nullable=True),
        sa.Column("status", sa.String(16), default="running", nullable=False),
        sa.Column("attempt", sa.Integer(), default=1, nullable=False),
        sa.Column("inputs_hash", sa.String(64), default="", nullable=False),
        sa.Column("cache_key", sa.String(80), index=True, nullable=True),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("ended_at", sa.DateTime(), nullable=True),
        sa.Column("error_json", sa.JSON(), nullable=True),
    )

    op.create_table(
        "artifacts",
        sa.Column("artifact_id", sa.String(40), primary_key=True),
        sa.Column("tenant_id", sa.String(64), index=True, nullable=False),
        sa.Column("job_id", sa.String(40), sa.ForeignKey("jobs.id"), index=True, nullable=True),
        sa.Column("object_key", sa.String(512), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("media_type", sa.String(128), nullable=False),
        sa.Column("schema_version", sa.String(8), default="1", nullable=False),
        sa.Column("size_bytes", sa.Integer(), default=0, nullable=False),
        sa.Column(
            "produced_by_stage_run", sa.String(40), sa.ForeignKey("stage_runs.id"), nullable=True
        ),
        sa.Column("adapter_id", sa.String(128), nullable=True),
        sa.Column("adapter_version", sa.String(32), nullable=True),
        sa.Column("params_json", sa.JSON(), nullable=False),
        sa.Column("seed", sa.Integer(), nullable=True),
        sa.Column("profile_hashes_json", sa.JSON(), nullable=False),
        sa.Column("synthetic", sa.Boolean(), default=False, nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )

    op.create_table(
        "lineage_edges",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "parent_id",
            sa.String(40),
            sa.ForeignKey("artifacts.artifact_id"),
            index=True,
            nullable=False,
        ),
        sa.Column(
            "child_id",
            sa.String(40),
            sa.ForeignKey("artifacts.artifact_id"),
            index=True,
            nullable=False,
        ),
        sa.Column("relation", sa.String(32), default="derived", nullable=False),
        sa.UniqueConstraint("parent_id", "child_id", name="uq_edge"),
    )

    op.create_table(
        "ledger_entries",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("tenant_id", sa.String(64), index=True, nullable=False),
        sa.Column("job_id", sa.String(40), sa.ForeignKey("jobs.id"), index=True, nullable=False),
        sa.Column("provider_id", sa.String(128), index=True, nullable=False),
        sa.Column("idempotency_key", sa.String(80), nullable=False),
        sa.Column("state", sa.String(16), default="ESTIMATED", index=True, nullable=False),
        sa.Column("currency", sa.String(8), default="USD", nullable=False),
        sa.Column("estimated_minor", sa.Integer(), default=0, nullable=False),
        sa.Column("reserved_minor", sa.Integer(), default=0, nullable=False),
        sa.Column("settled_minor", sa.Integer(), default=0, nullable=False),
        sa.Column("evidence", sa.String(512), default="", nullable=False),
        sa.Column("day", sa.Date(), index=True, nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("tenant_id", "idempotency_key", name="uq_idem"),
    )

    op.create_table(
        "kill_switch",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("enabled", sa.Boolean(), default=False, nullable=False),
        sa.Column("reason", sa.String(512), default="", nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )

    op.create_table(
        "approvals",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("tenant_id", sa.String(64), index=True, nullable=False),
        sa.Column("job_id", sa.String(40), sa.ForeignKey("jobs.id"), index=True, nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("required_config_hash", sa.String(64), default="", nullable=False),
        sa.Column("decision", sa.String(16), default="pending", nullable=False),
        sa.Column("decided_by", sa.String(128), default="", nullable=False),
        sa.Column("notes", sa.String(1024), default="", nullable=False),
        sa.Column("decided_at", sa.DateTime(), nullable=True),
    )

    op.create_table(
        "timeline_versions",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("tenant_id", sa.String(64), index=True, nullable=False),
        sa.Column("job_id", sa.String(40), sa.ForeignKey("jobs.id"), index=True, nullable=False),
        sa.Column("version", sa.Integer(), default=1, nullable=False),
        sa.Column("parent_version", sa.Integer(), nullable=True),
        sa.Column("timeline_hash", sa.String(64), nullable=False),
        sa.Column("content_json", sa.JSON(), nullable=False),
        sa.Column("invalidated", sa.Boolean(), default=False, nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("job_id", "version", name="uq_job_version"),
    )

    op.create_table(
        "rights_records",
        sa.Column("rights_id", sa.String(40), primary_key=True),
        sa.Column("tenant_id", sa.String(64), index=True, nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("subject", sa.String(256), default="", nullable=False),
        sa.Column("consent", sa.String(16), default="pending", nullable=False),
        sa.Column("commercial_use_cleared", sa.Boolean(), default=False, nullable=False),
        sa.Column("synthetic_fixture", sa.Boolean(), default=True, nullable=False),
        sa.Column("evidence_ref", sa.String(512), nullable=True),
        sa.Column("valid_until", sa.String(10), nullable=True),
        sa.Column("meta_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )

    op.create_table(
        "owner_media_items",
        sa.Column("item_id", sa.String(40), primary_key=True),
        sa.Column("tenant_id", sa.String(64), index=True, nullable=False),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column(
            "rights_record_id",
            sa.String(40),
            sa.ForeignKey("rights_records.rights_id"),
            nullable=False,
        ),
        sa.Column("object_key", sa.String(512), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("analysis_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )

    op.create_table(
        "cache_entries",
        sa.Column("cache_key", sa.String(80), primary_key=True),
        sa.Column("tenant_id", sa.String(64), index=True, nullable=False),
        sa.Column(
            "artifact_id", sa.String(40), sa.ForeignKey("artifacts.artifact_id"), nullable=False
        ),
        sa.Column("stage", sa.String(64), default="", nullable=False),
        sa.Column("hits", sa.Integer(), default=0, nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )

    op.create_table(
        "quota_observations",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("provider_id", sa.String(128), index=True, nullable=False),
        sa.Column("observed_at", sa.DateTime(), nullable=False),
        sa.Column("quota_kind", sa.String(64), default="", nullable=False),
        sa.Column("value", sa.Float(), default=0.0, nullable=False),
        sa.Column("note", sa.String(512), default="", nullable=False),
    )

    op.create_table(
        "deletion_requests",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("tenant_id", sa.String(64), index=True, nullable=False),
        sa.Column("subject", sa.String(256), nullable=False),
        sa.Column("status", sa.String(16), default="open", nullable=False),
        sa.Column("audit_ref", sa.String(512), nullable=True),
        sa.Column("requested_at", sa.DateTime(), nullable=False),
    )

    op.create_table(
        "adapter_registrations",
        sa.Column("adapter_id", sa.String(128), primary_key=True),
        sa.Column("version", sa.String(32), nullable=False),
        sa.Column("capability", sa.String(64), nullable=False),
        sa.Column("bench_only", sa.Boolean(), default=False, nullable=False),
        sa.Column("registered_at", sa.DateTime(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("adapter_registrations")
    op.drop_table("deletion_requests")
    op.drop_table("quota_observations")
    op.drop_table("cache_entries")
    op.drop_table("owner_media_items")
    op.drop_table("rights_records")
    op.drop_table("timeline_versions")
    op.drop_table("approvals")
    op.drop_table("kill_switch")
    op.drop_table("ledger_entries")
    op.drop_table("lineage_edges")
    op.drop_table("artifacts")
    op.drop_table("stage_runs")
    op.drop_table("jobs")
