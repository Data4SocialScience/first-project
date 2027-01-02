"""ORM tables (brief §5.10).

Postgres stores jobs, resolved profiles, stage runs, artifacts, lineage edges,
timeline versions, ledger entries, registries, approvals, review scores,
quota observations and deletion state. The same models run on SQLite for
offline tests.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from vp.db.base import Base, utcnow


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    title: Mapped[str] = mapped_column(String(512), default="")
    state: Mapped[str] = mapped_column(String(32), default="created")
    format: Mapped[str] = mapped_column(String(16), default="long_form")
    language: Mapped[str] = mapped_column(String(8), default="en")
    stack_profile: Mapped[str] = mapped_column(String(64), default="offline_fake")
    style_profile: Mapped[str] = mapped_column(String(64), default="")
    resolved_targets_hash: Mapped[str] = mapped_column(String(64), default="")
    stack_profile_hash: Mapped[str] = mapped_column(String(64), default="")
    style_profile_hash: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[Any] = mapped_column(DateTime, default=utcnow)


class StageRun(Base):
    __tablename__ = "stage_runs"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"), index=True)
    stage: Mapped[str] = mapped_column(String(64))
    adapter_id: Mapped[str | None] = mapped_column(String(128), default=None)
    adapter_version: Mapped[str | None] = mapped_column(String(32), default=None)
    status: Mapped[str] = mapped_column(
        String(16), default="running"
    )  # running|succeeded|failed|cached
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    inputs_hash: Mapped[str] = mapped_column(String(64), default="")
    cache_key: Mapped[str | None] = mapped_column(String(80), default=None, index=True)
    started_at: Mapped[Any] = mapped_column(DateTime, default=utcnow)
    ended_at: Mapped[Any] = mapped_column(DateTime, nullable=True, default=None)
    error_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)


class ArtifactRow(Base):
    __tablename__ = "artifacts"

    artifact_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    job_id: Mapped[str | None] = mapped_column(ForeignKey("jobs.id"), default=None, index=True)
    object_key: Mapped[str] = mapped_column(String(512))
    sha256: Mapped[str] = mapped_column(String(64))
    media_type: Mapped[str] = mapped_column(String(128))
    schema_version: Mapped[str] = mapped_column(String(8), default="1")
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    produced_by_stage_run: Mapped[str | None] = mapped_column(
        ForeignKey("stage_runs.id"), default=None
    )
    adapter_id: Mapped[str | None] = mapped_column(String(128), default=None)
    adapter_version: Mapped[str | None] = mapped_column(String(32), default=None)
    params_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    seed: Mapped[int | None] = mapped_column(Integer, default=None)
    profile_hashes_json: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)
    synthetic: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[Any] = mapped_column(DateTime, default=utcnow)


class LineageEdgeRow(Base):
    __tablename__ = "lineage_edges"
    __table_args__ = (UniqueConstraint("parent_id", "child_id", name="uq_edge"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    parent_id: Mapped[str] = mapped_column(
        String(40), ForeignKey("artifacts.artifact_id"), index=True
    )
    child_id: Mapped[str] = mapped_column(
        String(40), ForeignKey("artifacts.artifact_id"), index=True
    )
    relation: Mapped[str] = mapped_column(String(32), default="derived")


class LedgerEntry(Base):
    __tablename__ = "ledger_entries"
    __table_args__ = (UniqueConstraint("tenant_id", "idempotency_key", name="uq_idem"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"), index=True)
    provider_id: Mapped[str] = mapped_column(String(128), index=True)
    idempotency_key: Mapped[str] = mapped_column(String(80))
    state: Mapped[str] = mapped_column(String(16), default="ESTIMATED", index=True)
    currency: Mapped[str] = mapped_column(String(8), default="USD")
    estimated_minor: Mapped[int] = mapped_column(Integer, default=0)
    reserved_minor: Mapped[int] = mapped_column(Integer, default=0)
    settled_minor: Mapped[int] = mapped_column(Integer, default=0)
    evidence: Mapped[str] = mapped_column(String(512), default="")
    stage: Mapped[str] = mapped_column(String(32), default="")
    day: Mapped[Any] = mapped_column(Date, default=utcnow, index=True)
    created_at: Mapped[Any] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[Any] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class KillSwitch(Base):
    __tablename__ = "kill_switch"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)  # singleton row id=1
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    reason: Mapped[str] = mapped_column(String(512), default="")
    updated_at: Mapped[Any] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class Approval(Base):
    __tablename__ = "approvals"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"), index=True)
    kind: Mapped[str] = mapped_column(String(16))  # approval1|approval2
    required_config_hash: Mapped[str] = mapped_column(String(64), default="")
    decision: Mapped[str] = mapped_column(
        String(16), default="pending"
    )  # approved|rejected|pending
    decided_by: Mapped[str] = mapped_column(String(128), default="")
    # owner | developer_test | automatic_test | lead_final | policy_check | unknown (decided before roles existed)
    approver_role: Mapped[str] = mapped_column(
        String(24), default="unknown", server_default="unknown"
    )
    notes: Mapped[str] = mapped_column(String(1024), default="")
    decided_at: Mapped[Any] = mapped_column(DateTime, nullable=True, default=None)


class TimelineVersionRow(Base):
    __tablename__ = "timeline_versions"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"), index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    parent_version: Mapped[int | None] = mapped_column(Integer, default=None)
    timeline_hash: Mapped[str] = mapped_column(String(64))
    content_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    invalidated: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[Any] = mapped_column(DateTime, default=utcnow)
    __table_args__ = (UniqueConstraint("job_id", "version", name="uq_job_version"),)


class OwnerMediaRow(Base):
    __tablename__ = "owner_media_items"

    item_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    kind: Mapped[str] = mapped_column(String(8))  # photo|video
    rights_record_id: Mapped[str] = mapped_column(ForeignKey("rights_records.rights_id"))
    object_key: Mapped[str] = mapped_column(String(512))
    sha256: Mapped[str] = mapped_column(String(64))
    analysis_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[Any] = mapped_column(DateTime, default=utcnow)


class RightsRecordRow(Base):
    __tablename__ = "rights_records"

    rights_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    kind: Mapped[str] = mapped_column(String(32))
    subject: Mapped[str] = mapped_column(String(256), default="")
    consent: Mapped[str] = mapped_column(String(16), default="pending")
    commercial_use_cleared: Mapped[bool] = mapped_column(Boolean, default=False)
    synthetic_fixture: Mapped[bool] = mapped_column(Boolean, default=True)
    evidence_ref: Mapped[str | None] = mapped_column(String(512), default=None)
    valid_until: Mapped[str | None] = mapped_column(String(10), default=None)
    meta_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[Any] = mapped_column(DateTime, default=utcnow)


class CacheEntryRow(Base):
    __tablename__ = "cache_entries"

    cache_key: Mapped[str] = mapped_column(String(80), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    artifact_id: Mapped[str] = mapped_column(ForeignKey("artifacts.artifact_id"))
    stage: Mapped[str] = mapped_column(String(64), default="")
    result_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)
    hits: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[Any] = mapped_column(DateTime, default=utcnow)


class QuotaObservation(Base):
    __tablename__ = "quota_observations"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    provider_id: Mapped[str] = mapped_column(String(128), index=True)
    observed_at: Mapped[Any] = mapped_column(DateTime, default=utcnow)
    quota_kind: Mapped[str] = mapped_column(String(64), default="")
    value: Mapped[float] = mapped_column(Float, default=0.0)
    note: Mapped[str] = mapped_column(String(512), default="")


class DeletionRequest(Base):
    __tablename__ = "deletion_requests"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    subject: Mapped[str] = mapped_column(String(256))
    status: Mapped[str] = mapped_column(String(16), default="open")  # open|done|blocked
    audit_ref: Mapped[str | None] = mapped_column(String(512), default=None)
    requested_at: Mapped[Any] = mapped_column(DateTime, default=utcnow)


class AdapterRegistrationRow(Base):
    __tablename__ = "adapter_registrations"

    adapter_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    version: Mapped[str] = mapped_column(String(32))
    capability: Mapped[str] = mapped_column(String(64))
    bench_only: Mapped[bool] = mapped_column(Boolean, default=False)
    registered_at: Mapped[Any] = mapped_column(DateTime, default=utcnow)
