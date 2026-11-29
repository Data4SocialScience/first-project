"""Repeated presenter appearances must follow the canonical narration clock."""

import json

import pytest

from vp.adapters.builtins.edit_adapters import EditPlanCompiler
from vp.adapters.context import AdapterRunContext, StageContext
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import TimelineBuildingRequest
from vp.db.models import Job
from vp.failures import PipelineFailure
from vp.storage import ArtifactStore, FilesystemObjectStore


@pytest.mark.parametrize(
    "transition,aligned,master_duration",
    [("cut", True, 9), ("cross_dissolve", True, 9), ("cut", False, 9), ("cut", True, 5)],
)
def test_presenter_clock(session, tmp_path, transition, aligned, master_duration):
    session.add(Job(id="j", tenant_id="t", format="long_form"))
    session.flush()
    store = ArtifactStore(session, FilesystemObjectStore(tmp_path / "objects"))

    def put(data, media):
        row = store.put(tenant_id="t", job_id="j", data=data, media_type=media)
        return store.ref_dict(row.artifact_id)

    avatar = put(b"presenter", "video/mp4")
    stock = put(b"stock", "video/mp4")
    plan = {
        "scenes": [
            {
                "scene_id": str(i),
                "script_segment_ids": ["seg"],
                "source_policy": {"primary": source},
                "target_duration_s": 3,
                "timeline_start_s": i * 3,
            }
            for i, source in enumerate(("avatar", "stock", "avatar"))
        ]
    }
    ref = ArtifactRef.model_validate(put(json.dumps(plan).encode(), "application/json"))
    ctx = AdapterRunContext(
        stage_ctx=StageContext("t", "j", "timeline", store, {}), stage_run_id="run"
    )
    req = TimelineBuildingRequest(
        tenant_id="t",
        job_id="j",
        edit_plan_ref=ref,
        style_profile_hash="test",
        params={
            "assets": {"avatar": avatar, "stock": stock},
            "media_meta": {
                avatar["artifact_id"]: {
                    "duration_s": master_duration,
                    "narration_aligned": aligned,
                },
                stock["artifact_id"]: {"duration_s": 3},
            },
            "timeline_id": "tl",
            "job_id": "j",
            "tenant_id": "t",
            "total_duration_s": 9,
            "style_transitions": [transition],
        },
    )
    if aligned and master_duration < 9:
        with pytest.raises(PipelineFailure, match="master interval"):
            EditPlanCompiler(ctx).execute(req)
        return
    result = EditPlanCompiler(ctx).execute(req)
    timeline = json.loads(store.get_bytes(result["artifacts"][0]["artifact_id"]))
    clips = [c for c in timeline["video_clips"] if c["artifact"]["sha256"] == avatar["sha256"]]
    assert len(clips) == 2
    if aligned:
        assert all(abs(c["source_in_s"] - c["timeline_start_s"]) < 1e-6 for c in clips)
        from vp.adapters.builtins.render_adapters import EditQCChecker
        from vp.contracts.base import Capability
        from vp.contracts.capabilities import QCRequest

        def qc(value):
            subject = ArtifactRef.model_validate(
                put(json.dumps(value).encode(), "application/json")
            )
            return EditQCChecker(ctx).execute(
                QCRequest(
                    tenant_id="t",
                    job_id="j",
                    capability=Capability.EDIT_QC,
                    subject_ref=subject,
                    params={"min_reuse_distance_s": 45},
                )
            )

        checked = qc(timeline)
        assert all(
            c["passed"] for c in checked["checks"] if c["check"].startswith("presenter_clock")
        )
        assert next(c["passed"] for c in checked["checks"] if c["check"] == "no_close_reuse")
        from vp.adapters.builtins.edit_adapters import FakeReframing
        from vp.contracts.capabilities import ReframingRequest

        source_ref = ArtifactRef.model_validate(
            put(json.dumps(timeline).encode(), "application/json")
        )
        portrait_result = FakeReframing(ctx).execute(
            ReframingRequest(tenant_id="t", job_id="j", timeline_ref=source_ref)
        )
        portrait = json.loads(store.get_bytes(portrait_result["artifacts"][0]["artifact_id"]))
        assert all(
            c["crop_fit"]["mode"] == "blur_fill"
            for c in portrait["video_clips"]
            if c["visual_intent"].get("narration_aligned")
        )
        changed = next(
            c
            for c in reversed(timeline["video_clips"])
            if c["artifact"]["sha256"] == avatar["sha256"]
        )
        changed["source_in_s"] -= 0.5
        changed["source_out_s"] -= 0.5
        assert any(
            not c["passed"]
            for c in qc(timeline)["checks"]
            if c["check"].startswith("presenter_clock")
        )

        changed["source_in_s"] += 0.5
        changed["source_out_s"] += 0.5
        changed["visual_intent"]["narration_master_duration_s"] = "invalid"
        assert any(
            not c["passed"]
            for c in qc(timeline)["checks"]
            if c["check"].startswith("presenter_clock")
        )
    else:
        assert clips[1]["source_in_s"] != clips[1]["timeline_start_s"]
