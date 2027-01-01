"""Non-functional targets (brief §2.4).

Every value is a default, never a constant. All targets live in one
versioned, schema-validated YAML file (`config/targets.yaml`), never in code.
Resolution order: built-in defaults → tenant → format (long_form|shorts) →
job override. Changing a target is a config edit only; invalid values are
rejected with a clear message. Resolved targets are frozen and hashed with
each job like the stack profile.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, ValidationError, field_validator

from vp.hashing import canonical_hash

TARGETS_SCHEMA_VERSION = "1"

FORMATS = ("long_form", "shorts")

# Spend limits a brief (the job layer) may lower but never raise.
SPEND_CAP_FIELDS = (
    "cost_cap_long_minor",
    "cost_cap_short_minor",
    "daily_spend_cap_minor",
    "daily_spend_warn_minor",
)


class ResolvedTargets(BaseModel):
    """Typed view of every target field from brief §2.4 (defaults shown there)."""

    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)

    schema_version: str = TARGETS_SCHEMA_VERSION

    # Output format
    long_width: int = Field(default=1920, ge=1)
    long_height: int = Field(default=1080, ge=1)
    long_fps: float = Field(default=30.0, gt=0)
    shorts_width: int = Field(default=1080, ge=1)
    shorts_height: int = Field(default=1920, ge=1)
    shorts_fps: float = Field(default=30.0, gt=0)

    # Lengths (seconds)
    long_target_duration_s: int = Field(default=480, ge=1)
    long_min_duration_s: int = Field(default=120, ge=1)
    long_max_duration_s: int = Field(default=1200, ge=1)
    shorts_target_duration_s: int = Field(default=45, ge=1)
    shorts_min_duration_s: int = Field(default=15, ge=1)
    shorts_max_duration_s: int = Field(default=60, ge=1)

    # Languages: per-job choice from supported set (ur, en)
    supported_languages: tuple[str, str] = ("ur", "en")

    # Throughput & concurrency
    daily_long_form_jobs: int = Field(default=3, ge=1)
    daily_shorts_jobs: int = Field(default=6, ge=1)
    concurrent_master_renders: int = Field(default=1, ge=1)
    concurrent_pre_render_jobs: int = Field(default=2, ge=1)

    # Machine-time budgets (seconds; reference machine, brief §2.4)
    intake_to_approval1_s: int = Field(default=1200, ge=1)
    approval1_to_proxy_s: int = Field(default=2700, ge=1)
    proxy_render_s: int = Field(default=900, ge=1)
    master_render_long_s: int = Field(default=5400, ge=1)
    master_render_short_s: int = Field(default=900, ge=1)
    proxy_width: int = Field(default=960, ge=1)
    proxy_height: int = Field(default=540, ge=1)

    # Cost caps (minor units, USD). Owner: $5.00 a sprint (1 Jan 2027), warn at $3.00 (24 Dec 2026).
    cost_cap_long_minor: int = Field(default=300, ge=0)  # $3.00
    cost_cap_short_minor: int = Field(default=300, ge=0)  # $3.00
    daily_spend_cap_minor: int = Field(default=500, ge=0)  # $5.00
    daily_spend_warn_minor: int = Field(default=300, ge=0)  # $3.00
    currency: str = "USD"
    avatar_cost_per_accepted_minute_minor: int = Field(default=60, ge=0)  # $0.60

    # The daily cap and warning before any brief lowered them. Set by
    # resolve_targets, never from a document or brief. The shared record and the
    # kill switch use these; a job's own lower limit only limits that job.
    _owner_daily_cap_minor: int | None = PrivateAttr(default=None)
    _owner_daily_warn_minor: int | None = PrivateAttr(default=None)

    @property
    def owner_daily_spend_cap_minor(self) -> int:
        if self._owner_daily_cap_minor is None:
            return self.daily_spend_cap_minor
        return self._owner_daily_cap_minor

    @property
    def owner_daily_spend_warn_minor(self) -> int:
        if self._owner_daily_warn_minor is None:
            return self.daily_spend_warn_minor
        return self._owner_daily_warn_minor

    # AI-generated footage budget per video (seconds)
    gen_footage_max_long_s: int = Field(default=45, ge=0)
    gen_footage_max_short_s: int = Field(default=10, ge=0)

    # Repair & fallback
    max_repairs_per_scene: int = Field(default=2, ge=0)

    # Loudness (EBU R128)
    loudness_lufs: float = Field(default=-14.0, le=-1.0)
    true_peak_dbtp: float = Field(default=-1.0, le=0.0)

    # Retention (days)
    retention_master_days: int = Field(default=90, ge=1)
    retention_proxy_days: int = Field(default=14, ge=1)
    retention_failed_days: int = Field(default=30, ge=1)

    # Local storage
    object_store_cap_gb: float = Field(default=25.0, gt=0)
    min_free_disk_gb: float = Field(default=8.0, gt=0)

    # Spoken duration estimation & language rules
    urdu_chars_per_second: float = Field(default=13.5, gt=0)
    english_chars_per_second: float = Field(default=16.0, gt=0)
    spoken_duration_tolerance_pct: float = Field(default=0.15, ge=0.0, le=1.0)
    latin_script_allowlist: tuple[str, ...] = ("OPEC", "WTI", "IMF", "UN", "NATO", "AI", "US", "USD", "GDP")

    @field_validator("supported_languages", mode="after")
    @classmethod
    def _langs(cls, v: tuple[str, str]) -> tuple[str, str]:
        if sorted(v) != ["en", "ur"]:
            raise ValueError("supported_languages must be ('ur', 'en') per brief §2.4")
        return v


class TargetsDocument(BaseModel):
    """The versioned YAML document shape for config/targets.yaml."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = TARGETS_SCHEMA_VERSION
    defaults: dict[str, Any] = Field(default_factory=dict)
    per_format: dict[str, dict[str, Any]] = Field(default_factory=dict)
    per_tenant: dict[str, dict[str, Any]] = Field(default_factory=dict)


