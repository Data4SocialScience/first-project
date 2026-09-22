"""Contract foundations (brief §5.4).

Every capability has a versioned typed request/result pair. Media and large
artifacts cross boundaries as an ArtifactRef (ID + object-store reference +
SHA-256 + media type + schema version), never bytes. `tenant_id` is present in
all persistent domain records from day one (brief §5.1).
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from vp.ids import new_id


class Capability(StrEnum):
    """One value per capability contract listed in brief §5.4."""

    RESEARCH = "research"
    EVIDENCE_REVIEW = "evidence_review"
    BRIEF_NORMALIZATION = "brief_normalization"
    SCRIPT_WRITING = "script_writing"
    SCRIPT_REVIEW = "script_review"
    SHOT_PLANNING = "shot_planning"
    EDIT_PLANNING = "edit_planning"
    PLANNING_PREVIEW = "planning_preview"
    VOICE = "voice"
    AVATAR = "avatar"
    STOCK_BROLL = "stock_broll"
    VIDEO_GENERATION = "video_generation"
    IMAGE_GENERATION = "image_generation"
    OWNER_MEDIA_ANALYSIS = "owner_media_analysis"
    ASSET_MATCHING = "asset_matching"
    GRAPHICS = "graphics"
    CAPTIONS = "captions"
    MUSIC = "music"
    SFX = "sfx"
    REFRAMING = "reframing"
    TIMELINE_BUILDING = "timeline_building"
    RENDERING = "rendering"
    TIMELINE_INTERCHANGE = "timeline_interchange"
    TECHNICAL_QC = "technical_qc"
    VISUAL_QC = "visual_qc"
    EDIT_QC = "edit_qc"
    POLICY_QC = "policy_qc"
    METADATA_THUMBNAIL = "metadata_thumbnail"
    PUBLISHING = "publishing"
    DELIVERY_VERIFICATION = "delivery_verification"
    RETENTION = "retention"


CONTRACT_SCHEMA_VERSION = "1"


class ArtifactRef(BaseModel):
    """Reference to an artifact in the object store. Never carries bytes."""

    model_config = ConfigDict(frozen=True)

    artifact_id: str = Field(default_factory=lambda: new_id("art"))
    tenant_id: str
    object_key: str  # opaque, tenant-scoped; raw hashes are not object names (§5.10)
    sha256: str  # of the artifact content
    media_type: str  # e.g. video/mp4, audio/wav, image/png, application/json
    schema_version: str = CONTRACT_SCHEMA_VERSION
    size_bytes: int = Field(ge=0, default=0)
    synthetic: bool = False  # synthetic output drives disclosure (brief §5.15)


class MetricValue(BaseModel):
    """QC metric evidence. Explicit non-pass states route by policy (§5.12)."""

    code: str
    value: str | float | int | bool | None = None
    state: str = "MEASURED"  # MEASURED|NOT_EVALUATED|UNAVAILABLE|UNLICENSED|LOW_CONFIDENCE
    metric_revision: str | None = None  # exact code revision, never faked
    detail: dict[str, Any] = Field(default_factory=dict)


class BaseRequest(BaseModel):
    """Common request envelope. Concrete contracts add typed fields."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: str = CONTRACT_SCHEMA_VERSION
    tenant_id: str
    job_id: str
    stage_run_id: str | None = None
    seed: int | None = None  # adapters declare whether they honour it
    params: dict[str, Any] = Field(default_factory=dict)


class BaseResult(BaseModel):
    """Common result envelope. Concrete contracts add typed fields."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: str = CONTRACT_SCHEMA_VERSION
    request_id: str
    artifacts: tuple[ArtifactRef, ...] = ()
    metrics: tuple[MetricValue, ...] = ()
    adapter_id: str
    adapter_version: str
    provider_request_id: str | None = None  # recorded, never trusted as reproducibility (§5.5)
    cost: CostUsage | None = None


class CostUsage(BaseModel):
    """Provider-reported usage evidence. Internal estimates live in the ledger."""

    model_config = ConfigDict(frozen=True)

    amount_minor: int = Field(ge=0)
    currency: str
    billing_unit: str
    evidence: str  # e.g. provider response header/field name
    gpu_seconds: float | None = None


BaseResult.model_rebuild()
