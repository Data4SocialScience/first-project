"""Real avatar outputs must not inherit procedural-fixture clearance."""

from types import SimpleNamespace

import pytest

from vp.adapters.registry import AdapterRegistry
from vp.domain.lipsync_rights import real_lipsync_components
from vp.pipeline import OfflinePipeline, PipelinePaths
from vp.storage import ArtifactStore, FilesystemObjectStore


def test_real_lipsync_does_not_inherit_fixture_rights(session, tmp_path):
    objects = FilesystemObjectStore(tmp_path / "objects")
    store = ArtifactStore(session, objects)
    row = store.put(
        tenant_id="t",
        job_id=None,
        data=b"real output",
        media_type="video/mp4",
        adapter_id="lipsync_avatar",
        adapter_version="1",
        exact_params={"simulated_backend": False, "source_sha256": "a" * 64},
    )
    pipe = OfflinePipeline(session, AdapterRegistry(), objects, PipelinePaths(work_dir=tmp_path))
    components = pipe._collect_job_components(
        "t", {"avatar": store.ref_dict(row.artifact_id)}, [], None
    )
    assert all(not c["commercial_use_cleared"] for c in components)
    assert len(components) == 2


@pytest.mark.parametrize(
    "fault",
    [None, "fixture", "tenant", "source", "expired", "no_evidence", "no_consent", "ambiguous"],
)
def test_scoped_clearances_require_evidence_and_current_matching_records(fault):
    rows = [
        SimpleNamespace(
            tenant_id="t",
            kind=kind,
            subject=subject,
            synthetic_fixture=False,
            commercial_use_cleared=True,
            consent="granted",
            evidence_ref="private://reviewed-clearance",
            valid_until=None,
            meta_json={"licence_type": "reviewed"},
        )
        for kind, subject in (
            ("face", "presenter:" + "a" * 64),
            ("ai_output", "ByteDance/LatentSync-1.6"),
        )
    ]
    if fault == "fixture":
        rows[0].synthetic_fixture = True
    if fault == "tenant":
        rows[0].tenant_id = "other"
    if fault == "source":
        rows[0].subject = "presenter:" + "b" * 64
    if fault == "expired":
        rows[0].valid_until = "2000-01-01"
    if fault == "no_evidence":
        rows[0].evidence_ref = None
    if fault == "no_consent":
        rows[0].consent = "not_applicable"
    if fault == "ambiguous":
        rows.append(rows[0])
    components = real_lipsync_components("t", "a" * 64, rows)
    assert components[0]["commercial_use_cleared"] == (fault is None)
    assert components[1]["commercial_use_cleared"] is True
