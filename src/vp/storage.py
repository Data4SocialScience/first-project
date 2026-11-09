"""Object store + artifact store (brief §5.10).

The object store holds opaque bytes; the artifact store owns identity,
content hashes, metadata, lineage and tenant scoping. The offline profile
uses the filesystem backend (no network); the runtime backend is the
SeaweedFS S3 endpoint on 127.0.0.1:9000 (wired in M4; ADR-0001 pattern).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from vp.db.models import ArtifactRow, CacheEntryRow, LineageEdgeRow, StageRun
from vp.domain.artifacts import object_key_for
from vp.hashing import sha256_hex
from vp.ids import new_id


class ObjectStore(Protocol):
    def put(self, key: str, data: bytes, content_type: str) -> None: ...
    def get(self, key: str) -> bytes: ...
    def exists(self, key: str) -> bool: ...
    def delete(self, key: str) -> None: ...


class FilesystemObjectStore:
    """Local backend for the offline profile. Root is tenant-agnostic; the
    tenant scoping lives in the key (`tenant/...`)."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        safe = key.replace("\\", "/").lstrip("/")
        if ".." in safe.split("/"):
            raise ValueError(f"illegal object key: {key!r}")
        return self.root / safe

    def put(self, key: str, data: bytes, content_type: str) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def get(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def exists(self, key: str) -> bool:
        return self._path(key).exists()

    def delete(self, key: str) -> None:
        path = self._path(key)
        if path.exists():
            path.unlink()


def object_store_from_env() -> FilesystemObjectStore:
    root = os.environ.get("VP_OBJECT_STORE_DIR", ".artifacts")
    return FilesystemObjectStore(Path(root))


class ArtifactStore:
    """Transactional facade over the object store + artifact records."""

    def __init__(self, session: Session, objects: ObjectStore) -> None:
        self.session = session
        self.objects = objects

    def put(
        self,
        *,
        tenant_id: str,
        job_id: str | None,
        data: bytes,
        media_type: str,
        produced_by_stage_run: str | None = None,
        adapter_id: str | None = None,
        adapter_version: str | None = None,
        exact_params: dict[str, Any] | None = None,
        seed: int | None = None,
        profile_hashes: dict[str, str] | None = None,
        synthetic: bool = True,
        parent_ids: tuple[str, ...] = (),
        artifact_id: str | None = None,
    ) -> ArtifactRow:
        aid = artifact_id or new_id("art")
        key = object_key_for(tenant_id, aid, media_type)
        self.objects.put(key, data, media_type)
        row = ArtifactRow(
            artifact_id=aid,
            tenant_id=tenant_id,
            job_id=job_id,
            object_key=key,
            sha256=sha256_hex(data),
            media_type=media_type,
            size_bytes=len(data),
            produced_by_stage_run=produced_by_stage_run,
            adapter_id=adapter_id,
            adapter_version=adapter_version,
            params_json=exact_params or {},
            seed=seed,
            profile_hashes_json=profile_hashes or {},
            synthetic=synthetic,
        )
        self.session.add(row)
        for parent in parent_ids:
            self.session.add(LineageEdgeRow(parent_id=parent, child_id=aid))
        self.session.flush()
        return row

    def get_row(self, artifact_id: str) -> ArtifactRow:
        row = self.session.get(ArtifactRow, artifact_id)
        if row is None:
            raise KeyError(f"unknown artifact {artifact_id!r}")
        return row

    def get_bytes(self, artifact_id: str) -> bytes:
        row = self.get_row(artifact_id)
        return self.objects.get(row.object_key)

    def ref_dict(self, artifact_id: str) -> dict[str, Any]:
        """ArtifactRef-compatible dict (contracts never carry bytes)."""
        row = self.get_row(artifact_id)
        return {
            "artifact_id": row.artifact_id,
            "tenant_id": row.tenant_id,
            "object_key": row.object_key,
            "sha256": row.sha256,
            "media_type": row.media_type,
            "schema_version": row.schema_version or "1",
            "size_bytes": row.size_bytes or 0,
            "synthetic": bool(row.synthetic),
        }

    def descendants_exclusively_owned(self, artifact_id: str) -> list[str]:
        """Artifacts whose ancestors to the root are exclusively within `artifact_id`'s
        deletion tree (§5.10/§5.16). Shared artifacts (with any external parent) are never auto-removed."""
        exclusive_set: set[str] = {artifact_id}
        queue = [artifact_id]

        while queue:
            curr = queue.pop(0)
            children = (
                self.session.execute(
                    select(LineageEdgeRow.child_id).where(LineageEdgeRow.parent_id == curr)
                )
                .scalars()
                .all()
            )
            for child in children:
                if child in exclusive_set:
                    continue
                parents = (
                    self.session.execute(
                        select(LineageEdgeRow.parent_id).where(LineageEdgeRow.child_id == child)
                    )
                    .scalars()
                    .all()
                )
                if set(parents).issubset(exclusive_set):
                    exclusive_set.add(child)
                    queue.append(child)

        exclusive_set.discard(artifact_id)
        return sorted(exclusive_set)

    def delete(self, artifact_id: str) -> None:
        """Delete an artifact, removing its storage object, artifact row, cache entries, and lineage edges."""
        row = self.session.get(ArtifactRow, artifact_id)
        if row is not None:
            self.objects.delete(row.object_key)
            from sqlalchemy import delete as sql_delete

            self.session.execute(
                sql_delete(CacheEntryRow).where(CacheEntryRow.artifact_id == artifact_id)
            )
            self.session.execute(
                sql_delete(LineageEdgeRow).where(
                    (LineageEdgeRow.parent_id == artifact_id)
                    | (LineageEdgeRow.child_id == artifact_id)
                )
            )
            self.session.delete(row)
            self.session.flush()


def lookup_cache(
    session: Session, cache_key: str
) -> tuple[CacheEntryRow | None, ArtifactRow | None]:
    entry = session.get(CacheEntryRow, cache_key)
    if entry is None:
        return None, None
    art = session.get(ArtifactRow, entry.artifact_id)
    if art is None:  # dangling cache entry: treat as miss
        return None, None
    entry.hits += 1
    return entry, art


def record_cache_hit(
    session: Session,
    *,
    tenant_id: str,
    job_id: str,
    stage: str,
    cache_key: str,
    artifact_id: str,
) -> StageRun:
    """Cache hits still create a stage-run record pointing at the reused
    artifact (brief §5.10)."""
    run = StageRun(
        id=new_id("run"),
        tenant_id=tenant_id,
        job_id=job_id,
        stage=stage,
        status="cached",
        cache_key=cache_key,
        ended_at=None,
    )
    session.add(run)
    session.flush()
    return run


def record_cache_entry(
    session: Session, *, cache_key: str, artifact: ArtifactRow, stage: str
) -> CacheEntryRow:
    entry = CacheEntryRow(
        cache_key=cache_key,
        tenant_id=artifact.tenant_id,
        artifact_id=artifact.artifact_id,
        stage=stage,
    )
    session.add(entry)
    return entry
