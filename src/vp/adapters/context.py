"""Per-run context handed to adapters (brief §5.4/§5.10).

Adapters never touch the DB directly; they write artifacts through this
context, which records hashes, lineage, params and synthetic flags. Bytes
flow adapter → store; results carry references only.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from vp.storage import ArtifactStore


@dataclass(frozen=True)
class StageContext:
    """Stage identity + store handle passed to the StageRunner."""

    tenant_id: str
    job_id: str
    stage: str
    store: ArtifactStore
    profile_hashes: dict[str, str]
    policy_version: str = "1"
    run_id: str | None = None


@dataclass
class AdapterRunContext:
    stage_ctx: StageContext
    stage_run_id: str
    seed: int | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def store(self) -> ArtifactStore:
        return self.stage_ctx.store

    @property
    def tenant_id(self) -> str:
        return self.stage_ctx.tenant_id

    @property
    def job_id(self) -> str:
        return self.stage_ctx.job_id

    def write_artifact(
        self,
        data: bytes,
        *,
        media_type: str,
        synthetic: bool = True,
        parent_ids: tuple[str, ...] = (),
        adapter_id: str,
        adapter_version: str,
        exact_params: dict[str, Any] | None = None,
        artifact_id: str | None = None,
    ) -> dict[str, Any]:
        row = self.store.put(
            tenant_id=self.tenant_id,
            job_id=self.job_id,
            data=data,
            media_type=media_type,
            produced_by_stage_run=self.stage_run_id,
            adapter_id=adapter_id,
            adapter_version=adapter_version,
            exact_params=exact_params or {},
            seed=self.seed,
            profile_hashes=self.stage_ctx.profile_hashes,
            synthetic=synthetic,
            parent_ids=parent_ids,
            artifact_id=artifact_id,
        )
        return self.store.ref_dict(row.artifact_id)

    def read_bytes(self, artifact_id: str) -> bytes:
        return self.store.get_bytes(artifact_id)
