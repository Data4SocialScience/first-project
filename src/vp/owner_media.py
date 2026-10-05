"""Owner media import service (brief §5.8).

Files enter the library with a rights record (synthetic fixtures are the
default until owner-authorized records exist), are stored as artifacts, and
are analysed (duration/resolution/fps/orientation). Inserts reference items
by durable IDs, never by path or literal text.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from vp.db.models import OwnerMediaRow, RightsRecordRow
from vp.domain.owner_media import OwnerMediaItem
from vp.domain.rights import ConsentStatus, RightsKind, RightsRecord
from vp.hashing import sha256_hex
from vp.ids import new_id
from vp.media.ffmpeg import ffprobe
from vp.storage import ArtifactStore


def create_rights_record(
    session: Session,
    *,
    tenant_id: str,
    kind: RightsKind,
    subject: str = "",
    synthetic_fixture: bool = True,
    commercial_use_cleared: bool = False,
    consent: ConsentStatus = ConsentStatus.PENDING,
    evidence_ref: str | None = None,
) -> RightsRecordRow:
    record = RightsRecord(
        tenant_id=tenant_id,
        kind=kind,
        subject=subject,
        synthetic_fixture=synthetic_fixture,
        commercial_use_cleared=commercial_use_cleared,
        consent=consent,
        evidence_ref=evidence_ref,
    )
    row = RightsRecordRow(
        rights_id=record.rights_id,
        tenant_id=tenant_id,
        kind=record.kind.value,
        subject=record.subject,
        consent=record.consent.value,
        commercial_use_cleared=record.commercial_use_cleared,
        synthetic_fixture=record.synthetic_fixture,
        evidence_ref=record.evidence_ref,
        meta_json={},
    )
    session.add(row)
    session.flush()
    return row


def import_owner_media(
    session: Session,
    store: ArtifactStore,
    *,
    tenant_id: str,
    path: Path,
    kind: str,  # photo | video
    rights_record_id: str,
    synthetic: bool = True,
    job_id: str | None = None,
) -> OwnerMediaItem:
    """Import one owner file: store bytes + analysis + rights binding."""
    if not path.exists():
        raise FileNotFoundError(path)
    data = path.read_bytes()
    art = store.put(
        tenant_id=tenant_id,
        job_id=job_id,
        data=data,
        media_type="image/png" if kind == "photo" else "video/mp4",
        synthetic=synthetic,
        adapter_id="owner_import",
        adapter_version="1.0.0",
        exact_params={"source_name": path.name, "source_sha256": sha256_hex(data)},
    )
    analysis: dict[str, Any] = {}
    if kind == "video":
        import tempfile

        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "probe.mp4"
            p.write_bytes(data)
            probe = ffprobe(p)
        analysis = {
            "duration_s": probe.duration_s,
            "width": probe.width,
            "height": probe.height,
            "fps": probe.fps,
            "orientation": (
                "landscape" if (probe.width or 0) > (probe.height or 0) else "portrait"
            ),
            "face_count": None,
            "faces": "NOT_EVALUATED",  # explicit state until M4 analysis (§5.12)
        }
    else:
        analysis = {"kind": "photo", "faces": "NOT_EVALUATED"}
    item_id = new_id("om")
    row = OwnerMediaRow(
        item_id=item_id,
        tenant_id=tenant_id,
        kind=kind,
        rights_record_id=rights_record_id,
        object_key=art.object_key,
        sha256=art.sha256,
        analysis_json=analysis,
    )
    session.add(row)
    session.flush()
    return OwnerMediaItem(
        item_id=item_id,
        tenant_id=tenant_id,
        kind=kind,  # type: ignore[arg-type]
        rights_record_id=rights_record_id,
        analysis=analysis,
    )


def insert_request_for(
    item: OwnerMediaItem,
    *,
    anchor: dict[str, Any],
    treatment: dict[str, Any],
    store: ArtifactStore,
) -> dict[str, Any]:
    """Build an owner insert request bound to the item's artifact (§5.8)."""
    from sqlalchemy import select

    from vp.db.models import ArtifactRow

    row = store.session.execute(
        select(OwnerMediaRow).where(OwnerMediaRow.item_id == item.item_id)
    ).scalar_one()
    art = store.session.execute(
        select(ArtifactRow).where(ArtifactRow.object_key == row.object_key)
    ).scalar_one()
    return {
        "insert_id": new_id("ins"),
        "anchor": anchor,
        "treatment": treatment,
        "media": store.ref_dict(art.artifact_id),
        "rights_record_id": item.rights_record_id,
    }


def owner_media_json(item: OwnerMediaItem) -> str:
    return json.dumps(item.model_dump(mode="json"), indent=2)