def load_targets_document(path: Path) -> TargetsDocument:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    try:
        return TargetsDocument.model_validate(raw)
    except ValidationError as exc:
        raise ValueError(f"invalid targets document {path}: {exc}") from exc


def resolve_targets(
    doc: TargetsDocument,
    *,
    fmt: str,
    tenant_id: str | None = None,
    job_overrides: dict[str, Any] | None = None,
) -> ResolvedTargets:
    """defaults → tenant → format → job (brief §2.4). Every override key must
    be a known field; unknown keys are a hard error, not a silent pass."""
    if fmt not in FORMATS:
        raise ValueError(f"unknown format {fmt!r}; expected one of {FORMATS}")

    merged: dict[str, Any] = {}
    layers = [
        ("defaults", doc.defaults),
        ("tenant", doc.per_tenant.get(tenant_id or "", {})),
        ("format", doc.per_format.get(fmt, {})),
    ]
    for layer_name, layer in layers:
        _merge_layer(merged, layer_name, layer)

    try:
        configured = ResolvedTargets(**merged)
    except ValidationError as exc:
        raise ValueError(f"invalid resolved targets: {exc}") from exc
    _check_spend_caps(configured)

    job = dict(job_overrides or {})
    for key in SPEND_CAP_FIELDS:
        if key not in job:
            continue
        value = job[key]
        if not isinstance(value, int) or isinstance(value, bool):
            raise ValueError(f"job override {key!r} must be a whole number of cents")
        if value > getattr(configured, key):
            raise ValueError(
                f"a brief cannot raise {key} above the configured "
                f"{getattr(configured, key)} cents; only config/targets.yaml can"
            )
    _merge_layer(merged, "job", job)
    if "daily_spend_cap_minor" in job:
        # A brief that lowers the daily stop also lowers any limit it did not set
        # that would now be above it; the warning then comes at the stop.
        daily = int(job["daily_spend_cap_minor"])
        for key in ("cost_cap_long_minor", "cost_cap_short_minor", "daily_spend_warn_minor"):
            if key not in job:
                merged[key] = min(getattr(configured, key), daily)

    try:
        resolved = ResolvedTargets(**merged)
    except ValidationError as exc:
        raise ValueError(f"invalid resolved targets: {exc}") from exc
    _check_spend_caps(resolved)
    resolved._owner_daily_cap_minor = configured.daily_spend_cap_minor
    resolved._owner_daily_warn_minor = configured.daily_spend_warn_minor

    # Cross-field sanity: lengths must stay ordered.
    if not (
        resolved.long_min_duration_s
        <= resolved.long_target_duration_s
        <= resolved.long_max_duration_s
    ):
        raise ValueError("long-form min/target/max durations are inconsistent")
    if not (
        resolved.shorts_min_duration_s
        <= resolved.shorts_target_duration_s
        <= resolved.shorts_max_duration_s
    ):
        raise ValueError("shorts min/target/max durations are inconsistent")
    return resolved


def _merge_layer(merged: dict[str, Any], layer_name: str, layer: dict[str, Any]) -> None:
    for key, value in layer.items():
        if key not in ResolvedTargets.model_fields:
            raise ValueError(
                f"unknown target field {key!r} in {layer_name} overrides; "
                f"valid fields: {sorted(ResolvedTargets.model_fields)}"
            )
        merged[key] = value


def _check_spend_caps(t: ResolvedTargets) -> None:
    """No single video may be allowed to spend more than a whole day."""
    daily = t.daily_spend_cap_minor
    for key in ("cost_cap_long_minor", "cost_cap_short_minor"):
        if getattr(t, key) > daily:
            raise ValueError(
                f"{key} ({getattr(t, key)} cents) is above daily_spend_cap_minor ({daily} cents)"
            )
    if t.daily_spend_warn_minor > daily:
        raise ValueError(
            f"daily_spend_warn_minor ({t.daily_spend_warn_minor} cents) is above "
            f"daily_spend_cap_minor ({daily} cents)"
        )


def targets_hash(resolved: ResolvedTargets) -> str:
    return canonical_hash(resolved)
